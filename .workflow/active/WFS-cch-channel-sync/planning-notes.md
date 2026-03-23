# Planning Notes

## User Intent
GOAL: 构建一个可执行的 Python 工具（使用 uv 管理依赖，使用 git 管理版本），将 CCH 库中的供应商数据同步到 NewAPI 库中的渠道表，实现渠道新建。

SCOPE:
- 源库支持：PostgreSQL / MySQL（任选其一作为运行时 source）
- 目标库支持：PostgreSQL / MySQL（任选其一作为运行时 target）
- 读取对象：CCH 供应商表
- 写入对象：NewAPI 渠道表
- 核心能力：映射、去重/幂等、批量写入、错误处理、日志、可观测性、可测试性
- 文档输出：放在 docs 目录

CONTEXT:
- 当前仓库无现有业务代码（绿地项目）
- 当前目录尚未初始化 git 仓库
- 需要先产出实施计划与任务拆分，再进入执行阶段

## Context Findings
- Critical files: （暂无，需新建）
- Existing patterns: （暂无历史实现可复用）
- Integration points:
  - CCH 数据库（MySQL/PostgreSQL）
  - NewAPI 数据库（MySQL/PostgreSQL）
  - CLI 执行入口（手动或 CI 调度）
- Constraints:
  - 兼容双数据库方言（source/target 组合）
  - 保证幂等（重复执行不应产生重复渠道）
  - 测试需覆盖公共函数、边界与异常分支
  - 文档必须位于 docs/
- Conflict risk: low（无现有代码冲突面）

## Initial Decisions
1. 使用 Python + SQLAlchemy Core（或等效轻量 DB 抽象）统一方言差异。
2. 用“读取仓储 + 写入仓储 + 同步服务 + CLI”分层，保持单一职责。
3. 写入策略采用 upsert（按业务唯一键，如 supplier_code / channel_code）。
4. 配置通过 `.env` + 命令行参数组合，支持 dry-run 与 batch-size 控制。
5. 先完成最小可运行链路（MVP），再补齐矩阵集成测试与运维文档。

## DDL Inputs (2026-03-20)

### Target: NewAPI `channels` (MySQL)
- 表名：`channels`
- 关键字段：
  - `id` bigint PK auto increment
  - `type` bigint
  - ``key`` longtext NOT NULL
  - `status` bigint
  - `name` varchar(191)
  - `weight` bigint unsigned
  - `created_time` bigint
  - `base_url` varchar(191)
  - `models` longtext
  - ``group`` varchar(64)
  - `model_mapping` text
  - `priority` bigint
  - `tag` varchar(191)
  - `remark` varchar(255)
  - `channel_info` json

### Source: CCH `public.providers` (PostgreSQL)
- 表名：`public.providers`
- 关键字段：
  - `id` int4 PK
  - `name` varchar NOT NULL
  - `description` text
  - `url` varchar NOT NULL
  - ``key`` varchar NOT NULL
  - `is_enabled` bool
  - `weight` int4
  - `priority` int4
  - `group_tag` varchar(255)
  - `provider_type` varchar(20)
  - `model_redirects` jsonb
  - `allowed_models` jsonb
  - `created_at` timestamptz
  - `updated_at` timestamptz
  - `deleted_at` timestamptz

## Mapping Decisions (v1)
1. 同步首版固定链路：**PostgreSQL.providers → MySQL.channels**。
2. 幂等匹配键采用应用层键：`channels.tag = "cch_provider_{providers.id}"`（利用现有 `idx_channels_tag` 索引）。
3. `channels.name = providers.name`，`channels.base_url = providers.url`，``channels.key`` = ``providers.key``。
4. `channels.status` 由 `(providers.deleted_at, providers.is_enabled)` 推导（可配置 enabled/disabled 数值，默认 1/2）。
5. `channels.group = COALESCE(providers.group_tag, 'default')`（长度超限时截断到 64）。
6. `channels.priority = providers.priority`，`channels.weight = GREATEST(providers.weight, 0)`。
7. `channels.models` 存储 `providers.allowed_models` 的 JSON 字符串；`channels.model_mapping` 存储 `providers.model_redirects` JSON 字符串。
8. `channels.created_time = EXTRACT(EPOCH FROM providers.created_at)::bigint`。
9. `channels.channel_info` 写入源追踪元数据（provider_id、provider_type、limits、cost_multiplier 等）。

## Open Items (after DDL)
1. `channels.type` 的业务枚举值需确认（`provider_type` 到 `type` 的映射表）。
2. 是否需要额外 DDL（如唯一索引）提升并发下幂等一致性。
