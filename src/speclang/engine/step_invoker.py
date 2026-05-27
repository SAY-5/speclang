"""Runtime invocation of a single step."""

from __future__ import annotations

from typing import Any

from ..ast import StepBodyPy, StepBodyText, StepDecl, TypeRef
from ..sandbox.safe_eval import SandboxError, safe_eval


class StepInvokeError(Exception):
    pass


def _runtime_type_ok(expected: TypeRef, value: Any) -> bool:
    if expected == TypeRef.STRING:
        return isinstance(value, str)
    if expected == TypeRef.NUMBER:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == TypeRef.BOOL:
        return isinstance(value, bool)
    if expected == TypeRef.LIST:
        return isinstance(value, list)
    if expected == TypeRef.DICT:
        return isinstance(value, dict)
    if expected == TypeRef.UNKNOWN:
        return True
    return False


def invoke_step(step: StepDecl, kwargs: dict[str, Any], timeout_s: float = 5.0) -> Any:
    # Validate inputs at runtime.
    declared_in = {f.name: f.type for f in step.inputs}
    for name, ty in declared_in.items():
        if name not in kwargs:
            raise StepInvokeError(f"step {step.name}: missing input {name!r}")
        if not _runtime_type_ok(ty, kwargs[name]):
            raise StepInvokeError(
                f"step {step.name}: input {name!r} expected {ty.value} got {type(kwargs[name]).__name__}"
            )
    extra = set(kwargs) - set(declared_in)
    if extra:
        raise StepInvokeError(f"step {step.name}: extra inputs {sorted(extra)}")

    # Execute body.
    if isinstance(step.body, StepBodyPy):
        try:
            result = safe_eval(step.body.body, locals_in=kwargs, timeout_s=timeout_s)
        except SandboxError as exc:
            raise StepInvokeError(f"step {step.name}: {exc}") from exc
    elif isinstance(step.body, StepBodyText):
        # A text body is opaque, treated as a literal payload: for steps with a single
        # output it returns the literal string; multi-output text bodies are invalid
        # (they must use py).
        if len(step.outputs) != 1:
            raise StepInvokeError(
                f"step {step.name}: text body requires exactly one output declaration"
            )
        out_ty = step.outputs[0].type
        if out_ty != TypeRef.STRING:
            raise StepInvokeError(
                f"step {step.name}: text body returns string, declared {out_ty.value}"
            )
        result = step.body.body
    else:
        raise StepInvokeError(f"step {step.name}: unknown body kind")

    # Validate outputs.
    if len(step.outputs) == 1:
        out_ty = step.outputs[0].type
        if not _runtime_type_ok(out_ty, result):
            raise StepInvokeError(
                f"step {step.name}: output {step.outputs[0].name!r} expected {out_ty.value} got {type(result).__name__}"
            )
        return result
    # multi-output: result must be dict, and shape must match
    if not isinstance(result, dict):
        raise StepInvokeError(
            f"step {step.name}: multi-output step must produce dict, got {type(result).__name__}"
        )
    for f in step.outputs:
        if f.name not in result:
            raise StepInvokeError(f"step {step.name}: missing output {f.name!r}")
        if not _runtime_type_ok(f.type, result[f.name]):
            raise StepInvokeError(f"step {step.name}: output {f.name!r} expected {f.type.value}")
    return result
