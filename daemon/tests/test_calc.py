import pytest

from pod_assistant import calc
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


@pytest.mark.parametrize("text, out", [
    ("幫我算 15% 的小費，帳單 820 元", "820 的 15% = 123，加起來 943"),
    ("820 的 15% 是多少", "820 的 15% = 123"),
    ("百分之二十的 500", "500 的 20% = 100"),
    ("1200 打 75 折", "1200 打 75 折 = 900（省 300）"),
    ("1000 打八五折", "1000 打八五折 = 850（省 150）"),
])
def test_percent_and_discount(text, out):
    assert calc.percent(text) == out


@pytest.mark.parametrize("text", ["電池 80% 了", "螢幕亮度 70%", "音量調到 50%", "3 個 50%"])
def test_status_sentences_with_a_percent_are_not_calculations(text):
    assert calc.percent(text) is None


def test_common_math_functions_are_answered_by_the_rule():
    """#287：「log2 1024 是多少」交給模型查網路 5.6 秒。"""
    assert calc.functions("log2 1024 是多少") == "log₂(1024) = 10"
    assert calc.functions("log 1000") == "log₁₀(1000) = 3"
    assert calc.functions("根號 2 是多少") == "√2 ≈ 1.41421"
    assert calc.functions("sin 30 度") == "sin(30°) = 0.5"
    assert calc.functions("10 的階乘") == "10! = 3,628,800"
    assert calc.functions("log2 0") == "對數只對正數有定義。"
    assert calc.functions("我的 log 在哪") is None


def test_data_sizes_convert_and_explain_1000_and_1024():
    """#326：「1TB 等於幾 GB」交給模型 11.2 秒，答 1024 GB。"""
    from pod_assistant import calc
    out = calc.convert("1TB 等於幾 GB")
    assert out.startswith("1 TB = 1000 GB") and "931.3 GiB" in out
    assert calc.convert("1 TB 是多少 GiB") == "1 TB ≈ 931.3 GiB"
    assert calc.convert("2048 MB 是幾 GB").startswith("2048 MB = 2.048 GB")
    assert calc.convert("100 公里是幾英里") == "100 公里 ≈ 62.14 英里"
