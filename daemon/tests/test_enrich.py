import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from conftest import ANSWER, COMMAND, mutate, simp

from pod_assistant import cli, enrich, index, lint, overlay

NOW = datetime(2026, 10, 19, tzinfo=timezone.utc)


def imported(text: str, id: str, summary: str) -> str:
    text = mutate(text, 'trust   = "curated"', 'trust   = "imported"')
    text = mutate(text, 'type = "manual"', 'type = "tldr"')
    text = text.replace(text.split("\n")[1], f'id      = "{id}"', 1)
    return text.replace(text.split("\n")[4], f'summary = "{summary}"', 1)


@pytest.fixture
def dirs() -> overlay.OverlayDirs:
    d = overlay.OverlayDirs.for_root(lint.find_repo_root())
    assert d.recipes.is_relative_to(os.environ["POD_PRIVATE_DATA"])
    return d


@pytest.fixture
def corpus(dirs):
    files = {
        "tldr/tar/list.toml": imported(COMMAND, "tldr/tar/list", "List the contents of a tar file"),
        "tldr/tar/create.toml": imported(COMMAND, "tldr/tar/create", "Create an archive"),
        "hyprland/shot.toml": imported(ANSWER, "hyprland-bind/shot", "截圖的快捷鍵"),
    }
    for rel, text in files.items():
        path = dirs.recipes / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return files


def loaded(dirs):
    return lint.load_files(lint.toml_files([dirs.recipes])).loaded


