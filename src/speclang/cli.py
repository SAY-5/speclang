"""Command-line interface: parse / validate / run / lint."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import click

from .engine import RunError, Runner
from .obs.logger import configure
from .parser import ParseError, parse
from .validator import ModuleResolver, ValidationError, validate


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise click.ClickException(f"cannot read {path}: {exc}") from exc


def _parse_or_die(path: str) -> Any:
    try:
        return parse(_read(path))
    except ParseError as exc:
        raise click.ClickException(f"parse error: {exc}") from exc


def _parse_kv(pairs: tuple[str, ...]) -> dict[str, Any]:
    """Parse ``key=value`` CLI arguments. Values are JSON-decoded when possible,
    otherwise treated as plain strings."""
    out: dict[str, Any] = {}
    for pair in pairs:
        if "=" not in pair:
            raise click.ClickException(f"argument must be key=value: {pair!r}")
        key, raw = pair.split("=", 1)
        try:
            out[key] = json.loads(raw)
        except json.JSONDecodeError:
            out[key] = raw
    return out


@click.group()
@click.option("--log-level", default="WARNING", help="Structured log level.")
def main(log_level: str) -> None:
    """SpecLang: a modular DSL for step-based processes."""
    configure(log_level)


@main.command(name="parse")
@click.argument("file")
def parse_cmd(file: str) -> None:
    """Parse FILE and print its AST as JSON."""
    module = _parse_or_die(file)
    click.echo(module.model_dump_json(indent=2))


@main.command(name="validate")
@click.argument("file")
def validate_cmd(file: str) -> None:
    """Parse and validate FILE (shape + data-flow + module resolution)."""
    module = _parse_or_die(file)
    resolver = ModuleResolver([str(Path(file).resolve().parent)] + _path_dirs())
    try:
        validate(module, resolver)
    except ValidationError as exc:
        raise click.ClickException(f"validation error: {exc}") from exc
    click.echo(f"ok: {module.name}")


@main.command()
@click.argument("file")
@click.argument("procedure")
@click.argument("args", nargs=-1)
@click.option("--timeout", default=5.0, help="Per-step sandbox timeout (seconds).")
@click.option("--parallel", is_flag=True, help="Run independent steps concurrently via the DAG.")
def run(file: str, procedure: str, args: tuple[str, ...], timeout: float, parallel: bool) -> None:
    """Run PROCEDURE from FILE with ARGS given as key=value pairs."""
    module = _parse_or_die(file)
    resolver = ModuleResolver([str(Path(file).resolve().parent)] + _path_dirs())
    try:
        validate(module, resolver)
    except ValidationError as exc:
        raise click.ClickException(f"validation error: {exc}") from exc
    runner = Runner(module, resolver=resolver, timeout_s=timeout)
    try:
        if parallel:
            result = runner.run_parallel(procedure, **_parse_kv(args))
        else:
            result = runner.run(procedure, **_parse_kv(args))
    except RunError as exc:
        raise click.ClickException(f"run error: {exc}") from exc
    click.echo(json.dumps(result, default=str))


@main.command()
@click.argument("file")
def lint(file: str) -> None:
    """Parse, validate, and report style observations for FILE."""
    module = _parse_or_die(file)
    resolver = ModuleResolver([str(Path(file).resolve().parent)] + _path_dirs())
    try:
        validate(module, resolver)
    except ValidationError as exc:
        raise click.ClickException(f"validation error: {exc}") from exc

    findings: list[str] = []
    for step in module.steps:
        if not step.outputs:
            findings.append(f"step {step.name}: declares no outputs")
        if step.name != step.name.lower():
            findings.append(f"step {step.name}: name should be snake_case")
    for proc in module.procedures:
        if proc.name != proc.name.lower():
            findings.append(f"procedure {proc.name}: name should be snake_case")
    if findings:
        for f in findings:
            click.echo(f"warning: {f}")
        sys.exit(1)
    click.echo(f"clean: {module.name}")


def _path_dirs() -> list[str]:
    import os

    raw = os.environ.get("SPECLANG_PATH", "./modules:.")
    return [p for p in raw.split(":") if p]


if __name__ == "__main__":
    main()
