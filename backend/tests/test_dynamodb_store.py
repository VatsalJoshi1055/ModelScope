from app.dynamodb_store import DynamoDbStore
from app.question_bank import expected_display
from app.records import Item, Run


class ClaimConflict(Exception):
    pass


class FakeTable:
    def __init__(self):
        self.rows = []

    def put_item(self, Item):
        self.rows = [row for row in self.rows if not (row["pk"] == Item["pk"] and row["sk"] == Item["sk"])]
        self.rows.append(dict(Item))

    def get_item(self, Key):
        for row in self.rows:
            if row["pk"] == Key["pk"] and row["sk"] == Key["sk"]:
                return {"Item": row}
        return {}

    def query(self, ExpressionAttributeValues, IndexName=None, ScanIndexForward=True, **_kwargs):
        pk = ExpressionAttributeValues[":pk"]
        if IndexName:
            found = [row for row in self.rows if row.get("gsi1pk") == pk]
            found.sort(key=lambda row: row.get("gsi1sk", ""), reverse=not ScanIndexForward)
        else:
            found = [row for row in self.rows if row.get("pk") == pk]
        return {"Items": found}

    def update_item(self, Key, ExpressionAttributeValues, ConditionExpression=None, **_kwargs):
        for row in self.rows:
            if row["pk"] == Key["pk"] and row["sk"] == Key["sk"]:
                if ConditionExpression and row.get("status") != ExpressionAttributeValues[":pending"]:
                    raise ClaimConflict()
                row["status"] = ExpressionAttributeValues[":running"]
                return
        raise KeyError(Key)


def sample_run():
    item = Item(
        id="item1",
        run_id="run1",
        position=0,
        question_id="math-01",
        category="mathematics",
        model="openai/gpt-oss-20b",
        question="What is 17 multiplied by 6?",
        expected=expected_display({"matcher": "numeric", "answers": ["102"]}),
        matcher="numeric",
        answers=["102"],
        latency_ms=12.5,
        total_tokens=13,
        correct=True,
        status="completed",
        response="102",
    )
    return Run(
        id="run1",
        created_at="2026-11-27T00:00:00+00:00",
        status="completed",
        models=["openai/gpt-oss-20b"],
        categories=["mathematics"],
        question_count=1,
        settings={"temperature": 0},
        items=[item],
    )


def test_round_trip_and_claim():
    store = DynamoDbStore(FakeTable())
    run = sample_run()
    run.items[0].status = "pending"
    run.items.append(
        Item(
            id="item2",
            run_id="run1",
            position=1,
            question_id="math-02",
            category="mathematics",
            model="openai/gpt-oss-120b",
            question="What is 144 divided by 12?",
            expected="12",
            matcher="numeric",
            answers=["12"],
        )
    )
    store.create_run(run)
    claimed = store.claim_next("run1")
    assert claimed.id == "item1"
    claimed.status = "completed"
    claimed.correct = True
    claimed.latency_ms = 12.5
    store.save_item(claimed)
    loaded = store.get_run("run1")
    assert loaded.items[0].latency_ms == 12.5
    assert loaded.items[0].correct is True
    assert loaded.items[1].status == "pending"
    assert store.list_runs()[0].id == "run1"
