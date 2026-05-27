# Static type inference

SpecLang performs two kinds of static type checking at `validate` time, before
any code runs.

## Call-site inference

`let x = foo(...)` binds `x` to the output type of `foo`:

- a step with a single output binds that output's declared type,
- a step with multiple outputs binds `dict`,
- a procedure call binds the procedure's declared return type.

The data-flow validator then checks that every value passed to a later step or
procedure matches the declared input type, and that the procedure's `return`
matches its declared return type. A `list` where a `dict` is expected is
rejected here.

## py-body inference

For a single-output step with a `py "..."` body, the inferrer analyzes the
expression AST and assigns a type when the top-level shape is unambiguous:

| Expression form | Inferred type |
|---|---|
| list / tuple / set literal or comprehension | `list` |
| dict literal or comprehension | `dict` |
| numeric literal, `len`/`sum`/`abs`/`min`/`max`/`round`/`int`/`float`(...) | `number` |
| string literal, `str(...)`, `.upper()`/`.lower()`/`.title()`/`.strip()`/... | `string` |
| comparison, `and`/`or`, `not`, `bool`/`all`/`any`(...) | `bool` |
| `list`/`sorted`/`range`(...) | `list` |
| `dict`(...) | `dict` |
| `.split()` / `.splitlines()` | `list` |
| `a + b` (both `number`) | `number` |
| `'a' + 'b'` (both `string`) | `string` |

When the inferred type contradicts the declared output type, validation fails.
For example, a body of `[1, 2, 3]` under an output declared `dict` is rejected.

## Limits

Inference is intentionally conservative: an indeterminate result is `unknown`,
which is treated as compatible with any declaration so that valid programs are
never wrongly rejected.

- **Names are opaque.** A body of just `rows` infers `unknown`; element types of
  inputs are not tracked.
- **Conditionals must agree.** `[1] if c else [2]` infers `list`, but
  `a if c else b` with differing branch types infers `unknown`.
- **Method/attribute calls** are inferred only for a small known set of string
  and list methods.
- **Arithmetic on opaque operands** (`xs + ys` where both are names) infers
  `unknown` rather than guessing.

These limits keep the check sound in the "no false rejection" direction: every
rejection corresponds to a body whose shape is unambiguous and wrong.
