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


@pytest.mark.parametrize("text, n", [("三十", 30), ("一百", 100), ("十五", 15), ("二十五", 25), ("一半", 50), ("三三", None), ("一點", None)])
def test_cjk_int(text, n):
    from pod_assistant.slots import cjk_int
    assert cjk_int(text) == n


@pytest.mark.parametrize("text, n", [
    ("亮度調到三十", 30), ("把音量設成一半", 50), ("聲音開到百分之四十", 40), ("音量調成二十趴", 20),
    ("螢幕調暗一點", None), ("音量調到一點點", None), ("音量 30", 30),
])
def test_int_slot_from_chinese_numerals_after_a_verb(text, n):
    from pod_assistant.slots import from_sentence
    got = from_sentence({"level": IntSlot(type="int")}, text, {})
    assert got.get("level") == n


def test_int_answer_accepts_chinese_numerals(tmp_path):
    from pod_assistant.slots import parse_value
    assert parse_value(IntSlot(type="int"), "四十", tmp_path) == 40 and parse_value(IntSlot(type="int"), "百分之六十", tmp_path) == 60


@pytest.mark.parametrize("text, value", [("有沒有裝 ffmpeg", "ffmpeg"), ("linux-zen 是哪一版", "linux-zen"), ("ffmpeg 跟 sox 有裝嗎", None), ("有沒有裝影音轉檔的", None)])
def test_a_patterned_string_slot_takes_the_one_matching_word(text, value):
    from pod_assistant.slots import from_sentence
    slot = StringSlot(type="string", pattern="[A-Za-z0-9@._+-]+")
    assert from_sentence({"package": slot}, text, {}).get("package") == value


@pytest.mark.parametrize("text, term, kind", [
    ("幫我找一個叫 report 的 pdf", "report", "pdf"), ("找出所有 mp4", None, "mp4"), ("找檔名有 hw3 的檔案", "hw3", None),
])
def test_a_word_taken_by_an_enum_is_not_also_the_string_value(text, term, kind):
    """2026-12-08 #168：「叫 report 的 pdf」兩個英文詞 → term 沒填；「所有 mp4」→ term 也是 mp4。"""
    from pod_assistant.slots import from_sentence
    slots = {"term": StringSlot(type="string", pattern="[A-Za-z0-9._-]+"), "kind": EnumSlot(type="enum", choices=["pdf", "mp4"])}
    got = from_sentence(slots, text, {})
    assert (got.get("term"), got.get("kind")) == (term, kind)


@pytest.mark.asyncio
async def test_a_question_while_waiting_for_a_value_is_a_new_request(tmp_path):
    """2026-12-08 #97：gs 問 output.pdf，下一句「1 美元等於幾台幣」被當成檔名。"""
    from test_brain import DIRECT, FakeExecutor, Harness, say_of, texts
    gs = """schema = 1
id = "tldr/gs/merge"
kind = "command"
title = "gs：合併 PDF"
summary = "merge pdf"
trust = "imported"
[source]
type = "tldr"
[match]
examples = ["合併 pdf"]
keywords = ["pdf"]
[slots.output]
type = "string"
required = true
ask = "請提供 output.pdf"
[run]
argv = ["gs", "-sOutputFile={output}"]
[risk]
level = "write"
"""
    h = Harness(tmp_path, FakeExecutor(), DIRECT, texts=[gs])
    asked = say_of(await h.query("合併 pdf"))
    assert texts(asked)[-1].startswith("query:")
    again = say_of(await h.query("1 美元等於幾台幣"))
    assert any("放下那個問題" in t for t in texts(again))


def test_an_optional_enum_value_the_sentence_never_said_is_dropped(tmp_path):
    from pod_assistant.recipe import EnumSlot
    from pod_assistant.slots import accept
    slots = {"kind": EnumSlot(type="enum", choices=["pdf", "zip"])}
    got, dropped = accept(slots, {"kind": "pdf"}, tmp_path, ["下載資料夾有幾個檔案"])
    assert got == {} and "kind" in dropped
    got, _ = accept(slots, {"kind": "pdf"}, tmp_path, ["最近下載的 PDF"])
    assert got == {"kind": "pdf"}


@pytest.mark.parametrize("text, n", [("換到工作區五", 5), ("跳到第三個桌面", 3), ("音量調到五十", 50)])
def test_a_chinese_number_after_a_noun_is_read(text, n):
    # #132：「換到工作區五」問「要切到第幾個工作區？」
    from pod_assistant.recipe import IntSlot
    from pod_assistant.slots import prefill
    slots = {"n": IntSlot(type="int", required=True, ask="幾？")}
    assert prefill(slots, {}, text, {})[0].get("n") == n


