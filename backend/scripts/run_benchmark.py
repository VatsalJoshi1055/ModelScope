"""Run one local benchmark. Prints progress only, never credentials."""

import time

from fastapi.testclient import TestClient

from app.config import admin_token
from app.groq_client import GroqClient
from app.main import create_app

CATEGORIES = [
    "mathematics",
    "logical_reasoning",
    "coding_knowledge",
    "general_knowledge",
    "instruction_following",
]
MODELS = [
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
]


def main() -> None:
    client = TestClient(create_app(groq=GroqClient()))
    headers = {"X-Admin-Token": admin_token()}
    created = client.post(
        "/api/benchmarks",
        headers=headers,
        json={"models": MODELS, "categories": CATEGORIES, "question_count": 4},
    )
    if created.status_code != 200:
        raise SystemExit(f"create failed: {created.status_code}")
    run = created.json()
    run_id = run["id"]
    print(f"created {run_id} items={run['progress']['total']}", flush=True)
    for _ in range(240):
        if run["status"] in {"completed", "partial", "failed", "cancelled"}:
            break
        stepped = client.post(f"/api/benchmarks/{run_id}/step", headers=headers)
        if stepped.status_code != 200:
            raise SystemExit(f"step failed: {stepped.status_code}")
        body = stepped.json()
        if body["throttled"]:
            time.sleep(body["retry_after_ms"] / 1000)
            continue
        run = body["run"]
        progress = run["progress"]
        print(
            f"{progress['finished']}/{progress['total']} "
            f"correct={progress['correct']} failed={progress['failed']} skipped={progress['skipped']} "
            f"status={run['status']}",
            flush=True,
        )
    print(f"final {run['id']} status={run['status']} error={run.get('error')}", flush=True)


if __name__ == "__main__":
    main()
