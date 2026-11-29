import time

import pytest
from fastapi.testclient import TestClient

from app.groq_client import GroqReply, QuotaExhausted
from app.main import create_app
from app.rate_limit import RateState
from app.sqlite_store import SqliteStore


class FakeGroq:
    def __init__(self, fail_after=None):
        self.calls = 0
        self.fail_after = fail_after

    def chat(self, model, question):
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise QuotaExhausted("Groq daily request quota is exhausted.")
        return GroqReply(
            content="102",
            latency_ms=25,
            prompt_tokens=11,
            completion_tokens=2,
            reasoning_tokens=0,
            total_tokens=13,
            completion_time_s=0.01,
            tokens_per_second=200,
            remaining_requests=40,
            remaining_tokens=5000,
            reset_tokens_seconds=1,
        )


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MODELSCOPE_ADMIN_TOKEN", "test-admin-token")
    store = SqliteStore(tmp_path / "bench.sqlite")
    groq = FakeGroq()
    app = create_app(store=store, groq=groq)
    test_client = TestClient(app)
    test_client.store = store
    test_client.groq = groq
    return test_client


def test_reads_are_public_and_writes_require_admin(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/models").json()["models"][0]["id"] == "openai/gpt-oss-20b"
    assert client.get("/api/stats").status_code == 200
    denied = client.post("/api/benchmarks", json={"models": ["openai/gpt-oss-20b"], "categories": ["mathematics"], "question_count": 1})
    assert denied.status_code == 401
    rejected = client.post(
        "/api/benchmarks",
        headers={"X-Admin-Token": "test-admin-token"},
        json={"models": ["llama-3.1-8b-instant"], "categories": ["mathematics"], "question_count": 1},
    )
    assert rejected.status_code == 422


def test_run_scores_a_real_response_shape(client):
    created = client.post(
        "/api/benchmarks",
        headers={"X-Admin-Token": "test-admin-token"},
        json={"models": ["openai/gpt-oss-20b"], "categories": ["mathematics"], "question_count": 1},
    )
    assert created.status_code == 200
    run_id = created.json()["id"]
    stepped = client.post(f"/api/benchmarks/{run_id}/step", headers={"X-Admin-Token": "test-admin-token"})
    body = stepped.json()["run"]
    assert body["status"] == "completed"
    item = body["items"][0]
    assert item["status"] == "completed"
    assert item["correct"] is True
    assert item["response"] == "102"
    assert item["latency_ms"] == 25
    assert item["total_tokens"] == 13
    assert body["summaries"][0]["accuracy"] == 1
    listed = client.get("/api/benchmarks").json()["runs"]
    assert listed[0]["id"] == run_id


def test_quota_stop_preserves_completed_work(tmp_path, monkeypatch):
    monkeypatch.setenv("MODELSCOPE_ADMIN_TOKEN", "test-admin-token")
    store = SqliteStore(tmp_path / "bench.sqlite")
    app = create_app(store=store, groq=FakeGroq(fail_after=1))
    client = TestClient(app)
    created = client.post(
        "/api/benchmarks",
        headers={"X-Admin-Token": "test-admin-token"},
        json={"models": ["openai/gpt-oss-20b"], "categories": ["mathematics"], "question_count": 2},
    )
    run_id = created.json()["id"]
    headers = {"X-Admin-Token": "test-admin-token"}
    first = client.post(f"/api/benchmarks/{run_id}/step", headers=headers).json()["run"]
    assert first["progress"]["correct"] == 1
    store.save_rate_state(
        "openai/gpt-oss-20b",
        RateState(last_request_at=time.time() - 10, remaining_requests=10, remaining_tokens=5000),
    )
    second = client.post(f"/api/benchmarks/{run_id}/step", headers=headers).json()["run"]
    assert second["status"] == "partial"
    statuses = [item["status"] for item in second["items"]]
    assert statuses.count("completed") == 1
    assert statuses.count("skipped") == 1
    assert second["items"][1]["correct"] is None


def test_throttle_does_not_call_groq(client):
    created = client.post(
        "/api/benchmarks",
        headers={"X-Admin-Token": "test-admin-token"},
        json={"models": ["openai/gpt-oss-20b"], "categories": ["mathematics"], "question_count": 1},
    )
    client.store.save_rate_state("openai/gpt-oss-20b", RateState(last_request_at=time.time(), remaining_requests=10, remaining_tokens=5000))
    stepped = client.post(f"/api/benchmarks/{created.json()['id']}/step", headers={"X-Admin-Token": "test-admin-token"})
    assert stepped.json()["throttled"] is True
    assert client.groq.calls == 0
    assert stepped.json()["run"]["items"][0]["status"] == "pending"


def test_api_failure_is_not_scored_incorrect(tmp_path, monkeypatch):
    class FailingGroq:
        def chat(self, model, question):
            from app.groq_client import GroqError

            raise GroqError("Groq request timed out.")

    monkeypatch.setenv("MODELSCOPE_ADMIN_TOKEN", "test-admin-token")
    app = create_app(store=SqliteStore(tmp_path / "bench.sqlite"), groq=FailingGroq())
    client = TestClient(app)
    created = client.post(
        "/api/benchmarks",
        headers={"X-Admin-Token": "test-admin-token"},
        json={"models": ["qwen/qwen3.8-27b"], "categories": ["instruction_following"], "question_count": 1},
    )
    run = client.post(
        f"/api/benchmarks/{created.json()['id']}/step",
        headers={"X-Admin-Token": "test-admin-token"},
    ).json()["run"]
    assert run["status"] == "failed"
    assert run["items"][0]["status"] == "failed"
    assert run["items"][0]["correct"] is None
    assert run["summaries"][0]["accuracy"] is None
    assert run["summaries"][0]["reliability"] == 0
