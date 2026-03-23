# cch2newapi

将 CCH PostgreSQL `public.providers` 同步到 NewAPI MySQL `channels` 的命令行工具。

## 功能

- 从 `public.providers` 分页读取供应商数据
- 按 DDL 规则映射到 `channels`
- 基于 `channels.tag = cch_provider_{provider_id}` 实现应用层幂等 upsert
- 支持 `--dry-run`、`--since`、`--batch-size`
- 结构化运行摘要（JSON）

## 开发与运行（uv）

```bash
uv sync
uv run cch2newapi print-env-template
```

创建 `.env`（示例）：

```env
CCH2NEWAPI_SOURCE_DSN=postgresql+psycopg://cchuser:password@127.0.0.1:5432/cch
CCH2NEWAPI_TARGET_DSN=mysql+pymysql://root:password@127.0.0.1:3306/newapi
CCH2NEWAPI_BATCH_SIZE=200
CCH2NEWAPI_INCLUDE_DELETED=false
CCH2NEWAPI_DEFAULT_CHANNEL_TYPE=1
CCH2NEWAPI_DEFAULT_MODELS=gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex
CCH2NEWAPI_DEFAULT_TEST_MODEL=gpt-5.2
CCH2NEWAPI_PROVIDER_TYPE_MAPPING={"claude":1,"gemini":2,"openai":3}
```

执行同步：

```bash
# dry-run（只做读取+映射，不写入）
uv run cch2newapi sync --dry-run

# 实际写入
uv run cch2newapi sync --batch-size 100

# 增量同步
uv run cch2newapi sync --since 2026-03-20T00:00:00+08:00
```

## 测试

```bash
uv run pytest
```

覆盖率阈值：`>=80%`（见 `pyproject.toml`）。

## 文档

- 计划文档：`docs/cch-channel-sync-plan.md`
- 字段映射：`docs/cch-provider-to-newapi-channel-mapping.md`
