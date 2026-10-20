#!/usr/bin/env python3
"""Rehearses the demo (docs/demo.md) against a running pod-daemon and prints what Pod says.

  python3 tools/demo/rehearse.py [--socket PATH] [--explain] [QUERY ...]

Each query starts fresh: a `dismiss` first, as if Esc had been pressed between the steps (--keep sends it only once).
Options are always answered with 取消 (cancel), 了解 (ok) or 都不是 (none), so nothing runs, nothing is
copied and nothing is forced. --explain picks 解說 once first when it is offered (it only shows text).
Only the standard library: any python3 works.
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

DEMO = ["幫我截圖整個螢幕", "幫我把這個轉成 jpg", "關閉獨顯的程式是什麼，語法怎麼做", "跟我說一個笑話"]
SAFE_ANSWERS = ("cancel", "ok", "none")
PREFIX = {"report": "報告", "proposal": "提案", "alert": "警告", "query": "詢問"}
READ_TIMEOUT = 120.0


def default_socket() -> Path:
    return Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "pod" / "daemon.sock"


class Session:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer

    async def send(self, msg: dict) -> None:
        self.writer.write((json.dumps(msg, ensure_ascii=False) + "\n").encode())
        await self.writer.drain()

    async def recv(self) -> dict:
        line = await asyncio.wait_for(self.reader.readline(), READ_TIMEOUT)
        if not line:
            raise ConnectionError("daemon closed the connection")
        return json.loads(line)

    async def step(self) -> dict | None:
        """Reads until Pod asks for a choice (returns that say) or ends the turn with state idle (returns None)."""
        while True:
            msg = await self.recv()
            if msg.get("type") == "say":
                show(msg)
                if msg.get("options"):
                    return msg
            elif msg.get("type") == "error":
                print(f"  [error] {msg.get('message')}")
            elif msg.get("type") == "state" and msg.get("pod") == "idle":
                return None


def show(say: dict) -> None:
    for seg in say["segments"]:
        text = seg["text"].replace("\n", "\n      ")
        print(f"  {PREFIX.get(seg['tag'], seg['tag'])}：{text}")
    if say.get("options"):
        print("  " + "  ".join(f"▸ {o['label']}" for o in say["options"]))


def pick(options: list[dict], explained: bool, want_explain: bool) -> str | None:
    ids = [o["id"] for o in options]
    if want_explain and not explained and "explain" in ids:
        return "explain"
    return next((i for i in SAFE_ANSWERS if i in ids), None)


async def rehearse(socket: Path, queries: list[str], want_explain: bool, keep: bool) -> int:
    reader, writer = await asyncio.open_unix_connection(str(socket))
    s = Session(reader, writer)
    await s.send({"type": "hello", "client": "cli", "version": 1})
    await s.recv()  # the daemon answers hello with the current state
    for n, query in enumerate(queries, start=1):
        if not keep or n == 1:
            await s.send({"type": "dismiss"})
        print(f"\n[{n}] 使用者：{query}")
        start = time.monotonic()
        await s.send({"type": "query", "text": query})
        say = await s.step()
        explained = False
        while say is not None:
            choice = pick(say["options"], explained, want_explain)
            if choice is None:
                print(f"  （沒有安全的選項可選：{[o['id'] for o in say['options']]}，停在這裡）")
                break
            label = next(o["label"] for o in say["options"] if o["id"] == choice)
            print(f"  → 選 ▸ {label}")
            explained = explained or choice == "explain"
            await s.send({"type": "choose", "turn": say["turn"], "option": choice})
            say = await s.step()
        print(f"  （{time.monotonic() - start:.1f} 秒）")
    await s.send({"type": "dismiss"})
    writer.close()
    await writer.wait_closed()
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("queries", nargs="*", help="預設是 docs/demo.md 的四句")
    p.add_argument("--socket", type=Path, default=default_socket())
    p.add_argument("--explain", action="store_true", help="有 ▸ 解說 時先選一次")
    p.add_argument("--keep", action="store_true", help="句子之間不送 dismiss（測追問、slot 詢問）")
    args = p.parse_args()
    try:
        return asyncio.run(rehearse(args.socket, args.queries or DEMO, args.explain, args.keep))
    except (ConnectionError, FileNotFoundError, TimeoutError) as e:
        print(f"連不上 daemon 或 daemon 沒有回應（{args.socket}）：{e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
