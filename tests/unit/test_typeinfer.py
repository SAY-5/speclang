import pytest

from speclang.ast import StepBodyPy, StepBodyText, StepDecl, TypeField, TypeRef
from speclang.parser import parse
from speclang.typeinfer import infer_py_type, infer_step_output_type
from speclang.validator import ValidationError, validate
from speclang.validator.types import TypeError_, validate_body_types


@pytest.mark.parametrize(
    "expr, expected",
    [
        ("[1, 2, 3]", TypeRef.LIST),
        ("[x for x in items]", TypeRef.LIST),
        ("{'a': 1}", TypeRef.DICT),
        ("{k: v for k, v in pairs}", TypeRef.DICT),
        ("42", TypeRef.NUMBER),
        ("3.14", TypeRef.NUMBER),
        ("'hello'", TypeRef.STRING),
        ("True", TypeRef.BOOL),
        ("a < b", TypeRef.BOOL),
        ("a and b", TypeRef.BOOL),
        ("not x", TypeRef.BOOL),
        ("len(xs)", TypeRef.NUMBER),
        ("sum(xs)", TypeRef.NUMBER),
        ("sorted(xs)", TypeRef.LIST),
        ("list(range(n))", TypeRef.LIST),
        ("dict(pairs)", TypeRef.DICT),
        ("str(n)", TypeRef.STRING),
        ("s.upper()", TypeRef.STRING),
        ("s.title()", TypeRef.STRING),
        ("text.split(',')", TypeRef.LIST),
        ("a + b if cond else c + d", TypeRef.UNKNOWN),  # branches unknown
        ("1 + 2", TypeRef.NUMBER),
        ("'a' + 'b'", TypeRef.STRING),
        ("xs + ys", TypeRef.UNKNOWN),  # operand types unknown
        ("{1, 2, 3}", TypeRef.LIST),  # set literal
        ("{x for x in items}", TypeRef.LIST),  # set comprehension
        ("-x", TypeRef.UNKNOWN),  # unary minus on opaque name
        ("-5", TypeRef.NUMBER),  # unary minus on number
        ("None", TypeRef.UNKNOWN),  # constant of unsupported kind
        ("[1] + [2]", TypeRef.LIST),  # list concat
        ("all(xs)", TypeRef.BOOL),  # bool builtin
        ("any(xs)", TypeRef.BOOL),
        ("text.splitlines()", TypeRef.LIST),  # list method
    ],
)
def test_infer_py_type(expr, expected):
    assert infer_py_type(expr) == expected


def test_infer_step_output_type_multi_is_dict():
    step = StepDecl(
        name="s",
        inputs=[],
        outputs=[
            TypeField(name="a", type=TypeRef.NUMBER),
            TypeField(name="b", type=TypeRef.STRING),
        ],
        body=StepBodyPy(body="{'a': 1, 'b': 'x'}"),
    )
    assert infer_step_output_type(step) == TypeRef.DICT


def test_infer_step_output_type_text_body_unknown():
    step = StepDecl(
        name="s",
        inputs=[],
        outputs=[TypeField(name="r", type=TypeRef.STRING)],
        body=StepBodyText(body="hello"),
    )
    assert infer_step_output_type(step) == TypeRef.UNKNOWN


def test_infer_step_output_type_single_py():
    step = StepDecl(
        name="s",
        inputs=[],
        outputs=[TypeField(name="r", type=TypeRef.LIST)],
        body=StepBodyPy(body="[1, 2]"),
    )
    assert infer_step_output_type(step) == TypeRef.LIST


def test_infer_unknown_for_bare_name():
    assert infer_py_type("rows") == TypeRef.UNKNOWN


def test_infer_unknown_for_syntax_error():
    assert infer_py_type("1 +") == TypeRef.UNKNOWN


def test_ifexp_agreeing_branches():
    assert infer_py_type("[1] if c else [2]") == TypeRef.LIST


# ---- body-type validation ----


def test_list_vs_number_mismatch_rejected():
    m = parse(
        "module m\n"
        'step bad { inputs: {} outputs: { r: number } body: py "[1, 2, 3]" }\n'
        "procedure run() -> number { let r = bad(); return r; }"
    )
    with pytest.raises(TypeError_, match="infers list"):
        validate_body_types(m)


def test_list_vs_dict_mismatch_rejected_before_run():
    # The required case: a body that builds a list under a dict-declared output is
    # rejected at validate time, before any execution happens.
    m = parse(
        "module m\n"
        'step bad { inputs: {} outputs: { r: dict } body: py "[1, 2, 3]" }\n'
        "procedure run() -> dict { let r = bad(); return r; }"
    )
    with pytest.raises(ValidationError, match="infers list"):
        validate(m)


def test_matching_body_type_accepted():
    m = parse(
        "module m\n"
        'step ok { inputs: { n: number } outputs: { r: list } body: py "list(range(n))" }\n'
        "procedure run(n: number) -> list { let r = ok(n=n); return r; }"
    )
    validate(m)


def test_unknown_body_not_rejected():
    # A bare-name body cannot be inferred, so it must not be rejected.
    m = parse(
        "module m\n"
        'step passthru { inputs: { rows: list } outputs: { r: dict } body: py "rows" }\n'
        "procedure run(rows: list) -> dict { let r = passthru(rows=rows); return r; }"
    )
    validate(m)


def test_multi_output_step_not_flagged():
    m = parse(
        "module m\n"
        "step multi { inputs: {} outputs: { a: number, b: string } body: py \"{'a': 1, 'b': 'x'}\" }\n"
        "procedure run() -> dict { let r = multi(); return r; }"
    )
    validate(m)
