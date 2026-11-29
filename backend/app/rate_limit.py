"""Groq free-tier pacing.

Published limits used for spacing: 30 requests per minute.
Live headers decide when to stop: remaining requests are daily, remaining
tokens are per minute.
"""

import re
from dataclasses import dataclass


@dataclass
class RateState:
    last_request_at: float | None = None
    remaining_requests: int | None = None
    remaining_tokens: int | None = None
    reset_tokens_seconds: float | None = None


@dataclass
class RateDecision:
    action: str  # proceed, wait, stop
    wait_seconds: float = 0
    reason: str = ""


def parse_duration_seconds(value: str | None) -> float | None:
    if not value:
        return None
    total = 0.0
    found = False
    for amount, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|s|m)", value.strip()):
        found = True
        number = float(amount)
        if unit == "ms":
            total += number / 1000
        elif unit == "s":
            total += number
        elif unit == "m":
            total += number * 60
    return total if found else None


def parse_retry_after(value: str | None, default: float = 2) -> float:
    parsed = parse_duration_seconds(value)
    if parsed is not None:
        return parsed
    if value:
        try:
            return float(value)
        except ValueError:
            return default
    return default


def is_daily_limit(message: str) -> bool:
    text = message.lower()
    return any(phrase in text for phrase in ("per day", "requests per day", "tokens per day", " rpd", " tpd"))


def decide(
    now: float,
    state: RateState,
    min_interval_seconds: float,
    min_remaining_tokens: int,
) -> RateDecision:
    if state.remaining_requests is not None and state.remaining_requests <= 0:
        return RateDecision("stop", reason="Groq daily request quota is exhausted.")
    if state.remaining_tokens is not None and state.remaining_tokens < min_remaining_tokens:
        reset = state.reset_tokens_seconds
        if reset is not None and 0 < reset <= 60:
            return RateDecision("wait", wait_seconds=reset, reason="Waiting for the Groq per-minute token window.")
        return RateDecision("stop", reason="Groq token window is too low to continue safely.")
    if state.last_request_at is not None:
        elapsed = now - state.last_request_at
        if elapsed < min_interval_seconds:
            return RateDecision(
                "wait",
                wait_seconds=min_interval_seconds - elapsed,
                reason="Spacing requests to stay within the free-tier rate limit.",
            )
    return RateDecision("proceed")
