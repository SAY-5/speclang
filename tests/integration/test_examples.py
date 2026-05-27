import json
from pathlib import Path

import pytest

from speclang.engine import Runner
from speclang.parser import parse
from speclang.validator import ModuleResolver, validate

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
GOLDEN = EXAMPLES / "golden"

CASES = [
    ("etl.spec", "daily_etl", {"count": 3}, "etl.daily_etl.json"),
    ("stats.spec", "describe", {"text": "a 1 b -2 c 3"}, "stats.describe.json"),
    ("pipeline.spec", "combine", {"n": 3}, "pipeline.combine.json"),
]


@pytest.mark.parametrize("spec, proc, args, golden", CASES)
def test_example_matches_golden(spec, proc, args, golden):
    module = parse((EXAMPLES / spec).read_text(encoding="utf-8"))
    resolver = ModuleResolver([str(EXAMPLES)])
    validate(module, resolver)
    runner = Runner(module, resolver=resolver)
    result = runner.run(proc, **args)
    expected = json.loads((GOLDEN / golden).read_text(encoding="utf-8"))
    assert result == expected


@pytest.mark.parametrize("spec, _proc, _args, _golden", CASES)
def test_all_examples_validate(spec, _proc, _args, _golden):
    module = parse((EXAMPLES / spec).read_text(encoding="utf-8"))
    validate(module, ModuleResolver([str(EXAMPLES)]))
