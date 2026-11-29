import json

import httpx
import pytest

from app.config import USER_AGENT
from app.groq_client import ConfigurationError, GroqClient, GroqError, QuotaExhausted


def response(status, payload, headers=None):
    return httpx.Response(status, json=payload, headers=headers or {})


def test_successful_call_records_usage_and_user_agent():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["agent"] = request.headers.get("user-agent")
        seen["body"] = json.loads(request.content.decode())
        return response(
            200,
            {
                "choices": [{"message": {"role": "assistant", "content": "4"}}],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 4,
                    "total_tokens": 14,
                    "completion_time": 0.02,
                    "completion_tokens_details": {"reasoning_tokens": 1},
                },
            },
            {
                "x-ratelimit-remaining-requests": "999",
                "x-ratelimit-remaining-tokens": "7900",
                "x-ratelimit-reset-tokens": "1s",
            },
        )

    client = GroqClient(api_key="test-key", transport=httpx.MockTransport(handler))
    reply = client.chat("openai/gpt-oss-20b", "What is 2+2?")
    client.close()
    assert seen["agent"] == USER_AGENT
    assert seen["body"]["temperature"] == 0
    assert seen["body"]["max_tokens"] == 64
    assert reply.content == "4"
    assert reply.total_tokens == 14
    assert reply.tokens_per_second == 200
    assert reply.latency_ms > 0
    assert reply.remaining_requests == 999
    assert "test-key" not in reply.content


def test_daily_limit_stops_without_a_second_attempt():
    calls = {"count": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return response(429, {"error": {"message": "Rate limit reached. Limit 1000, Remaining 0. Please try again in 1 day. tokens per day"}}, {"retry-after": "86400"})

    client = GroqClient(api_key="test-key", transport=httpx.MockTransport(handler))
    with pytest.raises(QuotaExhausted):
        client.chat("openai/gpt-oss-20b", "Hi")
    client.close()
    assert calls["count"] == 1


def test_minute_limit_retries_once():
    calls = {"count": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return response(429, {"error": {"message": "Rate limit reached for requests per minute"}}, {"retry-after": "0"})
        return response(200, {"choices": [{"message": {"content": "4"}}], "usage": {"completion_tokens": 1, "completion_time": 0.01, "total_tokens": 2}})

    client = GroqClient(api_key="test-key", transport=httpx.MockTransport(handler))
    reply = client.chat("openai/gpt-oss-20b", "Hi")
    client.close()
    assert calls["count"] == 2
    assert reply.content == "4"


def test_missing_key_and_error_do_not_echo_the_key():
    client = GroqClient(api_key="")
    with pytest.raises(ConfigurationError):
        client.chat("openai/gpt-oss-20b", "Hi")
    client.close()

    def handler(_request: httpx.Request) -> httpx.Response:
        return response(500, {"error": {"message": "unavailable"}})

    client = GroqClient(api_key="test-key", transport=httpx.MockTransport(handler))
    with pytest.raises(GroqError) as caught:
        client.chat("openai/gpt-oss-20b", "Hi")
    client.close()
    assert "test-key" not in str(caught.value)
