import pytest

from pod_assistant.recipe import BoolSlot, EnumSlot, IntSlot, PathSlot, StringSlot
from pod_assistant.slots import could_be_answer


@pytest.mark.parametrize(
    ("slot", "text", "expected"),
    [
        (PathSlot(type="path", glob="*.svg"), "那改成截圖好了", False),
        (PathSlot(type="path", glob="*.svg"), "logo.svgg", True),
        (PathSlot(type="path", glob="*.svg"), "在 ~/Downloads 裡", True),
        (IntSlot(type="int"), "不用了換一個做法", False),
        (IntSlot(type="int"), "大概 512", True),
        (IntSlot(type="int"), "五百", True),
        (EnumSlot(type="enum", choices=["a", "b"]), "完全無關的一句話", True),
        (BoolSlot(type="bool"), "完全無關的一句話", True),
        (StringSlot(type="string"), "完全無關的一句話", True),
    ],
)
def test_only_answers_that_cannot_be_the_value_escape(slot, text, expected, tmp_path):
    assert could_be_answer(slot, text, tmp_path) is expected


def test_a_bare_name_that_exists_under_the_cwd_is_a_path_answer(tmp_path):
    (tmp_path / "Downloads").mkdir()
    (tmp_path / "桌面").mkdir()
    slot = PathSlot(type="path", glob="*.svg")
    assert could_be_answer(slot, "Downloads", tmp_path)
    assert could_be_answer(slot, "桌面", tmp_path)
    assert not could_be_answer(slot, "下載區", tmp_path)
