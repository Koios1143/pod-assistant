import pytest
from test_brain import DIRECT, FakeExecutor, Harness, say_of, texts

from pod_assistant import rules


@pytest.mark.parametrize("text, port", [
    ("誰在用 8080 port", 8080), ("8080 port 被誰佔用", 8080), ("哪個程式佔了 8080 port", 8080), ("port 3000 被誰佔走了", 3000),
    ("what is using port 8080", 8080), ("5432 埠在聽嗎", 5432),
    ("怎麼開放 8080 port", None), ("8080 port", None), ("防火牆開 443 port", None), ("誰在用 99999 port", None),
])
def test_port_owner_rule(text, port):
    hit = rules.match(text)
    assert (hit.slots["port"] if hit else None) == port


PORT_OWNER = """schema = 1
id = "port-owner"
kind = "command"
title = "哪個程式在用這個 port"
summary = "查 port"
trust = "curated"
[source]
type = "manual"
[match]
examples = ["哪個程式在聽 5432", "port 3000 被誰佔走了", "address already in use"]
keywords = ["port"]
[slots.port]
type = "int"
required = true
[run]
argv = ["ss", "-H", "-tulpn", "sport = :{port}"]
[risk]
level = "read"
"""


@pytest.mark.asyncio
async def test_the_rule_runs_the_recipe_with_the_port(tmp_path):
    h = Harness(tmp_path, FakeExecutor({"ss": "tcp LISTEN 0 4096 127.0.0.1:8080 0.0.0.0:* users:((\"llama-swap\",pid=1,fd=3))"}), DIRECT, texts=[PORT_OWNER])
    say = say_of(await h.query("誰在用 8080 port"))
    assert h.executor.calls == [["ss", "-H", "-tulpn", "sport = :8080"]] and "llama-swap" in " ".join(texts(say))


@pytest.mark.parametrize("text, recipe", [
    ("電腦好卡", "top-processes"), ("電腦變慢了怎麼辦", "top-processes"), ("筆電現在很燙嗎", "temperatures"), ("CPU 好熱", "temperatures"), ("筆電現在多熱", "temperatures"), ("我的電腦會不會太熱", "temperatures"),
    ("wifi 訊號強嗎", "network/connection-status"), ("聲音開到 80", "volume-set"), ("聲音調到五十", "volume-set"), ("聲音好大", None),
    ("清一下垃圾", "cache-usage"), ("系統要更新嗎", "pacman-pending"), ("更新系統", None), ("怎麼更新 firefox", None),
    ("WiFi 密碼給我", "wifi-show-password"), ("wifi 密碼是多少", "wifi-show-password"), ("怎麼改 wifi 密碼", None),
    ("熱水壺很燙嗎", None), ("這個網頁好卡", None), ("卡住了", None), ("電腦好卡，記憶體是不是不夠", None),
])
def test_phrase_rules(text, recipe):
    hit = rules.match(text)
    assert (hit.recipe if hit else None) == recipe


@pytest.mark.parametrize("text, package", [
    ("node 版本", "node"), ("python 的版本是多少", "python"), ("我的 hyprland 是哪一版", "hyprland"),
    ("python 是什麼版本", "python"), ("git 現在是幾版", "git"), ("ffmpeg 裝的是哪個版本", "ffmpeg"), ("node 版本是什麼", "node"),
    ("kernel 版本", None), ("hyprland 最新版本是幾版", None), ("版本", None), ("怎麼看 node 版本", None),
])
def test_version_rule(text, package):
    hit = rules.match(text)
    assert (hit.slots.get("package") if hit and hit.recipe == "pacman-installed-check" else None) == package


@pytest.mark.parametrize("text, recipe", [
    ("幫我把音量靜音", "audio/mute"), ("靜音", "audio/mute"), ("先把聲音關掉", "audio/mute"),
    ("取消靜音", "audio/unmute"), ("把聲音打開", "audio/unmute"),
    ("麥克風靜音", None), ("是不是靜音", None), ("靜音鍵在哪", None),
])
def test_mute_is_set_explicitly_not_toggled(text, recipe):
    # #138：靜音鍵是切換，已經靜音時說「靜音」會打開聲音
    hit = rules.match(text)
    assert (hit.recipe if hit else None) == recipe


def test_the_trash_is_not_the_cache():
    # #153：「幫我清理垃圾桶」被「清理垃圾」接到 cache-usage
    assert rules.match("幫我清理垃圾桶") is None
    assert rules.match("清一下垃圾").recipe == "cache-usage"


@pytest.mark.parametrize("text, hit", [
    ("我的核心是幾版", True), ("kernel 版本", True), ("核心版本是多少", True), ("linux 核心是哪一版", True),
    ("最新的 linux 核心是幾版", False), ("CPU 有幾個核心", False),
    ("更新完核心要重開機嗎", True), ("升級 kernel 之後需要重開嗎", True), ("幫我重開機", False),
])
def test_kernel_version_rule(text, hit):
    """2026-12-08 #175：「我的核心是幾版」答成 CPU 核心數。"""
    got = rules.match(text)
    assert (got is not None and got.recipe == "system/kernel-version") == hit


def test_opening_an_app_by_its_english_name_goes_to_open_app():
    """#283：「幫我開 Firefox」交給模型 7 秒；「打開 vlc」被 tldr 的 kde-inhibit 範例接走。"""
    assert rules.match("幫我開 Firefox") == rules.Hit("desktop/open-app", {"app": "Firefox"})
    assert rules.match("打開 Zen Browser") == rules.Hit("desktop/open-app", {"app": "Zen Browser"})
    for q in ("開 wifi", "打開藍牙", "打開 vlc 播放影片"):
        assert rules.match(q) is None or rules.match(q).recipe != "desktop/open-app", q
