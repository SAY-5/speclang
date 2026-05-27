"""Module loader: resolves `import` clauses against SPECLANG_PATH."""

from __future__ import annotations

import os
from pathlib import Path

from ..ast import Module
from ..parser import parse


class ResolveError(Exception):
    pass


class ModuleResolver:
    def __init__(self, search_path: list[str] | None = None) -> None:
        if search_path is None:
            raw = os.environ.get("SPECLANG_PATH", "./modules:.")
            search_path = [p for p in raw.split(":") if p]
        self.search_path = search_path
        self._cache: dict[str, Module] = {}

    def find(self, name: str) -> Path:
        for root in self.search_path:
            cand = Path(root) / f"{name}.spec"
            if cand.is_file():
                return cand
        raise ResolveError(f"module not found on SPECLANG_PATH: {name}")

    def load(self, name: str) -> Module:
        if name in self._cache:
            return self._cache[name]
        path = self.find(name)
        text = path.read_text(encoding="utf-8")
        module = parse(text)
        if module.name != name:
            raise ResolveError(f"module {name!r} resolves to file declaring module {module.name!r}")
        self._cache[name] = module
        return module

    def resolve_imports(self, module: Module) -> dict[str, Module]:
        out: dict[str, Module] = {}
        for imp in module.imports:
            out[imp.name] = self.load(imp.name)
        return out
