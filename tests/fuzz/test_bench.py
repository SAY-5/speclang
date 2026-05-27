"""Smoke + logic tests for the benchmark harness (no absolute-speed assertions)."""

from __future__ import annotations

import json

from speclang.parser import parse
from speclang.validator import validate
from tests.fuzz import bench_regress, bench_runner


def test_build_source_has_expected_step_count():
    src = bench_runner.build_source(50)
    module = parse(src)
    validate(module)
    proc = module.procedure_map()["chain"]
    # 50 let-bindings plus one return statement.
    assert len(proc.body) == 51


def test_run_bench_small_produces_sane_metrics():
    res = bench_runner.run_bench(n_steps=50, runs=2)
    assert res["n_steps"] == 50
    assert res["node_count"] > 0
    assert res["steps_per_sec"] > 0
    assert res["procedures_per_sec"] > 0
    assert res["validate_ns_per_node"] > 0


def test_regress_passes_when_within_threshold(monkeypatch, tmp_path):
    baseline = {
        "steps_per_sec": 1000.0,
        "procedures_per_sec": 1.0,
        "validate_ns_per_node": 1000.0,
    }
    bpath = tmp_path / "baseline.json"
    bpath.write_text(json.dumps(baseline), encoding="utf-8")
    monkeypatch.setattr(bench_regress, "BASELINE", bpath)
    # 20% slower throughput, 20% higher latency: all within the 30% gate.
    monkeypatch.setattr(
        bench_regress,
        "run_bench",
        lambda: {
            "steps_per_sec": 800.0,
            "procedures_per_sec": 0.8,
            "validate_ns_per_node": 1200.0,
        },
    )
    assert bench_regress.main() == 0


def test_regress_fails_on_throughput_drop(monkeypatch, tmp_path):
    baseline = {"steps_per_sec": 1000.0, "procedures_per_sec": 1.0, "validate_ns_per_node": 1000.0}
    bpath = tmp_path / "baseline.json"
    bpath.write_text(json.dumps(baseline), encoding="utf-8")
    monkeypatch.setattr(bench_regress, "BASELINE", bpath)
    monkeypatch.setattr(
        bench_regress,
        "run_bench",
        lambda: {
            "steps_per_sec": 500.0,  # 50% drop, beyond 30% gate
            "procedures_per_sec": 0.5,
            "validate_ns_per_node": 1000.0,
        },
    )
    assert bench_regress.main() == 1


def test_regress_fails_on_latency_growth(monkeypatch, tmp_path):
    baseline = {"steps_per_sec": 1000.0, "procedures_per_sec": 1.0, "validate_ns_per_node": 1000.0}
    bpath = tmp_path / "baseline.json"
    bpath.write_text(json.dumps(baseline), encoding="utf-8")
    monkeypatch.setattr(bench_regress, "BASELINE", bpath)
    monkeypatch.setattr(
        bench_regress,
        "run_bench",
        lambda: {
            "steps_per_sec": 1000.0,
            "procedures_per_sec": 1.0,
            "validate_ns_per_node": 1500.0,  # 50% slower validation
        },
    )
    assert bench_regress.main() == 1


def test_regress_missing_baseline(monkeypatch, tmp_path):
    monkeypatch.setattr(bench_regress, "BASELINE", tmp_path / "absent.json")
    assert bench_regress.main() == 1
