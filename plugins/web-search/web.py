"""web-search plugin：python3 -I web.py search QUERY | read URL。只用標準函式庫；輸出是給模型的資料。

- search：前 6 筆的標題、網址、摘要。預設 DuckDuckGo 的 HTML 版；它對連續的自動查詢會回驗證頁（anomaly），
  這時照實回報、不重試。穩定的作法是自己的 SearXNG：private_data/config.toml 的 [web-search] searxng = "http://127.0.0.1:8888"
  （使用者設定的位址，所以可以是本機；開 JSON 輸出：settings.yml 的 search.formats 加 json）
- read：一個公開網頁的文字。只接受 http/https，主機解析到 loopback、私有、link-local、保留位址的一律拒絕
  （不讓模型讀 127.0.0.1 上的服務或區域網路），轉址的每一站都重新檢查；最多讀 2 MB
"""

import html
import ipaddress
import json
import os
import tomllib
import re
import socket
import sys
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = "Mozilla/5.0 (X11; Linux x86_64) pod-assistant"
RESULTS = 6
MAX_BYTES = 2 * 1024 * 1024
TEXT_CHARS = 12000
TIMEOUT = 12


def public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            return False
    return bool(infos)


def check_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("只能讀 http 或 https 的網址")
    if not public_host(parts.hostname):
        raise ValueError("不讀本機、區域網路或解析不到的位址")
    return parts.geturl()


class Checked(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str, data: bytes | None = None, trusted: bool = False) -> tuple[str, str]:
    """trusted：使用者自己設定的位址（SearXNG），不檢查是不是公開網站；模型給的網址一律檢查。"""
    opener = urllib.request.build_opener() if trusted else urllib.request.build_opener(Checked)
    req = urllib.request.Request(url if trusted else check_url(url), data, {"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"})
    with opener.open(req, timeout=TIMEOUT) as resp:
        body = resp.read(MAX_BYTES + 1)[:MAX_BYTES]
        charset = resp.headers.get_content_charset() or "utf-8"
        return body.decode(charset, errors="replace"), resp.headers.get_content_type()


class Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre", "td"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self.in_title = False
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data)

    def text(self) -> str:
        raw = "".join(self.out)
        lines = (re.sub(r"[ \t ]+", " ", l).strip() for l in raw.splitlines())
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def config() -> dict:
    here = os.path.dirname(os.path.abspath(__file__))
    private = os.environ.get("POD_PRIVATE_DATA") or os.path.join(here, "..", "..", "private_data")
    try:
        with open(os.path.join(private, "config.toml"), "rb") as f:
            section = tomllib.load(f).get("web-search", {})
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    return section if isinstance(section, dict) else {}


def searxng(base: str, query: str) -> str:
    """上游引擎常常逾時或要求驗證（2026-12-07：同一句隔一分鐘從 0 筆變 20 筆）。0 筆而且有引擎沒回應時等一下再查一次；
    還是沒有就當成失敗（讓模型照實說查不到），不說成「沒有搜尋結果」。"""
    url = base.rstrip("/") + "/search?" + urllib.parse.urlencode({"q": query[:200], "format": "json"})
    for attempt in range(2):
        data = json.loads(fetch(url, trusted=True)[0])
        if data.get("results") or not data.get("unresponsive_engines"):
            break
        if attempt == 0:
            time.sleep(1.5)
    else:
        down = "、".join(f"{e[0]}（{e[1]}）" for e in data["unresponsive_engines"][:4])
        raise Refused(f"搜尋引擎暫時沒有回應：{down}")
    out = []
    for r in data.get("results", [])[:RESULTS]:
        out.append(f"[{len(out) + 1}] {r.get('title', '').strip()}\n{r.get('url', '')}\n{(r.get('content') or '').strip()}".rstrip())
    return "\n\n".join(out) if out else "沒有搜尋結果。"


# 使用者在台灣：「美元匯率多少」沒說換成什麼，模型查到美元對人民幣（#190）。只提到一種貨幣、又不是台幣時補上「新台幣」
CURRENCIES = re.compile(r"台幣|臺幣|TWD|NTD|人民幣|CNY|RMB|美元|美金|USD|日圓|日幣|JPY|歐元|EUR|港幣|HKD|韓元|韓幣|KRW|英鎊|GBP|澳幣|AUD|加幣|CAD|泰銖|新加坡幣|SGD", re.IGNORECASE)


def localize(query: str) -> str:
    if not re.search(r"匯率|exchange rate|換算", query, re.IGNORECASE):
        return query
    found = {m.group(0).lower() for m in CURRENCIES.finditer(query)}
    if any(c in ("台幣", "臺幣", "twd", "ntd") for c in found) or len(found) >= 2:
        return query
    return f"{query} 新台幣"


def search(query: str) -> str:
    query = localize(query)
    base = config().get("searxng")
    if isinstance(base, str) and base:
        return searxng(base, query)
    return duckduckgo(query)


class Refused(Exception):
    pass


def duckduckgo(query: str) -> str:
    body, _ = fetch("https://html.duckduckgo.com/html/", urllib.parse.urlencode({"q": query[:200]}).encode())
    if "result__a" not in body and ("anomaly" in body or "challenge" in body):
        raise Refused("DuckDuckGo 暫時拒絕自動查詢（回了驗證頁）。過一陣子再試，或在 private_data/config.toml 設定自己的 SearXNG")
    out = []
    for m in re.finditer(r'class="result__a" href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=class="result__a"|$)', body, re.S):
        href, title, rest = m.groups()
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(html.unescape(href)).query)
        url = q.get("uddg", [html.unescape(href)])[0]
        if "duckduckgo.com/y.js" in url:  # 廣告
            continue
        snip = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', rest, re.S)
        strip = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
        out.append(f"[{len(out) + 1}] {strip(title)}\n{url}\n{strip(snip.group(1)) if snip else ''}".rstrip())
        if len(out) == RESULTS:
            break
    return "\n\n".join(out) if out else "沒有搜尋結果。"


def read(url: str) -> str:
    body, ctype = fetch(url)
    if ctype in ("text/plain", "text/markdown"):
        text, title = body, ""
    elif ctype in ("text/html", "application/xhtml+xml"):
        p = Text()
        p.feed(body)
        text, title = p.text(), p.title.strip()
    else:
        raise ValueError(f"不是網頁（{ctype}）")
    text = text[:TEXT_CHARS] + ("\n…（後面截掉了）" if len(text) > TEXT_CHARS else "")
    return (f"標題：{title}\n\n" if title else "") + text


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("search", "read"):
        print("用法：web.py search QUERY | read URL", file=sys.stderr)
        return 2
    try:
        print(search(argv[2]) if argv[1] == "search" else read(argv[2]))
    except Refused as e:
        print(str(e), file=sys.stderr)
        return 5
    except ValueError as e:
        print(f"不讀這個網址：{e}", file=sys.stderr)
        return 3
    except OSError as e:
        print(f"連線失敗：{e}", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
