"""JSON shapes returned to the browser. No secrets are included."""

from app.catalog import label_for
from app.metrics import progress, summarize_models
from app.records import Item, Run

LATENCY_NOTE = (
    "Latency is the wall-clock time of the hosted Groq API call, including network and queue time. "
    "It is not a measure of the model's intrinsic speed. Throughput uses Groq's completion-token count "
    "divided by Groq's completion time."
)


def item_json(item: Item) -> dict:
    return {
        "id": item.id,
        "question_id": item.question_id,
        "category": item.category,
        "model": item.model,
        "label": label_for(item.model),
        "question": item.question,
        "expected": item.expected,
        "status": item.status,
        "correct": item.correct,
        "response": item.response,
        "error": item.error,
        "latency_ms": item.latency_ms,
        "prompt_tokens": item.prompt_tokens,
        "completion_tokens": item.completion_tokens,
        "reasoning_tokens": item.reasoning_tokens,
        "total_tokens": item.total_tokens,
        "tokens_per_second": item.tokens_per_second,
    }


def run_json(run: Run, include_items: bool = True) -> dict:
    payload = {
        "id": run.id,
        "created_at": run.created_at,
        "status": run.status,
        "models": run.models,
        "categories": run.categories,
        "question_count": run.question_count,
        "error": run.error,
        "progress": progress(run.items),
        "summaries": summarize_models(run.items),
    }
    if include_items:
        payload["items"] = [item_json(item) for item in run.items]
    return payload
