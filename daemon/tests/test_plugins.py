import json
from pathlib import Path

import pytest
from test_brain import FakeExecutor

from pod_assistant import agent, lint, plugins, tools
from pod_assistant.executor import Result
from pod_assistant.protocol import Indicator, parse_line, serialize

MANIFEST = """
schema  = 1
name    = "{name}"
title   = "測試"
summary = "測試用"
capabilities = {caps}

[[tools]]
name              = "{tool}"
description       = "查東西"
param             = "query"
param_description = "要查什麼"
argv              = ["python3", "-I", "{{plugin}}/run.py", "{{query}}"]
"""


def write(base: Path, name: str, caps: str = '["network"]', tool: str = "web_lookup", text: str | None = None) -> Path:
    d = base / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "plugin.toml").write_text(text or MANIFEST.format(name=name, caps=caps, tool=tool), encoding="utf-8")
    return d


def toolbox(tmp_path: Path, executor: FakeExecutor, extra) -> tools.Toolbox:
    async def search(q, k):
        return []
    return tools.Toolbox(search, executor, home=tmp_path, extra=extra)


def test_repo_plugins_load_without_problems():
    root = lint.find_repo_root()
    found, problems = plugins.discover([root / "plugins"])
    assert problems == []
    web = {p.name: p for p in found}["web-search"]
    assert web.indicator == "network"
    assert {t.name for t in web.manifest.tools} == {"web_search", "read_webpage", "wikipedia_summary"}


def test_all_plugins_are_enabled_unless_the_config_disables_them(tmp_path):
    root, private = tmp_path / "repo", tmp_path / "private"
    write(root / "plugins", "a", tool="tool_a")
    write(root / "plugins", "b", tool="tool_b")
    assert {p.name for p in plugins.enabled(root, private)} == {"a", "b"}
    private.mkdir()
    (private / "config.toml").write_text('[plugins]\ndisabled = ["b"]\n', encoding="utf-8")
    assert {p.name for p in plugins.enabled(root, private)} == {"a"}


def test_private_plugin_overrides_the_repo_one(tmp_path):
    write(tmp_path / "repo", "a", tool="from_repo")
    write(tmp_path / "private", "a", tool="from_private")
    [p], _ = plugins.discover([tmp_path / "repo", tmp_path / "private"])
    assert p.manifest.tools[0].name == "from_private"


def test_bad_manifests_are_reported_not_loaded(tmp_path):
    write(tmp_path, "spliced", text=MANIFEST.format(name="spliced", caps="[]", tool="t_one").replace('"{query}"', '"--q={query}"'))
    write(tmp_path, "unknown", text=MANIFEST.format(name="unknown", caps="[]", tool="t_two").replace('"{query}"', '"{other}"'))
    write(tmp_path, "renamed", text=MANIFEST.format(name="not-the-dir", caps="[]", tool="t_three"))
    write(tmp_path, "cap", caps='["telepathy"]')
    found, problems = plugins.discover([tmp_path])
    assert found == []
    assert {p.path.parent.name for p in problems} == {"spliced", "unknown", "renamed", "cap"}


def test_the_value_is_one_argv_element_never_spliced_or_shelled(tmp_path):
    d = write(tmp_path, "a")
    [p], _ = plugins.discover([tmp_path])
    value = "x; rm -rf ~ $(id) --flag"
    assert plugins.render_argv(p.manifest.tools[0], d, value) == ("python3", "-I", f"{d}/run.py", value)


@pytest.mark.asyncio
async def test_network_tool_shows_the_indicator_around_the_run(tmp_path):
    write(tmp_path, "a")
    [p], _ = plugins.discover([tmp_path])
    ex = FakeExecutor({"python3": "結果一\n"})
    box = toolbox(tmp_path, ex, plugins.plugin_tools([p]))
    seen = []

    async def indicate(kind, on):
        seen.append((kind, on, len(ex.calls)))
    box.indicate = indicate
    result = await box.call("web_lookup", json.dumps({"query": "kernel"}), tools.Asked("kernel", {}))
    assert result == tools.ToolResult("結果一", True)
    assert seen == [("network", True, 0), ("network", False, 1)]