def test_a_path_default_of_tilde_is_the_home_directory():
    """2026-12-08 #185：make-dir 的 parent 預設 ~，提案變成 mkdir -- '~/test'。"""
    import os
    from pod_assistant.slots import apply_defaults
    slots = {"parent": PathSlot(type="path", default="~"), "out": PathSlot(type="path", default="~/x/{parent|name}")}
    got = apply_defaults(slots, {})
    assert got["parent"] == os.path.expanduser("~") and not got["out"].startswith("~")


def test_a_word_taken_by_a_path_slot_is_not_also_the_string_value(tmp_path):
    """#185：「在 Downloads 裡開一個 notes 資料夾」→ parent=~/Downloads、name=notes（之前兩個英文詞 → name 沒填、改問）。"""
    from pod_assistant.slots import from_sentence
    (tmp_path / "Downloads").mkdir()
    slots = {"name": StringSlot(type="string", pattern="[^/\\s]+"), "parent": PathSlot(type="path", default="~")}
    got = from_sentence(slots, "在 Downloads 裡開一個 notes 資料夾", {"window.cwd": str(tmp_path)})
    assert got == {"parent": str(tmp_path / "Downloads"), "name": "notes"}


def test_a_required_enum_value_the_sentence_never_mentions_is_dropped(tmp_path):
    """2026-12-08 #189：「整理下載資料夾」被判斷填成 kind=pdf、to=文件，直接提案搬檔案。"""
    from pod_assistant.recipe import EnumSlot
    from pod_assistant.slots import accept
    slots = {"kind": EnumSlot(type="enum", required=True, choices=["pdf", "jpg"]), "to": EnumSlot(type="enum", required=True, choices=["文件", "圖片"])}
    ok, dropped = accept(slots, {"kind": "pdf", "to": "文件"}, tmp_path, ["整理下載資料夾"])
    assert ok == {} and set(dropped) == {"kind", "to"}
    ok, _ = accept(slots, {"kind": "pdf", "to": "文件"}, tmp_path, ["把 pdf 搬到文件"])
    assert ok == {"kind": "pdf", "to": "文件"}


def test_a_bare_format_name_is_not_a_file_name(tmp_path):
    """2026-12-08 #194：「tar.gz 怎麼解壓縮」→ 判斷把 targz_file 填成「tar.gz」，提案 `tar xzf tar.gz`。"""
    from pod_assistant.slots import accept
    slots = {"targz_file": StringSlot(type="string"), "input": PathSlot(type="path")}
    ok, dropped = accept(slots, {"targz_file": "tar.gz", "input": ".zip"}, tmp_path, ["tar.gz 怎麼解壓縮 .zip"])
    assert ok == {} and set(dropped) == {"targz_file", "input"}
    (tmp_path / "backup.tar.gz").write_text("")
    ok, _ = accept(slots, {"targz_file": "backup.tar.gz"}, tmp_path, ["解壓縮 backup.tar.gz"])
    assert ok == {"targz_file": "backup.tar.gz"}


@pytest.mark.asyncio
async def test_a_new_request_while_waiting_for_a_free_text_value(tmp_path):
    """2026-12-08 #201：wifi-diagnose 問「是哪一個 WiFi？」，下一句「螢幕一直閃」被當成 SSID。
    沒有格式可驗的值：這句話單獨就直接對到別的 recipe 時，放下問題、當成新的要求。"""
    from test_brain import ALL, DIRECT, FakeExecutor, Harness, say_of, texts
    ask = """schema = 1
id = "demo-wifi"
kind = "command"
title = "wifi 診斷"
summary = "wifi"
trust = "curated"
[source]
type = "manual"
[match]
examples = ["wifi 連不上"]
keywords = ["wifi"]
[slots.ssid]
type = "string"
required = true
ask = "是哪一個 WiFi？"
[run]
argv = ["nmcli", "{ssid}"]
[risk]
level = "read"
"""
    h = Harness(tmp_path, FakeExecutor({"statuser": "ok\\n"}), DIRECT, texts=[*ALL, ask])
    asked = say_of(await h.query("wifi 連不上"))
    assert texts(asked)[-1] == "query:是哪一個 WiFi？"
    again = say_of(await h.query("看一下狀態"))
    assert any("放下那個問題" in t for t in texts(again)) and texts(again)[-1].startswith("report:ok")


