# PRD 实施计划

## 目标

基于现有 Python 同步工具，补齐 `docs/prd.md` 中提出的产品化能力：

1. 提供 Vue 页面，所有功能支持点击触发。
2. 提供后端 API，统一承接同步、渠道测试、标签维护和日志查看。
3. 从 NewAPI `channels` 读取渠道，按模型/标签筛选后执行 OpenAI 兼容测试。
4. 根据测试结果自动追加标签、必要时停用渠道。
5. 支持按标签批量加 group。
6. 支持按标签批量删除 NewAPI 渠道及对应 CCH providers。
7. 保留现有 CLI 同步能力，不破坏原有测试。

## 实施拆分

### Phase 1

- 引入 `FastAPI`、`httpx`、`PyYAML`、`loguru`
- 新增 `config.yaml` 读取
- 使用 `loguru` 统一日志输出到控制台和文件

### Phase 2

- 扩展 repository 支持：
  - 渠道列表读取
  - 按 ID 更新渠道状态/tag/group/test_model/other_info
  - 按 ID 删除渠道
  - 按 provider ID 删除 CCH providers
- 新增标签工具和渠道测试器

### Phase 3

- 新增控制层服务：
  - 同步运行
  - 渠道测试
  - 按标签加 group
  - 按标签删除数据
  - 日志和文档读取

### Phase 4

- 新增 FastAPI 接口与静态页面托管
- 新增 Vue 单页控制台：
  - 左侧树导航
  - 多标签工作区
  - 同步执行面板
  - 渠道测试面板
  - 标签维护面板
  - 文档与日志面板

### Phase 5

- 为新模块补单元测试和 API 测试
- 更新 README 与运行说明

## 当前假设

1. `channels.tag` 允许存储多标签，采用英文逗号分隔。
2. `channels.group` 同样允许使用逗号形式累积多个 group。
3. 渠道测试走 `base_url + /chat/completions` 与 `base_url + /responses`。
4. `cch_provider_{id}` 仍保留在 tag 中，用于定位源 provider 并支持回删。
