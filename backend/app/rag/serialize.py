"""JSON for the RAG benchmark page. Secrets are never included."""

from app.catalog import label_for
from app.rag.repository import RagRun


def document_json(row: dict) -> dict:
    return row


def run_json(run: RagRun, include_items: bool = True) -> dict:
    payload = {
        "id": run.id,
        "created_at": run.created_at,
        "status": run.status,
        "error": run.error,
        "progress": _progress(run),
        "comparison": _comparison(run),
    }
    if include_items:
        payload["items"] = [_item_json(item) for item in run.items]
        payload["contexts"] = {
            question_id: {
                "embedding_ms": round(context.embedding_ms, 1),
                "retrieval_ms": round(context.retrieval_ms, 1),
                "chunks": context.chunks,
            }
            for question_id, context in run.contexts.items()
        }
    return payload


def _item_json(item) -> dict:
    return {
        "id": item.id,
        "question_id": item.question_id,
        "model": item.model,
        "label": label_for(item.model),
        "use_rag": item.use_rag,
        "question": item.question,
        "expected": item.expected,
        "source_document": item.source_document,
        "status": item.status,
        "correct": item.correct,
        "response": item.response,
        "error": item.error,
        "latency_ms": item.latency_ms,
        "prompt_tokens": item.prompt_tokens,
        "completion_tokens": item.completion_tokens,
        "total_tokens": item.total_tokens,
        "tokens_per_second": item.tokens_per_second,
        "embedding_ms": item.embedding_ms,
        "retrieval_ms": item.retrieval_ms,
        "total_ms": item.total_ms,
        "relevance": item.relevance,
        "source_hit": item.source_hit,
        "context": item.context,
    }


def _progress(run: RagRun) -> dict:
    items = run.items
    return {
        "total": len(items),
        "finished": sum(item.status != "pending" for item in items),
        "correct": sum(item.status == "completed" and item.correct is True for item in items),
        "incorrect": sum(item.status == "completed" and item.correct is False for item in items),
        "failed": sum(item.status == "failed" for item in items),
        "skipped": sum(item.status == "skipped" for item in items),
    }


def _comparison(run: RagRun) -> list[dict]:
    rows = []
    models = []
    for item in run.items:
        if item.model not in models:
            models.append(item.model)
    for model in models:
        with_rag = [item for item in run.items if item.model == model and item.use_rag]
        without = [item for item in run.items if item.model == model and not item.use_rag]
        rag_accuracy = _accuracy(with_rag)
        base_accuracy = _accuracy(without)
        delta = None if rag_accuracy is None or base_accuracy is None else rag_accuracy - base_accuracy
        rows.append(
            {
                "model": model,
                "label": label_for(model),
                "with_rag": _mode_summary(with_rag, rag_accuracy),
                "without_rag": _mode_summary(without, base_accuracy),
                "accuracy_delta": delta,
            }
        )
    return rows


def _mode_summary(items, accuracy) -> dict:
    completed = [item for item in items if item.status == "completed"]
    failed = [item for item in items if item.status == "failed"]
    attempted = len(completed) + len(failed)
    return {
        "completed": len(completed),
        "correct": sum(item.correct is True for item in completed),
        "incorrect": sum(item.correct is False for item in completed),
        "failed": len(failed),
        "accuracy": accuracy,
        "reliability": (len(completed) / attempted) if attempted else None,
        "median_latency_ms": _median([item.latency_ms for item in completed if item.latency_ms is not None]),
        "median_total_ms": _median([item.total_ms for item in completed if item.total_ms is not None]),
        "median_embedding_ms": _median([item.embedding_ms for item in completed if item.embedding_ms]),
        "median_retrieval_ms": _median([item.retrieval_ms for item in completed if item.retrieval_ms]),
        "total_tokens": sum(item.total_tokens or 0 for item in completed),
        "mean_relevance": _mean([item.relevance for item in completed if item.relevance is not None]),
        "source_hits": sum(item.source_hit is True for item in completed),
    }


def _accuracy(items) -> float | None:
    completed = [item for item in items if item.status == "completed"]
    if not completed:
        return None
    return sum(item.correct is True for item in completed) / len(completed)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[middle], 1)
    return round((ordered[middle - 1] + ordered[middle]) / 2, 1)


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 3)