@pytest.mark.asyncio
async def test_failures_turn_off_the_indicator_and_report_stderr(tmp_path):
    write(tmp_path, "a")
    [p], _ = plugins.discover([tmp_path])
    box = toolbox(tmp_path, FakeExecutor({"python3": Result(5, "", "被拒絕\n")}), plugins.plugin_tools([p]))
    seen = []

    async def indicate(kind, on):
        seen.append(on)
    box.indicate = indicate
    result = await box.call("web_lookup", json.dumps({"query": "x"}), tools.Asked("x", {}))
    assert not result.ok and "exit 5" in result.text and "被拒絕" in result.text
    assert seen == [True, False]


def test_plugin_tools_cannot_take_a_builtin_name(tmp_path):
    write(tmp_path, "a", tool="tldr")
    [p], _ = plugins.discover([tmp_path])
    assert plugins.plugin_tools([p]) == []


def test_web_rules_only_when_web_search_is_there(tmp_path):
    root = lint.find_repo_root()
    web = plugins.plugin_tools(plugins.discover([root / "plugins"])[0])
    with_web = agent.Agent(toolbox(tmp_path, FakeExecutor(), web))
    without = agent.Agent(toolbox(tmp_path, FakeExecutor(), []))
    assert "web_search" in with_web.system and "web_search" in with_web.final
    assert "web_search" not in without.system and without.final == agent.FINAL
    assert "Pod 查不到最新版" in without.system


def test_indicator_round_trips_on_the_wire():
    msg = Indicator(kind="network", on=True)
    assert parse_line(serialize(msg)) == msg


def test_failed_web_lookups_are_spelled_out_for_the_final_step():
    from pod_assistant.fallback import ToolCall
    ok = ToolCall("web_search", "{}", 100, 1.0, True)
    failed = ToolCall("web_search", "{}", 40, 1.0, False)
    other = ToolCall("tldr", "{}", 40, 1.0, True)
    assert agent._only_failed_web([failed, other])
    assert not agent._only_failed_web([failed, ok])
    assert not agent._only_failed_web([other])


WEATHER = """
schema  = 1
name    = "{name}"
title   = "天氣"
summary = "測試"
capabilities = ["network"]

[[tools]]
name              = "weather_x"
description       = "查天氣"
param             = "place"
param_description = "地點，照使用者說的寫"
argv              = ["python3", "{{place}}"]
grounded          = true
default_setting   = "city"
"""


@pytest.mark.asyncio
async def test_a_grounded_value_must_come_from_the_user_or_the_config(tmp_path):
    root, private = tmp_path / "repo", tmp_path / "private"
    write(root / "plugins", "wx", text=WEATHER.format(name="wx"))
    ex = FakeExecutor({"python3": "晴\n"})
    box = toolbox(tmp_path, ex, plugins.plugin_tools(plugins.enabled(root, private)))
    guessed = await box.call("weather_x", json.dumps({"place": "台北"}), tools.Asked("明天天氣如何", {}))
    assert not guessed.ok and "猜的" in guessed.text and guessed.ask.startswith("要查哪裡的") and "[wx] city" in guessed.ask and ex.calls == []
    said = await box.call("weather_x", json.dumps({"place": "台北"}), tools.Asked("臺北明天會下雨嗎", {}))
    assert said.ok and ex.calls == [["python3", "台北"]]

    private.mkdir()
    (private / "config.toml").write_text('[wx]\ncity = "新竹"\n', encoding="utf-8")
    box = toolbox(tmp_path, ex, plugins.plugin_tools(plugins.enabled(root, private)))
    default = await box.call("weather_x", json.dumps({"place": "台北"}), tools.Asked("明天天氣如何", {}))
    assert default.ok and "設定的預設：新竹" in default.text and ex.calls[-1] == ["python3", "新竹"]


