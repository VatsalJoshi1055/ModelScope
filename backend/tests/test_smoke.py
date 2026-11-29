"""One live request per verified free-tier model. Skipped when no key is configured."""

import time

import pytest
from fastapi.testclient import TestClient

from app.config import groq_api_key
from app.groq_client import GroqClient
from app.main import create_app
from app.scoring import is_correct
from app.sqlite_store import SqliteStore


@pytest.mark.smoke
def test_one_live_request_per_free_model(tmp_path, monkeypatch):
    if not groq_api_key():
        pytest.skip("GROQ_API_KEY is not configured")
    monkeypatch.setenv("MODELSCOPE_ADMIN_TOKEN", "smoke-admin-token")
    app = create_app(store=SqliteStore(tmp_path / "smoke.sqlite"), groq=GroqClient())
    client = TestClient(app)
    headers = {"X-Admin-Token": "smoke-admin-token"}
    created = client.post(
        "/api/benchmarks",
        headers=headers,
        json={
            "models": ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b"],
            "categories": ["mathematics"],
            "question_count": 1,
        },
    )
    assert created.status_code == 200
    run_id = created.json()["id"]
    run = created.json()
    for _ in range(6):
        if run["status"] in {"completed", "partial", "failed", "cancelled"}:
            break
        stepped = client.post(f"/api/benchmarks/{run_id}/step", headers=headers)
        assert stepped.status_code == 200
        body = stepped.json()
        if body["throttled"]:
            time.sleep(body["retry_after_ms"] / 1000)
            continue
        run = body["run"]
    assert run["status"] == "completed"
    assert len(run["items"]) == 3
    for item in run["items"]:
        assert item["status"] == "completed", item["error"]
        assert item["response"]
        assert item["latency_ms"] > 0
        assert item["total_tokens"] > 0
        assert item["correct"] is is_correct("numeric", ["102"], item["response"])
        assert groq_api_key() not in item["response"]
