"""Allowlist of safe stdlib modules and builtins for sandboxed py-bodies."""

from __future__ import annotations

import csv as _csv
import datetime as _datetime
import io as _io
import json as _json
import math as _math
import re as _re
from typing import Any


class _CsvAdapter:
    """A narrow csv helper that does not touch the filesystem."""

    @staticmethod
    def to_string(rows: list[list[Any]]) -> str:
        buf = _io.StringIO()
        writer = _csv.writer(buf)
        writer.writerows(rows)
        return buf.getvalue()

    @staticmethod
    def from_string(text: str) -> list[list[str]]:
        return list(_csv.reader(_io.StringIO(text)))

    @staticmethod
    def write_rows(_path: str, rows: list[list[Any]]) -> int:
        # path-aware sink intentionally not writing to disk during sandbox eval.
        # The runner can intercept this via a custom hook in tests.
        return len(rows)


SAFE_BUILTINS: dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "range": range,
    "reversed": reversed,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "True": True,
    "False": False,
    "None": None,
}


SAFE_MODULES: dict[str, Any] = {
    "csv": _CsvAdapter,
    "json": _json,
    "math": _math,
    "datetime": _datetime,
    "re": _re,
}


def build_safe_globals(extra: dict[str, Any] | None = None) -> dict[str, Any]:
    g: dict[str, Any] = {"__builtins__": SAFE_BUILTINS.copy()}
    g.update({k: v for k, v in SAFE_MODULES.items()})
    if extra:
        g.update(extra)
    return g
