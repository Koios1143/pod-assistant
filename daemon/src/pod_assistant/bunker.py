"""地堡：遠端 AI，opt-in（支柱 1、7，docs/proposals.md P6，design.md §4.10）。

**未經實際的遠端服務測試**（2026-12-07 使用者還沒有 API）：只用本機 llama-swap 當 OpenAI 相容端點跑過整條路徑。

- 設定（沒有就沒有這一層）：`private_data/config.toml`
    [bunker]
    base_url    = "https://api.openai.com/v1"      # 任何 OpenAI 相容的 /chat/completions
    model       = "gpt-4.1-mini"
    key_command = ["pass", "show", "pod/bunker"]   # 或 ["secret-tool", "lookup", "service", "pod-bunker"]；key 不進設定檔
- 只由使用者觸發：本地模型回答後的 ▸ 請求地堡支援。送出前先在浮動面板顯示**遮蔽後**、要送出的全文，使用者可以修改；
  以 # 開頭的行不送。▸ 送出 才連線
- 遮蔽（redact）在任何網路呼叫之前：home 路徑、使用者名稱、主機名稱、已存的 Wi-Fi／連線名稱、IP、MAC、email、token 形狀的字串
- 回答和本地模型同一種 JSON（fallback.ANSWER_FORMAT），經過同樣的 s2twp、vet 與確認；routing.jsonl 只記「送出到地堡」與字數，不記內容
"""

import getpass
import ipaddress
import json
import logging
import re
import socket
import subprocess
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import fallback as fb
from .protocol import Segment

log = logging.getLogger(__name__)

KEY_TIMEOUT = 10.0
REQUEST_TIMEOUT = 90.0
CONTEXT_KEYS = ("window.class", "window.title", "selection.text", "selection.file", "clipboard.text")
CONTEXT_CHARS = 2000
MAX_SEND_CHARS = 20000


class BunkerError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    base_url: str
    model: str
    key_command: tuple[str, ...]

    @property
    def host(self) -> str:
        m = re.match(r"https?://([^/:]+)", self.base_url)
        return m[1] if m else self.base_url


def load_config(private: Path) -> Config | None:
    """設定不完整時當成沒有設定（log 一行），不讓 daemon 起不來。"""
    try:
        raw = tomllib.loads((private / "config.toml").read_text(encoding="utf-8")).get("bunker")
    except FileNotFoundError:
        return None
    except (OSError, tomllib.TOMLDecodeError) as e:
        log.warning("config.toml 讀不到，不提供地堡：%s", e)
        return None
    if not isinstance(raw, dict):
        return None
    base, model, key = raw.get("base_url"), raw.get("model"), raw.get("key_command")
    if not (isinstance(base, str) and re.match(r"https?://", base) and isinstance(model, str) and model
            and isinstance(key, list) and key and all(isinstance(k, str) for k in key)):
        log.warning("[bunker] 要有 base_url（http/https）、model、key_command（字串陣列），不提供地堡")
        return None
    return Config(base.rstrip("/"), model, tuple(key))


# ── 遮蔽 ────────────────────────────────────────────────────────────────────────

IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
IPV6 = re.compile(r"(?<![\w:])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?:%\w+)?(?![\w:])")  # 候選；_ip 再確認
MAC = re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![\w:])")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TOKENS = (
    re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),  # JWT
    re.compile(r"(?<![A-Za-z0-9])[0-9a-fA-F]{32,}(?![A-Za-z0-9])"),
    re.compile(r"(?<![A-Za-z0-9+/])(?=[A-Za-z0-9+/_-]*\d)(?=[A-Za-z0-9+/_-]*[A-Z])(?=[A-Za-z0-9+/_-]*[a-z])[A-Za-z0-9+/_-]{32,}={0,2}"),
)


def _ip(match: re.Match[str]) -> str:
    try:
        ipaddress.ip_address(match[0].split("%")[0])
    except ValueError:
        return match[0]
    return "<IP>"


