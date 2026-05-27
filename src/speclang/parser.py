"""Lark-driven parser producing the typed AST."""

from __future__ import annotations

from importlib import resources
from typing import Any

from lark import Lark, Transformer, v_args
from lark.exceptions import LarkError

from . import ast as A


class ParseError(Exception):
    pass


def _load_grammar() -> str:
    return resources.files("speclang").joinpath("grammar.lark").read_text(encoding="utf-8")


_PARSER = Lark(_load_grammar(), parser="lalr", propagate_positions=True, maybe_placeholders=False)


def _strip_quotes(s: str) -> str:
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1].encode("utf-8").decode("unicode_escape")
    return s


@v_args(inline=True)
class _AstBuilder(Transformer[Any, A.Module]):
    def ty_string(self) -> A.TypeRef:
        return A.TypeRef.STRING

    def ty_number(self) -> A.TypeRef:
        return A.TypeRef.NUMBER

    def ty_bool(self) -> A.TypeRef:
        return A.TypeRef.BOOL

    def ty_list(self) -> A.TypeRef:
        return A.TypeRef.LIST

    def ty_dict(self) -> A.TypeRef:
        return A.TypeRef.DICT

    def type_field(self, name: Any, ty: A.TypeRef) -> A.TypeField:
        return A.TypeField(name=str(name), type=ty, line=name.line, column=name.column)

    @v_args(inline=False)
    def type_block(self, fields: list[A.TypeField]) -> list[A.TypeField]:
        return list(fields)

    def module_decl(self, name: Any) -> str:
        return str(name)

    def import_clause(self, name: Any) -> A.ImportClause:
        return A.ImportClause(name=str(name), line=name.line, column=name.column)

    def body_text(self, s: Any) -> A.StepBody:
        return A.StepBodyText(body=_strip_quotes(str(s)))

    def body_py(self, s: Any) -> A.StepBody:
        return A.StepBodyPy(body=_strip_quotes(str(s)))

    def step_meta(self, b: Any) -> bool:
        return str(b) == "true"

    def step_decl(self, *args: Any) -> A.StepDecl:
        name = args[0]
        inputs = args[1]
        outputs = args[2]
        body = args[3]
        sequential = bool(args[4]) if len(args) > 4 and args[4] is not None else False
        return A.StepDecl(
            name=str(name),
            inputs=list(inputs),
            outputs=list(outputs),
            body=body,
            sequential=sequential,
            line=name.line,
            column=name.column,
        )

    def param(self, name: Any, ty: A.TypeRef) -> A.Param:
        return A.Param(name=str(name), type=ty, line=name.line, column=name.column)

    @v_args(inline=False)
    def param_list(self, params: list[A.Param]) -> list[A.Param]:
        return list(params)

    def procedure_decl(self, *args: Any) -> A.ProcedureDecl:
        name = args[0]
        rest = list(args[1:])
        params: list[A.Param] = []
        if rest and isinstance(rest[0], list):
            params = rest.pop(0)
        return_type = rest.pop(0)
        body = list(rest)
        return A.ProcedureDecl(
            name=str(name),
            params=params,
            return_type=return_type,
            body=body,
            line=name.line,
            column=name.column,
        )

    def v_name(self, t: Any) -> A.Value:
        return A.NameValue(name=str(t), line=t.line, column=t.column)

    def v_number(self, t: Any) -> A.Value:
        return A.NumberValue(value=float(t), line=t.line, column=t.column)

    def v_string(self, t: Any) -> A.Value:
        return A.StringValue(value=_strip_quotes(str(t)), line=t.line, column=t.column)

    def v_bool(self, t: Any) -> A.Value:
        return A.BoolValue(value=(str(t) == "true"), line=t.line, column=t.column)

    def kwarg(self, name: Any, val: A.Value) -> A.Kwarg:
        return A.Kwarg(name=str(name), value=val, line=name.line, column=name.column)

    @v_args(inline=False)
    def kwarg_list(self, kws: list[A.Kwarg]) -> list[A.Kwarg]:
        return list(kws)

    def call_expr(self, *args: Any) -> A.CallExpr:
        name = args[0]
        kws = list(args[1]) if len(args) > 1 and args[1] is not None else []
        return A.CallExpr(target=str(name), kwargs=kws, line=name.line, column=name.column)

    def let_stmt(self, name: Any, call: A.CallExpr) -> A.LetStmt:
        return A.LetStmt(name=str(name), call=call, line=name.line, column=name.column)

    def return_stmt(self, value: A.Value) -> A.ReturnStmt:
        return A.ReturnStmt(value=value, line=value.line, column=value.column)

    @v_args(inline=False)
    def parallel_block(self, lets: list[A.LetStmt]) -> A.ParallelBlock:
        return A.ParallelBlock(lets=list(lets))

    def statement(self, s: Any) -> Any:
        return s

    def top_decl(self, d: Any) -> Any:
        return d

    @v_args(inline=False)
    def start(self, items: list[Any]) -> A.Module:
        if not items:
            raise ParseError("empty program")
        module_name = items[0]
        imports: list[A.ImportClause] = []
        steps: list[A.StepDecl] = []
        procedures: list[A.ProcedureDecl] = []
        for item in items[1:]:
            if isinstance(item, A.ImportClause):
                imports.append(item)
            elif isinstance(item, A.StepDecl):
                steps.append(item)
            elif isinstance(item, A.ProcedureDecl):
                procedures.append(item)
        return A.Module(name=str(module_name), imports=imports, steps=steps, procedures=procedures)


def parse(source: str) -> A.Module:
    try:
        tree = _PARSER.parse(source)
    except LarkError as exc:
        raise ParseError(str(exc)) from exc
    return _AstBuilder().transform(tree)
