from app.metrics import median, summarize_model
from app.records import Item


def item(status, correct=None, latency=None, completion_tokens=None, completion_time=None, total_tokens=None):
    return Item(
        id="i",
        run_id="r",
        position=0,
        question_id="q",
        category="mathematics",
        model="openai/gpt-oss-20b",
        question="q",
        expected="1",
        matcher="numeric",
        answers=["1"],
        status=status,
        correct=correct,
        latency_ms=latency,
        completion_tokens=completion_tokens,
        completion_time_s=completion_time,
        total_tokens=total_tokens,
    )


def test_failures_are_not_incorrect_answers():
    summary = summarize_model(
        "openai/gpt-oss-20b",
        [
            item("completed", correct=False, latency=100, completion_tokens=4, completion_time=0.02, total_tokens=20),
            item("failed"),
            item("skipped"),
        ],
    )
    assert summary["accuracy"] == 0
    assert summary["reliability"] == 0.5
    assert summary["incorrect"] == 1
    assert summary["failed"] == 1
    assert summary["skipped"] == 1
    assert summary["tokens_per_second"] == 200


def test_median_and_empty_accuracy():
    assert median([30, 10, 20]) == 20
    assert median([10, 30]) == 20
    summary = summarize_model("openai/gpt-oss-20b", [item("failed")])
    assert summary["accuracy"] is None
    assert summary["tokens_per_second"] is None
