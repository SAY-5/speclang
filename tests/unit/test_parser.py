import pytest

from speclang import ast as A
from speclang.parser import ParseError, parse


def test_parse_minimal_module():
    m = parse('module m\nstep s { inputs: {} outputs: { out: string } body: "x" }')
    assert m.name == "m"
    assert len(m.steps) == 1
    assert m.steps[0].name == "s"
    assert m.steps[0].inputs == []
    assert m.steps[0].outputs[0].name == "out"


def test_parse_step_inputs_outputs():
    m = parse(
        "module m\n" 'step s { inputs: { a: string, b: number } outputs: { r: list } body: "q" }'
    )
    step = m.steps[0]
    assert [(f.name, f.type) for f in step.inputs] == [
        ("a", A.TypeRef.STRING),
        ("b", A.TypeRef.NUMBER),
    ]
    assert step.outputs[0].type == A.TypeRef.LIST


def test_parse_py_body():
    m = parse('module m\nstep s { inputs: {} outputs: { r: list } body: py "[1, 2, 3]" }')
    body = m.steps[0].body
    assert isinstance(body, A.StepBodyPy)
    assert body.body == "[1, 2, 3]"


def test_parse_text_body_strips_quotes():
    m = parse('module m\nstep s { inputs: {} outputs: { r: string } body: "hello" }')
    body = m.steps[0].body
    assert isinstance(body, A.StepBodyText)
    assert body.body == "hello"


def test_parse_sequential_meta():
    m = parse(
        "module m\n" 'step s { inputs: {} outputs: { r: string } body: "x" sequential: true }'
    )
    assert m.steps[0].sequential is True


def test_parse_procedure_with_params():
    m = parse(
        "module m\n"
        'step s { inputs: { a: string } outputs: { r: string } body: "x" }\n'
        "procedure p(a: string) -> string { let r = s(a=a); return r; }"
    )
    proc = m.procedures[0]
    assert proc.name == "p"
    assert proc.params[0].name == "a"
    assert proc.return_type == A.TypeRef.STRING
    assert isinstance(proc.body[0], A.LetStmt)
    assert isinstance(proc.body[1], A.ReturnStmt)


def test_parse_procedure_no_params():
    m = parse(
        "module m\n"
        'step s { inputs: {} outputs: { r: string } body: "x" }\n'
        "procedure p() -> string { let r = s(); return r; }"
    )
    assert m.procedures[0].params == []


def test_parse_parallel_block():
    m = parse(
        "module m\n"
        'step a { inputs: {} outputs: { r: string } body: "x" }\n'
        'step b { inputs: {} outputs: { r: string } body: "y" }\n'
        "procedure p() -> string {\n"
        "  parallel { let x = a(); let y = b(); }\n"
        "  return x;\n"
        "}"
    )
    block = m.procedures[0].body[0]
    assert isinstance(block, A.ParallelBlock)
    assert [let.name for let in block.lets] == ["x", "y"]


def test_parse_kwarg_value_kinds():
    m = parse(
        "module m\n"
        'step s { inputs: { a: string, b: number, c: bool } outputs: { r: string } body: "x" }\n'
        'procedure p() -> string { let r = s(a="hi", b=3.5, c=true); return r; }'
    )
    call = m.procedures[0].body[0].call
    kinds = {kw.name: type(kw.value).__name__ for kw in call.kwargs}
    assert kinds == {"a": "StringValue", "b": "NumberValue", "c": "BoolValue"}


def test_parse_imports():
    m = parse(
        'module m\nimport other\nimport third\nstep s { inputs: {} outputs: { r: string } body: "x" }'
    )
    assert [i.name for i in m.imports] == ["other", "third"]


def test_parse_comments_ignored():
    m = parse('module m  # the module\nstep s { inputs: {} outputs: { r: string } body: "x" }')
    assert m.name == "m"


def test_parse_negative_number():
    m = parse(
        "module m\n"
        'step s { inputs: { n: number } outputs: { r: string } body: "x" }\n'
        "procedure p() -> string { let r = s(n=-2.5); return r; }"
    )
    assert m.procedures[0].body[0].call.kwargs[0].value.value == -2.5


def test_parse_error_on_garbage():
    with pytest.raises(ParseError):
        parse("this is not speclang")


def test_parse_error_missing_module():
    with pytest.raises(ParseError):
        parse('step s { inputs: {} outputs: { r: string } body: "x" }')


def test_positions_propagated():
    m = parse('module m\nstep s { inputs: {} outputs: { r: string } body: "x" }')
    assert m.steps[0].line == 2
