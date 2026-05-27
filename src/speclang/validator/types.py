"""Static body-type checking.

For each single-output step with a ``py`` body whose return type can be inferred
unambiguously, reject the step when the inferred type contradicts the declared
output type. Inference returning UNKNOWN never triggers a rejection, so this
check only ever flags clear contradictions (e.g. a body that plainly builds a
list under an output declared ``number``).
"""

from __future__ import annotations

from ..ast import Module, StepBodyPy, TypeRef
from ..typeinfer import infer_py_type


class TypeError_(Exception):
    pass


def validate_body_types(module: Module) -> None:
    for step in module.steps:
        if len(step.outputs) != 1 or not isinstance(step.body, StepBodyPy):
            continue
        declared = step.outputs[0].type
        inferred = infer_py_type(step.body.body)
        if inferred == TypeRef.UNKNOWN or declared == TypeRef.UNKNOWN:
            continue
        if inferred != declared:
            raise TypeError_(
                f"step {step.name!r}: body infers {inferred.value} "
                f"but output {step.outputs[0].name!r} is declared {declared.value}"
            )
