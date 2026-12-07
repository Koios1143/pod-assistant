import pytest

from pod_assistant.calc import answer


@pytest.mark.parametrize("text, out", [
    ("123 乘以 456 是多少", "123 × 456 = 56,088"), ("2 的 10 次方", "2 ^ 10 = 1024"), ("算一下 3.5 + 2", "3.5 + 2 = 5.5"),
    ("(1+2)*3=?", "(1 + 2) × 3 = 9"), ("5 - 8 等於多少", "5 - 8 = -3"), ("10 除以 0", "不能除以 0。"), ("1/3", "1 ÷ 3 = 0.3333333333"), ("-3 * 2", "-3 × 2 = -6"),
])
def test_arithmetic(text, out):
    assert answer(text) == out


@pytest.mark.parametrize("text", ["100 公里是幾英里", "今天幾號", "iPhone 15 多少錢", "2**100000", "__import__('os')", "3", "十分鐘後叫我"])
def test_not_arithmetic(text):
    assert answer(text) is None
