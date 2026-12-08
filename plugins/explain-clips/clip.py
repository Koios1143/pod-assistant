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
