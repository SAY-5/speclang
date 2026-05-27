"""Property test: validator cycle detection matches an independent DFS reference.

The validator records a dependency edge from a binding to a referenced name only
when that name was already bound earlier in the body (a backward edge in the
ordering). The reference detector below mirrors that exact edge-construction rule
and then runs an independent three-colour DFS, so the two must agree on every
generated procedure.
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from speclang import ast as A
from speclang.validator.dataflow import DataflowError, _detect_cycles


def _reference_verdict(names: list[str], deps: dict[str, list[str]]) -> str:
    """Return 'rebind', 'cycle', or 'ok' using the same rules as the validator."""
    seen: set[str] = set()
    edges: dict[str, set[str]] = {}
    for name in names:
        if name in seen:
            return "rebind"
        seen.add(name)
        edges[name] = {d for d in deps[name] if d in seen}

    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = {}

    def visit(node: str) -> bool:
        color[node] = GRAY
        for nxt in edges.get(node, ()):
            c = color.get(nxt, WHITE)
            if c == GRAY:
                return True
            if c == WHITE and visit(nxt):
                return True
        color[node] = BLACK
        return False

    has_cycle = any(visit(n) for n in edges if color.get(n, WHITE) == WHITE)
    return "cycle" if has_cycle else "ok"


def _build_proc(names: list[str], deps: dict[str, list[str]]) -> A.ProcedureDecl:
    body: list[A.Statement] = []
    for name in names:
        kwargs = [
            A.Kwarg(name=f"d{i}", value=A.NameValue(name=dep)) for i, dep in enumerate(deps[name])
        ]
        body.append(A.LetStmt(name=name, call=A.CallExpr(target="noop", kwargs=kwargs)))
    tail = A.NameValue(name=names[0]) if names else A.NumberValue(value=0)
    body.append(A.ReturnStmt(value=tail))
    return A.ProcedureDecl(name="p", params=[], return_type=A.TypeRef.UNKNOWN, body=body)


@st.composite
def name_sequences(draw: st.DrawFn) -> tuple[list[str], dict[str, list[str]]]:
    pool = [f"v{i}" for i in range(draw(st.integers(min_value=1, max_value=5)))]
    names = draw(st.lists(st.sampled_from(pool), min_size=1, max_size=7))
    deps: dict[str, list[str]] = {}
    for name in names:
        deps[name] = draw(st.lists(st.sampled_from(pool), min_size=0, max_size=3, unique=True))
    return names, deps


@settings(max_examples=400)
@given(name_sequences())
def test_validator_cycle_matches_dfs_reference(
    case: tuple[list[str], dict[str, list[str]]],
) -> None:
    names, deps = case
    expected = _reference_verdict(names, deps)
    proc = _build_proc(names, deps)

    verdict = "ok"
    try:
        _detect_cycles(proc, {})
    except DataflowError as exc:
        msg = str(exc)
        verdict = "rebind" if "rebinding" in msg else "cycle"

    assert verdict == expected
