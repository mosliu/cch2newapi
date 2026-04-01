# PRD 疑问记录

以下问题在当前实现中已做默认假设，后续可按你的反馈调整：

1. `channels.tag` 当前按逗号分隔多标签处理，默认保留 `cch_provider_{id}` 作为同步锚点。
2. `channels.group` 当前也按逗号方式累加 group。
3. 渠道测试默认直接请求 `base_url/chat/completions` 与 `base_url/responses`。
4. 如果渠道测试失败，当前实现会写入 `不可用` 和捕获到的 HTTP 状态码标签，并将渠道置为停用。
5. 如果只有流式回退成功，当前会追加 `仅流式`；如果只有 responses 成功，当前会追加 `仅response`。

如需改成别的 tag 格式、group 存储格式、测试探测路径或禁用策略，可以继续在这个文件基础上迭代。
