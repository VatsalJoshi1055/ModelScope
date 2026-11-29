"""Create a benchmark run and evaluate one model response per step."""

import threading
import time
import uuid
from datetime import datetime, timezone

from app.catalog import MODEL_IDS
from app.config import (
    MAX_OUTPUT_TOKENS,
    MIN_REMAINING_TOKENS,
    MIN_REQUEST_INTERVAL_SECONDS,
    REASONING_EFFORT,
    SYSTEM_PROMPT,
    TEMPERATURE,
)
from app.groq_client import ConfigurationError, GroqError, QuotaExhausted
from app.question_bank import expected_display, questions_for
from app.rate_limit import decide
from app.records import Item, Run
from app.scoring import is_correct

TERMINAL = {"completed", "partial", "cancelled", "failed"}


class BenchmarkService:
    def __init__(self, store, groq):
        self.store = store
        self.groq = groq
        self._lock = threading.Lock()

    def create_run(self, models: list[str], categories: list[str], question_count: int) -> Run:
        unknown = [model for model in models if model not in MODEL_IDS]
        if unknown:
            raise ValueError("Only verified Groq free-tier text models are allowed.")
        questions = questions_for(categories, question_count)
        if not questions:
            raise ValueError("Select at least one category.")
        run_id = uuid.uuid4().hex[:12]
        items: list[Item] = []
        position = 0
        for question in questions:
            for model in models:
                items.append(
                    Item(
                        id=uuid.uuid4().hex[:12],
                        run_id=run_id,
                        position=position,
                        question_id=question["id"],
                        category=question["category"],
                        model=model,
                        question=question["prompt"],
                        expected=expected_display(question),
                        matcher=question["matcher"],
                        answers=list(question["answers"]),
                    )
                )
                position += 1
        run = Run(
            id=run_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            status="running",
            models=list(models),
            categories=list(categories),
            question_count=question_count,
            settings={
                "temperature": TEMPERATURE,
                "max_tokens": MAX_OUTPUT_TOKENS,
                "reasoning_effort": REASONING_EFFORT,
                "system_prompt": SYSTEM_PROMPT,
            },
            items=items,
        )
        self.store.create_run(run)
        return run

    def step(self, run_id: str) -> dict | None:
        if not self._lock.acquire(blocking=False):
            run = self.store.get_run(run_id)
            if run is None:
                return None
            return {"run": run, "throttled": True, "retry_after_ms": 400}
        try:
            return self._step(run_id)
        finally:
            self._lock.release()

    def cancel(self, run_id: str) -> Run | None:
        run = self.store.get_run(run_id)
        if run is None:
            return None
        run.cancel_requested = True
        self.store.save_run_meta(run)
        if self._lock.acquire(blocking=False):
            try:
                self._halt(run_id, "Cancelled by the administrator.", "cancelled")
            finally:
                self._lock.release()
        return self.store.get_run(run_id)

    def _step(self, run_id: str) -> dict | None:
        run = self.store.get_run(run_id)
        if run is None:
            return None
        if run.status in TERMINAL:
            return {"run": run, "throttled": False, "retry_after_ms": 0}
        if run.cancel_requested:
            self._halt(run_id, "Cancelled by the administrator.", "cancelled")
            return {"run": self.store.get_run(run_id), "throttled": False, "retry_after_ms": 0}

        item = self.store.claim_next(run_id)
        if item is None:
            self._finish(run_id)
            return {"run": self.store.get_run(run_id), "throttled": False, "retry_after_ms": 0}

        decision = decide(
            time.time(),
            self.store.get_rate_state(item.model),
            MIN_REQUEST_INTERVAL_SECONDS,
            MIN_REMAINING_TOKENS,
        )
        if decision.action == "wait":
            item.status = "pending"
            self.store.save_item(item)
            return {
                "run": self.store.get_run(run_id),
                "throttled": True,
                "retry_after_ms": max(int(decision.wait_seconds * 1000), 200),
            }
        if decision.action == "stop":
            self._halt(run_id, decision.reason, "partial")
            return {"run": self.store.get_run(run_id), "throttled": False, "retry_after_ms": 0}

        try:
            reply = self.groq.chat(item.model, item.question)
        except QuotaExhausted as exc:
            self._remember_rate(item.model, remaining_requests=0)
            self._halt(run_id, str(exc), "partial")
            return {"run": self.store.get_run(run_id), "throttled": False, "retry_after_ms": 0}
        except ConfigurationError as exc:
            self._halt(run_id, str(exc), "failed")
            return {"run": self.store.get_run(run_id), "throttled": False, "retry_after_ms": 0}
        except GroqError as exc:
            item.status = "failed"
            item.error = str(exc)
            item.correct = None
            self.store.save_item(item)
            self._remember_rate(item.model)
            return self._after_item(run_id)

        item.status = "completed"
        item.response = reply.content
        item.correct = is_correct(item.matcher, item.answers, reply.content)
        item.error = None
        item.latency_ms = round(reply.latency_ms, 1)
        item.prompt_tokens = reply.prompt_tokens
        item.completion_tokens = reply.completion_tokens
        item.reasoning_tokens = reply.reasoning_tokens
        item.total_tokens = reply.total_tokens
        item.completion_time_s = reply.completion_time_s
        item.tokens_per_second = reply.tokens_per_second
        self.store.save_item(item)
        self._remember_rate(
            item.model,
            remaining_requests=reply.remaining_requests,
            remaining_tokens=reply.remaining_tokens,
            reset_tokens_seconds=reply.reset_tokens_seconds,
        )
        return self._after_item(run_id)

    def _after_item(self, run_id: str) -> dict:
        run = self.store.get_run(run_id)
        if run.cancel_requested:
            self._halt(run_id, "Cancelled by the administrator.", "cancelled")
        elif not any(item.status == "pending" for item in run.items):
            self._finish(run_id)
        return {"run": self.store.get_run(run_id), "throttled": False, "retry_after_ms": 0}

    def _finish(self, run_id: str) -> None:
        run = self.store.get_run(run_id)
        if any(item.status == "completed" for item in run.items):
            run.status = "completed"
            run.error = None
        else:
            run.status = "failed"
            run.error = run.error or "Every request failed."
        self.store.save_run_meta(run)

    def _halt(self, run_id: str, reason: str, status: str) -> None:
        run = self.store.get_run(run_id)
        for item in run.items:
            if item.status in {"pending", "running"}:
                item.status = "skipped"
                item.error = reason
                item.correct = None
                self.store.save_item(item)
        run.status = status
        run.error = reason
        run.cancel_requested = status == "cancelled" or run.cancel_requested
        self.store.save_run_meta(run)

    def _remember_rate(
        self,
        model: str,
        remaining_requests: int | None = None,
        remaining_tokens: int | None = None,
        reset_tokens_seconds: float | None = None,
    ) -> None:
        state = self.store.get_rate_state(model)
        state.last_request_at = time.time()
        if remaining_requests is not None:
            state.remaining_requests = remaining_requests
        if remaining_tokens is not None:
            state.remaining_tokens = remaining_tokens
        if reset_tokens_seconds is not None:
            state.reset_tokens_seconds = reset_tokens_seconds
        self.store.save_rate_state(model, state)
