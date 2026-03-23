# IMPL_PLAN — CCH 供应商 → NewAPI 渠道同步工具

Session: `WFS-cch-channel-sync`  
Date: 2026-03-20  
Mode: plan

---

## 1) Requirements Summary

### 1.1 目标
构建一个基于 **Python + uv + git** 的可执行工具，将 **CCH 库供应商数据** 同步到 **NewAPI 渠道表**，用于新建渠道。

### 1.2 必选约束
1. 已确认源表：PostgreSQL `public.providers`  
2. 已确认目标表：MySQL `channels`  
3. 支持幂等写入（重复执行不重复建渠道）  
4. 提供清晰日志、错误处理、可追踪输出  
5. 测试覆盖公有函数、边界条件、异常路径  
6. 所有用户文档存放在 `docs/`
7. 保留后续扩展：支持 source/target 双向 PG/MySQL 组合

### 1.3 成功标准（DoD）
- 能通过 CLI 执行一次完整同步流程；
- 首版支持并验证：`PostgreSQL.providers → MySQL.channels`；
- 幂等策略基于 `tag = cch_provider_{id}` 生效；
- 重复执行同一批数据无重复渠道记录；
- 测试通过，文档可指导新成员 30 分钟内跑通。

---

## 2) Architecture Decisions

1. **工程与依赖管理**
   - 使用 `uv` 初始化与锁定依赖；
   - 使用 `git` 管理版本、分支与提交粒度。

2. **分层设计（单一职责）**
   - `config`: 配置模型与参数校验
   - `db`: 数据库引擎/连接工厂
   - `repositories`: 源读取与目标写入
   - `mappers`: 供应商→渠道字段映射
   - `services`: 同步编排（批处理、重试、事务边界）
   - `cli`: 命令入口（dry-run / sync）

3. **数据库兼容策略**
   - 首版固定 `PG(source) -> MySQL(target)`，优先交付可用链路；
   - 保持 SQLAlchemy Core 抽象，后续扩展为任意组合时可复用；
   - 方言差异收敛到 repository 层（upsert/时间函数/JSON 序列化差异）。

4. **幂等策略**
   - 采用应用层业务键：`tag = cch_provider_{providers.id}`；
   - 写入前按 `tag` 查询是否存在（命中则 update，未命中则 insert）；
   - 使用事务保护单批次一致性，避免半成功状态。

5. **质量与可运维**
   - 结构化日志（run_id / batch_id / source / target）；
   - 区分可重试错误与不可重试错误；
   - 支持 dry-run 与批次大小控制；
   - 测试优先覆盖公共函数和边界分支。

6. **字段映射策略（已依据 DDL 固化）**
   - `providers.name -> channels.name`
   - `providers.url -> channels.base_url`
   - `providers.key -> channels.key`
   - `(providers.deleted_at, providers.is_enabled) -> channels.status`
   - `providers.priority -> channels.priority`
   - `providers.weight -> channels.weight`
   - `providers.group_tag -> channels.group`
   - `providers.provider_type -> channels.tag`（保留至 `channel_info`），幂等 tag 使用 `cch_provider_{id}`
   - `providers.model_redirects -> channels.model_mapping`（JSON 字符串）
   - `providers.allowed_models -> channels.models`（JSON 字符串）
   - `providers.created_at -> channels.created_time`（epoch 秒）
   - 来源审计信息写入 `channels.channel_info`（json）

---

## 3) Task Breakdown (with dependencies)

| ID | Title | Depends On | 说明 |
|---|---|---|---|
| IMPL-1 | 初始化仓库与 uv 工程骨架 | - | 建立可运行 Python 项目、基础目录与工具链 |
| IMPL-2 | 配置模型与参数规范 | IMPL-1 | 定义 source/target DSN、表名、批处理参数、dry-run |
| IMPL-3 | 双方言数据库连接层 | IMPL-1, IMPL-2 | 实现 MySQL/PG 引擎工厂与健康检查 |
| IMPL-4 | CCH 供应商读取仓储 | IMPL-2, IMPL-3 | 针对 `public.providers` 分页读取、可选增量读取、字段标准化 |
| IMPL-5 | NewAPI 渠道写入仓储 | IMPL-2, IMPL-3 | 针对 `channels` 按 `tag` 做应用层 upsert，事务与批量写入 |
| IMPL-6 | 映射规则与数据校验 | IMPL-2, IMPL-4 | providers→channels 映射、字段长度约束、状态映射策略 |
| IMPL-7 | 同步编排服务 | IMPL-4, IMPL-5, IMPL-6 | 抽取-映射-写入、重试、统计汇总 |
| IMPL-8 | CLI 入口与日志体系 | IMPL-2, IMPL-7 | 提供命令行入口，输出执行摘要与错误清单 |
| IMPL-9 | 测试体系（单测+集成） | IMPL-4, IMPL-5, IMPL-6, IMPL-7, IMPL-8 | Mock 外部依赖 + 核心集成路径验证 |
| IMPL-10 | 文档落地到 docs/ | IMPL-1, IMPL-2, IMPL-7, IMPL-8, IMPL-9 | 快速开始、架构说明、配置模板、运维与排错 |

---

## 4) Implementation Strategy

### Phase A — Foundation
- IMPL-1 → IMPL-2 → IMPL-3

### Phase B — Core Data Flow
- 并行：IMPL-4 与 IMPL-5
- 然后：IMPL-6 → IMPL-7

### Phase C — Interface & Quality
- IMPL-8 → IMPL-9 → IMPL-10

### 执行建议
- 开发策略：小步提交（每个 IMPL 任务单独 commit）
- Git 粒度：仅提交当前任务产物，避免跨任务混提
- 每个阶段结束执行 `uv run pytest` 作为收敛门禁

---

## 5) Risk Assessment

| 风险 | 等级 | 描述 | 缓解措施 |
|---|---|---|---|
| 方言差异导致 SQL 行为不一致 | 中 | 首版仅 PG→MySQL，仍有 JSON/时间类型差异 | repository 层封装差异 + 类型转换测试 |
| channels 无唯一约束导致并发重复风险 | 高 | 仅应用层 upsert 在并发下有重复写入窗口 | 单实例串行执行 + 可选补充唯一索引方案 |
| 大批量同步性能抖动 | 中 | 全量扫描造成慢查询 | 分页 + batch_size + 可选增量过滤 |
| 脏数据导致同步中断 | 中 | 源字段缺失/非法值 | 映射前校验 + reject 清单 + continue-on-error |
| 无历史代码可复用 | 低 | 绿地项目规范易漂移 | 首先固化目录/编码规范/测试模板 |

---

## 6) Deliverables

1. `.workflow/active/WFS-cch-channel-sync/IMPL_PLAN.md`
2. `.workflow/active/WFS-cch-channel-sync/plan.json`
3. `.workflow/active/WFS-cch-channel-sync/.task/IMPL-*.json`
4. `.workflow/active/WFS-cch-channel-sync/TODO_LIST.md`
5. `docs/cch-channel-sync-plan.md`（对外可读版本）
