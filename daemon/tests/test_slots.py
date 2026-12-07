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


def test_an_input_path_must_exist_but_an_output_path_need_not(tmp_path):
    """2026-12-07 #53：「要轉哪個文件？」回答打錯的檔名時照收，到執行時才失敗。"""
    from pod_assistant.recipe import PathSlot
    from pod_assistant.slots import Invalid, parse_value
    inp = PathSlot(type="path")
    out = PathSlot(type="path", default="{input|stem}.pdf")
    assert isinstance(parse_value(inp, "nope.docx", tmp_path), Invalid)
    (tmp_path / "real.docx").write_text("x")
    assert parse_value(inp, "real.docx", tmp_path) == str(tmp_path / "real.docx")
    assert parse_value(out, "new.pdf", tmp_path) == str(tmp_path / "new.pdf")


def test_a_bare_existing_name_fills_the_only_input_path(tmp_path):
    """2026-12-07 #53：「幫我把 Downloads 資料夾壓縮起來」——沒有 / . ~ 的名稱、還有一個輸出檔 slot 時，原本都不填。"""
    from pod_assistant.recipe import PathSlot
    from pod_assistant.slots import from_sentence
    (tmp_path / "Downloads").mkdir()
    slots_ = {"input": PathSlot(type="path"), "output": PathSlot(type="path", default="{input}.tar.gz")}
    ctx = {"window.cwd": str(tmp_path)}
    assert from_sentence(slots_, "幫我把 Downloads 資料夾壓縮起來", ctx) == {"input": str(tmp_path / "Downloads")}
    assert from_sentence(slots_, "幫我把 Music 資料夾壓縮起來", ctx) == {}  # 不存在
