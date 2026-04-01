# cch2newapi 使用手册

## 1. 系统概览

`cch2newapi` 由两部分组成：

- CLI：负责同步、启动服务以及输出环境变量模板
- Web 控制台：负责页面化执行同步、渠道测试、标签维护、文档查看和日志查看

系统的核心数据流是：

1. 从 CCH PostgreSQL `public.providers` 读取 provider。
2. 按映射规则转换成 NewAPI `channels`。
3. 通过 `cch_provider_{provider_id}` 标签实现幂等更新。
4. 在需要时对 NewAPI 渠道执行 OpenAI 兼容健康检查，并把结果写回 `channels`。

## 2. 运行前准备

### 2.1 安装依赖

```bash
uv sync
```

### 2.2 生成 `.env` 模板

```bash
uv run cch2newapi print-env-template
```

### 2.3 配置 `.env`

至少需要设置以下变量：

```env
CCH2NEWAPI_SOURCE_DSN=postgresql+psycopg://cchuser:password@127.0.0.1:5432/cch
CCH2NEWAPI_TARGET_DSN=mysql+pymysql://root:password@127.0.0.1:3306/newapi
CCH2NEWAPI_SOURCE_TABLE=public.providers
CCH2NEWAPI_TARGET_TABLE=channels
CCH2NEWAPI_BATCH_SIZE=50
CCH2NEWAPI_INCLUDE_DELETED=false
CCH2NEWAPI_ENABLED_STATUS=1
CCH2NEWAPI_DISABLED_STATUS=2
CCH2NEWAPI_DEFAULT_GROUP=default
CCH2NEWAPI_DEFAULT_CHANNEL_TYPE=1
CCH2NEWAPI_DEFAULT_MODELS=gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex
CCH2NEWAPI_DEFAULT_TEST_MODEL=gpt-5.2
```

说明：

- `SOURCE_DSN` 指向 CCH PostgreSQL
- `TARGET_DSN` 指向 NewAPI MySQL
- `DEFAULT_MODELS` 是 provider 没有给出模型列表时的回退值
- `DEFAULT_TEST_MODEL` 用于同步时填充 `channels.test_model`

### 2.4 配置 `config.yaml`

`config.yaml` 保存 UI 和测试默认值，不适合放敏感信息。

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
  system_prompt: "You are a health-check assistant."
  user_prompt: "Reply with a short OK token."
  health_tags:
    unavailable: "不可用"
    stream_only: "仅流式"
    response_only: "仅response"

paths:
  log_path: "logs/cch2newapi.log"
  plan_path: "docs/prd-implementation-plan.md"
  question_log_path: "docs/prd-open-questions.md"
```

## 3. CLI 使用说明

### 3.1 查看帮助

```bash
uv run cch2newapi --help
```

### 3.2 执行同步

```bash
# 只做读取和映射，不写数据库
uv run cch2newapi sync --dry-run

# 实际写入
uv run cch2newapi sync --no-dry-run

# 指定批量大小
uv run cch2newapi sync --batch-size 100

# 只同步指定时间之后更新的数据
uv run cch2newapi sync --since 2026-03-20T00:00:00+08:00
```

同步命令会：

- 先校验源库和目标库连接
- 分页读取 provider
- 按映射规则生成 channel payload
- 输出结构化 JSON 结果，包含 `read / transformed / inserted / updated / skipped / failed`

### 3.3 启动 Web 服务

```bash
uv run cch2newapi serve --host 127.0.0.1 --port 8000
```

可选参数：

- `--host`：绑定地址
- `--port`：监听端口
- `--log-level`：日志级别
- `--reload`：开发时启用自动重载

## 4. Web 控制台使用说明

启动服务后，浏览器访问 `http://127.0.0.1:8000`。

### 4.1 仪表总览

这里展示：

- 渠道总数、激活数、停用数
- 高频标签
- 渠道预览列表
- 选中渠道的详情字段，包括 `base_url`、`tag`、`models`、`test_time`、`response_time`
- 扩展字段，包括 `setting`、`param_override`、`channel_info`、`other_info`

### 4.2 同步执行

支持从页面触发同步：

- `仅演练`：等价于 CLI 的 `--dry-run`
- `批量大小`：覆盖默认批量
- `增量时间`：只同步该时间之后变更的数据
- `包含软删除`：允许把软删除 provider 也纳入同步范围

### 4.3 渠道测试

渠道测试面板支持以下输入：

