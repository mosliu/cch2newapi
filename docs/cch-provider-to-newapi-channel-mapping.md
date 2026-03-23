# CCH providers → NewAPI channels 字段映射（基于已提供 DDL）

更新时间：2026-03-20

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
| `provider_type` | `channel_info.provider_type` | 进入 `channel_info`；`channels.type` 由配置映射 |
| 其他限额/偏好字段 | `channel_info` | 写入 JSON 审计信息 |

## 4. 目标默认值建议

对于目标表以下字段建议采用配置默认值或保留表默认：

- `type`: 来自 `provider_type -> type` 映射表；无映射时使用 `default_channel_type`（默认 1）
- `open_ai_organization`: `NULL`
- `models`: 默认 `gpt-5.2,gpt-5.3-codex,gpt-5.4,gpt-5.1-codex,gpt-5.1,gpt-5.2-codex`
- `test_model`: 默认 `gpt-5.2`
- `auto_ban`: 默认 `1`
- `settings`: 预留 JSON 字符串（可为空）

## 5. `channel_info` 建议结构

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
  "source_timestamps": {
    "created_at": "2026-03-20T01:23:45Z",
    "updated_at": "2026-03-20T02:34:56Z",
    "deleted_at": null
  }
}
```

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
