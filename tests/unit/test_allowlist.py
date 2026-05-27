from speclang.sandbox import safe_eval
from speclang.sandbox.allowlist import build_safe_globals


def test_csv_to_string_roundtrip():
    out = safe_eval("csv.to_string(rows)", {"rows": [["a", "b"], ["c", "d"]]})
    assert out == "a,b\r\nc,d\r\n"


def test_csv_from_string():
    out = safe_eval("csv.from_string(text)", {"text": "a,b\nc,d\n"})
    assert out == [["a", "b"], ["c", "d"]]


def test_csv_write_rows_does_not_touch_disk():
    out = safe_eval("csv.write_rows(p, rows)", {"p": "/etc/evil", "rows": [[1], [2]]})
    assert out == 2


def test_build_safe_globals_extra_merged():
    g = build_safe_globals({"injected": 99})
    assert g["injected"] == 99
    assert "json" in g and "math" in g
