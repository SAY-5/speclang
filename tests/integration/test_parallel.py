"""Dependency-DAG parallel execution: correctness, layering, and speedup."""

from __future__ import annotations

import time

from speclang.engine import Runner, build_dependencies, collect_lets, layer
from speclang.parser import parse
from speclang.validator import validate

# A procedure with three independent loads feeding two dependent reducers.
DAG_SRC = (
    "module dag\n"
    'step la { inputs: { n: number } outputs: { r: list } body: py "list(range(n))" }\n'
    'step lb { inputs: { n: number } outputs: { r: list } body: py "list(range(n))" }\n'
    'step lc { inputs: { n: number } outputs: { r: list } body: py "list(range(n))" }\n'
    'step merge { inputs: { x: list, y: list } outputs: { r: list } body: py "x + y" }\n'
    'step total { inputs: { xs: list } outputs: { r: number } body: py "sum(xs)" }\n'
    "procedure run(n: number) -> number {\n"
    "  let a = la(n=n);\n"
    "  let b = lb(n=n);\n"
    "  let c = lc(n=n);\n"
    "  let m = merge(x=a, y=b);\n"
    "  let s = total(xs=m);\n"
    "  return s;\n"
    "}"
)


def _module(src: str):
    m = parse(src)
    validate(m)
    return m


def test_dag_layers_group_independent_steps():
    module = _module(DAG_SRC)
    proc = module.procedure_map()["run"]
    lets = collect_lets(proc)
    deps = build_dependencies(lets)
    assert deps["a"] == set()
    assert deps["m"] == {"a", "b"}
    layers = layer(lets, module.step_map())
    # First layer: the three independent loads. Then merge. Then total.
    assert {let.name for let in layers[0]} == {"a", "b", "c"}
    assert [let.name for let in layers[1]] == ["m"]
    assert [let.name for let in layers[2]] == ["s"]


def test_parallel_result_matches_serial():
    module = _module(DAG_SRC)
    serial = Runner(module).run("run", n=5)
    parallel = Runner(module).run_parallel("run", n=5)
    assert serial == parallel == sum(list(range(5)) + list(range(5)))


def test_parallel_faster_than_serial():
    module = _module(DAG_SRC)
    delay = 0.08

    def hook(_name: str) -> None:
        time.sleep(delay)  # releases the GIL, modelling external latency

    runner = Runner(module, step_hook=hook)

    t0 = time.perf_counter()
    runner.run("run", n=3)
    serial_s = time.perf_counter() - t0

    t0 = time.perf_counter()
    runner.run_parallel("run", n=3)
    parallel_s = time.perf_counter() - t0

    # Serial runs 5 steps sequentially (~5*delay). Parallel collapses the three
    # independent loads into one layer (~delay) plus merge + total (~2*delay), so
    # roughly 3*delay. Require at least a 1.5x speedup.
    assert serial_s / parallel_s >= 1.5


def test_sequential_step_runs_alone():
    src = (
        "module m\n"
        'step a { inputs: {} outputs: { r: number } body: py "1" }\n'
        'step b { inputs: {} outputs: { r: number } body: py "2" }\n'
        'step side { inputs: {} outputs: { r: number } body: py "3" sequential: true }\n'
        'step c { inputs: {} outputs: { r: number } body: py "4" sequential: true }\n'
        "step sink { inputs: { w: number, x: number, y: number, z: number } "
        'outputs: { r: number } body: py "w + x + y + z" }\n'
        "procedure run() -> number {\n"
        "  let a1 = a();\n"
        "  let b1 = b();\n"
        "  let s1 = side();\n"
        "  let c1 = c();\n"
        "  let out = sink(w=a1, x=b1, y=s1, z=c1);\n"
        "  return out;\n"
        "}"
    )
    module = _module(src)
    layers = layer(collect_lets(module.procedure_map()["run"]), module.step_map())
    # a1 and b1 are independent and parallelizable; side and c are sequential and
    # must each occupy their own layer.
    assert {let.name for let in layers[0]} == {"a1", "b1"}
    sequential_layers = [lyr for lyr in layers if len(lyr) == 1]
    seq_names = {lyr[0].name for lyr in sequential_layers}
    assert {"s1", "c1"}.issubset(seq_names)
    assert Runner(module).run_parallel("run") == 10


def test_parallel_block_executes_concurrently():
    src = (
        "module m\n"
        'step a { inputs: {} outputs: { r: number } body: py "1" }\n'
        'step b { inputs: {} outputs: { r: number } body: py "2" }\n'
        'step add { inputs: { x: number, y: number } outputs: { r: number } body: py "x + y" }\n'
        "procedure run() -> number {\n"
        "  parallel { let x = a(); let y = b(); }\n"
        "  let z = add(x=x, y=y);\n"
        "  return z;\n"
        "}"
    )
    module = _module(src)
    layers = layer(collect_lets(module.procedure_map()["run"]), module.step_map())
    assert {let.name for let in layers[0]} == {"x", "y"}
    assert Runner(module).run_parallel("run") == 3


def test_parallel_literal_return():
    src = (
        "module m\n"
        'step a { inputs: {} outputs: { r: number } body: py "1" }\n'
        "procedure run() -> number { let x = a(); return 7; }"
    )
    module = _module(src)
    assert Runner(module).run_parallel("run") == 7
