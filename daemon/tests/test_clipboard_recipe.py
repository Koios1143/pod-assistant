"""recipes/convert/clipboard-image-to-jpg.toml run for real (sh, grep, magick) against fake wl-paste / wl-copy on PATH.

The real clipboard is never touched: the fakes read and write files in tmp_path."""

import shutil
import subprocess
from pathlib import Path

import pytest
from test_brain import DIRECT, Harness, option_ids, say_of, texts

from pod_assistant.executor import ProcessExecutor

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(shutil.which("magick") is None, reason="needs ImageMagick"),
]

RECIPE = Path(__file__).parents[2] / "recipes" / "convert" / "clipboard-image-to-jpg.toml"

WL_PASTE = """#!/bin/sh
if [ "$1" = "--list-types" ]; then
  [ -s "$FAKE_CLIP/types" ] || { echo "Nothing is copied" >&2; exit 1; }
  cat "$FAKE_CLIP/types"
elif [ "$1 $2" = "--type image/png" ] && grep -qx image/png "$FAKE_CLIP/types"; then
  cat "$FAKE_CLIP/data"
else
  echo "Clipboard content is not available as requested type" >&2; exit 1
fi
"""

WL_COPY = """#!/bin/sh
echo "$@" > "$FAKE_CLIP/copy-args"
cat > "$FAKE_CLIP/copied"
"""


class Clipboard:
    def __init__(self, root: Path, monkeypatch):
        self.dir = root / "clip"
        bin_ = root / "bin"
        self.dir.mkdir()
        bin_.mkdir()
        for name, body in (("wl-paste", WL_PASTE), ("wl-copy", WL_COPY)):
            (bin_ / name).write_text(body)
            (bin_ / name).chmod(0o755)
        monkeypatch.setenv("PATH", f"{bin_}:{Path(shutil.which('magick')).parent}:/usr/bin:/bin")
        monkeypatch.setenv("FAKE_CLIP", str(self.dir))

    def holds(self, types: str, data: bytes = b"") -> None:
        (self.dir / "types").write_text(types)
        (self.dir / "data").write_bytes(data)

    @property
    def copied(self) -> bytes | None:
        path = self.dir / "copied"
        return path.read_bytes() if path.exists() else None


def png(tmp_path: Path) -> bytes:
    out = tmp_path / "shot.png"
    subprocess.run(["magick", "-size", "8x8", "xc:#ff000080", str(out)], check=True)
    return out.read_bytes()


@pytest.fixture
def clip(tmp_path, monkeypatch):
    return Clipboard(tmp_path, monkeypatch)


def harness(tmp_path: Path) -> Harness:
    return Harness(tmp_path, ProcessExecutor(), DIRECT, texts=[RECIPE.read_text(encoding="utf-8")])


async def test_png_in_the_clipboard_comes_back_as_jpeg(tmp_path, clip):
    clip.holds("image/png\n", png(tmp_path))
    h = harness(tmp_path)
    say = say_of(await h.query("幫我把這個轉成 jpg"))
    # 多行的腳本不塞進對話框，提案只說要做什麼，完整指令在 ▸ 解說（#228）
    assert texts(say)[-1] == "proposal:要執行「剪貼簿的圖片轉成 JPG」嗎？（完整指令在 ▸ 解說）"
    assert option_ids(say) == ["run", "explain", "cancel"]
    from pod_assistant.brain import _command_in_explain
    assert _command_in_explain(h.brain.recipes["clipboard-image-to-jpg"], ())  # ▸ 解說 會附上完整指令（長的開在文件面板）
    assert clip.copied is None
    done = say_of(await h.choose(say.turn, "run"))
    assert texts(done) == ["report:已把剪貼簿的圖片轉成 JPEG 放回剪貼簿，可以直接貼上。"]
    assert clip.copied[:3] == b"\xff\xd8\xff"
    assert (clip.dir / "copy-args").read_text().split() == ["--type", "image/jpeg"]
    [action] = h.actions()
    assert action["recipe"] == "clipboard-image-to-jpg" and action["risk"] == "write" and action["argv"][:2] == ["sh", "-c"]


@pytest.mark.parametrize("types", ["", "text/plain;charset=utf-8\nTEXT\n", "text/uri-list\n"])
async def test_no_png_in_the_clipboard_says_so_and_leaves_it_alone(tmp_path, clip, types):
    clip.holds(types)
    h = harness(tmp_path)
    say = say_of(await h.query("幫我把這個轉成 jpg"))
    failed = say_of(await h.choose(say.turn, "run"))
    assert texts(failed) == [
        "alert:執行失敗（exit 3）。",
        "report:錯誤訊息的最後幾行：\n剪貼簿裡沒有 PNG 圖片：先截圖，或在圖片上按右鍵複製，再試一次。",
    ]
    assert clip.copied is None


async def test_a_broken_image_is_not_copied_over_the_clipboard(tmp_path, clip):
    clip.holds("image/png\n", b"not a png")
    h = harness(tmp_path)
    say = say_of(await h.query("幫我把這個轉成 jpg"))
    failed = say_of(await h.choose(say.turn, "run"))
    assert texts(failed)[0].startswith("alert:執行失敗")
    assert clip.copied is None
