"""Property tests: parse <-> unparse round-trip and grammar fuzzing."""

from __future__ import annotations

import string

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from speclang import ast as A
from speclang.parser import ParseError, parse
from speclang.unparse import unparse

RESERVED = {
    "module",
    "step",
    "procedure",
    "inputs",
    "outputs",
    "body",
    "let",
    "return",
    "py",
    "if",
    "then",
    "else",
    "parallel",
    "string",
    "number",
    "bool",
    "list",
    "dict",
    "import",
    "true",
    "false",
}

_first = st.sampled_from(string.ascii_lowercase + "_")
_rest = st.text(alphabet=string.ascii_lowercase + string.digits + "_", min_size=0, max_size=6)
identifiers = st.builds(lambda a, b: a + b, _first, _rest).filter(lambda s: s not in RESERVED)

types = st.sampled_from(list(A.TypeRef)).filter(lambda t: t != A.TypeRef.UNKNOWN)


@st.composite
def type_fields(draw: st.DrawFn, min_size: int = 0, max_size: int = 4) -> list[A.TypeField]:
    names = draw(st.lists(identifiers, min_size=min_size, max_size=max_size, unique=True))
    return [A.TypeField(name=n, type=draw(types)) for n in names]


@st.composite
def steps(draw: st.DrawFn) -> A.StepDecl:
    name = draw(identifiers)
    inputs = draw(type_fields(0, 3))
    outputs = draw(type_fields(1, 3))
    use_py = draw(st.booleans())
    body: A.StepBody = (
        A.StepBodyPy(body=draw(st.sampled_from(["1", "[1, 2]", "{'a': 1}", "x + 1"])))
        if use_py
        else A.StepBodyText(body=draw(st.text(alphabet=string.ascii_letters + " ", max_size=10)))
    )
    return A.StepDecl(
        name=name,
        inputs=inputs,
        outputs=outputs,
        body=body,
        sequential=draw(st.booleans()),
    )


@st.composite
def modules(draw: st.DrawFn) -> A.Module:
    name = draw(identifiers)
    step_list = draw(st.lists(steps(), min_size=1, max_size=4, unique_by=lambda s: s.name))
    return A.Module(name=name, steps=step_list)


def _normalize(module: A.Module) -> dict:
    return module.model_dump(exclude={"line", "column"})


def _strip_pos(d: object) -> object:
    if isinstance(d, dict):
        return {k: _strip_pos(v) for k, v in d.items() if k not in ("line", "column")}
    if isinstance(d, list):
        return [_strip_pos(x) for x in d]
    return d


@settings(max_examples=200, suppress_health_check=[HealthCheck.too_slow])
@given(modules())
def test_parse_unparse_roundtrip(module: A.Module) -> None:
    text = unparse(module)
    reparsed = parse(text)
    assert _strip_pos(reparsed.model_dump()) == _strip_pos(module.model_dump())


@settings(max_examples=300)
@given(st.text(max_size=60))
def test_fuzz_random_text_never_crashes(src: str) -> None:
    # Random text must either parse or raise ParseError; never an uncaught error.
    try:
        parse(src)
    except ParseError:
        pass


@settings(max_examples=200)
@given(
    st.lists(
        st.sampled_from(
            ["module", "step", "{", "}", "inputs", ":", "x", "string", "body", '"q"', "procedure"]
        ),
        min_size=1,
        max_size=12,
    )
)
def test_fuzz_token_salad_never_crashes(tokens: list[str]) -> None:
    src = " ".join(tokens)
    assume(src.strip())
    try:
        parse(src)
    except ParseError:
        pass
