"""Plain data objects shared by SQLite, DynamoDB, and the API."""

from dataclasses import dataclass, field


@dataclass
class Item:
    id: str
    run_id: str
    position: int
    question_id: str
    category: str
    model: str
    question: str
    expected: str
    matcher: str
    answers: list[str]
    status: str = "pending"
    correct: bool | None = None
    response: str | None = None
    error: str | None = None
    latency_ms: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    completion_time_s: float | None = None
    tokens_per_second: float | None = None


@dataclass
class Run:
    id: str
    created_at: str
    status: str
    models: list[str]
    categories: list[str]
    question_count: int
    settings: dict
    error: str | None = None
    cancel_requested: bool = False
    items: list[Item] = field(default_factory=list)