@pytest.mark.asyncio
async def test_a_complaint_while_waiting_for_a_free_text_value_is_a_new_request(tmp_path):
    """#201：「螢幕一直閃」沒有對應的 recipe（NoMatch），但「一直」「閃」不會是 WiFi 名稱。"""
    from test_brain import DIRECT, FakeExecutor, Harness, say_of, texts
    ask = """schema = 1
id = "demo-wifi"
kind = "command"
title = "wifi 診斷"
summary = "wifi"
trust = "curated"
[source]
type = "manual"
[match]
examples = ["wifi 連不上"]
keywords = ["wifi"]
[slots.ssid]
type = "string"
required = true
ask = "是哪一個 WiFi？"
[run]
argv = ["nmcli", "{ssid}"]
[risk]
level = "read"
"""
    h = Harness(tmp_path, FakeExecutor(), DIRECT, texts=[ask])
    await h.query("wifi 連不上")
    again = say_of(await h.query("螢幕一直閃"))
    assert any("放下那個問題" in t for t in texts(again))
    h2 = Harness(tmp_path / "b", FakeExecutor(), DIRECT, texts=[ask])
    await h2.query("wifi 連不上")
    named = say_of(await h2.query("csie-5G"))
    assert not any("放下那個問題" in t for t in texts(named))


@pytest.mark.asyncio
async def test_chinese_names_of_user_folders_fill_path_slots(tmp_path, monkeypatch):
    from pod_assistant.recipe import PathSlot
    from pod_assistant.slots import could_be_answer, from_sentence, parse_value

    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".config").mkdir()
    (tmp_path / ".config/user-dirs.dirs").write_text('XDG_DOWNLOAD_DIR="$HOME/下載"\n')
    (tmp_path / "下載").mkdir()
    (tmp_path / "Documents").mkdir()
    slot = PathSlot(type="path", required=False, default="~")
    assert from_sentence({"dir": slot}, "下載資料夾佔多少空間", {}) == {"dir": str(tmp_path / "下載")}
    assert from_sentence({"dir": slot}, "文件的資料夾多大", {}) == {"dir": str(tmp_path / "Documents")}
    # 沒有「資料夾」的「下載」是動詞，不是資料夾
    assert from_sentence({"dir": slot}, "下載完的東西佔多少", {}) == {}
    assert parse_value(slot, "下載", tmp_path) == str(tmp_path / "下載")
    assert could_be_answer(PathSlot(type="path"), "文件資料夾", tmp_path)


@pytest.mark.asyncio
async def test_an_answer_that_mentions_one_choice_picks_it(tmp_path):
    from pod_assistant.recipe import EnumSlot
    from pod_assistant.slots import Invalid, parse_value

    slot = EnumSlot(type="enum", choices=["開", "關"])
    assert parse_value(slot, "開飛航模式", tmp_path) == "開"
    assert parse_value(slot, "關掉", tmp_path) == "關"
    assert isinstance(parse_value(slot, "開關", tmp_path), Invalid)  # 兩個都提到：不猜
    assert isinstance(parse_value(slot, "wifi 連不上", tmp_path), Invalid)


@pytest.mark.asyncio
async def test_switch_verbs_mark_a_new_request():
    from pod_assistant.brain import REQUEST_WORDS
    assert REQUEST_WORDS.search("無線網路關一下") and REQUEST_WORDS.search("打開藍牙")
    assert not REQUEST_WORDS.search("MyHome_5G")


@pytest.mark.asyncio
async def test_a_url_in_the_sentence_fills_a_url_slot():
    from pod_assistant.recipe import StringSlot
    from pod_assistant.slots import from_sentence
    slot = StringSlot(type="string", required=True, pattern=r"https?://[^\s]+")
    assert from_sentence({"url": slot}, "幫我把這個網址存起來 https://example.com/a?b=1", {}) == {"url": "https://example.com/a?b=1"}


def test_a_choice_inside_another_mentioned_choice_does_not_count():
    """#318：「螢幕縮放改成 1.25」同時含 1 和 1.25，原本兩個都算、不猜，就再問一次。"""
    from pod_assistant import slots
    assert slots.mentioned_choices(["1", "1.25", "1.5", "2"], "螢幕縮放改成 1.25") == ["1.25"]
    assert slots.mentioned_choices(["png", "jpg"], "png 還是 jpg") == ["png", "jpg"]
