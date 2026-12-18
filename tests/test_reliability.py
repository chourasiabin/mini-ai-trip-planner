import time

import pytest

from app.reliability import (
    CircuitBreaker,
    CircuitOpenError,
    RetryPolicy,
    TransientToolError,
    ValidationToolError,
    call_with_reliability,
)
from evals.eval_tools import run_eval


def test_retries_transient_errors():
    attempts = {"n": 0}

    def flaky():
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise TransientToolError("503")
        return "ok"

    assert call_with_reliability(flaky, RetryPolicy(backoff_s=0.01)) == "ok"
    assert attempts["n"] == 3


def test_never_retries_validation_errors():
    attempts = {"n": 0}

    def bad_request():
        attempts["n"] += 1
        raise ValidationToolError("400")

    with pytest.raises(ValidationToolError):
        call_with_reliability(bad_request, RetryPolicy(backoff_s=0.01))
    assert attempts["n"] == 1


def test_non_read_only_not_retried():
    attempts = {"n": 0}

    def write():
        attempts["n"] += 1
        raise TransientToolError("503")

    with pytest.raises(TransientToolError):
        call_with_reliability(write, RetryPolicy(backoff_s=0.01), read_only=False)
    assert attempts["n"] == 1


def test_deadline_budget_bounds_latency():
    def slow():
        time.sleep(0.4)
        return "ok"

    policy = RetryPolicy(max_retries=5, attempt_timeout_s=0.1, deadline_s=0.35, backoff_s=0.01)
    started = time.perf_counter()
    with pytest.raises(TransientToolError):
        call_with_reliability(slow, policy)
    assert time.perf_counter() - started < 1.0


def test_circuit_breaker_opens_and_recovers():
    breaker = CircuitBreaker(failure_threshold=2, window_s=30, cooldown_s=0.05)

    def failing():
        raise TransientToolError("503")

    policy = RetryPolicy(max_retries=0, backoff_s=0.01)
    for _ in range(2):
        with pytest.raises(TransientToolError):
            call_with_reliability(failing, policy, breaker=breaker)
    with pytest.raises(CircuitOpenError):
        call_with_reliability(lambda: "ok", policy, breaker=breaker)
    time.sleep(0.06)
    assert call_with_reliability(lambda: "ok", policy, breaker=breaker) == "ok"


def test_reliability_reduces_error_rate():
    off = run_eval(calls=100, reliability_on=False)
    on = run_eval(calls=100, reliability_on=True)
    assert on["error_rate"] < off["error_rate"]
