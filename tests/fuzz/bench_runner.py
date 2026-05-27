"""Execution benchmark for SpecLang.

Generates a procedure with ~1000 chained steps that mix sandboxed py-bodies and
spec arithmetic, then measures:

  - steps/sec        : per-step execution throughput
  - procedures/sec   : whole-procedure runs per second
  - validate_ns_node : validation wall-time divided by AST node count

Results are written as JSON to ``bench/latest.json`` so ``bench_regress`` can
compare a fresh run against a committed baseline.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from speclang.parser import parse
from speclang.validator import validate

ROOT = Path(__file__).resolve().parents[2]
BENCH_DIR = ROOT / "bench"
BASELINE = BENCH_DIR / "baseline.json"
LATEST = BENCH_DIR / "latest.json"

N_STEPS = 1000


def build_source(n_steps: int = N_STEPS) -> str:
    """A procedure that threads a number through ``n_steps`` alternating steps."""
    lines = ["module bench"]
    # Two reusable steps: a sandboxed py increment and a sandboxed py scale.
    lines.append('step inc { inputs: { n: number } outputs: { r: number } body: py "n + 1" }')
    lines.append('step scale { inputs: { n: number } outputs: { r: number } body: py "n * 2 - n" }')
    body = ["  let v0 = inc(n=seed);"]
    for i in range(1, n_steps):
        step = "inc" if i % 2 else "scale"
        body.append(f"  let v{i} = {step}(n=v{i - 1});")
    body.append(f"  return v{n_steps - 1};")
    lines.append("procedure chain(seed: number) -> number {")
    lines.extend(body)
    lines.append("}")
    return "\n".join(lines) + "\n"


def _count_nodes(obj: Any) -> int:
    total = 1
    if hasattr(obj, "__dict__"):
        for value in vars(obj).values():
            total += _count_nodes_value(value)
    return total


def _count_nodes_value(value: Any) -> int:
    if isinstance(value, list):
        return sum(_count_nodes_value(v) for v in value)
    if isinstance(value, BaseModel):
        return _count_nodes(value)
    return 0


def run_bench(n_steps: int = N_STEPS, runs: int = 5) -> dict[str, float]:
    from speclang.engine import Runner
    from speclang.obs.logger import configure

    configure("ERROR")  # silence per-step structured logs during measurement

    source = build_source(n_steps)

    t0 = time.perf_counter()
    module = parse(source)
    parse_s = time.perf_counter() - t0

    node_count = _count_nodes(module)

    t0 = time.perf_counter()
    for _ in range(runs):
        validate(module)
    validate_s = (time.perf_counter() - t0) / runs

    runner = Runner(module)
    # Warm-up
    runner.run("chain", seed=0)

    t0 = time.perf_counter()
    for _ in range(runs):
        runner.run("chain", seed=0)
    proc_s = (time.perf_counter() - t0) / runs

    steps_per_sec = n_steps / proc_s if proc_s else 0.0
    procs_per_sec = 1.0 / proc_s if proc_s else 0.0
    validate_ns_node = (validate_s * 1e9) / node_count if node_count else 0.0

    return {
        "n_steps": float(n_steps),
        "node_count": float(node_count),
        "parse_s": parse_s,
        "steps_per_sec": steps_per_sec,
        "procedures_per_sec": procs_per_sec,
        "validate_ns_per_node": validate_ns_node,
    }


def main() -> int:
    results = run_bench()
    BENCH_DIR.mkdir(exist_ok=True)
    LATEST.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    if "--save-baseline" in sys.argv:
        BASELINE.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(f"baseline written to {BASELINE}")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
