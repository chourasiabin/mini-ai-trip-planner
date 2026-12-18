"""Reliability layer for tool calls: retries, per-attempt timeout, an overall
deadline budget, and a simple circuit breaker.

Rules of thumb encoded here (Week 3 of the practice plan):
- Retry transient failures (503-style / timeouts), never validation errors
  (400-style): retrying a bad request just fails slower.
- Only read-only calls are retried automatically; callers pass
  ``read_only=False`` for anything with side effects.
- The deadline budget protects tail latency (p95): retries stop when the
  budget is spent, even if attempts remain.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass, field
from typing import Callable, TypeVar

T = TypeVar("T")


class TransientToolError(Exception):
    """Retryable failure, e.g. a supplier 503."""


class ToolTimeoutError(TransientToolError):
    """An attempt exceeded its timeout or the overall deadline."""


class ValidationToolError(Exception):
    """Non-retryable failure, e.g. invalid arguments (400-style)."""


class CircuitOpenError(TransientToolError):
    """Circuit breaker is open; failing fast."""


@dataclass
class RetryPolicy:
    max_retries: int = 3
    attempt_timeout_s: float = 0.5
    deadline_s: float = 1.5
    backoff_s: float = 0.05
    enabled: bool = True


@dataclass
class CircuitBreaker:
    failure_threshold: int = 5
    window_s: float = 30.0
    cooldown_s: float = 10.0
    _failures: list[float] = field(default_factory=list)
    _opened_at: float | None = None

    def _prune(self, now: float) -> None:
        self._failures = [t for t in self._failures if now - t <= self.window_s]

    def before_call(self) -> None:
        now = time.monotonic()
        if self._opened_at is not None:
            if now - self._opened_at < self.cooldown_s:
                raise CircuitOpenError("circuit breaker open; failing fast")
            self._opened_at = None  # cooldown elapsed: allow a trial call
            self._failures.clear()

    def record_success(self) -> None:
        self._failures.clear()
        self._opened_at = None

    def record_failure(self) -> None:
        now = time.monotonic()
        self._prune(now)
        self._failures.append(now)
        if len(self._failures) >= self.failure_threshold:
            self._opened_at = now


def _run_with_timeout(fn: Callable[[], T], timeout_s: float) -> T:
    # A thread lets us enforce an attempt timeout on synchronous callables.
    # The abandoned thread finishes on its own; mock calls are short-lived.
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fn)
        try:
            return future.result(timeout=timeout_s)
        except FutureTimeoutError as exc:
            raise ToolTimeoutError(f"attempt exceeded {timeout_s:.2f}s") from exc


def call_with_reliability(
    fn: Callable[[], T],
    policy: RetryPolicy | None = None,
    *,
    read_only: bool = True,
    breaker: CircuitBreaker | None = None,
) -> T:
    """Call ``fn`` with retries/timeout/deadline according to ``policy``."""
    policy = policy or RetryPolicy()
    if not policy.enabled or not read_only:
        return fn()

    if breaker is not None:
        breaker.before_call()

    deadline = time.monotonic() + policy.deadline_s
    last_error: Exception | None = None
    attempts = policy.max_retries + 1
    for attempt in range(attempts):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            last_error = ToolTimeoutError("deadline budget exhausted")
            break
        try:
            result = _run_with_timeout(fn, min(policy.attempt_timeout_s, remaining))
            if breaker is not None:
                breaker.record_success()
            return result
        except ValidationToolError:
            raise  # 400-style: never retry
        except TransientToolError as exc:
            last_error = exc
            if breaker is not None:
                breaker.record_failure()
            if attempt < attempts - 1:
                sleep_for = min(policy.backoff_s * (2**attempt), max(deadline - time.monotonic(), 0))
                if sleep_for > 0:
                    time.sleep(sleep_for)
    assert last_error is not None
    raise last_error
