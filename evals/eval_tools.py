"""Tool reliability eval: error rate and p95 latency, reliability off vs on.

Run:  python -m evals.eval_tools --calls 300

A deterministic flaky supplier (seeded) fails/slows at the configured chaos
rates, so off/on runs are comparable. Retries should cut the error rate;
watch whether p95 holds, and tune attempt_timeout/deadline/max_retries in
app/reliability.py if it does not. Practice-project numbers on mock data.
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.reliability import RetryPolicy, TransientToolError, call_with_reliability  # noqa: E402


def make_flaky(seed: int, error_rate: float, slow_rate: float, slow_seconds: float):
    rng = random.Random(seed)

    def call() -> dict:
        roll = rng.random()
        if roll < error_rate:
            raise TransientToolError("mock supplier 503 (simulated)")
        if roll < error_rate + slow_rate:
            time.sleep(slow_seconds)
        return {"ok": True}

    return call


def run_eval(calls: int, reliability_on: bool, seed: int = 7) -> dict:
    flaky = make_flaky(seed, settings.mock_error_rate, settings.mock_slow_rate,
                       settings.mock_slow_seconds)
    policy = RetryPolicy(enabled=reliability_on)
    latencies: list[float] = []
    errors = 0
    for _ in range(calls):
        started = time.perf_counter()
        try:
            call_with_reliability(flaky, policy, read_only=True)
        except TransientToolError:
            errors += 1
        latencies.append(time.perf_counter() - started)
    latencies.sort()
    p95 = latencies[min(int(0.95 * len(latencies)), len(latencies) - 1)]
    return {
        "reliability": "on" if reliability_on else "off",
        "calls": calls,
        "error_rate": errors / calls,
        "p95_s": p95,
        "mean_s": statistics.mean(latencies),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calls", type=int, default=300)
    args = parser.parse_args()
    print(f"Chaos: error_rate={settings.mock_error_rate}, slow_rate={settings.mock_slow_rate}, "
          f"slow_seconds={settings.mock_slow_seconds}")
    print(f"{'Reliability':<14} {'Calls':>6} {'Error rate':>12} {'p95 (s)':>9} {'Mean (s)':>9}")
    for on in (False, True):
        result = run_eval(args.calls, on)
        print(f"{result['reliability']:<14} {result['calls']:>6} "
              f"{result['error_rate']:>11.1%} {result['p95_s']:>9.2f} {result['mean_s']:>9.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
