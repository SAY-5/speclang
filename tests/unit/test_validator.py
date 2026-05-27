import pytest

from speclang import ast as A
from speclang.parser import parse
from speclang.validator import (
    DataflowError,
    ShapeError,
    ValidationError,
    validate,
    validate_dataflow,
    validate_shape,
)


def _parse(src: str):
    return parse(src)


def _step(name, inputs, outputs, body="x"):
    return A.StepDecl(
        name=name,
        inputs=[A.TypeField(name=n, type=t) for n, t in inputs],
        outputs=[A.TypeField(name=n, type=t) for n, t in outputs],
        body=A.StepBodyText(body=body),
    )


def test_shape_duplicate_output_names():
    m = A.Module(
        name="m",
        steps=[_step("s", [], [("r", A.TypeRef.STRING), ("r", A.TypeRef.NUMBER)])],
    )
    with pytest.raises(ShapeError, match="duplicate output"):
        validate_shape(m)


def test_shape_duplicate_procedure_name():
    proc = A.ProcedureDecl(
        name="p",
        params=[],
        return_type=A.TypeRef.STRING,
        body=[A.ReturnStmt(value=A.StringValue(value="x"))],
    )
    m = A.Module(name="m", procedures=[proc, proc])
    with pytest.raises(ShapeError, match="duplicate procedure"):
        validate_shape(m)


def test_shape_duplicate_param_names():
    proc = A.ProcedureDecl(
        name="p",
        params=[A.Param(name="a", type=A.TypeRef.STRING), A.Param(name="a", type=A.TypeRef.NUMBER)],
        return_type=A.TypeRef.STRING,
        body=[A.ReturnStmt(value=A.StringValue(value="x"))],
    )
    m = A.Module(name="m", procedures=[proc])
    with pytest.raises(ShapeError, match="duplicate parameter"):
        validate_shape(m)


# ---- shape ----


def test_shape_duplicate_step_name():
    m = _parse(
        "module m\n"
        'step s { inputs: {} outputs: { r: string } body: "x" }\n'
        'step s { inputs: {} outputs: { r: string } body: "y" }'
    )
    with pytest.raises(ShapeError, match="duplicate step"):
        validate_shape(m)


def test_shape_step_requires_output():
    m = _parse('module m\nstep s { inputs: {} outputs: {} body: "x" }')
    with pytest.raises(ShapeError, match="at least one output"):
        validate_shape(m)


def test_shape_duplicate_input_names():
    m = _parse(
        "module m\n" 'step s { inputs: { a: string, a: number } outputs: { r: string } body: "x" }'
    )
    with pytest.raises(ShapeError, match="duplicate input"):
        validate_shape(m)


def test_shape_proc_step_name_collision():
    m = _parse(
        "module m\n"
        'step p { inputs: {} outputs: { r: string } body: "x" }\n'
        "procedure p() -> string { let r = p(); return r; }"
    )
    with pytest.raises(ShapeError, match="collides"):
        validate_shape(m)


# ---- dataflow ----


def test_dataflow_happy_path():
    m = _parse(
        "module m\n"
        'step a { inputs: { x: string } outputs: { r: list } body: "q" }\n'
        'step b { inputs: { rows: list } outputs: { out: list } body: py "rows" }\n'
        "procedure p(x: string) -> list {\n"
        "  let rows = a(x=x);\n"
        "  let out = b(rows=rows);\n"
        "  return out;\n"
        "}"
    )
    validate_shape(m)
    validate_dataflow(m)


def test_dataflow_unknown_call_target():
    m = _parse(
        "module m\n"
        'step a { inputs: {} outputs: { r: string } body: "x" }\n'
        "procedure p() -> string { let r = missing(); return r; }"
    )
    with pytest.raises(DataflowError, match="unknown step/procedure"):
        validate_dataflow(m)


def test_dataflow_missing_input():
    m = _parse(
        "module m\n"
        'step a { inputs: { x: string } outputs: { r: string } body: "x" }\n'
        "procedure p() -> string { let r = a(); return r; }"
    )
    with pytest.raises(DataflowError, match="missing input"):
        validate_dataflow(m)


def test_dataflow_type_mismatch_at_call():
    m = _parse(
        "module m\n"
        'step a { inputs: { x: number } outputs: { r: string } body: "x" }\n'
        'procedure p() -> string { let r = a(x="not a number"); return r; }'
    )
    with pytest.raises(DataflowError, match="expects number"):
        validate_dataflow(m)


def test_dataflow_undefined_name():
    m = _parse(
        "module m\n"
        'step a { inputs: { x: string } outputs: { r: string } body: "x" }\n'
        "procedure p() -> string { let r = a(x=ghost); return r; }"
    )
    with pytest.raises(DataflowError, match="undefined name"):
        validate_dataflow(m)


def test_dataflow_missing_return():
    m = _parse(
        "module m\n"
        'step a { inputs: {} outputs: { r: string } body: "x" }\n'
        "procedure p() -> string { let r = a(); }"
    )
    with pytest.raises(DataflowError, match="missing return"):
        validate_dataflow(m)


def test_dataflow_rebinding_rejected():
    m = _parse(
        "module m\n"
        'step a { inputs: {} outputs: { r: string } body: "x" }\n'
        "procedure p() -> string { let r = a(); let r = a(); return r; }"
    )
    with pytest.raises(DataflowError, match="rebinding"):
        validate_dataflow(m)


def test_dataflow_return_type_mismatch():
    m = _parse(
        "module m\n"
        'step a { inputs: {} outputs: { r: list } body: py "[1]" }\n'
        "procedure p() -> string { let r = a(); return r; }"
    )
    with pytest.raises(DataflowError, match="returns list"):
        validate_dataflow(m)


def test_dataflow_parallel_internal_dependency_rejected():
    m = _parse(
        "module m\n"
        'step a { inputs: {} outputs: { r: string } body: "x" }\n'
        'step b { inputs: { y: string } outputs: { r: string } body: "x" }\n'
        "procedure p() -> string {\n"
        "  parallel { let x = a(); let z = b(y=x); }\n"
        "  return x;\n"
        "}"
    )
    with pytest.raises(DataflowError, match="internal dependency"):
        validate_dataflow(m)


# ---- combined entry point ----


def test_validate_combined_ok():
    m = _parse(
        "module m\n"
        'step a { inputs: { x: string } outputs: { r: string } body: "x" }\n'
        "procedure p(x: string) -> string { let r = a(x=x); return r; }"
    )
    validate(m)


def test_validate_wraps_shape_error():
    m = _parse('module m\nstep s { inputs: {} outputs: {} body: "x" }')
    with pytest.raises(ValidationError):
        validate(m)