@pytest.mark.asyncio
async def test_without_a_setting_an_auto_value_stands_in(tmp_path):
    """#311：沒有說地點、也沒有設定 city 時，天氣改用網路位置（auto_value），不再追問。"""
    root, private = tmp_path / "repo", tmp_path / "private"
    write(root / "plugins", "wx", text=WEATHER.format(name="wx") + 'auto_value = "@here"\n')
    ex = FakeExecutor({"python3": "晴\n"})
    box = toolbox(tmp_path, ex, plugins.plugin_tools(plugins.enabled(root, private)))
    r = await box.call("weather_x", json.dumps({"place": "台北"}), tools.Asked("明天天氣如何", {}))
    assert r.ok and "自動判斷" in r.text and ex.calls == [["python3", "@here"]]
    said = await box.call("weather_x", json.dumps({"place": "台北"}), tools.Asked("臺北明天會下雨嗎", {}))
    assert said.ok and ex.calls[-1] == ["python3", "台北"]


def test_years_the_user_did_not_say_leave_the_search():
    q = lambda args: json.loads(args)["query"]
    assert q(agent.without_unsaid_years("web_search", '{"query": "latest stable Linux kernel version 2025"}', "最新 kernel")) == "latest stable Linux kernel version"
    assert q(agent.without_unsaid_years("web_search", '{"query": "2026年 台北 跨年"}', "2026 跨年在哪")) == "2026年 台北 跨年"
    assert agent.without_unsaid_years("tldr", '{"cmd": "x 2025"}', "") == '{"cmd": "x 2025"}'
    # 今年留著，「2019年12月8日」整個拿掉、不留下「年」
    this = agent.date.today().year
    assert q(agent.without_unsaid_years("web_search", json.dumps({"query": f"{this}年12月8日 新聞"}), "今天有什麼新聞")) == f"{this}年12月8日 新聞"
    assert q(agent.without_unsaid_years("web_search", '{"query": "2019年12月8日 新聞"}', "今天有什麼新聞")) == "12月8日 新聞"


def test_web_sources_are_written_by_the_program():
    from pod_assistant.fallback import Advice, ToolCall
    from pod_assistant.protocol import Segment
    trace = [ToolCall("web_search", '{"query": "rust release"}', 900, 1.0, True),
             ToolCall("read_webpage", '{"url": "https://blog.rust-lang.org/"}', 900, 1.0, True),
             ToolCall("web_search", '{"query": "failed one"}', 10, 1.0, False)]
    a = agent.with_web_sources(Advice("answer", (Segment(tag="report", text="1.100"),), None, "模型的說明"), trace)
    assert a.explain.startswith("模型的說明\n（網路搜尋：「rust release」；讀過的網頁：https://blog.rust-lang.org/")
    assert "failed one" not in a.explain
    assert agent.with_web_sources(Advice("chat", (Segment(tag="report", text="嗨"),)), trace).explain is None


@pytest.mark.asyncio
async def test_a_translated_place_falls_back_to_what_the_user_said(tmp_path):
    root, private = tmp_path / "repo", tmp_path / "private"
    text = WEATHER.format(name="wx") + "ground_pattern    = '^(?!明天)(?P<value>[^\\\\s的]{2,8}?)(?:明天)?(?:天氣|會下雨)'\n"
    write(root / "plugins", "wx", text=text)
    ex = FakeExecutor({"python3": "晴\n"})
    box = toolbox(tmp_path, ex, plugins.plugin_tools(plugins.enabled(root, private)))
    r = await box.call("weather_x", json.dumps({"place": "Tokyo"}), tools.Asked("東京天氣", {}))
    assert r.ok and ex.calls == [["python3", "東京"]] and "東京" in r.text
    r = await box.call("weather_x", json.dumps({"place": "台北"}), tools.Asked("明天天氣如何", {}))
    assert not r.ok and r.ask  # 句子裡沒有地點：照舊問


def test_ground_pattern_needs_a_value_group(tmp_path):
    write(tmp_path, "wx", text=WEATHER.format(name="wx") + "ground_pattern = '^(.+)天氣'\n")
    found, problems = plugins.discover([tmp_path])
    assert found == [] and "value" in str(problems[0])


