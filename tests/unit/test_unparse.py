from speclang.parser import parse
from speclang.unparse import unparse


def _strip(d: object) -> object:
    if isinstance(d, dict):
        return {k: _strip(v) for k, v in d.items() if k not in ("line", "column")}
    if isinstance(d, list):
        return [_strip(x) for x in d]
    return d


def _roundtrip(src: str) -> None:
    m1 = parse(src)
    m2 = parse(unparse(m1))
    assert _strip(m1.model_dump()) == _strip(m2.model_dump())


def test_unparse_full_module():
    src = (
        "module app\n"
        "import lib\n"
        'step txt { inputs: {} outputs: { r: string } body: "hello" sequential: true }\n'
        'step calc { inputs: { a: number, b: number } outputs: { r: number } body: py "a + b" }\n'
        "step multi { inputs: {} outputs: { x: number, y: string } body: py \"{'x': 1, 'y': 'z'}\" }\n"
        "procedure run(a: number, b: number) -> number {\n"
        "  parallel { let s = txt(); let m = multi(); }\n"
        "  let c = calc(a=a, b=b);\n"
        "  return c;\n"
        "}"
    )
    _roundtrip(src)


def test_unparse_value_kinds():
    src = (
        "module m\n"
        "step s { inputs: { a: string, b: number, c: bool, d: number } "
        'outputs: { r: string } body: "x" }\n'
        'procedure p() -> string { let r = s(a="hi", b=3.5, c=true, d=-7); return r; }'
    )
    _roundtrip(src)


def test_unparse_escapes_quotes():
    m = parse('module m\nstep s { inputs: {} outputs: { r: string } body: "a \\"q\\" b" }')
    text = unparse(m)
    assert '\\"q\\"' in text
    _roundtrip('module m\nstep s { inputs: {} outputs: { r: string } body: "a \\"q\\" b" }')


def test_unparse_no_params_no_imports():
    src = (
        "module m\n"
        'step s { inputs: {} outputs: { r: number } body: py "1" }\n'
        "procedure p() -> number { let r = s(); return r; }"
    )
    out = unparse(parse(src))
    assert "import" not in out
    assert "()" in out
