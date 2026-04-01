```
CREATE TABLE "public"."providers" (
  "id" int4 NOT NULL DEFAULT nextval('providers_id_seq'::regclass),
  "name" varchar COLLATE "pg_catalog"."default" NOT NULL,
  "description" text COLLATE "pg_catalog"."default",
  "url" varchar COLLATE "pg_catalog"."default" NOT NULL,
  "key" varchar COLLATE "pg_catalog"."default" NOT NULL,
  "is_enabled" bool NOT NULL DEFAULT true,
  "weight" int4 NOT NULL DEFAULT 1,
  "priority" int4 NOT NULL DEFAULT 0,
  "cost_multiplier" numeric(10,4) DEFAULT 1.0,
  "group_tag" varchar(255) COLLATE "pg_catalog"."default",
  "provider_type" varchar(20) COLLATE "pg_catalog"."default" NOT NULL DEFAULT 'claude'::character varying,
  "model_redirects" jsonb,
  "limit_5h_usd" numeric(10,2),
  "limit_weekly_usd" numeric(10,2),
  "limit_monthly_usd" numeric(10,2),
  "limit_concurrent_sessions" int4 DEFAULT 0,
  "tpm" int4 DEFAULT 0,
  "rpm" int4 DEFAULT 0,
  "rpd" int4 DEFAULT 0,
  "cc" int4 DEFAULT 0,
  "created_at" timestamptz(6) DEFAULT now(),
  "updated_at" timestamptz(6) DEFAULT now(),
  "deleted_at" timestamptz(6),
  "allowed_models" jsonb DEFAULT 'null'::jsonb,
  "circuit_breaker_failure_threshold" int4 DEFAULT 5,
  "circuit_breaker_open_duration" int4 DEFAULT 1800000,
  "circuit_breaker_half_open_success_threshold" int4 DEFAULT 2,
  "proxy_url" varchar(512) COLLATE "pg_catalog"."default",
  "proxy_fallback_to_direct" bool DEFAULT false,
  "codex_instructions_strategy" varchar(20) COLLATE "pg_catalog"."default" DEFAULT 'auto'::character varying,
  "website_url" text COLLATE "pg_catalog"."default",
  "favicon_url" text COLLATE "pg_catalog"."default",
  "first_byte_timeout_streaming_ms" int4 NOT NULL DEFAULT 0,
  "streaming_idle_timeout_ms" int4 NOT NULL DEFAULT 0,
  "request_timeout_non_streaming_ms" int4 NOT NULL DEFAULT 0,
  "mcp_passthrough_type" varchar(20) COLLATE "pg_catalog"."default" NOT NULL DEFAULT 'none'::character varying,
  "mcp_passthrough_url" varchar(512) COLLATE "pg_catalog"."default",
  "daily_reset_mode" "public"."daily_reset_mode" NOT NULL DEFAULT 'fixed'::daily_reset_mode,
  "limit_daily_usd" numeric(10,2),
  "daily_reset_time" varchar(5) COLLATE "pg_catalog"."default" NOT NULL DEFAULT '00:00'::character varying,
  "max_retry_attempts" int4,
  "cache_ttl_preference" varchar(10) COLLATE "pg_catalog"."default",
  "preserve_client_ip" bool NOT NULL DEFAULT false,
  "context_1m_preference" varchar(20) COLLATE "pg_catalog"."default",
  "limit_total_usd" numeric(10,2),
  "total_cost_reset_at" timestamptz(6),
  "codex_reasoning_effort_preference" varchar(20) COLLATE "pg_catalog"."default",
  "codex_reasoning_summary_preference" varchar(20) COLLATE "pg_catalog"."default",
  "codex_text_verbosity_preference" varchar(10) COLLATE "pg_catalog"."default",
  "codex_parallel_tool_calls_preference" varchar(10) COLLATE "pg_catalog"."default",
  "provider_vendor_id" int4,
  "anthropic_max_tokens_preference" varchar(20) COLLATE "pg_catalog"."default",
  "anthropic_thinking_budget_preference" varchar(20) COLLATE "pg_catalog"."default",
  "gemini_google_search_preference" varchar(20) COLLATE "pg_catalog"."default",
  "group_priorities" jsonb DEFAULT 'null'::jsonb,
  "anthropic_adaptive_thinking" jsonb,
  "swap_cache_ttl_billing" bool NOT NULL DEFAULT false,
  "allowed_clients" jsonb NOT NULL DEFAULT '[]'::jsonb,
  "blocked_clients" jsonb NOT NULL DEFAULT '[]'::jsonb,
  "active_time_start" varchar(5) COLLATE "pg_catalog"."default",
  "active_time_end" varchar(5) COLLATE "pg_catalog"."default",
  "codex_service_tier_preference" varchar(20) COLLATE "pg_catalog"."default",
  CONSTRAINT "providers_pkey" PRIMARY KEY ("id"),
  CONSTRAINT "providers_provider_vendor_id_provider_vendors_id_fk" FOREIGN KEY ("provider_vendor_id") REFERENCES "public"."provider_vendors" ("id") ON DELETE RESTRICT ON UPDATE NO ACTION
)
;

ALTER TABLE "public"."providers" 
  OWNER TO "cchuser";

CREATE INDEX "idx_providers_created_at" ON "public"."providers" USING btree (
  "created_at" "pg_catalog"."timestamptz_ops" ASC NULLS LAST
);

CREATE INDEX "idx_providers_deleted_at" ON "public"."providers" USING btree (
  "deleted_at" "pg_catalog"."timestamptz_ops" ASC NULLS LAST
);

CREATE INDEX "idx_providers_enabled_priority" ON "public"."providers" USING btree (
  "is_enabled" "pg_catalog"."bool_ops" ASC NULLS LAST,
  "priority" "pg_catalog"."int4_ops" ASC NULLS LAST,
  "weight" "pg_catalog"."int4_ops" ASC NULLS LAST
) WHERE deleted_at IS NULL;

CREATE INDEX "idx_providers_enabled_vendor_type" ON "public"."providers" USING btree (
  "provider_vendor_id" "pg_catalog"."int4_ops" ASC NULLS LAST,
  "provider_type" COLLATE "pg_catalog"."default" "pg_catalog"."text_ops" ASC NULLS LAST
) WHERE deleted_at IS NULL AND is_enabled = true AND provider_vendor_id IS NOT NULL AND provider_vendor_id > 0;

CREATE INDEX "idx_providers_group" ON "public"."providers" USING btree (
  "group_tag" COLLATE "pg_catalog"."default" "pg_catalog"."text_ops" ASC NULLS LAST
) WHERE deleted_at IS NULL;

CREATE INDEX "idx_providers_vendor_type" ON "public"."providers" USING btree (
  "provider_vendor_id" "pg_catalog"."int4_ops" ASC NULLS LAST,
  "provider_type" COLLATE "pg_catalog"."default" "pg_catalog"."text_ops" ASC NULLS LAST
) WHERE deleted_at IS NULL;

CREATE INDEX "idx_providers_vendor_type_url_active" ON "public"."providers" USING btree (
  "provider_vendor_id" "pg_catalog"."int4_ops" ASC NULLS LAST,
  "provider_type" COLLATE "pg_catalog"."default" "pg_catalog"."text_ops" ASC NULLS LAST,
  "url" COLLATE "pg_catalog"."default" "pg_catalog"."text_ops" ASC NULLS LAST
) WHERE deleted_at IS NULL;
```