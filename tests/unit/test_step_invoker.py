import pytest

from speclang.ast import StepBodyPy, StepBodyText, StepDecl, TypeField, TypeRef
from speclang.engine.step_invoker import StepInvokeError, invoke_step


def _step(inputs, outputs, body):
    return StepDecl(
        name="s",
        inputs=[TypeField(name=n, type=t) for n, t in inputs],
        outputs=[TypeField(name=n, type=t) for n, t in outputs],
        body=body,
    )


def test_py_body_single_output():
    step = _step([("n", TypeRef.NUMBER)], [("r", TypeRef.NUMBER)], StepBodyPy(body="n + 1"))
    assert invoke_step(step, {"n": 4}) == 5


def test_py_body_multi_output_dict():
    step = _step(
        [],
        [("a", TypeRef.NUMBER), ("b", TypeRef.STRING)],
        StepBodyPy(body="{'a': 1, 'b': 'x'}"),
    )
    assert invoke_step(step, {}) == {"a": 1, "b": "x"}


def test_text_body_string():
    step = _step([], [("r", TypeRef.STRING)], StepBodyText(body="hello"))
    assert invoke_step(step, {}) == "hello"


def test_text_body_non_string_output_rejected():
    step = _step([], [("r", TypeRef.LIST)], StepBodyText(body="hello"))
    with pytest.raises(StepInvokeError, match="text body returns string"):
        invoke_step(step, {})


def test_missing_input_rejected():
    step = _step([("n", TypeRef.NUMBER)], [("r", TypeRef.NUMBER)], StepBodyPy(body="n"))
    with pytest.raises(StepInvokeError, match="missing input"):
        invoke_step(step, {})


def test_wrong_input_type_rejected():
    step = _step([("n", TypeRef.NUMBER)], [("r", TypeRef.NUMBER)], StepBodyPy(body="n"))
    with pytest.raises(StepInvokeError, match="expected number"):
        invoke_step(step, {"n": "not a number"})


def test_bool_is_not_number():
    step = _step([("n", TypeRef.NUMBER)], [("r", TypeRef.NUMBER)], StepBodyPy(body="n"))
    with pytest.raises(StepInvokeError):
        invoke_step(step, {"n": True})


def test_extra_input_rejected():
    step = _step([], [("r", TypeRef.NUMBER)], StepBodyPy(body="1"))
    with pytest.raises(StepInvokeError, match="extra inputs"):
        invoke_step(step, {"x": 1})


def test_output_type_violation_rejected():
    step = _step([], [("r", TypeRef.NUMBER)], StepBodyPy(body="[1, 2]"))
    with pytest.raises(StepInvokeError, match="expected number"):
        invoke_step(step, {})


def test_multi_output_missing_key_rejected():
    step = _step([], [("a", TypeRef.NUMBER), ("b", TypeRef.NUMBER)], StepBodyPy(body="{'a': 1}"))
    with pytest.raises(StepInvokeError, match="missing output"):
        invoke_step(step, {})


def test_multi_output_non_dict_rejected():
    step = _step([], [("a", TypeRef.NUMBER), ("b", TypeRef.NUMBER)], StepBodyPy(body="[1, 2]"))
    with pytest.raises(StepInvokeError, match="must produce dict"):
        invoke_step(step, {})


def test_sandbox_error_wrapped():
    step = _step([], [("r", TypeRef.NUMBER)], StepBodyPy(body="__import__('os')"))
    with pytest.raises(StepInvokeError):
        invoke_step(step, {})
