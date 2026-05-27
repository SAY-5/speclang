"""Guarded eval for `py "..."` step bodies.

The expression is parsed with `ast` and rejected if it contains any forbidden
node kind. The remaining expression is compiled and executed against the
allowlisted globals + caller-provided locals. Execution is time-boxed via a
SIGALRM-based watchdog on POSIX platforms; on platforms without SIGALRM the
watchdog is a no-op (the static AST filter is the primary defense).
"""

from __future__ import annotations

import ast as _ast
import contextlib
import re as _re
import signal
import threading
from typing import Any

from .allowlist import build_safe_globals


class SandboxError(Exception):
    pass


_FORBIDDEN_NODES: tuple[type, ...] = (
    _ast.Import,
    _ast.ImportFrom,
    _ast.Global,
    _ast.Nonlocal,
    _ast.Lambda,
    _ast.AsyncFunctionDef,
    _ast.FunctionDef,
    _ast.ClassDef,
    _ast.Yield,
    _ast.YieldFrom,
    _ast.Await,
    _ast.Try,
    _ast.With,
    _ast.AsyncWith,
    _ast.Delete,
    _ast.Assert,
    _ast.Raise,
    _ast.For,
    _ast.AsyncFor,
    _ast.While,
)


_FORBIDDEN_NAMES: frozenset[str] = frozenset(
    {
        "__import__",
        "__builtins__",
        "__class__",
        "__bases__",
        "__subclasses__",
        "__mro__",
        "__dict__",
        "__globals__",
        "__getattribute__",
        "__getattr__",
        "__setattr__",
        "__delattr__",
        "__code__",
        "__closure__",
        "__init_subclass__",
        "__reduce__",
        "__reduce_ex__",
        "compile",
        "eval",
        "exec",
        "open",
        "input",
        "exit",
        "quit",
        "globals",
        "locals",
        "vars",
        "dir",
        "getattr",
        "setattr",
        "delattr",
        "hasattr",
        "breakpoint",
        "memoryview",
        "object",
        "type",
        "super",
        "classmethod",
        "staticmethod",
        "property",
        "help",
    }
)


_FORBIDDEN_MODULES: frozenset[str] = frozenset(
    {"os", "sys", "subprocess", "shutil", "socket", "ctypes", "importlib", "pickle"}
)


# ``str.format`` and friends evaluate field accessors like ``{0.__class__}`` at
# runtime, which reaches through the static node filter (the dunder lives inside
# a string literal). Block the methods outright and reject any string constant
# that contains a format-field referencing an attribute.
_FORBIDDEN_ATTRS: frozenset[str] = frozenset(
    {"format", "format_map", "encode", "decode", "translate", "maketrans"}
)

_FORMAT_FIELD_ATTR = _re.compile(r"\{[^{}]*\.[A-Za-z_]")


def _check_node_kinds(tree: _ast.AST) -> None:
    for node in _ast.walk(tree):
        if isinstance(node, _FORBIDDEN_NODES):
            raise SandboxError(f"forbidden syntax: {type(node).__name__}")
        if isinstance(node, _ast.Name):
            if node.id in _FORBIDDEN_NAMES or node.id in _FORBIDDEN_MODULES:
                raise SandboxError(f"forbidden name: {node.id}")
        if isinstance(node, _ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                raise SandboxError(f"forbidden dunder access: {node.attr}")
            if node.attr in _FORBIDDEN_NAMES or node.attr in _FORBIDDEN_ATTRS:
                raise SandboxError(f"forbidden attribute: {node.attr}")
        if isinstance(node, _ast.Constant) and isinstance(node.value, str):
            if _FORMAT_FIELD_ATTR.search(node.value):
                raise SandboxError("forbidden format-field attribute access in string literal")
        if isinstance(node, _ast.JoinedStr):
            # f-strings can embed arbitrary attribute access; the FormattedValue
            # children are walked normally, but reject the f-string container too
            # so a `{x.__class__}` field cannot slip through string-constant scans.
            for fv in node.values:
                if isinstance(fv, _ast.FormattedValue):
                    inner = fv.value
                    if isinstance(inner, _ast.Attribute) and inner.attr.startswith("__"):
                        raise SandboxError("forbidden dunder access in f-string")


@contextlib.contextmanager
def _time_limit(seconds: float) -> Any:
    if not hasattr(signal, "SIGALRM") or threading.current_thread() is not threading.main_thread():
        yield
        return

    def handler(_signum: int, _frame: Any) -> None:
        raise SandboxError(f"sandbox eval exceeded {seconds}s")

    prev = signal.signal(signal.SIGALRM, handler)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, prev)


def safe_eval(
    expression: str,
    locals_in: dict[str, Any] | None = None,
    timeout_s: float = 5.0,
) -> Any:
    if not expression.strip():
        raise SandboxError("empty expression")
    try:
        tree = _ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise SandboxError(f"syntax error: {exc}") from exc
    _check_node_kinds(tree)
    code = compile(tree, "<sandbox>", "eval")
    globals_ = build_safe_globals()
    locals_ = dict(locals_in or {})
    with _time_limit(timeout_s):
        try:
            return eval(code, globals_, locals_)  # noqa: S307 - guarded
        except SandboxError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise SandboxError(f"runtime error: {type(exc).__name__}: {exc}") from exc
