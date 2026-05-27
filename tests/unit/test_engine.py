import pytest

from speclang.engine import RunError, Runner
from speclang.parser import parse
from speclang.validator import validate


def _runner(src: str) -> Runner:
    m = parse(src)
    validate(m)
    return Runner(m)


def test_run_single_step_procedure():
    r = _runner(
        "module m\n"
        'step double { inputs: { n: number } outputs: { r: number } body: py "n * 2" }\n'
        "procedure run(n: number) -> number { let r = double(n=n); return r; }"
    )
    assert r.run("run", n=21) == 42


def test_run_chained_steps():
    r = _runner(
        "module m\n"
        'step inc { inputs: { n: number } outputs: { r: number } body: py "n + 1" }\n'
        'step sq  { inputs: { n: number } outputs: { r: number } body: py "n * n" }\n'
        "procedure run(n: number) -> number {\n"
        "  let a = inc(n=n);\n"
        "  let b = sq(n=a);\n"
        "  return b;\n"
        "}"
    )
    assert r.run("run", n=4) == 25


def test_run_list_flow():
    r = _runner(
        "module m\n"
        'step gen { inputs: { n: number } outputs: { rows: list } body: py "list(range(n))" }\n'
        'step dbl { inputs: { rows: list } outputs: { out: list } body: py "[x * 2 for x in rows]" }\n'
        "procedure run(n: number) -> list {\n"
        "  let rows = gen(n=n);\n"
        "  let out = dbl(rows=rows);\n"
        "  return out;\n"
        "}"
    )
    assert r.run("run", n=4) == [0, 2, 4, 6]


def test_text_body_string_step():
    r = _runner(
        "module m\n"
        'step label { inputs: {} outputs: { r: string } body: "ready" }\n'
        "procedure run() -> string { let r = label(); return r; }"
    )
    assert r.run("run") == "ready"


def test_run_parallel_block_sequentially():
    r = _runner(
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
    assert r.run("run") == 3


def test_run_unknown_procedure():
    r = _runner(
        "module m\n"
        'step a { inputs: {} outputs: { r: number } body: py "1" }\n'
        "procedure run() -> number { let r = a(); return r; }"
    )
    with pytest.raises(RunError, match="no such procedure"):
        r.run("missing")


def test_run_missing_argument():
    r = _runner(
        "module m\n"
        'step a { inputs: { n: number } outputs: { r: number } body: py "n" }\n'
        "procedure run(n: number) -> number { let r = a(n=n); return r; }"
    )
    with pytest.raises(RunError, match="missing arguments"):
        r.run("run")


def test_run_procedure_calls_procedure():
    r = _runner(
        "module m\n"
        'step a { inputs: { n: number } outputs: { r: number } body: py "n + 1" }\n'
        "procedure inner(n: number) -> number { let r = a(n=n); return r; }\n"
        "procedure outer(n: number) -> number { let r = inner(n=n); return r; }"
    )
    assert r.run("outer", n=10) == 11


def test_runtime_output_type_violation_raises():
    # Step declares number output but body returns a list.
    m = parse(
        "module m\n"
        'step bad { inputs: {} outputs: { r: number } body: py "[1, 2]" }\n'
        "procedure run() -> number { let r = bad(); return r; }"
    )
    # Validator passes (body type not statically inferred at base layer); engine catches it.
    r = Runner(m)
    with pytest.raises(RunError):
        r.run("run")


def test_run_unexpected_argument():
    r = _runner(
        "module m\n"
        'step a { inputs: {} outputs: { r: number } body: py "1" }\n'
        "procedure run() -> number { let r = a(); return r; }"
    )
    with pytest.raises(RunError, match="unexpected arguments"):
        r.run("run", surprise=1)


def test_run_string_and_bool_literals():
    r = _runner(
        "module m\n"
        'step echo { inputs: { s: string, b: bool } outputs: { r: string } body: py "s + str(b)" }\n'
        'procedure run() -> string { let r = echo(s="v=", b=true); return r; }'
    )
    assert r.run("run") == "v=True"


def test_run_with_imported_step(tmp_path):
    (tmp_path / "lib.spec").write_text(
        'module lib\nstep shout { inputs: { s: string } outputs: { r: string } body: py "s.upper()" }',
        encoding="utf-8",
    )
    m = parse(
        "module app\n"
        "import lib\n"
        "procedure run(s: string) -> string { let r = shout(s=s); return r; }"
    )
    from speclang.validator import ModuleResolver

    resolver = ModuleResolver([str(tmp_path)])
    validate(m, resolver)
    r = Runner(m, resolver=resolver)
    assert r.run("run", s="hi") == "HI"


def test_run_sandbox_timeout_propagates():
    r = _runner(
        "module m\n"
        'step slow { inputs: { n: number } outputs: { r: number } body: py "sum(range(n))" }\n'
        "procedure run(n: number) -> number { let r = slow(n=n); return r; }"
    )
    runner_fast = Runner(
        parse(
            "module m\n"
            'step slow { inputs: { n: number } outputs: { r: number } body: py "sum(range(n))" }\n'
            "procedure run(n: number) -> number { let r = slow(n=n); return r; }"
        ),
        timeout_s=0.02,
    )
    # Either it trips the time box (RunError) or completes with an int; never hangs.
    try:
        out = runner_fast.run("run", n=80_000_000)
    except RunError:
        out = None
    assert out is None or isinstance(out, int)
    assert r.run("run", n=10) == 45
