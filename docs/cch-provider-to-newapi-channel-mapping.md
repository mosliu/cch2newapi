# CCH providers → NewAPI channels 字段映射（基于当前 DDL）

更新时间：2026-03-28

## 1. 输入/输出表

- Source（PostgreSQL）：`public.providers`
- Target（MySQL）：`channels`

## 2. 幂等策略

由于 `channels` 当前没有天然唯一键覆盖 CCH provider 主键，当前版本采用两层幂等策略：

- `channels.tag = "cch_provider_{providers.id}"`
- 额外去重键：`(channels.base_url, channels.key)`

执行逻辑：
1. 按 tag 查询目标渠道；
2. tag 存在则 UPDATE；
3. tag 不存在时，若存在相同 `base_url + key` 记录则 SKIP；
4. 否则 INSERT。

> 说明：`channels.tag` 有索引 `idx_channels_tag`，可支撑主查找路径。

## 3. 字段映射表

| providers (PG) | channels (MySQL) | 规则 |
|---|---|---|
| `id` | `tag` | `f"cch_provider_{id}"` |
| `name` | `name` | 直接映射，超长截断到 191 |
| `url` | `base_url` | 先去除末尾 `/`，再映射，超长截断到 191 |
| `key` | ``key`` | 直接映射（注意 SQL 保留字转义） |
| `is_enabled`, `deleted_at` | `status` | 若 `deleted_at` 非空或 `is_enabled=false` 则 disabled；否则 enabled |
| `weight` | `weight` | 小于 0 则归 0（`bigint unsigned`） |
| `priority` | `priority` | 反向映射：`100 - providers.priority`，并限制在 `0~100` |
| `group_tag` | ``group`` | 空值回退 `default`，截断到 64 |
| `description` | `remark` | 截断到 255 |
| `created_at` | `created_time` | 转 Unix epoch 秒（bigint） |
| `model_redirects` | `model_mapping` | JSON 序列化为字符串 |
| `allowed_models` | `models` | 优先转为逗号分隔模型串；空值时使用配置默认模型串 |
| `provider_type` | `type` / `channel_info.provider_type` | `type` 由配置映射，原始类型保留到 `channel_info` |
| `proxy_url`, `proxy_fallback_to_direct` | `setting`, `settings`, `channel_info` | 写入运行配置 JSON |
| `limit_concurrent_sessions`, `tpm`, `rpm`, `rpd`, `cc` | `settings`, `param_override`, `channel_info` | 保留到 DDL 对应的配置长文本字段 |
| `cache_ttl_preference`, `context_1m_preference`, `codex_*`, `anthropic_*`, `gemini_*` | `param_override`, `settings` | 作为模型/请求偏好配置写入 JSON |
| `website_url`, `favicon_url` | `other`, `channel_info` | 作为展示与审计信息保留 |
| `allowed_clients`, `blocked_clients`, `preserve_client_ip` | `settings`, `channel_info` | 保留访问控制快照 |
| `daily_reset_mode`, `daily_reset_time`, `active_time_start`, `active_time_end` | `setting`, `settings` | 写入调度配置 JSON |
| 其他限额/偏好字段 | `channel_info`, `other_info`, `settings` | 写入 JSON 审计与控制信息 |

## 4. 目标默认值建议

对于目标表以下字段建议采用配置默认值或保留表默认：

- `type`: 来自 `provider_type -> type` 映射表；无映射时使用 `default_channel_type`（默认 1）
- `open_ai_organization`: `NULL`
- `models`: 默认 `gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex`
- `test_model`: 默认 `gpt-5.2`
- `auto_ban`: 默认 `1`
- `setting`: 简化运行配置 JSON
- `settings`: 完整运行配置 JSON
- `param_override`: 参数偏好 JSON
- `header_override`: 当前默认不主动生成，保留为空
- `status_code_mapping`: 当前默认空串，保留给后续人工配置
- `test_time`: 渠道测试后写入 Unix epoch 秒
- `response_time`: 渠道测试后写入最快成功探测耗时（毫秒）

## 5. `channel_info` / `setting` / `other_info` 建议结构

```json
{
  "source": "cch.providers",
  "provider_id": 123,
  "provider_type": "claude",
  "provider_vendor_id": 8,
  "cost_multiplier": "1.0000",
  "limits": {
    "limit_5h_usd": "20.00",
    "limit_daily_usd": "50.00",
    "limit_weekly_usd": "200.00",
    "limit_monthly_usd": "500.00",
    "limit_total_usd": "1000.00"
  },
  "network": {
    "proxy_url": "http://proxy.internal:7890",
    "proxy_fallback_to_direct": true,
    "mcp_passthrough_type": "none"
  },
  "client_filters": {
    "allowed_clients": [],
    "blocked_clients": [],
    "preserve_client_ip": false
  },
  "source_timestamps": {
    "created_at": "2026-03-20T01:23:45Z",
    "updated_at": "2026-03-20T02:34:56Z",
    "deleted_at": null
  }
}
```

`setting` / `settings` / `param_override` 当前实现分别承载：

- `setting`: 常用运行时配置，如代理、超时、重置时间窗口
- `settings`: 更完整的配置快照，含 limits / client_filters / provider_preferences
- `param_override`: 模型或请求偏好，如 `codex_reasoning_effort_preference`
- `other_info`: 同步快照和后续健康检查结果

## 6. 写入伪代码（应用层 upsert）

```python
tag = f"cch_provider_{provider.id}"
payload = map_provider_to_channel(provider)  # includes base_url trailing-slash normalization

existing_by_tag = select_channel_by_tag(tag)
if existing_by_tag:
    update_channel(existing_by_tag.id, payload)
elif exists_channel_by_base_url_and_key(payload.base_url, payload.key):
    skip_as_duplicate(payload.base_url, payload.key)
else:
    insert_channel(payload)
```

## 7. 可选增强（并发一致性）

若后续需要多实例并发同步，建议评估额外唯一约束策略，例如：

1. 增加稳定唯一列（如 `external_ref`）并建 unique index；
2. 或通过迁移策略保证 `tag` 非空唯一并加唯一索引。

当前版本先保持无侵入方案（不改目标 DDL）。

## 8. 渠道测试回写

控制台执行渠道测试后，会基于当前 DDL 更新这些列：

- `status`: 全部探测失败时置为禁用状态
- `tag`: 追加 `不可用` / `401` / `403` / `仅流式` / `仅response`
- `test_model`: 记录本次测试使用的首选模型
- `test_time`: 本次测试时间（epoch 秒）
- `response_time`: 成功探测中的最短耗时（毫秒）
- `other_info`: 合并保存健康检查结果和同步快照