- `筛选模型`：先过滤 `channels.models`，再决定哪些渠道参与测试
- `测试模型`：真正发请求时使用的模型列表
- `限定标签`：只测试包含指定标签的渠道
- `最大数量`：本轮最多测试多少个渠道
- `并发线程数`：并发执行的最大工作线程数
- `跳过最近已测（分钟）`：读取 `tested_at:*` 标签，跳过刚测过的渠道
- `仅测试激活渠道`：只处理 `status == enabled_status` 的渠道
- `仅演练，不写库`：执行探测但不把结果回写到数据库

### 4.4 标签维护

支持两类操作：

- 按标签加 group：把给定 group 追加到命中渠道的 `group` 字段
- 按标签删除：删除命中的 NewAPI `channels` 和/或对应的 CCH provider

删除功能依赖 `cch_provider_{provider_id}` 标签来定位来源 provider。

### 4.5 文档与日志

- 文档视图：直接查看 `docs/prd.md`、`docs/prd-implementation-plan.md`、`docs/prd-open-questions.md`
- 运行日志：查看 `logs/cch2newapi.log` 的最近内容

## 5. 渠道测试行为说明

### 5.1 测试流程

每个测试模型都会依次执行：

1. `POST {base_url}/v1/chat/completions` 非流式
2. 非流式失败时，对同一接口再发一次流式请求
3. `POST {base_url}/v1/responses` 非流式
4. 非流式失败时，对同一接口再发一次流式请求

如果 `base_url` 没带 `/v1`，系统会自动补上。

### 5.2 标签与状态语义

- `200`：本轮至少有一次探测成功
- `仅流式`：只有流式 fallback 成功，所有非流式请求都失败
- `仅response`：Responses 成功，但 Chat 全部失败
- `不可用`：所有探测都失败，并且收到了明确的 HTTP 失败响应
- `401`、`403`、`404` 等：与 `不可用` 一起写入，表示明确的失败状态码
- `tested_at:<epoch_seconds>`：本轮测试完成的时间戳

### 5.3 不确定失败

如果所有探测都在 transport 层失败，例如：

- DNS 解析失败
- TCP 连接失败
- TLS / SSL 错误
- 客户端超时

这类情况会记录到 `other_info.health_check`，并在结果里保留 `attempts` 和 `notes`，但不会自动：

- 打上 `不可用`
- 写入 HTTP 状态码标签
- 把渠道禁用

这样可以避免把环境侧故障误判成渠道本身不可用。

### 5.4 回写字段

测试结束后，系统会写回：

- `status`
- `tag`
- `test_model`
- `test_time`
- `response_time`
- `other_info.health_check`

其中 `response_time` 取成功探测里最快的一次耗时。

## 6. API 摘要

Web 控制台使用同源 API，主要接口如下：

- `GET /api/health`
- `GET /api/config`
- `GET /api/summary`
- `GET /api/tags`
- `GET /api/channels`
- `POST /api/sync/run`
- `POST /api/tests/run`
- `POST /api/channels/groups`
- `POST /api/channels/delete`
- `GET /api/logs`
- `GET /api/docs/{name}`

这些接口默认由 `uv run cch2newapi serve` 提供。

## 7. 测试与验证

执行默认单元测试：

```bash
uv run pytest
```

执行真实数据库集成测试前，需要显式设置：

```bash
$env:CCH2NEWAPI_RUN_INTEGRATION_TESTS="1"
$env:CCH2NEWAPI_TEST_SOURCE_DSN="postgresql+psycopg://user:password@127.0.0.1:5432/cch_test"
$env:CCH2NEWAPI_TEST_TARGET_DSN="mysql+pymysql://root:password@127.0.0.1:3306/newapi_test"
uv run pytest -m integration
```

## 8. 常见排障

### 8.1 `getaddrinfo failed`

这通常不是渠道逻辑错误，而是当前运行环境无法解析目标域名。优先检查：

- 机器的 DNS 配置
- 是否需要代理或内网 DNS
- 当前服务进程和手动测试是否走了不同网络路径

### 8.2 同步没有写入任何数据

优先确认：

- `.env` 里的 `SOURCE_DSN` / `TARGET_DSN` 是否正确
- `--dry-run` 是否仍然开启
- `--since` 时间条件是否过严
- provider 是否因为 `deleted_at IS NOT NULL` 被默认过滤

### 8.3 页面测试命中了 0 个渠道

优先检查：

- `仅测试激活渠道` 是否过滤掉了停用渠道
- `筛选模型` 是否和 `channels.models` 有交集
- `限定标签` 是否太窄
- `跳过最近已测（分钟）` 是否把本轮目标都排除了
