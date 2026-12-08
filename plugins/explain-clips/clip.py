"""explain-clips plugin：python3 -I clip.py 主題。

挑一個範本（scenes.py），用 manim 算成 mp4，放在 $XDG_RUNTIME_DIR/pod-assistant/images。輸出 JSON：text 是 Pod 直接說的話（範本附的、寫好的說明，
模型不改寫），figure 是 {"kind": "video", "path", "caption", "source"}。只執行這裡的範本。
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "pod-assistant"
DEFAULT_MANIM = Path.home() / ".local/share/pod-assistant/manim-venv/bin/manim"
TEMPLATES = [
    (r"sin|cos|正弦|餘弦|三角函數|單位圓", "UnitCircleSine", "sin 與單位圓",
     "動畫在旁邊：一個點沿著半徑 1 的圓走一圈，它的高度就是 sin θ；把高度隨角度畫出來，就是 sin 的波形。\n"
     "所以 sin 每 2π 重複一次、最大 1、最小 -1；cos 是同一個點的水平位置。"),
    (r"泡泡排序|氣泡排序|bubble ?sort|排序", "BubbleSort", "泡泡排序",
     "動畫在旁邊：泡泡排序從頭開始比相鄰的兩個，前面比較大就交換；一輪走完，最大的就「浮」到最後面。\n"
     "重複 n-1 輪就排好了，比較次數約 n²/2，所以只適合少量資料。"),
    (r"二分搜尋|二元搜尋|binary ?search|二分法", "BinarySearch", "二分搜尋",
     "動畫在旁邊：二分搜尋只用在排好序的資料，每次看中間那個，比目標小就丟掉左半、比較大就丟掉右半。\n"
     "每一步少一半，所以一百萬筆最多約 20 步。"),
    (r"三次握手|三向交握|three.?way|tcp ?handshake|TCP.{0,6}(?:連線|握手)", "TcpHandshake", "TCP 三次握手",
     "動畫在旁邊：用戶端先送 SYN，伺服器回 SYN-ACK（收到了，也要連），用戶端再回 ACK，連線才建立。\n"
     "三次是為了讓雙方都確認「我送得出去、也收得到對方」，並交換起始序號。"),
    (r"git.{0,8}(?:分支|branch|merge|合併)|分支.{0,6}合併", "GitBranch", "git 分支與合併",
     "動畫在旁邊：分支是從某個 commit 分出去的另一條線，兩邊可以各自加 commit 而不互相影響。\n"
     "merge 會產生一個有兩個父 commit 的合併 commit，把兩邊的改動都帶進來。"),
    (r"行程.{0,6}執行緒|執行緒.{0,6}行程|進程.{0,6}線程|process.{0,10}thread|thread.{0,10}process|多執行緒|多線程", "ProcessThread", "行程與執行緒",
     "動畫在旁邊：行程（process）是一個執行中的程式，有自己的一份記憶體；執行緒（thread）在行程裡面跑，同一個行程的執行緒共用那份記憶體。\n"
     "所以執行緒之間交換資料很快，但同時改同一個變數要上鎖；不同行程彼此隔離，要透過管線、socket 或檔案交換。"),
]


def manim_path() -> Path | None:
    cfg = Path(os.environ.get("POD_PRIVATE_DATA") or Path.home() / "pod-assistant/private_data") / "config.toml"
    try:
        custom = tomllib.loads(cfg.read_text(encoding="utf-8")).get("explain-clips", {}).get("manim")
    except (OSError, tomllib.TOMLDecodeError):
        custom = None
    p = Path(custom).expanduser() if custom else DEFAULT_MANIM
    return p if p.exists() else (Path(found) if (found := shutil.which("manim")) else None)


def out(text: str, figure: dict | None = None) -> int:
    print(json.dumps({"text": text} | ({"figure": figure} if figure else {}), ensure_ascii=False))
    return 0


def main(argv: list[str]) -> int:
    topic = argv[1].strip() if len(argv) == 2 else ""
    pick = next((t for t in TEMPLATES if re.search(t[0], topic, re.IGNORECASE)), None)
    if pick is None:
        names = "、".join(t[2] for t in TEMPLATES)
        return out(f"說明短片目前只有這幾種：{names}。「{topic}」還沒有範本。")
    _, scene, name, say = pick
    manim = manim_path()
    if manim is None:
        return out("這台還沒有裝 manim（說明短片要用）。可以裝在獨立的 venv：uv venv ~/.local/share/pod-assistant/manim-venv，"
                   "再 uv pip install --python ~/.local/share/pod-assistant/manim-venv/bin/python manim。")
    media = RUN / "manim"
    images = RUN / "images"
    images.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run([str(manim), "-qm", "--disable_caching", "--progress_bar", "none", "--media_dir", str(media),
                        "-o", scene, str(HERE / "scenes.py"), scene], capture_output=True, timeout=55, check=True, cwd=str(RUN))
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
        print(f"manim 失敗：{type(e).__name__}", file=sys.stderr)
        return 4
    found = next(media.glob(f"videos/scenes/*/{scene}.mp4"), None)
    if found is None:
        print("manim 沒有產生影片", file=sys.stderr)
        return 4
    dest = images / f"clip-{scene}.mp4"
    shutil.move(str(found), dest)
    shutil.rmtree(media, ignore_errors=True)
    return out(say, {"kind": "video", "path": str(dest), "caption": f"{name}（說明動畫）", "source": "本機以 manim 產生"})


if __name__ == "__main__":
    sys.exit(main(sys.argv))
