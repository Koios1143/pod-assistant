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


from pod_assistant.calc import convert  # noqa: E402


@pytest.mark.parametrize("text, out", [
    ("100 公里是幾英里", "100 公里 ≈ 62.14 英里"), ("5 磅是幾公斤", "5 磅 ≈ 2.268 公斤"),
    ("攝氏 30 度是華氏幾度", "攝氏 30 度 ≈ 華氏 86 度"), ("86°F 是幾度C", "華氏 86 度 ≈ 攝氏 30 度"), ("10 km 是多少 miles", "10 km ≈ 6.214 miles"),
])
def test_unit_conversion(text, out):
    assert convert(text) == out


@pytest.mark.parametrize("text", ["100 公里", "30 度是幾度", "2 公斤是幾公里", "十分鐘後叫我", "今天幾度"])
def test_not_a_conversion(text):
    assert convert(text) is None
