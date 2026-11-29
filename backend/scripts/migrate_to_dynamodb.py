"""Copy completed local runs into the deployed DynamoDB table.

Uses the current AWS credentials in us-east-2. Prints run ids and counts only.
"""

import boto3

from app.config import database_path
from app.dynamodb_store import DynamoDbStore
from app.sqlite_store import SqliteStore

TABLE = "modelscope-results"
REGION = "us-east-2"


def main() -> None:
    local = SqliteStore(database_path())
    session = boto3.Session(region_name=REGION)
    remote = DynamoDbStore(session.resource("dynamodb").Table(TABLE))
    existing = {run.id for run in remote.list_runs()}
    for run in local.list_runs():
        if run.id in existing:
            print(f"already_present {run.id} items={len(run.items)}")
            continue
        remote.create_run(run)
        print(f"migrated {run.id} status={run.status} items={len(run.items)}")
    stored = remote.list_runs()
    print(f"remote_runs={len(stored)}")
    for run in stored:
        completed = sum(item.status == "completed" for item in run.items)
        correct = sum(item.correct is True or item.correct == 1 for item in run.items)
        print(f"remote {run.id} status={run.status} items={len(run.items)} completed={completed} correct={correct}")


if __name__ == "__main__":
    main()
