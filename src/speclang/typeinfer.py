"""Best-effort static type inference for `py "..."` step bodies.

The inferrer walks the Python expression AST and assigns a :class:`TypeRef` when
the top-level shape is unambiguous: literals, comprehensions, common builtin
calls, and allowlisted helpers with known return shapes. When the result cannot
be determined it returns ``TypeRef.UNKNOWN`` and the validator treats it as
compatible with any declaration (no false rejection).

Inference limits (documented and intentional):
  - Names bound to step inputs are not propagated (input element types are not
    tracked), so ``rows`` alone infers UNKNOWN.
  - Conditional expressions infer a type only when both branches agree.
  - Attribute/method calls infer a type only for a small known set
    (``str.title``/``upper``/``lower`` -> string, ``str.split`` -> list).
  - Arithmetic infers NUMBER only when both operands infer NUMBER.
"""

from __future__ import annotations

import ast as _ast

from .ast import StepBodyPy, StepDecl, TypeRef

_STR_METHODS = frozenset({"title", "upper", "lower", "strip", "capitalize", "replace", "format"})
_LIST_METHODS = frozenset({"split", "splitlines"})
_LIST_BUILTINS = frozenset({"list", "sorted", "range"})
_DICT_BUILTINS = frozenset({"dict"})
_NUMBER_BUILTINS = frozenset({"len", "sum", "abs", "min", "max", "round", "int", "float"})
_STR_BUILTINS = frozenset({"str"})
_BOOL_BUILTINS = frozenset({"bool", "all", "any"})


def infer_py_type(expr: str) -> TypeRef:
    """Infer the TypeRef of a py-body expression, or UNKNOWN when unclear."""
    try:
        tree = _ast.parse(expr, mode="eval")
    except SyntaxError:
        return TypeRef.UNKNOWN
    return _infer(tree.body)


def _infer(node: _ast.expr) -> TypeRef:  # noqa: C901 - small dispatch table
    if isinstance(node, _ast.Constant):
        return _infer_constant(node.value)
    if isinstance(node, (_ast.List, _ast.ListComp, _ast.Tuple)):
        return TypeRef.LIST
    if isinstance(node, (_ast.Dict, _ast.DictComp)):
        return TypeRef.DICT
    if isinstance(node, (_ast.Set, _ast.SetComp)):
        return TypeRef.LIST
    if isinstance(node, _ast.Compare):
        return TypeRef.BOOL
    if isinstance(node, _ast.BoolOp):
        return TypeRef.BOOL
    if isinstance(node, _ast.UnaryOp):
        if isinstance(node.op, _ast.Not):
            return TypeRef.BOOL
        return _infer(node.operand)
    if isinstance(node, _ast.BinOp):
        return _infer_binop(node)
    if isinstance(node, _ast.IfExp):
        a, b = _infer(node.body), _infer(node.orelse)
        return a if a == b else TypeRef.UNKNOWN
    if isinstance(node, _ast.Call):
        return _infer_call(node)
    return TypeRef.UNKNOWN


def _infer_constant(value: object) -> TypeRef:
    if isinstance(value, bool):
        return TypeRef.BOOL
    if isinstance(value, (int, float)):
        return TypeRef.NUMBER
    if isinstance(value, str):
        return TypeRef.STRING
    return TypeRef.UNKNOWN


def _infer_binop(node: _ast.BinOp) -> TypeRef:
    left, right = _infer(node.left), _infer(node.right)
    if isinstance(node.op, _ast.Add):
        if left == TypeRef.STRING and right == TypeRef.STRING:
            return TypeRef.STRING
        if left == TypeRef.LIST and right == TypeRef.LIST:
            return TypeRef.LIST
    if left == TypeRef.NUMBER and right == TypeRef.NUMBER:
        return TypeRef.NUMBER
    return TypeRef.UNKNOWN


def _infer_call(node: _ast.Call) -> TypeRef:
    func = node.func
    if isinstance(func, _ast.Name):
        name = func.id
        if name in _LIST_BUILTINS:
            return TypeRef.LIST
        if name in _DICT_BUILTINS:
            return TypeRef.DICT
        if name in _NUMBER_BUILTINS:
            return TypeRef.NUMBER
        if name in _STR_BUILTINS:
            return TypeRef.STRING
        if name in _BOOL_BUILTINS:
            return TypeRef.BOOL
    if isinstance(func, _ast.Attribute):
        if func.attr in _STR_METHODS:
            return TypeRef.STRING
        if func.attr in _LIST_METHODS:
            return TypeRef.LIST
    return TypeRef.UNKNOWN


def infer_step_output_type(step: StepDecl) -> TypeRef:
    """Infer the type produced by a step's py-body for a single-output step.

    Multi-output steps return a dict by contract, so they infer DICT directly.
    Non-py bodies and steps with no inferable shape return UNKNOWN.
    """
    if len(step.outputs) != 1:
        return TypeRef.DICT
    if isinstance(step.body, StepBodyPy):
        return infer_py_type(step.body.body)
    return TypeRef.UNKNOWN
