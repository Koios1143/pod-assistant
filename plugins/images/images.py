"""images plugin：python3 -I images.py screenshot URL ｜ images.py wiki 主題。

輸出 JSON：text 給模型讀，figure 是 {"kind": "image", "path", "caption", "source"}，UI 開圖片卡片。
圖片存在 $XDG_RUNTIME_DIR/pod-assistant/images（tmpfs，關機清掉），每次執行先刪掉一天以上的。只用標準函式庫與 zen-browser。
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "pod-assistant"
RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "pod-assistant"
IMAGES = RUN / "images"
PROFILE = RUN / "shot-profile"  # 和使用者自己的瀏覽器分開：不帶 cookie、登入狀態
BROWSERS = ("zen-browser", "firefox")
MAX_BYTES = 8 * 2**20


def out(text: str, figure: dict | None = None) -> int:
    print(json.dumps({"text": text} | ({"figure": figure} if figure else {}), ensure_ascii=False))
    return 0


def prune() -> None:
    IMAGES.mkdir(parents=True, exist_ok=True)
    for f in IMAGES.iterdir():
        if time.time() - f.stat().st_mtime > 86400:
            f.unlink(missing_ok=True)


def name_for(key: str, ext: str) -> Path:
    return IMAGES / (hashlib.sha256(key.encode()).hexdigest()[:16] + ext)


def screenshot(url: str) -> int:
    if not re.fullmatch(r"https?://[^\s'\"<>]+", url):
        return out(f"「{url}」不是 http／https 的網址，沒有截圖。")
    browser = next((b for b in BROWSERS if shutil.which(b)), None)
    if browser is None:
        return out("這台沒有可以無視窗截圖的瀏覽器（zen-browser 或 firefox）。")
    PROFILE.mkdir(parents=True, exist_ok=True)
    path = name_for(url + str(time.time()), ".png")
    try:
        subprocess.run([browser, "--headless", "--no-remote", "--profile", str(PROFILE), "--screenshot", str(path),
                        "--window-size=1280,800", url], capture_output=True, timeout=35, check=False)
    except subprocess.TimeoutExpired:
        return out(f"{url} 截圖超過 35 秒，放棄。")
    if not path.exists() or path.stat().st_size == 0:
        return out(f"{url} 截圖失敗（網頁打不開或瀏覽器出錯）。")
    host = urllib.parse.urlsplit(url).hostname or url
    return out(f"已經把 {url} 的第一個畫面截圖，顯示在 Pod 旁邊的卡片。截圖看不到文字內容；要講內容的話用 read_webpage 讀。",
               {"kind": "image", "path": str(path), "caption": f"{host} 的第一個畫面", "source": url})


def get_json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=8) as r:
        return json.loads(r.read())


def first_photo(lang: str, title: str) -> str | None:
    try:
        items = get_json(f"https://{lang}.wikipedia.org/api/rest_v1/page/media-list/" + urllib.parse.quote(title.replace(" ", "_")))["items"]
    except (OSError, ValueError, KeyError):
        return None
    for it in items:
        srcset = it.get("srcset") or []
        src = srcset[-1]["src"] if srcset else ""
        if it.get("type") == "image" and re.search(r"\.jpe?g", src, re.IGNORECASE) and "logo" not in src.lower():
            return "https:" + src if src.startswith("//") else src
    return None


def wiki(topic: str) -> int:
    # #284：「水蓮長怎樣，可以給我看一下圖片嗎」剝成「水蓮，可以一下嗎」→ 查不到。先拿掉客套與問法，再取第一個子句
    topic = re.sub(r"(長什麼樣子?|長怎樣|長相|的?(照片|圖片|相片|圖|樣子)|給我看看?|看一下|看看|請問|請|幫我|可以|可不可以|能不能|一下|是什麼|嗎|吧|呢)", "", topic)
    topic = next((p.strip() for p in re.split(r"[，,。？?！!、]", topic) if p.strip()), "")
    if not topic:
        return out("沒有說要看什麼的圖片。")
    for lang, variant in (("zh", "zh-tw"), ("en", None)):
        url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(topic.replace(" ", "_"))
        try:
            data = get_json(url + (f"?variant={variant}" if variant else ""))
        except (OSError, ValueError):
            continue
        thumb = (data.get("thumbnail") or {}).get("source")
        if not thumb or data.get("type") == "disambiguation":
            continue
        # 代表圖是標誌或向量圖（台北101 是 logo）時，改用條目裡第一張照片
        if re.search(r"logo|標誌|\.svg", thumb, re.IGNORECASE) and (photo := first_photo(lang, data.get("title") or topic)):
            thumb = photo
        # 縮圖網址的 /330px- 改大一點：卡片約 600 px 寬
        src = re.sub(r"/\d+px-", "/800px-", thumb)
        ext = Path(urllib.parse.urlsplit(src).path).suffix.lower() or ".jpg"
        if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
            ext = ".png"  # svg 的縮圖是 png
        path = name_for(src, ext)
        try:
            with urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": UA}), timeout=10) as r:
                body = r.read(MAX_BYTES + 1)
        except OSError:
            try:
                with urllib.request.urlopen(urllib.request.Request(thumb, headers={"User-Agent": UA}), timeout=10) as r:
                    body = r.read(MAX_BYTES + 1)
            except OSError:
                continue
        if len(body) > MAX_BYTES:
            continue
        path.write_bytes(body)
        title = data.get("title") or topic
        page = (data.get("content_urls") or {}).get("desktop", {}).get("page", "")
        extract = (data.get("extract") or "")[:300]
        alias = f"（使用者說的「{topic}」，維基百科的條目名稱是「{title}」）" if title != topic else ""
        return out(f"維基百科「{title}」條目的代表圖片已經顯示在 Pod 旁邊的卡片{alias}。條目摘要（資料）：{extract}\n"
                   "你看不到這張圖片：回答用一兩句、只根據摘要說這是什麼，說明圖片來自維基百科；不要描述圖片裡畫了什麼。",
                   {"kind": "image", "path": str(path), "caption": f"{title}（維基百科）" if title == topic else f"{topic}＝{title}（維基百科）",
                    "source": page or "維基百科"})
    return out(f"維基百科找不到「{topic}」的圖片。照實告訴使用者，可以換個說法或給網址截圖。")


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("screenshot", "wiki") or not argv[2].strip():
        print("用法：images.py screenshot URL ｜ images.py wiki 主題", file=sys.stderr)
        return 2
    prune()
    return screenshot(argv[2].strip()) if argv[1] == "screenshot" else wiki(argv[2].strip())


if __name__ == "__main__":
    sys.exit(main(sys.argv))
