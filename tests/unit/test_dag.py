import pytest

from speclang import ast as A
from speclang.engine.dag import DagError, build_dependencies, collect_lets, layer, return_name


def _let(name, target, deps):
    kwargs = [A.Kwarg(name=f"d{i}", value=A.NameValue(name=d)) for i, d in enumerate(deps)]
    return A.LetStmt(name=name, call=A.CallExpr(target=target, kwargs=kwargs))


def test_build_dependencies_restricted_to_lets():
    lets = [_let("a", "s", []), _let("b", "s", ["a", "external"])]
    deps = build_dependencies(lets)
    assert deps == {"a": set(), "b": {"a"}}


def test_layer_detects_cycle():
    # a depends on b and b depends on a (constructed directly; the parser cannot
    # produce this, but the layering algorithm must still refuse it).
    lets = [_let("a", "s", ["b"]), _let("b", "s", ["a"])]
    with pytest.raises(DagError, match="cycle"):
        layer(lets, {})


def test_collect_lets_includes_parallel_block():
    proc = A.ProcedureDecl(
        name="p",
        params=[],
        return_type=A.TypeRef.NUMBER,
        body=[
            A.ParallelBlock(lets=[_let("x", "s", []), _let("y", "s", [])]),
            _let("z", "add", ["x", "y"]),
            A.ReturnStmt(value=A.NameValue(name="z")),
        ],
    )
    assert [let.name for let in collect_lets(proc)] == ["x", "y", "z"]
    assert return_name(proc) == "z"


def test_return_name_none_for_literal():
    proc = A.ProcedureDecl(
        name="p",
        params=[],
        return_type=A.TypeRef.NUMBER,
        body=[A.ReturnStmt(value=A.NumberValue(value=1))],
    )
    assert return_name(proc) is None
