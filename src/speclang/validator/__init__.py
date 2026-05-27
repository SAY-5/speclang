"""Validator package: shape, dataflow, module resolution."""

from __future__ import annotations

from ..ast import Module
from .dataflow import DataflowError, validate_dataflow
from .module_resolver import ModuleResolver, ResolveError
from .shape import ShapeError, validate_shape
from .types import TypeError_, validate_body_types


class ValidationError(Exception):
    """Wraps any validator failure with a stable, user-facing message."""


def validate(module: Module, resolver: ModuleResolver | None = None) -> None:
    """Run the full validation pipeline: shape, body-type inference, module
    resolution, and data-flow.

    If the module declares imports, a resolver is required (or one is built from
    ``SPECLANG_PATH``) so imported steps and procedures can be type-checked at
    call sites.
    """
    try:
        validate_shape(module)
        validate_body_types(module)
        imports: dict[str, Module] = {}
        if module.imports:
            resolver = resolver or ModuleResolver()
            imports = resolver.resolve_imports(module)
        validate_dataflow(module, imports)
    except (ShapeError, DataflowError, ResolveError, TypeError_) as exc:
        raise ValidationError(str(exc)) from exc


__all__ = [
    "DataflowError",
    "ModuleResolver",
    "ResolveError",
    "ShapeError",
    "TypeError_",
    "ValidationError",
    "validate",
    "validate_body_types",
    "validate_dataflow",
    "validate_shape",
]
