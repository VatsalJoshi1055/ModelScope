"""Aggregate stored results. Failed calls are not counted as incorrect answers."""

from app.catalog import label_for
from app.records import Item


def median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def summarize_model(model: str, items: list[Item]) -> dict:
    completed = [item for item in items if item.status == "completed"]
    failed = [item for item in items if item.status == "failed"]
    skipped = [item for item in items if item.status == "skipped"]
    correct = [item for item in completed if item.correct is True]
    incorrect = [item for item in completed if item.correct is False]
    accuracy = len(correct) / len(completed) if completed else None
    attempted = len(completed) + len(failed)
    reliability = len(completed) / attempted if attempted else None
    generated_tokens = 0
    generation_time = 0.0
    for item in completed:
        if item.completion_tokens is not None and item.completion_time_s:
            generated_tokens += item.completion_tokens
            generation_time += item.completion_time_s
    throughput = generated_tokens / generation_time if generation_time else None
    total_tokens = sum(item.total_tokens or 0 for item in completed)
    return {
        "model": model,
        "label": label_for(model),
        "completed": len(completed),
        "correct": len(correct),
        "incorrect": len(incorrect),
        "failed": len(failed),
        "skipped": len(skipped),
        "accuracy": accuracy,
        "reliability": reliability,
        "median_latency_ms": median([item.latency_ms for item in completed if item.latency_ms is not None]),
        "tokens_per_second": throughput,
        "total_tokens": total_tokens,
    }


def summarize_models(items: list[Item]) -> list[dict]:
    grouped: dict[str, list[Item]] = {}
    for item in items:
        grouped.setdefault(item.model, []).append(item)
    summaries = [summarize_model(model, rows) for model, rows in grouped.items()]
    summaries.sort(key=lambda row: (-(row["accuracy"] if row["accuracy"] is not None else -1), row["median_latency_ms"] or 10**9))
    return summaries


def progress(items: list[Item]) -> dict:
    return {
        "total": len(items),
        "finished": sum(item.status != "pending" for item in items),
        "correct": sum(item.status == "completed" and item.correct is True for item in items),
        "incorrect": sum(item.status == "completed" and item.correct is False for item in items),
        "failed": sum(item.status == "failed" for item in items),
        "skipped": sum(item.status == "skipped" for item in items),
    }
