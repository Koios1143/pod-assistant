import json
import subprocess
from pathlib import Path

import pytest
from test_brain import FakeExecutor, option_ids, say_of, texts
from test_fallback import FakeServer, harness

from conftest import simp
from pod_assistant import bunker
from pod_assistant.protocol import Indicator, Panel, PanelCancel, PanelSubmit, Segment, State

CFG = bunker.Config("https://api.example.com/v1", "remote-model", ("pass", "show", "pod/bunker"))
R = bunker.redactor("/home/koios", "koios", "koios-laptop", ["csie-5G", "Home WiFi"])


# ── 遮蔽 ────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw, want", [
    ("/home/koios/proj/a.txt 和 /home/koios", "~/proj/a.txt 和 ~"),
    ("/home/koiosx/a", "/home/koiosx/a"),  # 別人的家目錄不是這個
    ("koios@koios-laptop:~$", "<USER>@<HOST>:~$"),
    ("連到 csie-5G 和 Home WiFi", "連到 <NETWORK> 和 <NETWORK>"),
    ("inet 192.168.1.23/24 brd 192.168.1.255", "inet <IP>/24 brd <IP>"),
    ("fe80::1c2b:3cff:fe4d:5e6f%wlan0 up", "<IP> up"),
    ("ether 3c:22:fb:01:ab:cd", "ether <MAC>"),
    ("寄到 someone.name+tag@example.co.uk", "寄到 <EMAIL>"),
    ("key sk-abcdefghijklmnopqrstuvwx", "key <SECRET>"),
    ("ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZabcd", "<SECRET>"),
    ("sha 0123456789abcdef0123456789abcdef", "sha <SECRET>"),
    ("token=Zm9vYmFyYmF6UXV4MTIzNDU2Nzg5MEFCQ0RFRg==", "token=<SECRET>"),
    ("版本 6.12.3 與 1.2.3.4.5", "版本 6.12.3 與 1.2.3.4.5"),
    ("300.1.2.3 不是 IP", "300.1.2.3 不是 IP"),
])
def test_redaction(raw, want):
    assert R(raw) == want


def test_preview_is_redacted_and_comments_are_not_sent():
    ctx = {"window.class": "kitty", "selection.text": "ssh koios@192.168.1.5", "unused": "x"}
    text = bunker.preview(CFG, R, "為什麼 /home/koios/x 打不開", ctx, (Segment(tag="report", text="權限不足。"),))
    assert "koios" not in text and "192.168" not in text and "unused" not in text
    assert "remote-model @ api.example.com" in text
    sent = bunker.outgoing(text)
    assert not any(line.startswith("#") for line in sent.splitlines())
    assert sent.startswith("使用者的問題：\n為什麼 ~/x 打不開") and "權限不足。" in sent


def test_outgoing_sends_what_the_user_edited():
    assert bunker.outgoing("# 註解\n  # 縮排的註解\n我改過的問題\n") == "我改過的問題"
    assert bunker.outgoing("# 只有註解\n") == ""


# ── 設定、key、回應 ──────────────────────────────────────────────────────────────

def test_config_needs_all_three_fields(tmp_path):
    assert bunker.load_config(tmp_path) is None
    (tmp_path / "config.toml").write_text('[bunker]\nbase_url = "https://x/v1/"\nmodel = "m"\n', encoding="utf-8")
    assert bunker.load_config(tmp_path) is None
    (tmp_path / "config.toml").write_text('[bunker]\nbase_url = "https://x/v1/"\nmodel = "m"\nkey_command = ["pass", "show", "k"]\n', encoding="utf-8")
    assert bunker.load_config(tmp_path) == bunker.Config("https://x/v1", "m", ("pass", "show", "k"))


def test_api_key_comes_from_the_command_only():
    ok = lambda argv: subprocess.CompletedProcess(argv, 0, "secret-key\nmetadata\n", "")
    assert bunker.api_key(CFG, ok) == "secret-key"
    with pytest.raises(bunker.BunkerError, match="結束碼 1"):
        bunker.api_key(CFG, lambda argv: subprocess.CompletedProcess(argv, 1, "", "not found"))


def test_ask_accepts_json_wrapped_in_prose_and_converts_to_taiwan_terms():
    seen = {}

    def post(url, body, headers):
        seen.update(url=url, auth=headers["Authorization"], system=body["messages"][0]["content"])
        content = '好的：\n```json\n{"kind": "answer", "say": [{"tag": "report", "text": "' + simp("打開文件的權限不足。") + '"}]}\n```'
        return {"choices": [{"message": {"content": content}}]}

    advice = bunker.ask(CFG, "問題", post, key="k")
    assert seen["url"] == "https://api.example.com/v1/chat/completions" and seen["auth"] == "Bearer k"
    assert advice.kind == "answer" and advice.say[0].text == "開啟檔案的權限不足。"