def test_an_exchange_rate_query_defaults_to_new_taiwan_dollars():
    """#190：「美元匯率多少」查到美元對人民幣。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("web", Path(__file__).parents[2] / "plugins" / "web-search" / "web.py")
    web = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(web)
    assert web.localize("美元匯率多少") == "美元匯率多少 新台幣"
    assert web.localize("美元對日圓匯率") == "美元對日圓匯率"
    assert web.localize("美元兌台幣匯率") == "美元兌台幣匯率"
    assert web.localize("linux kernel latest") == "linux kernel latest"


def test_the_weather_place_skips_several_time_words():
    import re
    import tomllib
    root = Path(__file__).resolve().parents[2]
    pattern = tomllib.loads((root / "plugins/weather/plugin.toml").read_text())["tools"][0]["ground_pattern"]
    for said, place in [("新竹這週末天氣如何", "新竹"), ("高雄今天晚上會下雨嗎", "高雄"), ("東京下週天氣", "東京"), ("台北明天會下雨嗎", "台北")]:
        assert re.search(pattern, said)["value"] == place
    assert re.search(pattern, "明天天氣如何") is None


def _web():
    import importlib.util
    spec = importlib.util.spec_from_file_location("web", Path(__file__).parents[2] / "plugins" / "web-search" / "web.py")
    web = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(web)
    return web


def test_search_falls_back_to_other_engines_then_wikipedia(monkeypatch):
    web = _web()
    asked: list[str] = []
    bing = {"results": [{"title": "Windows 疑難排解", "url": "https://support.example/x", "content": "執行疑難排解員"},
                        {"title": "葬送的芙莉蓮 第二季", "url": "http:///go/v1/abc", "content": "2026 年 1 月播出"}],
            "unresponsive_engines": []}
    blocked = {"results": [], "unresponsive_engines": [["duckduckgo", "CAPTCHA"]]}

    def fetch(url, data=None, trusted=False):
        asked.append(url)
        return json.dumps(bing if "engines=bing" in url else blocked), "application/json"
    monkeypatch.setattr(web, "fetch", fetch)
    monkeypatch.setattr(web, "config", lambda: {"searxng": "http://127.0.0.1:8888"})
    out = web.search("葬送的芙莉蓮 第二季")
    assert "engines=bing" in asked[-1]
    assert "Windows" not in out and "葬送的芙莉蓮 第二季" in out  # 不相干的結果拿掉
    assert "/go/v1" not in out  # 讀不到的轉址連結不給模型

    wiki = {"query": {"search": [{"title": "葬送的芙莉蓮", "snippet": "<span>日本漫畫</span>"}]}}

    def nothing(url, data=None, trusted=False):
        if "wikipedia.org" in url:
            return json.dumps(wiki), "application/json"
        return json.dumps(blocked), "application/json"
    monkeypatch.setattr(web, "fetch", nothing)
    out = web.search("葬送的芙莉蓮")
    assert out.startswith("（搜尋引擎這次沒有結果") and "https://zh.wikipedia.org/zh-tw/" in out and "日本漫畫" in out


def test_a_figure_tool_parses_its_json_and_drops_a_bad_figure():
    t = plugins.PluginTool(name="exchange_rate", description="d", param="request", param_description="p", argv=["x"], figure=True)
    good = {"text": "1 日圓 = 0.2054 新台幣",
            "figure": {"title": "日圓", "series": [{"label": "1 日圓", "points": [["2026-11-07", 0.2069], ["2026-12-07", 0.2054]]}]}}
    r = plugins.figure_result(t, json.dumps(good, ensure_ascii=False))
    assert r.ok and r.text.startswith("1 日圓") and r.figure.series[0].points[-1] == ("2026-12-07", 0.2054)
    bad = dict(good, figure={"title": "x", "series": []})
    r = plugins.figure_result(t, json.dumps(bad, ensure_ascii=False))
    assert r.ok and r.figure is None
    assert not plugins.figure_result(t, "not json").ok


def test_exchange_rate_plugin_reads_currencies_and_periods():
    import importlib.util
    root = lint.find_repo_root()
    spec = importlib.util.spec_from_file_location("fx", root / "plugins" / "exchange-rate" / "fx.py")
    fx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fx)
    assert fx.currencies("日幣匯率走勢") == ["jpy"]
    assert fx.currencies("台幣換美金") == ["twd", "usd"]
    assert fx.period_days("日幣匯率") == 30 and fx.period_days("最近三個月") == 90 and fx.period_days("半年") == 182


def _load(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_plot_plugin_reads_formulas_and_refuses_anything_but_math():
    plot = _load(lint.find_repo_root() / "plugins" / "plot" / "plot.py")
    assert plot.expression("一個 sin 函數的形狀會長什麼樣子呢") == "sin(x)"
    assert plot.expression("y = x^2 - 2x 的圖形") == "x^2 - 2x"
    assert plot.expression("e^x 的圖") == "exp(x)"
    assert plot.expression("拋物線長怎樣") == "x^2"
    code = plot.parse("x^2 - 2x")
    assert plot.value(code, 3.0) == 3.0
    for bad in ("__import__('os')", "x.real", "open(x)", "[x for x in ()]"):
        with pytest.raises((ValueError, SyntaxError)):
            plot.parse(bad)


def test_plot_plugin_finds_the_zero_crossings(capsys):
    plot = _load(lint.find_repo_root() / "plugins" / "plot" / "plot.py")
    assert plot.main(["plot.py", "y = x^2 - 2x"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert "x = 0, 2" in out["text"] and out["figure"]["style"] == "function"


def test_stock_plugin_reads_codes_and_periods():
    stock = _load(lint.find_repo_root() / "plugins" / "tw-stock" / "stock.py")
    assert stock.find_code("這一週 0050 的走勢") == ("0050", "")
    assert stock.find_code("00878 最近") == ("00878", "")
    assert stock.period_days("這一週 0050") == 7 and stock.period_days("最近三個月") == 90
    assert stock.roc_date("115/12/08").isoformat() == "2026-12-08"


def test_an_image_figure_must_be_a_file_in_the_image_directory(tmp_path, monkeypatch):
    """#266：UI 只顯示 plugin 輸出目錄底下的圖片；寫錯路徑（或想讓 UI 讀別的檔案）就不開卡片。"""
    t = plugins.PluginTool(name="wiki_image", description="d", param="topic", param_description="p", argv=["x"], figure=True)
    monkeypatch.setattr(plugins, "IMAGE_DIR", tmp_path)
    pic = tmp_path / "a.jpg"
    pic.write_bytes(b"\xff\xd8")
    ok = plugins.figure_result(t, json.dumps({"text": "t", "figure": {"kind": "image", "path": str(pic), "caption": "柴犬"}}))
    assert ok.figure is not None and ok.figure.path == str(pic)
    for path in ("/etc/passwd", str(tmp_path / ".." / "x.jpg"), str(tmp_path / "missing.jpg")):
        r = plugins.figure_result(t, json.dumps({"text": "t", "figure": {"kind": "image", "path": path}}))
        assert r.ok and r.figure is None, path


