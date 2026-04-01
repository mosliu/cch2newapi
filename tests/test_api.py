from __future__ import annotations

from fastapi.testclient import TestClient

from cch2newapi.api import create_app
from cch2newapi.app_config import AppConfig
from cch2newapi.config import SyncSettings
from cch2newapi.models import (
    ChannelOperationResult,
    ChannelRecord,
    ChannelTestAttempt,
    ChannelTestRunSummary,
    ChannelTestResult,
    SyncStats,
)


def _settings() -> SyncSettings:
    return SyncSettings(
        source_dsn="postgresql+psycopg://u:p@localhost:5432/cch",
        target_dsn="mysql+pymysql://u:p@localhost:3306/newapi",
    )


class FakeService:
    def channel_summary(self):
        return {"total_channels": 2, "active_channels": 1, "inactive_channels": 1, "top_tags": []}

    def list_tag_counts(self):
        return [{"tag": "ops", "count": 2}]

    def list_channels(self, *, selected_tags=None, active_only=None, match_models=None):  # noqa: ANN001
        return [
            ChannelRecord(
                id=1,
                channel_type=1,
                key="secret",
                status=1,
                name="demo",
                weight=1,
                created_time=1,
                base_url="https://example.test/v1",
                models="gpt-5.2",
                group_name="default",
                model_mapping=None,
                priority=1,
                tag="cch_provider_1,ops",
                remark=None,
                channel_info=None,
                settings=None,
                test_model="gpt-5.2",
                auto_ban=1,
                other_info=None,
            )
        ]

    def run_sync(self, **kwargs):  # noqa: ANN003
        return SyncStats(read=1, transformed=1, inserted=1, dry_run=kwargs["dry_run"])

    def run_channel_tests(self, **kwargs):  # noqa: ANN003
        return ChannelTestRunSummary(
            dry_run=kwargs["dry_run"],
            matched=1,
            tested=1,
            passed=1,
            results=[
                ChannelTestResult(
                    channel_id=1,
                    channel_name="demo",
                    base_url="https://example.test/v1",
                    passed=True,
                    status_after=1,
                    tags_after=["cch_provider_1", "ops"],
                    attempts=[ChannelTestAttempt(endpoint="chat", model="gpt-5.2", stream=False, success=True)],
                )
            ],
        )

    def add_group_by_tags(self, **kwargs):  # noqa: ANN003
        return ChannelOperationResult(matched=1, updated=1, dry_run=kwargs["dry_run"])

    def delete_by_tags(self, **kwargs):  # noqa: ANN003
        return ChannelOperationResult(matched=1, deleted_channels=1, deleted_providers=1, dry_run=kwargs["dry_run"])

    def read_recent_logs(self, *, line_count):  # noqa: ANN001
        return [f"log-{line_count}"]

    def read_document(self, name: str):
        if name == "unknown":
            raise KeyError(name)
        return {"name": name, "path": f"docs/{name}.md", "content": f"# {name}"}


def test_api_routes_and_static_root() -> None:
    app = create_app(settings=_settings(), app_config=AppConfig(), service=FakeService())
    client = TestClient(app)

    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/config").status_code == 200
    assert client.get("/api/summary").json()["total_channels"] == 2
    assert client.get("/api/tags").json()[0]["tag"] == "ops"
    assert client.get("/api/channels?tags=ops&models=gpt-5.2&active_only=true").json()[0]["id"] == 1
    assert client.post("/api/sync/run", json={"dry_run": True}).json()["dry_run"] is True
    assert (
        client.post(
            "/api/tests/run",
            json={"dry_run": False, "max_concurrency": 8, "skip_recent_minutes": 30},
        ).json()["tested"]
        == 1
    )
    assert client.post("/api/channels/groups", json={"selected_tags": ["ops"], "group_name": "nightly"}).json()["updated"] == 1
    assert client.post("/api/channels/delete", json={"selected_tags": ["ops"]}).json()["deleted_channels"] == 1
    assert client.get("/api/logs?limit=30").json()["lines"] == ["log-30"]
    assert client.get("/api/docs/prd").json()["content"] == "# prd"
    assert client.get("/").status_code == 200
    assert "Control Center" in client.get("/").text


def test_api_unknown_doc_returns_404() -> None:
    app = create_app(settings=_settings(), app_config=AppConfig(), service=FakeService())
    client = TestClient(app)

    response = client.get("/api/docs/unknown")

    assert response.status_code == 404
