"""Dependency DAG construction and layering for procedure bodies.

Each ``let`` binding becomes a node. An edge ``a -> b`` means binding ``a``
references binding ``b``, so ``b`` must run first. The DAG is partitioned into
layers (a topological generation order): every binding in layer *k* depends only
on bindings in earlier layers, so the bindings within a layer are mutually
independent and may run concurrently.

Steps declared ``sequential: true`` (side-effecting) are pinned to their own
single-node layer so they never run alongside another binding.
"""

from __future__ import annotations

from ..ast import LetStmt, NameValue, ParallelBlock, ProcedureDecl, ReturnStmt, StepDecl


class DagError(Exception):
    pass


def collect_lets(proc: ProcedureDecl) -> list[LetStmt]:
    lets: list[LetStmt] = []
    for stmt in proc.body:
        if isinstance(stmt, LetStmt):
            lets.append(stmt)
        elif isinstance(stmt, ParallelBlock):
            lets.extend(stmt.lets)
    return lets


def return_name(proc: ProcedureDecl) -> str | None:
    for stmt in proc.body:
        if isinstance(stmt, ReturnStmt) and isinstance(stmt.value, NameValue):
            return stmt.value.name
    return None


def build_dependencies(lets: list[LetStmt]) -> dict[str, set[str]]:
    """Return name -> set of binding-names it depends on (restricted to lets)."""
    names = {let.name for let in lets}
    deps: dict[str, set[str]] = {}
    for let in lets:
        refs = {
            kw.value.name
            for kw in let.call.kwargs
            if isinstance(kw.value, NameValue) and kw.value.name in names
        }
        deps[let.name] = refs
    return deps


def layer(
    lets: list[LetStmt],
    steps: dict[str, StepDecl],
) -> list[list[LetStmt]]:
    """Partition bindings into dependency layers (topological generations).

    Bindings whose call target is a ``sequential: true`` step are isolated into a
    layer of their own, preserving program order among such side-effecting steps.
    """
    by_name = {let.name: let for let in lets}
    deps = build_dependencies(lets)
    done: set[str] = set()
    layers: list[list[LetStmt]] = []

    remaining = [let.name for let in lets]
    while remaining:
        ready = [n for n in remaining if deps[n] <= done]
        if not ready:
            raise DagError("dependency cycle in procedure body")

        # Separate side-effecting (sequential) bindings: each gets its own layer,
        # taken in program order, so they never overlap with other work.
        parallelizable = [n for n in ready if not _is_sequential(by_name[n], steps)]
        sequential = [n for n in ready if _is_sequential(by_name[n], steps)]

        if parallelizable:
            layers.append([by_name[n] for n in parallelizable])
            for n in parallelizable:
                done.add(n)
            remaining = [n for n in remaining if n not in done]
            continue

        # Only sequential bindings are ready: emit the earliest one alone.
        first = sequential[0]
        layers.append([by_name[first]])
        done.add(first)
        remaining = [n for n in remaining if n != first]

    return layers


def _is_sequential(let: LetStmt, steps: dict[str, StepDecl]) -> bool:
    step = steps.get(let.call.target)
    return bool(step and step.sequential)
