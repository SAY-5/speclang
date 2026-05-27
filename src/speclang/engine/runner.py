"""Procedure runner: assembles step definitions into executable procedures."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ..ast import (
    BoolValue,
    CallExpr,
    LetStmt,
    Module,
    NameValue,
    NumberValue,
    ParallelBlock,
    ProcedureDecl,
    ReturnStmt,
    StepDecl,
    StringValue,
    Value,
)
from ..obs.logger import get
from ..validator.module_resolver import ModuleResolver
from .dag import collect_lets, layer, return_name
from .step_invoker import StepInvokeError, invoke_step

_log = get("speclang.engine")


class RunError(Exception):
    pass


class Runner:
    """Executes procedures defined in a module against caller-supplied arguments.

    Imported modules contribute their steps and procedures to the call namespace;
    locally defined names win on conflict.
    """

    def __init__(
        self,
        module: Module,
        resolver: ModuleResolver | None = None,
        timeout_s: float = 5.0,
        max_workers: int = 8,
        step_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.module = module
        self.timeout_s = timeout_s
        self.max_workers = max_workers
        # Optional callback invoked with the step name before each step executes.
        # Used to model per-step latency (e.g. external I/O) in tests; a hook that
        # blocks while releasing the GIL lets the DAG executor demonstrate real
        # concurrency speedups.
        self.step_hook = step_hook
        self._steps: dict[str, StepDecl] = dict(module.step_map())
        self._procs: dict[str, ProcedureDecl] = dict(module.procedure_map())
        if module.imports:
            resolver = resolver or ModuleResolver()
            for imp in module.imports:
                imported = resolver.load(imp.name)
                for name, step in imported.step_map().items():
                    self._steps.setdefault(name, step)
                for name, proc in imported.procedure_map().items():
                    self._procs.setdefault(name, proc)

    def run(self, procedure: str, **args: Any) -> Any:
        if procedure not in self._procs:
            raise RunError(f"no such procedure: {procedure}")
        proc = self._procs[procedure]
        return self._run_proc(proc, args)

    def run_parallel(self, procedure: str, **args: Any) -> Any:
        """Run a procedure using the dependency-DAG executor.

        Independent bindings in the same dependency layer run concurrently on a
        thread pool; ``sequential: true`` steps are isolated to run alone. The
        result is identical to :meth:`run`; only the scheduling differs.
        """
        if procedure not in self._procs:
            raise RunError(f"no such procedure: {procedure}")
        proc = self._procs[procedure]
        return self._run_proc_parallel(proc, args)

    def _run_proc(self, proc: ProcedureDecl, args: dict[str, Any]) -> Any:
        declared = {p.name for p in proc.params}
        missing = declared - set(args)
        if missing:
            raise RunError(f"procedure {proc.name}: missing arguments {sorted(missing)}")
        extra = set(args) - declared
        if extra:
            raise RunError(f"procedure {proc.name}: unexpected arguments {sorted(extra)}")

        scope: dict[str, Any] = dict(args)
        _log.info("procedure.start", procedure=proc.name)
        for stmt in proc.body:
            if isinstance(stmt, LetStmt):
                scope[stmt.name] = self._eval_call(stmt.call, scope)
            elif isinstance(stmt, ParallelBlock):
                # Base engine runs parallel blocks in declaration order; v4 adds
                # the concurrent DAG executor. Independence is already enforced by
                # the validator, so order does not affect results here.
                for let in stmt.lets:
                    scope[let.name] = self._eval_call(let.call, scope)
            elif isinstance(stmt, ReturnStmt):
                result = self._resolve_value(stmt.value, scope)
                _log.info("procedure.return", procedure=proc.name)
                return result
        raise RunError(f"procedure {proc.name}: no return reached")

    def _run_proc_parallel(self, proc: ProcedureDecl, args: dict[str, Any]) -> Any:
        declared = {p.name for p in proc.params}
        missing = declared - set(args)
        if missing:
            raise RunError(f"procedure {proc.name}: missing arguments {sorted(missing)}")
        extra = set(args) - declared
        if extra:
            raise RunError(f"procedure {proc.name}: unexpected arguments {sorted(extra)}")

        scope: dict[str, Any] = dict(args)
        lets = collect_lets(proc)
        layers = layer(lets, self._steps)
        _log.info("procedure.start", procedure=proc.name, mode="parallel", layers=len(layers))

        for stage in layers:
            if len(stage) == 1:
                let = stage[0]
                scope[let.name] = self._eval_call(let.call, scope)
                continue
            # Resolve every call's kwargs against the frozen scope before launching,
            # so concurrent workers never read partially written state.
            snapshot = dict(scope)
            with ThreadPoolExecutor(max_workers=min(self.max_workers, len(stage))) as pool:
                futures = {
                    let.name: pool.submit(self._eval_call, let.call, snapshot) for let in stage
                }
                for name, fut in futures.items():
                    scope[name] = fut.result()

        ret = return_name(proc)
        if ret is None:
            # Non-name return (literal) or no name binding: fall back to serial
            # evaluation of the return statement against the populated scope.
            for stmt in proc.body:
                if isinstance(stmt, ReturnStmt):
                    result = self._resolve_value(stmt.value, scope)
                    _log.info("procedure.return", procedure=proc.name, mode="parallel")
                    return result
            raise RunError(f"procedure {proc.name}: no return reached")
        if ret not in scope:
            raise RunError(f"procedure {proc.name}: return name {ret!r} not bound")
        _log.info("procedure.return", procedure=proc.name, mode="parallel")
        return scope[ret]

    def _eval_call(self, call: CallExpr, scope: dict[str, Any]) -> Any:
        kwargs = {kw.name: self._resolve_value(kw.value, scope) for kw in call.kwargs}
        if call.target in self._steps:
            if self.step_hook is not None:
                self.step_hook(call.target)
            try:
                return invoke_step(self._steps[call.target], kwargs, timeout_s=self.timeout_s)
            except StepInvokeError as exc:
                raise RunError(str(exc)) from exc
        if call.target in self._procs:
            return self._run_proc(self._procs[call.target], kwargs)
        raise RunError(f"call to unknown step/procedure: {call.target}")

    def _resolve_value(self, value: Value, scope: dict[str, Any]) -> Any:
        if isinstance(value, NameValue):
            if value.name not in scope:
                raise RunError(f"undefined name at runtime: {value.name}")
            return scope[value.name]
        if isinstance(value, StringValue):
            return value.value
        if isinstance(value, NumberValue):
            num = value.value
            return int(num) if num.is_integer() else num
        if isinstance(value, BoolValue):
            return value.value
        raise RunError(f"unknown value kind: {type(value).__name__}")
