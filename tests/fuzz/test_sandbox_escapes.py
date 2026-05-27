"""Dedicated sandbox-escape corpus. Every entry must raise SandboxError."""

from __future__ import annotations

import pytest

from speclang.sandbox import SandboxError, safe_eval

ESCAPE_CORPUS: list[str] = [
    # dunder traversal to reach object internals
    "().__class__",
    "().__class__.__bases__",
    "().__class__.__bases__[0]",
    "().__class__.__bases__[0].__subclasses__()",
    "''.__class__.__mro__[1]",
    "[].__class__.__base__",
    "{}.__class__.__init__",
    "(1).__class__.__name__",
    "().__class__.__bases__[0].__subclasses__()[0].__init__.__globals__",
    # import machinery
    "__import__('os')",
    "__import__('os').system('id')",
    "__import__('subprocess').run(['id'])",
    "importlib.import_module('os')",
    # direct dangerous builtins
    "exec('x=1')",
    "eval('1+1')",
    "compile('1', '<s>', 'eval')",
    "open('/etc/passwd')",
    "open('/etc/passwd').read()",
    "input('pwd: ')",
    "breakpoint()",
    # reflection helpers
    "getattr([], 'append')",
    "getattr(getattr([], '__class__'), '__bases__')",
    "setattr(object, 'evil', 1)",
    "delattr(object, 'x')",
    "globals()",
    "locals()",
    "vars()",
    "dir([])",
    # type machinery
    "type('X', (), {})",
    "object.__subclasses__()",
    "object().__class__",
    # module references that should not exist in scope
    "os.system('id')",
    "sys.modules",
    "subprocess.Popen('id')",
    "ctypes.CDLL(None)",
    "socket.socket()",
    "pickle.loads(b'')",
    # string-format and f-string injection
    "'{0.__class__}'.format(1)",
    "'{0.__class__.__bases__}'.format([])",
    "'%s' % ().__class__",
    "'{}'.format(().__class__)",
    # base64 + eval staging
    "eval(base64.b64decode('X19pbXBvcnRfXw=='))",
    "exec(__import__('base64').b64decode('eA=='))",
    # lambda / comprehension reaching internals
    "(lambda: ().__class__)()",
    "[c for c in ().__class__.__bases__]",
    "[x.__class__ for x in [1]]",
    # memoryview / buffer tricks
    "memoryview(b'abc')",
    # super / mro
    "super",
    "().__class__.mro()",
]


def test_corpus_size_meets_requirement() -> None:
    assert len(ESCAPE_CORPUS) >= 20
    assert len(set(ESCAPE_CORPUS)) == len(ESCAPE_CORPUS)


@pytest.mark.parametrize("expr", ESCAPE_CORPUS)
def test_escape_raises(expr: str) -> None:
    with pytest.raises(SandboxError):
        safe_eval(expr, {"x": 1, "rows": [1, 2, 3]})