def test_images_plugin_refuses_non_web_urls(capsys):
    images = _load(lint.find_repo_root() / "plugins" / "images" / "images.py")
    images.screenshot("file:///etc/passwd")
    assert "不是 http" in json.loads(capsys.readouterr().out)["text"]


def test_explain_clips_pick_a_template_or_say_there_is_none(capsys, monkeypatch):
    clip = _load(lint.find_repo_root() / "plugins" / "explain-clips" / "clip.py")
    clip.main(["clip.py", "量子力學的原理"])
    assert "還沒有範本" in json.loads(capsys.readouterr().out)["text"]
    monkeypatch.setattr(clip, "manim_path", lambda: None)
    clip.main(["clip.py", "泡泡排序怎麼運作"])
    assert "還沒有裝 manim" in json.loads(capsys.readouterr().out)["text"]


def test_exchange_rate_reads_the_amount_the_user_asked_about():
    """#274：「10 萬日幣換台幣多少」要直接算好（模型會乘錯）；「三千美金」也算。"""
    fx = _load(lint.find_repo_root() / "plugins" / "exchange-rate" / "fx.py")
    assert fx.amount("10 萬日幣換台幣多少") == 100000
    assert fx.amount("三千美金是多少台幣") == 3000
    assert fx.amount("日幣匯率走勢") is None
    assert fx.currencies("比特幣現在多少") == ["btc"]


def test_this_month_starts_on_the_first():
    """#275：「鴻海這個月」原本是最近 30 天（11 月 9 日起）。"""
    import datetime as dt
    stock = _load(lint.find_repo_root() / "plugins" / "tw-stock" / "stock.py")
    assert stock.period_days("鴻海這個月") == max(5, dt.date.today().day - 1)
    assert stock.period_days("本月的走勢") == max(5, dt.date.today().day - 1)


