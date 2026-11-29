"""DynamoDB storage adapter used by the Lambda deployment.

One run is a META item plus one item per question/model pair.
pk = RUN#<id>, sk = META or ITEM#<position>.
A GSI lists runs by creation time. Rate-limit state uses pk = RATE.
"""

import json
from decimal import Decimal

from app.rate_limit import RateState
from app.records import Item, Run


def to_dynamo(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, list):
        return [to_dynamo(item) for item in value]
    if isinstance(value, dict):
        return {key: to_dynamo(item) for key, item in value.items()}
    return value


def from_dynamo(value):
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, list):
        return [from_dynamo(item) for item in value]
    if isinstance(value, dict):
        return {key: from_dynamo(item) for key, item in value.items()}
    return value


class DynamoDbStore:
    def __init__(self, table):
        self.table = table

    @classmethod
    def from_env(cls):
        import boto3

        from app.config import dynamodb_table_name

        resource = boto3.resource("dynamodb")
        return cls(resource.Table(dynamodb_table_name()))

    def _put(self, record: dict) -> None:
        prepared = to_dynamo(record)
        cleaned = {key: value for key, value in prepared.items() if value is not None}
        self.table.put_item(Item=cleaned)

    def create_run(self, run: Run) -> None:
        self._put(self._meta(run))
        for item in run.items:
            self._put(self._item_record(item))

    def save_run_meta(self, run: Run) -> None:
        self._put(self._meta(run))

    def save_item(self, item: Item) -> None:
        self._put(self._item_record(item))

    def claim_next(self, run_id: str) -> Item | None:
        run = self.get_run(run_id)
        if run is None:
            return None
        for item in run.items:
            if item.status != "pending":
                continue
            try:
                self.table.update_item(
                    Key={"pk": f"RUN#{run_id}", "sk": f"ITEM#{item.position:04d}"},
                    UpdateExpression="SET #status = :running",
                    ConditionExpression="#status = :pending",
                    ExpressionAttributeNames={"#status": "status"},
                    ExpressionAttributeValues={":running": "running", ":pending": "pending"},
                )
            except Exception as exc:
                response = getattr(exc, "response", {})
                code = response.get("Error", {}).get("Code") if isinstance(response, dict) else ""
                if code == "ConditionalCheckFailedException" or exc.__class__.__name__ == "ClaimConflict":
                    continue
                raise
            item.status = "running"
            return item
        return None

    def get_run(self, run_id: str) -> Run | None:
        response = self.table.query(
            KeyConditionExpression="pk = :pk",
            ExpressionAttributeValues={":pk": f"RUN#{run_id}"},
        )
        records = [from_dynamo(record) for record in response.get("Items", [])]
        meta = next((record for record in records if record.get("sk") == "META"), None)
        if meta is None:
            return None
        items = [self._item_from_record(record) for record in records if record.get("entity") == "item"]
        items.sort(key=lambda item: item.position)
        return self._run_from_meta(meta, items)

    def list_runs(self) -> list[Run]:
        response = self.table.query(
            IndexName="gsi1",
            KeyConditionExpression="gsi1pk = :pk",
            ExpressionAttributeValues={":pk": "RUN"},
            ScanIndexForward=False,
        )
        runs = []
        for record in response.get("Items", []):
            meta = from_dynamo(record)
            run = self.get_run(meta["run_id"])
            if run is not None:
                runs.append(run)
        return runs

    def get_rate_state(self, model: str) -> RateState:
        response = self.table.get_item(Key={"pk": "RATE", "sk": f"MODEL#{model}"})
        record = response.get("Item")
        if not record:
            return RateState()
        data = from_dynamo(record)
        return RateState(
            last_request_at=data.get("last_request_at"),
            remaining_requests=data.get("remaining_requests"),
            remaining_tokens=data.get("remaining_tokens"),
            reset_tokens_seconds=data.get("reset_tokens_seconds"),
        )

    def save_rate_state(self, model: str, state: RateState) -> None:
        self._put(
            {
                "pk": "RATE",
                "sk": f"MODEL#{model}",
                "entity": "rate",
                "last_request_at": state.last_request_at,
                "remaining_requests": state.remaining_requests,
                "remaining_tokens": state.remaining_tokens,
                "reset_tokens_seconds": state.reset_tokens_seconds,
            }
        )

    def _meta(self, run: Run) -> dict:
        return {
            "pk": f"RUN#{run.id}",
            "sk": "META",
            "gsi1pk": "RUN",
            "gsi1sk": run.created_at,
            "entity": "run",
            "run_id": run.id,
            "created_at": run.created_at,
            "status": run.status,
            "models_json": json.dumps(run.models),
            "categories_json": json.dumps(run.categories),
            "question_count": run.question_count,
            "settings_json": json.dumps(run.settings),
            "error": run.error,
            "cancel_requested": run.cancel_requested,
        }

    def _item_record(self, item: Item) -> dict:
        return {
            "pk": f"RUN#{item.run_id}",
            "sk": f"ITEM#{item.position:04d}",
            "entity": "item",
            "id": item.id,
            "run_id": item.run_id,
            "position": item.position,
            "question_id": item.question_id,
            "category": item.category,
            "model": item.model,
            "question": item.question,
            "expected": item.expected,
            "matcher": item.matcher,
            "answers_json": json.dumps(item.answers),
            "status": item.status,
            "correct": item.correct,
            "response": item.response,
            "error": item.error,
            "latency_ms": item.latency_ms,
            "prompt_tokens": item.prompt_tokens,
            "completion_tokens": item.completion_tokens,
            "reasoning_tokens": item.reasoning_tokens,
            "total_tokens": item.total_tokens,
            "completion_time_s": item.completion_time_s,
            "tokens_per_second": item.tokens_per_second,
        }

    def _run_from_meta(self, meta: dict, items: list[Item]) -> Run:
        return Run(
            id=meta["run_id"],
            created_at=meta["created_at"],
            status=meta["status"],
            models=json.loads(meta["models_json"]),
            categories=json.loads(meta["categories_json"]),
            question_count=int(meta["question_count"]),
            settings=json.loads(meta["settings_json"]),
            error=meta.get("error"),
            cancel_requested=bool(meta.get("cancel_requested")),
            items=items,
        )

    def _item_from_record(self, record: dict) -> Item:
        return Item(
            id=record["id"],
            run_id=record["run_id"],
            position=int(record["position"]),
            question_id=record["question_id"],
            category=record["category"],
            model=record["model"],
            question=record["question"],
            expected=record["expected"],
            matcher=record["matcher"],
            answers=json.loads(record["answers_json"]),
            status=record["status"],
            correct=record.get("correct"),
            response=record.get("response"),
            error=record.get("error"),
            latency_ms=record.get("latency_ms"),
            prompt_tokens=record.get("prompt_tokens"),
            completion_tokens=record.get("completion_tokens"),
            reasoning_tokens=record.get("reasoning_tokens"),
            total_tokens=record.get("total_tokens"),
            completion_time_s=record.get("completion_time_s"),
            tokens_per_second=record.get("tokens_per_second"),
        )
