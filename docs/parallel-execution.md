# Parallel execution

SpecLang can run the steps of a procedure concurrently when they do not depend on
one another. Use `Runner.run_parallel(...)` or pass `--parallel` to the CLI:

```
speclang run examples/pipeline.spec combine n=3 --parallel
```

The result is identical to the serial `run`; only the scheduling differs.

## How it works

1. **Dependency DAG.** Every `let` binding becomes a node. If binding `m`
   references binding `a` (passes `a` as a call argument), there is an edge
   `m -> a`, meaning `a` must run first. References to procedure parameters or to
   names that are not bindings do not create edges.

2. **Layering.** The DAG is split into topological generations. Each layer
   contains bindings that depend only on earlier layers, so the bindings within a
   layer are mutually independent.

3. **Concurrent stages.** Each layer runs on a `ThreadPoolExecutor`. Call
   arguments are resolved against a frozen snapshot of the scope taken before the
   stage launches, so concurrent workers never observe partially written state.
   Results are written back after the stage completes.

```
let a = la(n=n);     # layer 0
let b = lb(n=n);     # layer 0   (a, b, c run concurrently)
let c = lc(n=n);     # layer 0
let m = merge(x=a, y=b);   # layer 1 (waits for a, b)
let s = total(xs=m);       # layer 2 (waits for m)
return s;
```

## The `parallel { }` block

A `parallel { }` block is an explicit declaration that its bindings are
independent. The validator rejects any internal dependency between bindings in
the same block, so the block is always safe to schedule together. The DAG
executor treats those bindings the same way it treats any other independent
bindings.

## `sequential: true` steps

Steps that have side effects should be declared `sequential: true`:

```
step write_audit { inputs: { row: dict } outputs: { ok: bool } body: py "..." sequential: true }
```

A sequential step is pinned to its own single-step layer and never runs
alongside another binding, preserving program order among side-effecting steps
even when their data dependencies would otherwise allow parallelism.

## Threads and the time box

The sandbox time box uses `SIGALRM`, which only works on the main thread. When a
`py` body runs inside a worker thread the time box is a no-op; the static
expression filter (which rejects imports, `exec`/`eval`, attribute traversal, and
the rest of the escape surface) remains the primary defense and is unaffected by
threading. CPU-bound `py` bodies do not speed up under the GIL; the parallel
executor pays off for steps that release the GIL (I/O, C extensions, blocking
calls modelled by the runner's `step_hook` in tests).