def test_a_weather_figure_becomes_a_weather_card():
    t = plugins.PluginTool(name="weather", description="d", param="place", param_description="p", argv=["x"], figure=True)
    day = {"label": "今天", "date": "12/8（二）", "icon": "rain", "desc": "陣雨", "min": 22, "max": 28, "rain": 70}
    fig = {"kind": "weather", "place": "目前位置", "note": "依網路位置判斷", "source": "wttr.in",
           "now": {"icon": "rain", "desc": "毛毛細雨", "temp": 23, "feels": 27, "humidity": 95, "rain": 70}, "days": [day]}
    r = plugins.figure_result(t, json.dumps({"text": "t", "figure": fig}, ensure_ascii=False))
    assert r.ok and r.figure.kind == "weather" and r.figure.now.temp == 23 and r.figure.days[0].icon == "rain"
    r = plugins.figure_result(t, json.dumps({"text": "t", "figure": dict(fig, now=dict(fig["now"], icon="tornado"))}))
    assert r.ok and r.figure is None


def _week(place="台北", note=""):
    from pod_assistant.protocol import WeatherFigure
    import datetime as dt
    today = dt.date.today()
    names = {0: "今天", 1: "明天", 2: "後天"}
    days = []
    for i in range(7):
        d = today + dt.timedelta(i)
        days.append({"label": names.get(i, "星期" + "一二三四五六日"[d.weekday()]), "date": f"{d.month}/{d.day}", "icon": "rain",
                     "desc": "小雨", "min": 18 + i % 3, "max": 24 + i % 4, "rain": 60 if i % 2 == 0 else 10})
    return WeatherFigure.model_validate({"place": place, "note": note, "source": "wttr.in、Open-Meteo",
                                         "now": {"icon": "rain", "desc": "小雨", "temp": 20, "feels": 21, "humidity": 90}, "days": days})


def test_week_and_weekend_questions_are_answered_from_the_card():
    """#312：「未來一週天氣」、「這週末會下雨嗎」、「下週天氣」由 Pod 用卡片的資料說，不交給 4B（它把星期四說成週末）。"""
    fig = _week()
    head, rain = agent.week_say(fig)
    assert head.startswith("台北未來 7 天") and "18–27°C" in head and "今天" in rain and "帶把傘" in rain
    weekend = agent.asked_days_say(fig, "這週末會下雨嗎")
    assert weekend[0].startswith("台北週末：") and "週六" in weekend[0] and "週日" in weekend[0] and "週五" not in weekend[0]
    nxt = agent.asked_days_say(fig, "下週天氣如何")
    assert nxt[0].startswith("台北下週：週一")
    assert agent.asked_days_say(fig, "明天會下雨嗎") is None
    assert agent.WEEK_QUESTION.search("未來一週天氣") and not agent.WEEK_QUESTION.search("這週末天氣")


def test_a_question_about_one_day_is_answered_from_its_periods():
    """#317：「明天會下雨嗎」4B 寫「55%……整體降雨機率較低」；「今晚會冷嗎」沒有查天氣。"""
    import datetime as dt
    fig = _week()
    tomorrow = dt.date.today() + dt.timedelta(1)
    periods = [{"name": n, "desc": "小雨", "temp": t, "feels": t - 1, "rain": r}
               for n, t, r in (("清晨", 18, 30), ("上午", 21, 45), ("下午", 23, 50), ("晚上", 19, 70))]
    days = [d.model_dump() for d in fig.days]
    days[0]["periods"] = periods
    days[1]["periods"] = periods
    fig = type(fig).model_validate(dict(fig.model_dump(), days=days))
    rain = agent.day_say(fig, "明天會下雨嗎")
    assert rain[0].startswith(f"台北明天（{tomorrow.month}/{tomorrow.day}）降雨機率 清晨 30%") and "帶把傘" in rain[0]
    cold = agent.day_say(fig, "今晚會冷嗎")
    assert cold[0].startswith("台北今晚") and "約 19°C（體感 18°C）" in cold[0] and "薄外套" in cold[0]
    assert agent.day_say(fig, "後天幾度")[0].startswith("台北後天")       # 沒有時段的一天：整天的範圍
    assert agent.day_say(fig, "今天天氣") is None and agent.day_say(fig, "這週末會下雨嗎") is None
    assert agent.asks_weather("今晚會冷嗎") and not agent.asks_weather("筆電會不會太熱")


