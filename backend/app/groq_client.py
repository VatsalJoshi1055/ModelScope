"""One Groq chat client for every free-tier text model."""

import time
from dataclasses import dataclass

import httpx

from app.config import (
    GROQ_BASE_URL,
    MAX_OUTPUT_TOKENS,
    MAX_RETRY_WAIT_SECONDS,
    REASONING_EFFORT,
    REQUEST_TIMEOUT_SECONDS,
    SYSTEM_PROMPT,
    TEMPERATURE,
    USER_AGENT,
    groq_api_key,
)
from app.rate_limit import is_daily_limit, parse_duration_seconds, parse_retry_after


class GroqError(Exception):
    """The provider returned an error or the call timed out. The answer is unknown."""


class QuotaExhausted(GroqError):
    """The free-tier quota cannot accept another request."""


class ConfigurationError(GroqError):
    """The server is missing the API key."""


@dataclass
class GroqReply:
    content: str
    latency_ms: float
    prompt_tokens: int | None
    completion_tokens: int | None
    reasoning_tokens: int | None
    total_tokens: int | None
    completion_time_s: float | None
    tokens_per_second: float | None
    remaining_requests: int | None
    remaining_tokens: int | None
    reset_tokens_seconds: float | None


def _header_int(headers: httpx.Headers, name: str) -> int | None:
    value = headers.get(name)
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def _safe_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:
        return response.text[:300]
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        return str(error.get("message") or error)[:300]
    return str(payload)[:300]


class GroqClient:
    def __init__(self, api_key: str | None = None, base_url: str = GROQ_BASE_URL, transport: httpx.BaseTransport | None = None):
        self.api_key = groq_api_key() if api_key is None else api_key
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS, transport=transport)

    def close(self) -> None:
        self._client.close()

    def chat(self, model: str, question: str, user_content: str | None = None) -> GroqReply:
        if not self.api_key:
            raise ConfigurationError("Groq API key is not configured.")
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": question if user_content is None else user_content},
            ],
            "temperature": TEMPERATURE,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "reasoning_effort": REASONING_EFFORT,
        }
        response, latency_ms = self._send(payload)
        if response.status_code == 400 and "reasoning_effort" in payload:
            payload.pop("reasoning_effort")
            response, latency_ms = self._send(payload)
        if response.status_code != 200:
            raise GroqError(f"Groq returned HTTP {response.status_code}.")
        return self._parse(response, latency_ms)

    def _send(self, payload: dict) -> tuple[httpx.Response, float]:
        last_error = "Groq request failed."
        for attempt in range(2):
            try:
                response, latency_ms = self._post(payload)
            except httpx.TimeoutException as exc:
                raise GroqError("Groq request timed out.") from exc
            except httpx.HTTPError as exc:
                raise GroqError("Groq request failed.") from exc
            if response.status_code == 429:
                message = _safe_message(response)
                retry_after = parse_retry_after(response.headers.get("retry-after"))
                if is_daily_limit(message) or attempt == 1 or retry_after > MAX_RETRY_WAIT_SECONDS:
                    raise QuotaExhausted(message or "Groq free-tier quota is exhausted.")
                time.sleep(retry_after)
                last_error = message
                continue
            if response.status_code in {500, 502, 503, 504} and attempt == 0:
                time.sleep(1)
                last_error = _safe_message(response)
                continue
            if response.status_code == 401:
                raise ConfigurationError("Groq rejected the API key.")
            if response.status_code == 402:
                raise QuotaExhausted("Groq reported a billing limit. ModelScope will not continue.")
            if response.status_code >= 400 and response.status_code != 400:
                raise GroqError(_safe_message(response) or last_error)
            return response, latency_ms
        raise GroqError(last_error)

    def _post(self, payload: dict) -> tuple[httpx.Response, float]:
        started = time.perf_counter()
        response = self._client.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
            json=payload,
        )
        latency_ms = (time.perf_counter() - started) * 1000
        return response, latency_ms

    def _parse(self, response: httpx.Response, latency_ms: float) -> GroqReply:
        # latency_ms is wall-clock time for this hosted API call, not model-only speed.
        payload = response.json()
        choices = payload.get("choices") or []
        message = choices[0].get("message", {}) if choices else {}
        content = message.get("content")
        if not isinstance(content, str):
            content = ""
        usage = payload.get("usage") or {}
        details = usage.get("completion_tokens_details") or {}
        completion_tokens = usage.get("completion_tokens")
        completion_time = usage.get("completion_time")
        tokens_per_second = None
        if completion_tokens is not None and completion_time:
            tokens_per_second = completion_tokens / completion_time
        return GroqReply(
            content=content,
            latency_ms=latency_ms,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=completion_tokens,
            reasoning_tokens=details.get("reasoning_tokens"),
            total_tokens=usage.get("total_tokens"),
            completion_time_s=completion_time,
            tokens_per_second=tokens_per_second,
            remaining_requests=_header_int(response.headers, "x-ratelimit-remaining-requests"),
            remaining_tokens=_header_int(response.headers, "x-ratelimit-remaining-tokens"),
            reset_tokens_seconds=parse_duration_seconds(response.headers.get("x-ratelimit-reset-tokens")),
        )
