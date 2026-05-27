"""Shape validation: enforce step-shape invariants."""

from __future__ import annotations

from ..ast import Module


class ShapeError(Exception):
    pass


def validate_shape(module: Module) -> None:
    """Verify each step's declared inputs/outputs are well-formed and named uniquely."""

    seen_step_names: set[str] = set()
    for step in module.steps:
        if step.name in seen_step_names:
            raise ShapeError(f"duplicate step name: {step.name}")
        seen_step_names.add(step.name)

        in_names = [f.name for f in step.inputs]
        if len(in_names) != len(set(in_names)):
            raise ShapeError(f"step {step.name}: duplicate input names")
        out_names = [f.name for f in step.outputs]
        if len(out_names) != len(set(out_names)):
            raise ShapeError(f"step {step.name}: duplicate output names")
        if not step.outputs:
            raise ShapeError(f"step {step.name}: must declare at least one output")

    seen_proc_names: set[str] = set()
    for proc in module.procedures:
        if proc.name in seen_proc_names:
            raise ShapeError(f"duplicate procedure name: {proc.name}")
        seen_proc_names.add(proc.name)
        if proc.name in seen_step_names:
            raise ShapeError(f"procedure name {proc.name!r} collides with step")
        param_names = [p.name for p in proc.params]
        if len(param_names) != len(set(param_names)):
            raise ShapeError(f"procedure {proc.name}: duplicate parameter names")