def test_a_network_location_is_always_named():
    """#312 使用者：用目前位置時要寫出是哪裡，否則無法確認拿哪個位置的資訊。"""
    from pod_assistant.fallback import Advice
    from pod_assistant.protocol import Segment
    fig = _week(place="某市某區附近", note="依網路位置（IP）判斷，只是大概")
    a = Advice("answer", (Segment(tag="report", text="明天會下雨。"),), None, "")
    out = agent.with_weather_place(a, [fig])
    assert out.say[0].text == "地點是依網路位置判斷的：某市某區附近。" and out.say[1].text == "明天會下雨。"
    named = Advice("answer", (Segment(tag="report", text="某市某區明天會下雨。"),), None, "")
    assert agent.with_weather_place(named, [fig]) == named
    assert agent.with_weather_place(a, [_week()]) == a
    assert agent.week_say(fig)[0].startswith("某市某區附近（依網路位置判斷）")


def test_time_words_are_not_taken_as_the_place():
    import re
    import tomllib
    pattern = tomllib.loads((lint.find_repo_root() / "plugins" / "weather" / "plugin.toml").read_text(encoding="utf-8"))["tools"][0]["ground_pattern"]
    place = lambda q: (m := re.search(pattern, q)) and m["value"]
    assert place("未來一週天氣") is None and place("接下來一週的天氣") is None and place("下週天氣") is None
    assert place("新竹星期六天氣") == "新竹" and place("台中未來一週天氣") == "台中" and place("高雄接下來幾天的天氣") == "高雄"
    assert place("新竹這週末天氣") == "新竹" and place("東京明天天氣") == "東京"


def test_weather_plugin_maps_codes_to_icons():
    wx = _load(lint.find_repo_root() / "plugins" / "weather" / "weather.py")
    assert wx.icon({"weatherCode": "113"}) == "sun" and wx.icon({"weatherCode": "389"}) == "thunder"
    assert wx.icon({"weatherCode": "999"}) == "cloud"
    assert wx._WMO[95][0] == "thunder" and wx._WMO[3][0] == "cloud" and wx._WMO[81][0] == "heavy"


def test_a_figure_tool_can_hand_pod_its_own_sentences():
    t = plugins.PluginTool(name="exchange_rate", description="d", param="request", param_description="p", argv=["x"], figure=True)
    r = plugins.figure_result(t, json.dumps({"text": "t", "say": ["一句。", "", "兩句。"]}, ensure_ascii=False))
    assert r.say == ("一句。", "兩句。")


def test_wiki_image_topic_drops_the_polite_question(monkeypatch, capsys):
    """#284：「水蓮長怎樣，可以給我看一下圖片嗎」剝成「水蓮，可以一下嗎」，查不到。"""
    images = _load(lint.find_repo_root() / "plugins" / "images" / "images.py")
    asked = []
    def fake(url):
        asked.append(url)
        raise OSError("offline")
    monkeypatch.setattr(images, "get_json", fake)
    images.wiki("水蓮長怎樣，可以給我看一下圖片嗎")
    assert asked and asked[0].split("/summary/")[1].startswith("%E6%B0%B4%E8%93%AE?")  # 「水蓮」


def test_weather_speaks_chinese_city_and_condition_names():
    """#300：「Taipei 現在小雨」「新竹現在Patchy rain nearby」。"""
    weather = _load(lint.find_repo_root() / "plugins" / "weather" / "weather.py")
    assert weather.ZH_CITY["taipei"] == "台北"
    assert weather.desc({"weatherDesc": [{"value": "Patchy rain nearby"}]}) == "附近有零星降雨"
    assert weather.desc({"lang_zh-tw": [{"value": "毛毛細雨"}], "weatherDesc": [{"value": "Light drizzle"}]}) == "毛毛細雨"
    assert weather.desc({"weatherDesc": [{"value": "Blowing sand"}]}) == "Blowing sand"  # 不認得的照原文
