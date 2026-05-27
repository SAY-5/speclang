import pytest

from speclang.parser import parse
from speclang.validator import validate
from speclang.validator.module_resolver import ModuleResolver, ResolveError

LIB = 'module lib\nstep greet { inputs: { who: string } outputs: { msg: string } body: "hi" }\n'


def test_resolver_finds_and_loads(tmp_path):
    (tmp_path / "lib.spec").write_text(LIB, encoding="utf-8")
    resolver = ModuleResolver([str(tmp_path)])
    mod = resolver.load("lib")
    assert mod.name == "lib"
    assert "greet" in mod.step_map()


def test_resolver_caches(tmp_path):
    (tmp_path / "lib.spec").write_text(LIB, encoding="utf-8")
    resolver = ModuleResolver([str(tmp_path)])
    assert resolver.load("lib") is resolver.load("lib")


def test_resolver_missing_module(tmp_path):
    resolver = ModuleResolver([str(tmp_path)])
    with pytest.raises(ResolveError, match="not found"):
        resolver.load("nope")


def test_resolver_name_mismatch(tmp_path):
    (tmp_path / "lib.spec").write_text(
        'module other\nstep s { inputs: {} outputs: { r: string } body: "x" }', encoding="utf-8"
    )
    resolver = ModuleResolver([str(tmp_path)])
    with pytest.raises(ResolveError, match="declaring module"):
        resolver.load("lib")


def test_resolve_imports_for_module(tmp_path):
    (tmp_path / "lib.spec").write_text(LIB, encoding="utf-8")
    main = parse(
        "module app\n"
        "import lib\n"
        "procedure run(who: string) -> string { let m = greet(who=who); return m; }"
    )
    resolver = ModuleResolver([str(tmp_path)])
    imports = resolver.resolve_imports(main)
    assert "lib" in imports
    validate(main, resolver)


def test_resolver_env_default(monkeypatch, tmp_path):
    (tmp_path / "lib.spec").write_text(LIB, encoding="utf-8")
    monkeypatch.setenv("SPECLANG_PATH", str(tmp_path))
    resolver = ModuleResolver()
    assert resolver.load("lib").name == "lib"
