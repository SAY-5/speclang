"""Benchmark regression gate.

Runs the execution benchmark and compares throughput metrics against the
committed baseline. A throughput metric that drops by more than the allowed
fraction (default 30%) fails the gate; the latency-style metric
(validate_ns_per_node) fails if it grows by more than the same fraction.
"""

from __future__ import annotations

import json
import sys

from .bench_runner import BASELINE, run_bench

THRESHOLD = 0.30

# (metric, direction) where direction "higher" means bigger is better.
METRICS = [
    ("steps_per_sec", "higher"),
    ("procedures_per_sec", "higher"),
    ("validate_ns_per_node", "lower"),
]


def main() -> int:
    if not BASELINE.is_file():
        print(f"no baseline at {BASELINE}; run `python -m tests.fuzz.bench_runner --save-baseline`")
        return 1

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    current = run_bench()

    failures: list[str] = []
    for metric, direction in METRICS:
        base = baseline.get(metric)
        cur = current.get(metric)
        if not base or cur is None:
            continue
        if direction == "higher":
            ratio = cur / base
            if ratio < 1.0 - THRESHOLD:
                failures.append(
                    f"{metric}: {cur:.1f} is {(1 - ratio) * 100:.0f}% below baseline {base:.1f}"
                )
        else:
            ratio = cur / base
            if ratio > 1.0 + THRESHOLD:
                failures.append(
                    f"{metric}: {cur:.1f} is {(ratio - 1) * 100:.0f}% above baseline {base:.1f}"
                )

    print(json.dumps({"baseline": baseline, "current": current}, indent=2))
    if failures:
        for f in failures:
            print(f"REGRESSION: {f}", file=sys.stderr)
        return 1
    print(f"bench within {int(THRESHOLD * 100)}% of baseline")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
