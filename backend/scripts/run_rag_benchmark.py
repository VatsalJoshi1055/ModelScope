"""Ingest the Harborline corpus and run the 10-question RAG comparison.

Uses the current AWS credentials and the local .env file. Prints ids and counts only.
Set RAG_RUN_ID to resume a run that stopped early.
"""

import os
import time

from app.catalog import MODEL_IDS
from app.rag.service import RagService

TERMINAL = {"completed", "partial", "cancelled", "failed"}


def main() -> None:
    service = RagService(groq=None, rate_store=None)
    from app.groq_client import GroqClient
    from app.sqlite_store import SqliteStore
    from app.config import database_path, storage_name

    if storage_name() == "dynamodb":
        from app.dynamodb_store import DynamoDbStore

        rate_store = DynamoDbStore.from_env()
    else:
        rate_store = SqliteStore(database_path())
    service.groq = GroqClient()
    service.rate_store = rate_store

    print("documents", len(service.list_documents()))
    for _ in range(12):
        result = service.ingest_next()
        print("ingest", result)
        if result.get("busy"):
            time.sleep(1)
            continue
        if result.get("done"):
            break
        if result.get("document", {}).get("status") == "failed":
            raise SystemExit("Ingestion failed. Partial document status was saved.")

    existing = os.environ.get("RAG_RUN_ID", "").strip()
    if existing:
        run = service.get_run(existing)
        if run is None:
            raise SystemExit("RAG run was not found.")
        print(f"resume {run.id} status={run.status} items={len(run.items)}")
    else:
        run = service.create_run(list(MODEL_IDS))
        print(f"created {run.id} items={len(run.items)}")
    for step in range(160):
        result = service.step(run.id)
        if result is None:
            raise SystemExit("Run disappeared.")
        current = result["run"]
        progress = sum(item.status != "pending" for item in current.items)
        correct = sum(item.status == "completed" and item.correct is True for item in current.items)
        failed = sum(item.status == "failed" for item in current.items)
        print(
            f"{progress}/{len(current.items)} phase={result['phase']} correct={correct} "
            f"failed={failed} status={current.status}"
        )
        if current.status in TERMINAL:
            print(f"final {current.id} status={current.status} error={current.error}")
            return
        if result["throttled"]:
            time.sleep(result["retry_after_ms"] / 1000)
    raise SystemExit("Benchmark did not finish.")


if __name__ == "__main__":
    main()
