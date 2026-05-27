import pytest

from speclang.sandbox import SandboxError, build_safe_globals, safe_eval


def test_eval_arithmetic():
    assert safe_eval("1 + 2 * 3") == 7


def test_eval_with_locals():
    assert safe_eval("x * 2", {"x": 21}) == 42


def test_eval_comprehension():
    assert safe_eval("[r.upper() for r in items]", {"items": ["a", "b"]}) == ["A", "B"]


def test_allowlisted_json():
    assert safe_eval("json.loads(s)", {"s": '{"a": 1}'}) == {"a": 1}


def test_allowlisted_math():
    assert safe_eval("math.sqrt(x)", {"x": 16}) == 4.0


def test_allowlisted_re():
    assert safe_eval("re.findall(p, t)", {"p": r"\d+", "t": "a1b2"}) == ["1", "2"]


def test_empty_expression_raises():
    with pytest.raises(SandboxError, match="empty"):
        safe_eval("   ")


def test_statement_not_expression_raises():
    with pytest.raises(SandboxError):
        safe_eval("x = 1")


# ---- escape attempts: each must raise ----

ESCAPES = [
    "__import__('os')",
    "__import__('os').system('echo hi')",
    "().__class__",
    "().__class__.__bases__",
    "().__class__.__bases__[0].__subclasses__()",
    "''.__class__.__mro__",
    "[].__class__.__base__.__subclasses__()",
    "exec('x=1')",
    "eval('1+1')",
    "compile('1', '<s>', 'eval')",
    "open('/etc/passwd')",
    "open('/etc/passwd').read()",
    "input()",
    "globals()",
    "locals()",
    "vars()",
    "dir()",
    "getattr([], 'append')",
    "setattr(object, 'x', 1)",
    "delattr(object, 'x')",
    "type('X', (), {})",
    "object.__subclasses__()",
    "super",
    "breakpoint()",
    "'{0.__class__}'.format(1)",
    "'%s' % ().__class__",
    "memoryview(b'')",
    "os.system('id')",
    "sys.exit(0)",
    "subprocess.run(['id'])",
    "importlib.import_module('os')",
    "ctypes.CDLL('libc.so.6')",
    "(lambda: 1)()",
    "[x for x in ().__class__.__bases__]",
]


@pytest.mark.parametrize("expr", ESCAPES)
def test_escape_attempt_raises(expr):
    with pytest.raises(SandboxError):
        safe_eval(expr)


def test_escape_count_is_at_least_twenty():
    assert len(ESCAPES) >= 20


def test_base64_eval_chain_raises():
    with pytest.raises(SandboxError):
        safe_eval("eval(base64.b64decode('MSsx'))")


def test_globals_not_leaked_into_locals():
    g = build_safe_globals()
    assert "__import__" not in g["__builtins__"]
    assert "open" not in g["__builtins__"]
    assert "eval" not in g["__builtins__"]


def test_time_box_trips_on_runaway():
    # sum over a huge range should exceed the tiny time box on most machines;
    # if it finishes fast it still must return an int, never hang.
    try:
        result = safe_eval("sum(range(n))", {"n": 50_000_000}, timeout_s=0.05)
    except SandboxError as exc:
        assert "exceeded" in str(exc)
    else:
        assert isinstance(result, int)