@dataclass(frozen=True)
class Redactor:
    home: str
    words: tuple[tuple[str, str], ...]  # (原字串, 代換)，長的先換

    def __call__(self, text: str) -> str:
        if self.home and self.home != "/":
            text = re.sub(re.escape(self.home) + r"(?=/|\b|$)", "~", text)
        for word, mask in self.words:
            text = re.sub(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", mask, text)
        text = MAC.sub("<MAC>", text)
        text = IPV4.sub(_ip, text)
        text = IPV6.sub(_ip, text)
        text = EMAIL.sub("<EMAIL>", text)
        for pattern in TOKENS:
            text = pattern.sub("<SECRET>", text)
        return text


def redactor(home: str, user: str, host: str, networks: Iterable[str] = ()) -> Redactor:
    words = [(w, m) for w, m in ((user, "<USER>"), (host, "<HOST>")) if len(w) >= 2]
    words += [(n, "<NETWORK>") for n in networks if len(n) >= 3]
    words.sort(key=lambda p: -len(p[0]))
    return Redactor(home.rstrip("/"), tuple(words))


def saved_networks(run: Callable[[Sequence[str]], str | None]) -> list[str]:
    """已存的 NetworkManager 連線名稱（多半是 SSID）。讀不到就是空的，其他規則照樣遮。"""
    out = run(["nmcli", "-t", "-f", "NAME", "connection", "show"]) or ""
    return [line.replace("\\:", ":") for line in out.splitlines() if line.strip()]


def _run_quiet(argv: Sequence[str]) -> str | None:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def local_redactor() -> Redactor:
    return redactor(str(Path.home()), getpass.getuser(), socket.gethostname(), saved_networks(_run_quiet))


# ── 預覽與送出 ──────────────────────────────────────────────────────────────────

PREVIEW_HEAD = """\
# 要送給地堡（{model} @ {host}）的內容。下面的文字就是全部，可以直接修改；以 # 開頭的行不會送出。
# 已遮蔽：家目錄、使用者名稱、主機名稱、已存的網路名稱、IP、MAC、email、像 token 的字串。送出前請再看一次。
"""


def preview(cfg: Config, redact: Redactor, query: str, context: Mapping[str, Any], local: Sequence[Segment]) -> str:
    parts = [PREVIEW_HEAD.format(model=cfg.model, host=cfg.host), "使用者的問題：", redact(query), ""]
    ctx = [(k, str(context[k])) for k in CONTEXT_KEYS if context.get(k)]
    if ctx:
        parts.append("情境（使用者叫出 Pod 時的畫面）：")
        parts += [f"- {k}：{redact(v[:CONTEXT_CHARS])}" for k, v in ctx]
        parts.append("")
    if local:
        parts.append("Pod 的本地模型先回答了（可能不對）：")
        parts += [f"- {redact(s.text)}" for s in local]
    return "\n".join(parts).rstrip() + "\n"


def outgoing(edited: str) -> str:
    """使用者改過的預覽 → 要送的文字：去掉 # 開頭的行。遮蔽只在預覽時做一次：使用者看到的就是送出的。"""
    text = "\n".join(line for line in edited.splitlines() if not line.lstrip().startswith("#")).strip()
    return text[:MAX_SEND_CHARS]


SYSTEM = "\n".join((
    "你是 Pod 的後援（地堡），回答使用者在 Arch Linux（Hyprland）筆電上的問題。Pod 的本地小模型已經試過，回答可能不完整或錯誤。",
    "使用者的內容已經遮蔽過（<USER>、<HOST>、<IP> 這類標記），不要要求真實的值。說話方式：繁體中文（台灣用語），冷靜、精簡，不用「您」。",
    "只輸出一個 JSON 物件：{\"kind\": \"answer\" 或 \"propose\", \"say\": [{\"tag\": \"report|proposal|alert|query\", \"text\": \"…\"}], "
    "\"command\": \"propose 時的一行指令\", \"explain\": \"背景與參數說明\"}。",
    fb.ANSWER_FORMAT,
))

Post = Callable[[str, dict[str, Any], dict[str, str]], dict[str, Any]]


def _http_post(url: str, body: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise BunkerError(f"地堡回了 HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise BunkerError(f"連不上地堡：{type(e).__name__}") from e


def api_key(cfg: Config, run: Callable[[Sequence[str]], subprocess.CompletedProcess[str]] | None = None) -> str:
    run = run or (lambda argv: subprocess.run(argv, capture_output=True, text=True, timeout=KEY_TIMEOUT, check=False))
    try:
        r = run(cfg.key_command)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise BunkerError(f"取不到 API key（{cfg.key_command[0]}：{type(e).__name__}）") from e
    key = r.stdout.splitlines()[0].strip() if r.returncode == 0 and r.stdout.strip() else ""
    if not key:
        raise BunkerError(f"取不到 API key（{cfg.key_command[0]} 結束碼 {r.returncode}）")
    return key


def first_json(content: str) -> str:
    """遠端模型沒有 grammar 約束：可能包在 ```json 裡或前後有字，取第一個完整的物件。"""
    start = content.find("{")
    if start < 0:
        raise BunkerError("地堡的回答不是 JSON")
    try:
        _, end = json.JSONDecoder().raw_decode(content[start:])
    except ValueError as e:
        raise BunkerError("地堡的回答不是 JSON") from e
    return content[start:start + end]


def ask(cfg: Config, text: str, post: Post = _http_post, key: str | None = None) -> fb.Advice:
    body = {
        "model": cfg.model, "temperature": 0.3, "max_tokens": 1200,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}],
    }
    resp = post(f"{cfg.base_url}/chat/completions", body, {"Authorization": f"Bearer {key if key is not None else api_key(cfg)}"})
    try:
        content = resp["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise BunkerError("地堡的回應格式不對") from e
    if not isinstance(content, str):
        raise BunkerError("地堡的回應格式不對")
    try:
        advice = fb.parse_reply(first_json(content))
    except fb.FallbackError as e:
        raise BunkerError(f"地堡的回答不合格式：{e}") from e
    return advice if advice.kind != "chat" else fb.Advice("answer", advice.say, None, advice.explain)
