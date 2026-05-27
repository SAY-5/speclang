"""Render an AST back to SpecLang source text.

Used by property tests to exercise a parse -> unparse -> parse round-trip. The
output is canonical (not byte-identical to arbitrary input) but must parse back
to an equivalent AST.
"""

from __future__ import annotations

from . import ast as A


def _fields(fields: list[A.TypeField]) -> str:
    inner = ", ".join(f"{f.name}: {f.type.value}" for f in fields)
    return "{ " + inner + " }" if inner else "{}"


def _value(value: A.Value) -> str:
    if isinstance(value, A.NameValue):
        return value.name
    if isinstance(value, A.StringValue):
        return '"' + value.value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, A.NumberValue):
        num = value.value
        return str(int(num)) if num.is_integer() else repr(num)
    if isinstance(value, A.BoolValue):
        return "true" if value.value else "false"
    raise TypeError(f"unknown value: {type(value).__name__}")


def _body(body: A.StepBody) -> str:
    escaped = body.body.replace("\\", "\\\\").replace('"', '\\"')
    if isinstance(body, A.StepBodyPy):
        return f'py "{escaped}"'
    return f'"{escaped}"'


def _call(call: A.CallExpr) -> str:
    args = ", ".join(f"{kw.name}={_value(kw.value)}" for kw in call.kwargs)
    return f"{call.target}({args})"


def _statement(stmt: A.Statement) -> str:
    if isinstance(stmt, A.LetStmt):
        return f"let {stmt.name} = {_call(stmt.call)};"
    if isinstance(stmt, A.ReturnStmt):
        return f"return {_value(stmt.value)};"
    if isinstance(stmt, A.ParallelBlock):
        lets = " ".join(f"let {let.name} = {_call(let.call)};" for let in stmt.lets)
        return "parallel { " + lets + " }"
    raise TypeError(f"unknown statement: {type(stmt).__name__}")


def unparse(module: A.Module) -> str:
    lines: list[str] = [f"module {module.name}"]
    for imp in module.imports:
        lines.append(f"import {imp.name}")
    for step in module.steps:
        meta = " sequential: true" if step.sequential else ""
        lines.append(
            f"step {step.name} {{ inputs: {_fields(step.inputs)} "
            f"outputs: {_fields(step.outputs)} body: {_body(step.body)}{meta} }}"
        )
    for proc in module.procedures:
        params = ", ".join(f"{p.name}: {p.type.value}" for p in proc.params)
        body = " ".join(_statement(s) for s in proc.body)
        lines.append(f"procedure {proc.name}({params}) -> {proc.return_type.value} {{ {body} }}")
    return "\n".join(lines) + "\n"
