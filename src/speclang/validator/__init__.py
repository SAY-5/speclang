"""Validator package: shape, dataflow, module resolution."""

from __future__ import annotations

from ..ast import Module
from .dataflow import DataflowError, validate_dataflow
from .module_resolver import ModuleResolver, ResolveError
from .shape import ShapeError, validate_shape


class ValidationError(Exception):
    """Wraps any validator failure with a stable, user-facing message."""


def validate(module: Module, resolver: ModuleResolver | None = None) -> None:
    """Run the full validation pipeline: shape, module resolution, data-flow.

    If the module declares imports, a resolver is required (or one is built from
    ``SPECLANG_PATH``) so imported steps and procedures can be type-checked at
    call sites.
    """
    try:
        validate_shape(module)
        imports: dict[str, Module] = {}
        if module.imports:
            resolver = resolver or ModuleResolver()
            imports = resolver.resolve_imports(module)
        validate_dataflow(module, imports)
    except (ShapeError, DataflowError, ResolveError) as exc:
        raise ValidationError(str(exc)) from exc


__all__ = [
    "DataflowError",
    "ModuleResolver",
    "ResolveError",
    "ShapeError",
    "ValidationError",
    "validate",
    "validate_dataflow",
    "validate_shape",
]
