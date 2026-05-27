# SpecLang

A modular DSL for step-based processes. SpecLang lets you declare reusable
`step` definitions, compose them into `procedure`s, and run the result through
a sandboxed execution engine.

A Lark-based parser produces a typed (Pydantic) AST. A validator enforces step
shape, data-flow, and module-resolution invariants. The engine assembles step
definitions into procedures and runs `py "..."` bodies inside a sandbox that
allows only a small set of stdlib helpers (no import, exec, file I/O), with a
wall-clock time box.

## Example

```
module etl

step fetch_users {
  inputs:  { db_url: string }
  outputs: { rows: list }
  body: "SELECT * FROM users"
}

step transform {
  inputs:  { rows: list }
  outputs: { records: list }
  body: py "[{'id': r[0], 'name': r[1].title()} for r in rows]"
}

procedure daily_etl(db_url: string) -> list {
  let rows = fetch_users(db_url=db_url);
  let recs = transform(rows=rows);
  return recs;
}
```

## Reserved words

`module step procedure inputs outputs body let return py if then else parallel
string number bool list dict`

## CLI

```
speclang parse    file.spec       # print the parsed AST
speclang validate file.spec       # run shape + data-flow + module checks
speclang run      file.spec proc  # execute a procedure
speclang lint     file.spec       # parse + validate + style checks
```

## Development

```
make install     # editable install with dev extras
make lint        # ruff + black --check
make typecheck   # mypy strict
make test        # pytest
make bench       # execution benchmark (writes bench/latest.json)
make bench-regress  # fail if throughput drops >30% vs bench/baseline.json
```

## Benchmarking

`make bench` builds a 1000-step procedure that threads a number through
alternating sandboxed `py` bodies and reports steps/sec, procedures/sec, and
validation time per AST node. Refresh the committed baseline with:

```
python -m tests.fuzz.bench_runner --save-baseline
```

`make bench-regress` re-runs the benchmark and fails if any throughput metric
falls more than 30% below the baseline (or validation time per node rises more
than 30% above it).

## License

MIT
