# CCH 供应商同步到 NewAPI 渠道 — 实施计划

> 该文档是面向项目成员的可读版计划。机器可执行任务定义位于：
> `.workflow/active/WFS-cch-channel-sync/.task/IMPL-*.json`

## 1. 需求概述

目标：构建一个 Python 工具（使用 **uv** 管理依赖，使用 **git** 管理版本），从 **PostgreSQL 的 CCH `public.providers`** 读取数据，写入 **MySQL 的 NewAPI `channels`**，用于新建渠道。

核心约束：
- 首版固定 `PG.providers -> MySQL.channels`，架构可扩展到更多组合；
- 同步幂等，重复执行不重复建渠道；
- 有日志、有错误处理、有测试；
- 文档统一放在 `docs/`。

## 2. 技术方案（简）

- 语言：Python 3.12+
- 依赖管理：uv
- 数据库抽象：SQLAlchemy Core（推荐）
- CLI：Typer（推荐）
- 测试：pytest + pytest-mock（集成测试可选 testcontainers）

分层：
- `config`：配置与校验
- `db`：连接工厂（PG/MySQL）
- `repositories`：读取供应商 / 写入渠道
- `mappers`：字段映射和校验
- `services`：同步编排（批处理、重试、摘要）
- `cli`：命令入口

## 3. 任务拆分

1. IMPL-1 初始化仓库与 uv 工程骨架  
2. IMPL-2 配置模型与参数规范  
3. IMPL-3 双方言数据库连接层  
4. IMPL-4 CCH 供应商读取仓储  
5. IMPL-5 NewAPI 渠道写入仓储  
6. IMPL-6 映射规则与数据校验  
7. IMPL-7 同步编排服务  
8. IMPL-8 CLI 入口与日志体系  
9. IMPL-9 测试体系（单测+集成）  
10. IMPL-10 文档落地到 docs/

详细依赖关系见：`.workflow/active/WFS-cch-channel-sync/IMPL_PLAN.md`

## 4. DDL 映射关键点（已确认）

- 幂等键：`channels.tag = "cch_provider_{providers.id}"`（走 `idx_channels_tag`）
- 核心字段：
  - `providers.name -> channels.name`
  - `providers.url -> channels.base_url`
  - `providers.key -> channels.key`
  - `providers.priority -> channels.priority`（按反向规则映射：`100 - providers.priority`，并限制在 `0~100`）
  - `providers.weight -> channels.weight`
  - `providers.group_tag -> channels.group`
  - `providers.created_at -> channels.created_time`（epoch 秒）
  - `providers.model_redirects -> channels.model_mapping`（JSON 字符串）
  - `providers.allowed_models -> channels.models`（逗号分隔字符串；空值回退默认模型配置）
  - `providers.*(审计字段) -> channels.channel_info`（JSON）
- 状态映射：`deleted_at/is_enabled -> channels.status`（默认 enabled=1, disabled=2，可配置）
- 默认配置：`type=1`，`test_model=gpt-5.2`，`models=gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex`

完整字段说明见：`docs/cch-provider-to-newapi-channel-mapping.md`

## 5. 执行顺序建议

- **Phase A（基础）**：1 → 2 → 3
- **Phase B（核心）**：4 与 5 并行，之后 6 → 7
- **Phase C（质量）**：8 → 9 → 10

## 6. 首次执行建议命令（示例）

```bash
# 初始化（在仓库根目录）
git init
uv init

# 安装依赖（示例）
uv add sqlalchemy pydantic-settings typer
uv add --dev pytest pytest-mock
```

## 7. 待业务确认项

1. `channels.type` 的枚举值与 `providers.provider_type` 的映射关系  
2. 是否需要补充唯一索引以增强并发幂等（当前为应用层 upsert）  
3. 是否首版即支持增量同步窗口（如 updated_at）  

---

如果要进入执行阶段，可按 `IMPL-1` 开始逐任务落地，并保证每个任务独立提交（小步可回滚）。
