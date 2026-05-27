from pathlib import Path

from click.testing import CliRunner

from speclang.cli import main

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _run(*args):
    return CliRunner().invoke(main, list(args))


def test_cli_parse_emits_json():
    res = _run("parse", str(EXAMPLES / "etl.spec"))
    assert res.exit_code == 0
    assert '"name": "etl"' in res.output


def test_cli_validate_ok():
    res = _run("validate", str(EXAMPLES / "stats.spec"))
    assert res.exit_code == 0
    assert res.output.strip() == "ok: stats"


def test_cli_run_etl():
    res = _run("run", str(EXAMPLES / "etl.spec"), "daily_etl", "count=2")
    assert res.exit_code == 0
    assert "User_0" in res.output


def test_cli_run_arithmetic_pipeline():
    res = _run("run", str(EXAMPLES / "pipeline.spec"), "combine", "n=3")
    assert res.exit_code == 0
    assert res.output.strip() == "15"


def test_cli_lint_clean():
    res = _run("lint", str(EXAMPLES / "etl.spec"))
    assert res.exit_code == 0
    assert res.output.startswith("clean:")


def test_cli_run_parallel_flag():
    res = _run("run", str(EXAMPLES / "pipeline.spec"), "combine", "n=3", "--parallel")
    assert res.exit_code == 0
    assert res.output.strip() == "15"


def test_cli_parse_error_reported(tmp_path):
    bad = tmp_path / "bad.spec"
    bad.write_text("not a program", encoding="utf-8")
    res = _run("parse", str(bad))
    assert res.exit_code != 0
    assert "parse error" in res.output


def test_cli_validate_error_reported(tmp_path):
    bad = tmp_path / "bad.spec"
    bad.write_text('module m\nstep s { inputs: {} outputs: {} body: "x" }', encoding="utf-8")
    res = _run("validate", str(bad))
    assert res.exit_code != 0
    assert "validation error" in res.output


def test_cli_lint_flags_non_snake_case(tmp_path):
    f = tmp_path / "Mixed.spec"
    f.write_text(
        'module m\nstep BadName { inputs: {} outputs: { r: string } body: "x" }\n'
        "procedure run() -> string { let r = BadName(); return r; }",
        encoding="utf-8",
    )
    res = _run("lint", str(f))
    assert res.exit_code == 1
    assert "snake_case" in res.output


def test_cli_run_missing_file():
    res = _run("run", "/no/such/file.spec", "p")
    assert res.exit_code != 0
    assert "cannot read" in res.output


def test_cli_run_bad_kv_argument():
    res = _run("run", str(EXAMPLES / "pipeline.spec"), "combine", "noequals")
    assert res.exit_code != 0
    assert "key=value" in res.output