def test_ask_reports_a_reply_it_cannot_read():
    with pytest.raises(bunker.BunkerError, match="不是 JSON"):
        bunker.ask(CFG, "問題", lambda *a: {"choices": [{"message": {"content": "抱歉"}}]}, key="k")


# ── 流程（brain） ────────────────────────────────────────────────────────────────

LOCAL = {"kind": "answer", "say": [{"tag": "report", "text": "可能是權限。"}], "explain": "看 ls -l。"}


def with_bunker(tmp_path, reply: dict | Exception):
    h = harness(tmp_path, FakeServer(LOCAL))
    h.brain.bunker = CFG
    posted = []

    def post(url, body, headers):
        posted.append(body)
        if isinstance(reply, Exception):
            raise reply
        return {"choices": [{"message": {"content": json.dumps(reply, ensure_ascii=False)}}]}

    h.brain.bunker_post = post
    return h, posted


async def submit(h, panel_id, content):
    start = len(h.sent)
    await h.brain.on_panel(PanelSubmit(id=panel_id, content=content), h.send)
    return h.sent[start:]


@pytest.mark.asyncio
async def test_no_bunker_option_without_a_config(tmp_path):
    h = harness(tmp_path, FakeServer(LOCAL))
    assert "bunker" not in (option_ids(say_of(await h.query("檔案打不開"))) or [])


@pytest.mark.asyncio
async def test_bunker_flow_previews_then_sends_only_on_submit(tmp_path, monkeypatch):
    monkeypatch.setattr(bunker, "api_key", lambda cfg: "k")
    monkeypatch.setattr(bunker, "local_redactor", lambda: R)
    h, posted = with_bunker(tmp_path, {"kind": "propose", "say": [{"tag": "report", "text": "列出權限。"}], "command": "ls -l"})
    first = say_of(await h.query("/home/koios/a 打不開"))
    assert option_ids(first) == ["ok", "explain", "bunker"]

    drafted = await h.choose(first.turn, "bunker")
    [panel] = [m for m in drafted if isinstance(m, Panel)]
    assert panel.kind == "editor" and "~/a 打不開" in panel.content and "/home/koios" not in panel.content
    assert option_ids(say_of(drafted)) == ["cancel"] and posted == []  # 還沒連線

    done = await submit(h, panel.id, panel.content.replace("打不開", "打不開，錯誤是 EACCES"))
    assert [m.on for m in done if isinstance(m, Indicator)] == [True, False]
    [body] = posted
    assert "EACCES" in body["messages"][1]["content"] and "#" not in body["messages"][1]["content"].splitlines()[0]
    assert texts(say_of(done))[:1] == ["report:列出權限。"] and say_of(done).segments[0].source == "bunker"
    assert option_ids(say_of(done))[0] == "run"  # 地堡的指令一樣要使用者確認
    assert h.routing()[-1]["outcome"] == {"kind": "bunker", "chars": len(body["messages"][1]["content"])}
    assert "EACCES" not in json.dumps(h.routing()[-1], ensure_ascii=False)  # 不記內容


@pytest.mark.asyncio
async def test_cancel_from_the_panel_or_the_dialog_sends_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(bunker, "local_redactor", lambda: R)
    h, posted = with_bunker(tmp_path, LOCAL)
    first = say_of(await h.query("檔案打不開"))
    panel = next(m for m in await h.choose(first.turn, "bunker") if isinstance(m, Panel))
    start = len(h.sent)
    await h.brain.on_panel(PanelCancel(id=panel.id), h.send)
    assert texts(say_of(h.sent[start:])) == ["report:已取消，沒有送出。"]
    assert await submit(h, panel.id, "太晚了") == [State(pod="idle")]  # 已經不等了
    assert posted == []


@pytest.mark.asyncio
async def test_bunker_failure_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(bunker, "api_key", lambda cfg: "k")
    monkeypatch.setattr(bunker, "local_redactor", lambda: R)
    h, _ = with_bunker(tmp_path, bunker.BunkerError("連不上地堡：URLError"))
    first = say_of(await h.query("檔案打不開"))
    panel = next(m for m in await h.choose(first.turn, "bunker") if isinstance(m, Panel))
    done = await submit(h, panel.id, panel.content)
    assert texts(say_of(done)) == ["alert:地堡沒有回應：連不上地堡：URLError。"]


@pytest.mark.asyncio
async def test_explain_keeps_the_bunker_option(tmp_path, monkeypatch):
    h, _ = with_bunker(tmp_path, LOCAL)
    first = say_of(await h.query("檔案打不開"))
    explained = say_of(await h.choose(first.turn, "explain"))
    assert "bunker" in option_ids(explained)
