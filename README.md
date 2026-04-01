# cch2newapi

`cch2newapi` 用来把 CCH PostgreSQL `public.providers` 同步到 NewAPI MySQL `channels`，并通过一个 FastAPI + Vue 控制台把同步、渠道测试、标签维护和日志查看统一起来。

## 功能概览

- 从 `public.providers` 分页读取供应商数据，并按目标 DDL 映射到 `channels`
- 基于 `channels.tag = cch_provider_{provider_id}` 实现应用层幂等 upsert
- 保留 CLI 同步入口，支持 `--dry-run`、`--since`、`--batch-size`
- 提供 Web 控制台，支持页面化触发同步、测试、按标签加 group、按标签删除
- 提供 OpenAI 兼容渠道测试，覆盖 Chat Completions 与 Responses 接口，并在需要时自动回退到流式测试
- 测试结果会立即回写 `status / tag / test_time / response_time / other_info`
- 自动维护 `tested_at:<epoch_seconds>` 时间戳标签，支持按最近 N 分钟跳过已测渠道
- 当前实现已按 [docs/cch_providers_ddl.md](docs/cch_providers_ddl.md) 与 [docs/newapi_channels_ddl.md](docs/newapi_channels_ddl.md) 对齐核心字段

## 快速开始

先安装依赖并生成环境变量模板：

```bash
uv sync
uv run cch2newapi print-env-template
```

创建 `.env`，至少包含以下配置：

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

然后先做一次同步演练：

```bash
uv run cch2newapi sync --dry-run
```

确认无误后执行实际同步：

```bash
uv run cch2newapi sync --no-dry-run --batch-size 100
```

最后启动控制台：

```bash
uv run cch2newapi serve --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000`。

## 常用命令

```bash
# 查看命令帮助
uv run cch2newapi --help

# 打印 .env 模板
uv run cch2newapi print-env-template

# 增量同步 updated_at >= 指定时间的数据
uv run cch2newapi sync --since 2026-03-20T00:00:00+08:00

# 启动 Web UI / API
uv run cch2newapi serve --host 127.0.0.1 --port 8000
```

## 配置说明

敏感配置和数据库 DSN 放在 `.env`，页面标题、测试默认值、日志与文档路径放在 `config.yaml`。默认配置如下：

```yaml
web:
  title: "CCH / NewAPI Control Center"
  host: "127.0.0.1"
  port: 8000

testing:
  match_models:
    - "gpt-5.2"
  request_models:
    - "gpt-5.2"
    - "gpt-5.4"
  timeout_seconds: 15
  max_channels_per_run: 20
  max_concurrency: 20
  skip_recent_minutes: 0
  timestamp_tag_prefix: "tested_at:"
  verify_ssl: true
  chat_path: "/chat/completions"
  responses_path: "/responses"
  health_tags:
    unavailable: "不可用"
    stream_only: "仅流式"
    response_only: "仅response"

paths:
  log_path: "logs/cch2newapi.log"
  plan_path: "docs/prd-implementation-plan.md"
  question_log_path: "docs/prd-open-questions.md"
```

## 渠道测试结果规则

Web 控制台和后端服务在测试渠道时会同时探测 Chat 与 Responses，并在非流式失败时自动回退到流式请求。测试结果会反映到标签和状态上：

- `200`：至少有一个探测成功
- `仅流式`：只有流式 fallback 成功，所有非流式请求都失败
- `仅response`：Responses 成功，但 Chat 全部失败
- `不可用`：所有探测都失败，并且拿到了明确的 HTTP 失败响应
- `401`、`403` 等：与 `不可用` 一起写入，用于标记明确的 HTTP 失败码
- `tested_at:<epoch_seconds>`：最近一次完成测试的时间戳

如果失败发生在 DNS、连接、超时、SSL 等 transport 层，还没收到任何 HTTP 响应，系统会把这次测试记为不确定失败并保留详细记录，但不会自动把渠道打成 `不可用` 或禁用。

## Web 控制台

默认页面提供以下工作区：

- 仪表总览：查看渠道总数、状态分布、高频标签和渠道详情
- 同步执行：从页面触发 dry-run / 实际同步
- 渠道测试：按模型、标签、并发、最近测试时间窗口批量探测渠道
- 标签维护：按标签为 NewAPI 渠道追加 group，或删除 NewAPI / CCH 数据
- 文档视图：查看 PRD、实施计划和疑问记录
- 运行日志：查看最近的 `logs/cch2newapi.log`

## 测试

执行默认测试：

```bash
uv run pytest
```

覆盖率阈值：`>=80%`，见 `pyproject.toml`。

真实数据库集成测试默认跳过，只有显式设置环境变量后才会执行。测试会创建并删除随机后缀的临时表，不会直接操作 `public.providers` 或 `channels`：

```bash
$env:CCH2NEWAPI_RUN_INTEGRATION_TESTS="1"
$env:CCH2NEWAPI_TEST_SOURCE_DSN="postgresql+psycopg://user:password@127.0.0.1:5432/cch_test"
$env:CCH2NEWAPI_TEST_TARGET_DSN="mysql+pymysql://root:password@127.0.0.1:3306/newapi_test"
uv run pytest -m integration
```

## 文档索引

- 使用手册：[docs/usage-guide.md](docs/usage-guide.md)
- PRD 原文：[docs/prd.md](docs/prd.md)
- 实施计划：[docs/prd-implementation-plan.md](docs/prd-implementation-plan.md)
- 疑问记录：[docs/prd-open-questions.md](docs/prd-open-questions.md)
- 同步方案：[docs/cch-channel-sync-plan.md](docs/cch-channel-sync-plan.md)
- providers DDL：[docs/cch_providers_ddl.md](docs/cch_providers_ddl.md)
- channels DDL：[docs/newapi_channels_ddl.md](docs/newapi_channels_ddl.md)
- 字段映射：[docs/cch-provider-to-newapi-channel-mapping.md](docs/cch-provider-to-newapi-channel-mapping.md)
