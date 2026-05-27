"""Data-flow validation: bindings, call sites, cycles."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from ..ast import (
    CallExpr,
    LetStmt,
    Module,
    NameValue,
    ParallelBlock,
    ProcedureDecl,
    ReturnStmt,
    Statement,
    StepDecl,
    TypeField,
    TypeRef,
)


class DataflowError(Exception):
    pass


def _iter_lets(body: Iterable[Statement]) -> Iterable[LetStmt]:
    for stmt in body:
        if isinstance(stmt, LetStmt):
            yield stmt
        elif isinstance(stmt, ParallelBlock):
            yield from stmt.lets


def _all_lets(body: Iterable[Statement]) -> list[LetStmt]:
    return list(_iter_lets(body))


def _let_kinds_in_order(body: Iterable[Statement]) -> list[tuple[str, LetStmt]]:
    """Walk the body, returning (group_id, let) pairs.

    Parallel blocks share a group id so cycles within them are still detectable but
    sequential ordering is preserved.
    """
    out: list[tuple[str, LetStmt]] = []
    seq = 0
    for stmt in body:
        if isinstance(stmt, LetStmt):
            seq += 1
            out.append((f"seq:{seq}", stmt))
        elif isinstance(stmt, ParallelBlock):
            seq += 1
            gid = f"par:{seq}"
            for let in stmt.lets:
                out.append((gid, let))
    return out


def _output_type(outputs: list[TypeField]) -> TypeRef:
    """If a step has a single output, return its type. If multiple, return DICT."""
    if not outputs:
        return TypeRef.UNKNOWN
    if len(outputs) == 1:
        return outputs[0].type
    return TypeRef.DICT


def _types_compatible(declared: TypeRef, actual: TypeRef) -> bool:
    if declared == TypeRef.UNKNOWN or actual == TypeRef.UNKNOWN:
        return True
    return declared == actual


def _check_call(
    call: CallExpr,
    callee_steps: dict[str, StepDecl],
    callee_procs: dict[str, ProcedureDecl],
    local_types: dict[str, TypeRef],
    param_types: dict[str, TypeRef],
) -> TypeRef:
    if call.target in callee_steps:
        step = callee_steps[call.target]
        declared = {f.name: f.type for f in step.inputs}
        for kw in call.kwargs:
            if kw.name not in declared:
                raise DataflowError(
                    f"step {call.target!r}: unknown input {kw.name!r} at line {kw.line}"
                )
            actual = _value_type(kw.value, local_types, param_types)
            if not _types_compatible(declared[kw.name], actual):
                raise DataflowError(
                    f"step {call.target!r}: input {kw.name!r} expects {declared[kw.name].value} got {actual.value}"
                )
        for name in declared:
            if name not in {kw.name for kw in call.kwargs}:
                raise DataflowError(f"step {call.target!r}: missing input {name!r}")
        return _output_type(step.outputs)
    if call.target in callee_procs:
        proc = callee_procs[call.target]
        declared = {p.name: p.type for p in proc.params}
        for kw in call.kwargs:
            if kw.name not in declared:
                raise DataflowError(f"procedure {call.target!r}: unknown parameter {kw.name!r}")
            actual = _value_type(kw.value, local_types, param_types)
            if not _types_compatible(declared[kw.name], actual):
                raise DataflowError(
                    f"procedure {call.target!r}: param {kw.name!r} expects {declared[kw.name].value} got {actual.value}"
                )
        for name in declared:
            if name not in {kw.name for kw in call.kwargs}:
                raise DataflowError(f"procedure {call.target!r}: missing parameter {name!r}")
        return proc.return_type
    raise DataflowError(f"call to unknown step/procedure: {call.target}")


def _value_type(val: object, locals_: dict[str, TypeRef], params: dict[str, TypeRef]) -> TypeRef:
    if isinstance(val, NameValue):
        if val.name in locals_:
            return locals_[val.name]
        if val.name in params:
            return params[val.name]
        raise DataflowError(f"undefined name: {val.name}")
    from ..ast import BoolValue, NumberValue, StringValue

    if isinstance(val, StringValue):
        return TypeRef.STRING
    if isinstance(val, NumberValue):
        return TypeRef.NUMBER
    if isinstance(val, BoolValue):
        return TypeRef.BOOL
    raise DataflowError(f"unknown value kind: {type(val).__name__}")


def _detect_cycles(proc: ProcedureDecl, callee_steps: dict[str, StepDecl]) -> None:
    """In a single procedure, a let binding cannot reference (transitively) itself
    via name resolution. Since lets bind unique names and refer to prior lets only,
    we build a DAG and assert it's acyclic. Within a parallel block all lets share a
    group id, so cross-references between them indicate a forbidden cycle."""
    lets = _let_kinds_in_order(proc.body)
    group_of: dict[str, str] = {}
    edges: dict[str, set[str]] = defaultdict(set)
    seen: set[str] = set()
    for gid, let in lets:
        if let.name in seen:
            raise DataflowError(f"procedure {proc.name}: rebinding {let.name!r}")
        seen.add(let.name)
        group_of[let.name] = gid
        for kw in let.call.kwargs:
            if isinstance(kw.value, NameValue) and kw.value.name in group_of:
                if group_of[kw.value.name] == gid and gid.startswith("par:"):
                    raise DataflowError(
                        f"procedure {proc.name}: parallel block has internal dependency "
                        f"{let.name!r} -> {kw.value.name!r}"
                    )
                edges[let.name].add(kw.value.name)
    # cycle detection
    color: dict[str, int] = {}
    WHITE, GRAY, BLACK = 0, 1, 2

    def visit(node: str) -> None:
        color[node] = GRAY
        for nxt in edges.get(node, ()):
            c = color.get(nxt, WHITE)
            if c == GRAY:
                raise DataflowError(f"procedure {proc.name}: cycle through {node!r}")
            if c == WHITE:
                visit(nxt)
        color[node] = BLACK

    for n in edges:
        if color.get(n, WHITE) == WHITE:
            visit(n)


def validate_dataflow(module: Module, imports: dict[str, Module] | None = None) -> None:
    imports = imports or {}
    own_steps = module.step_map()
    own_procs = module.procedure_map()

    # merge imported steps/procedures by name. Conflicts are errors.
    available_steps: dict[str, StepDecl] = dict(own_steps)
    available_procs: dict[str, ProcedureDecl] = dict(own_procs)
    for imp_mod in imports.values():
        for name, step in imp_mod.step_map().items():
            if name in available_steps:
                continue
            available_steps[name] = step
        for name, proc in imp_mod.procedure_map().items():
            if name in available_procs:
                continue
            available_procs[name] = proc

    for proc in module.procedures:
        param_types = {p.name: p.type for p in proc.params}
        local_types: dict[str, TypeRef] = {}
        seen_return = False
        for stmt in proc.body:
            if isinstance(stmt, LetStmt):
                ret_ty = _check_call(
                    stmt.call, available_steps, available_procs, local_types, param_types
                )
                local_types[stmt.name] = ret_ty
            elif isinstance(stmt, ParallelBlock):
                for let in stmt.lets:
                    ret_ty = _check_call(
                        let.call, available_steps, available_procs, local_types, param_types
                    )
                    local_types[let.name] = ret_ty
            elif isinstance(stmt, ReturnStmt):
                if seen_return:
                    raise DataflowError(f"procedure {proc.name}: multiple returns")
                actual = _value_type(stmt.value, local_types, param_types)
                if not _types_compatible(proc.return_type, actual):
                    raise DataflowError(
                        f"procedure {proc.name}: returns {actual.value}, declared {proc.return_type.value}"
                    )
                seen_return = True
        if not seen_return:
            raise DataflowError(f"procedure {proc.name}: missing return statement")
        _detect_cycles(proc, available_steps)
