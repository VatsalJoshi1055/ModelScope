from app.rate_limit import RateState, decide, parse_duration_seconds, parse_retry_after


def test_parse_groq_durations():
    assert parse_duration_seconds("870ms") == 0.87
    assert parse_duration_seconds("7.66s") == 7.66
    assert round(parse_duration_seconds("1m26.4s"), 1) == 86.4
    assert parse_retry_after("2") == 2


def test_spacing_and_daily_stop():
    wait = decide(100, RateState(last_request_at=99), 2.2, 200)
    assert wait.action == "wait"
    stop = decide(100, RateState(remaining_requests=0, remaining_tokens=5000), 2.2, 200)
    assert stop.action == "stop"
    proceed = decide(100, RateState(last_request_at=90, remaining_requests=10, remaining_tokens=1000), 2.2, 200)
    assert proceed.action == "proceed"


def test_low_token_window_waits_when_reset_is_soon():
    decision = decide(100, RateState(remaining_tokens=10, reset_tokens_seconds=5), 2.2, 200)
    assert decision.action == "wait"
    assert decision.wait_seconds == 5