def reply(data: dict, finish: str = "stop") -> dict:
    return {
        "choices": [{"message": {"content": json.dumps(data, ensure_ascii=False)}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 400, "completion_tokens": 150},
    }


GOOD = {
    "title": "列出 tar 內容",
    "summary": "列出封存檔裡的文件",
    "examples": ["這個 tar 裡面有什麼", "幫我看壓縮包的" + simp("默認") + "內容", "list the files", "列出 tar 內容", "轉檔", "x" * 50 + "很長"],
    "keywords": ["打包", "convert", "打包", "信息"],
}


class FakeModel:
    def __init__(self, data: dict = GOOD, fail: set[str] = frozenset()):
        self.data = data
        self.fail = fail
        self.calls: list[dict] = []

    def __call__(self, body: dict) -> dict:
        self.calls.append(body)
        if any(f in body["messages"][1]["content"] for f in self.fail):
            raise OSError("connection refused")
        return reply(self.data)


def run_all(dirs, model, **kw):
    p = enrich.plan(loaded(dirs), dirs, **kw)
    return p, list(enrich.run(p.todo, model, "fake", workers=2, now=lambda: NOW))


def test_enriched_fields_reach_the_router_in_taiwanese_and_filtered(dirs, corpus):
    run_all(dirs, FakeModel())
    by_id = {r.id: r for r in index.router_corpus(lint.find_repo_root(), enriched=True)}
    r = by_id["tldr/tar/list"]
    assert r.title == "列出 tar 內容"
    assert r.summary == "列出封存檔裡的檔案"
    generated = r.match.examples[len(r.match.examples) - 2 :]
    assert generated == ["這個 tar 裡面有什麼", "幫我看壓縮包的預設內容"]
    assert "List the contents of a tar file" in r.match.examples
    assert r.match.keywords[-2:] == ["打包", "資訊"]
    assert r.run == by_id["tldr/tar/create"].run


def test_human_chinese_title_is_not_rewritten(dirs, corpus):
    model = FakeModel()
    run_all(dirs, model, sources=["hyprland"])
    schema = model.calls[0]["response_format"]["json_schema"]["schema"]
    assert "title" not in schema["properties"]
    (r,) = [r for r in index.router_corpus(lint.find_repo_root(), enriched=True) if r.id == "hyprland-bind/shot"]
    assert r.title == "示範回答" and r.summary == "截圖的快捷鍵"


def test_rerun_is_a_no_op_and_a_changed_recipe_is_redone_alone(dirs, corpus):
    first, done = run_all(dirs, FakeModel())
    assert len(done) == 3 and first.up_to_date == 0
    again, done = run_all(dirs, FakeModel())
    assert (len(again.todo), again.up_to_date, done) == (0, 3, [])

    path = dirs.recipes / "tldr/tar/create.toml"
    path.write_text(path.read_text().replace("Create an archive", "Create a tar archive"))
    model = FakeModel()
    third, done = run_all(dirs, model)
    assert [d.job.recipe.id for d in done] == ["tldr/tar/create"]
    assert third.up_to_date == 2


def test_failures_write_nothing_and_are_retried(dirs, corpus):
    _, done = run_all(dirs, FakeModel(fail={"Create an archive"}))
    assert [d.job.recipe.id for d in done if d.error] == ["tldr/tar/create"]
    assert not (dirs.enrich / "tldr/tar/create.toml").exists()
    p = enrich.plan(loaded(dirs), dirs)
    assert [j.recipe.id for j in p.todo] == ["tldr/tar/create"]


def test_truncated_or_malformed_output_is_a_failure(dirs, corpus):
    job = enrich.plan(loaded(dirs), dirs).todo[0]
    assert enrich.generate(job, lambda b: reply(GOOD, "length"), "fake", lambda: NOW).error
    bad = {"choices": [{"message": {"content": "我覺得"}, "finish_reason": "stop"}]}
    assert enrich.generate(job, lambda b: bad, "fake", lambda: NOW).error


def test_stops_sending_after_consecutive_failures(dirs, corpus):
    model = FakeModel(fail={"標題"})
    p = enrich.plan(loaded(dirs), dirs)
    done = list(enrich.run(p.todo, model, "fake", workers=1, now=lambda: NOW, max_consecutive_errors=2))
    assert len(done) == 2 and len(model.calls) == 2


def test_interrupted_run_keeps_finished_overlays(dirs, corpus):
    p = enrich.plan(loaded(dirs), dirs)
    for _ in enrich.run(p.todo, FakeModel(), "fake", workers=1, now=lambda: NOW):
        break
    after = enrich.plan(loaded(dirs), dirs)
    assert after.up_to_date == 1 and len(after.todo) == 2


def test_plan_filters_by_source_ids_and_limit(dirs, corpus):
    assert [j.recipe.id for j in enrich.plan(loaded(dirs), dirs, sources=["hyprland"]).todo] == ["hyprland-bind/shot"]
    assert [j.recipe.id for j in enrich.plan(loaded(dirs), dirs, ids=["tldr/tar/list"]).todo] == ["tldr/tar/list"]
    assert len(enrich.plan(loaded(dirs), dirs, limit=1).todo) == 1


def test_s2twp_keeps_words_taiwan_already_uses():
    assert enrich.to_taiwan(simp("默認 信息 文件")) == "預設 資訊 檔案"
    assert enrich.to_taiwan("清單項目 說明文件") == "清單項目 說明文件"
    assert enrich.to_taiwan("有什麼參數 把兩個檔案連接起來 列出這種類型的檔案") == "有什麼參數 把兩個檔案連接起來 列出這種類型的檔案"
    assert enrich.to_taiwan("列出目前的會話") == "列出目前的工作階段"


def power_supplies(tmp_path: Path, **supplies: tuple[str, str | None]) -> Path:
    for name, (kind, online) in supplies.items():
        d = tmp_path / name
        d.mkdir(parents=True)
        (d / "type").write_text(kind + "\n")
        if online is not None:
            (d / "online").write_text(online + "\n")
    return tmp_path


def test_ac_power(tmp_path):
    assert enrich.on_ac_power(power_supplies(tmp_path / "a", ACAD=("Mains", "1"), BAT1=("Battery", None)))
    assert not enrich.on_ac_power(power_supplies(tmp_path / "b", ACAD=("Mains", "0"), BAT1=("Battery", None)))
    assert enrich.on_ac_power(power_supplies(tmp_path / "c"))


def test_cli_refuses_on_battery_unless_forced(dirs, corpus, monkeypatch, capsys):
    monkeypatch.setattr(enrich, "on_ac_power", lambda: False)
    model = FakeModel()
    monkeypatch.setattr(enrich, "http_transport", lambda url: model)
    assert cli.main(["enrich"]) == 3
    assert model.calls == []
    assert cli.main(["enrich", "--force", "--workers", "1"]) == 0
    assert len(model.calls) == 3
    assert "寫入 3 份" in capsys.readouterr().out


def test_taiwan_text_keeps_line_breaks_and_taiwanese_words():
    assert enrich.taiwan_text(simp("默認\n  權限")) == "預設\n  權限"
    assert enrich.to_taiwan("台北的權限") == "台北的權限"


@pytest.mark.parametrize("text, taiwan", [
    ("Pacman 是 Arch Linux 的核心包管理器", "Pacman 是 Arch Linux 的核心套件管理程式"),
    ("進程佔用太多記憶體", "行程佔用太多記憶體"),
    ("網卡驅動", "網路卡驅動"),
    ("構建失敗", "建置失敗"),
    ("處理程序", "處理程序"),
    ("安裝程序", "安裝程式"),
    ("殭屍進程未被父進程回收", "殭屍行程未被父行程回收"),
    ("檢查當前流量與連線程式", "檢查當前流量與連線程式"),
    (simp("多線程程序"), "多執行緒程式"),
    (simp("以擴展可用的內存空間"), "以擴充可用的記憶體空間"),  # #174
    (simp("全局快捷鍵"), "全域快捷鍵"),
    (simp("安裝瀏覽器擴展"), "安裝瀏覽器擴充套件"),
    (simp("從眷村飲食擴展為日常早餐"), "從眷村飲食擴充為日常早餐"),  # #199
    (simp("閒置後會自動卸載"), "閒置後會自動卸載"), (simp("卸載模型"), "卸載模型"), (simp("卸載軟件"), "解除安裝軟體"),  # #209
])
def test_mainland_terms_s2twp_misses(text, taiwan):
    assert enrich.taiwan_text(text) == taiwan


@pytest.mark.parametrize("text", ["還是只想要一句話", "還是只要一句", "就是只有這樣"])
def test_shi_zhi_is_not_turned_into_the_measure_word(text):
    """2026-12-08 #83：s2twp 把「還是只想要」轉成「還是隻想要」。"""
    assert enrich.taiwan_text(text) == text


@pytest.mark.parametrize("text, taiwan", [("滑鼠遊標大小", "滑鼠游標大小"), ("Hyprland 窗體管理器", "Hyprland 視窗管理器"), ("旅遊標準", "旅遊標準")])
def test_cursor_and_window_manager(text, taiwan):
    assert enrich.taiwan_text(text) == taiwan


def test_mainland_words_from_page_summaries_become_taiwanese():
    """#269：read_webpage 的摘要「Linux 分發版」「包管理倉」，404 的「無法訪問」。"""
    out = enrich.to_taiwan(simp("輕量的 Linux 分發版，社區的包管理倉，目前無法訪問，按回車鍵"))
    assert out == "輕量的 Linux 發行版，社群的套件庫，目前無法連上，按 Enter 鍵"


def test_protocol_and_distribution_words_are_taiwanese():
    assert enrich.to_taiwan(simp("Wayland 是一種顯示服務器協議，概率分布")) == "Wayland 是一種顯示伺服器協定，機率分布"


def test_only_text_with_simplified_characters_is_converted():
    """#286：送出前的最後一關。繁體原樣不動（s2twp 會把「項目」換成「專案」），有簡體字才轉。"""
    assert enrich.no_simplified("這個項目的設定") == "這個項目的設定"
    assert enrich.no_simplified(simp("這個程序的設置")) == "這個程式的設定"


def test_math_function_words_are_taiwanese():
    """#287：數學裡台灣說「損失函數」「局部極小值」，不是程式的「函式」、s2twp 的「區域性」。"""
    assert enrich.to_taiwan(simp("最小化損失函數，逼近局部極小值")) == "最小化損失函數，逼近局部極小值"


def test_function_is_hanshu_in_math_and_hanshi_in_code():
    """#293：「sin 函式」——數學裡台灣說函數；程式裡說函式。"""
    assert enrich.to_taiwan(simp("sin 函數是一條週期性的波形")) == "sin 函數是一條週期性的波形"
    assert enrich.to_taiwan(simp("Python 的 len 函數回傳長度")) == "Python 的 len 函式回傳長度"


def test_cycle_is_loop_only_in_code():
    """#309：s2twp 把「惡性循環」「循環播放」也換成程式的「迴圈」。"""
    assert enrich.to_taiwan(simp("惡性循環、血液循環、循環播放")) == "惡性循環、血液循環、循環播放"
    assert enrich.to_taiwan(simp("for 循環")) == "for 迴圈"


def test_people_and_documents_keep_their_everyday_words():
    """#310：「交往對象」→「交往物件」、「說明文件」→「說明檔案」、「我支持你」→「我支援你」。程式的用法不變。"""
    assert enrich.to_taiwan(simp("交往對象、研究對象")) == "交往對象、研究對象"
    assert enrich.to_taiwan(simp("請看說明文件")) == "請看說明文件"
    assert enrich.to_taiwan(simp("我支持你")) == "我支持你"
    assert enrich.to_taiwan(simp("對象導向、打開文件")) == "物件導向、開啟檔案"


def test_le_is_not_turned_into_liao():
    """#319：s2twp 把「明白了如何」換成「明白瞭如何」；「瞭」只留在瞭解、明瞭這類詞裡。"""
    from conftest import simp
    out = enrich.taiwan_text(simp("他明白了如何做，也了解了原因，一目了然"))
    assert "明白了如何" in out and "瞭如何" not in out
    assert enrich.taiwan_text("明瞭、瞭望") == "明瞭、瞭望"
