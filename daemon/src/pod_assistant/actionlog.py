"""private_data/history/ 底下的紀錄，一行一筆 JSON：

- actions.jsonl（§11）：Pod 每執行一個有副作用的指令追加一行（ActionRecord）
- routing.jsonl（§12）：每句交給 router 的 query 追加一行（RoutingRecord）：階段一的結果與分數、模型判斷、最後的結果，
  以及 NoMatch 時 fallback 模型的回答種類、延遲與指令的檢查結果
"""

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .recipe import RiskLevel


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass(frozen=True)
class ActionRecord:
    ts: str
    recipe: str
    trust: str
    query: str
    argv: list[str]
    cwd: str
    exit: int
    risk: RiskLevel
    undo: list[str] | None
    # 模型提的指令有警告時，使用者選「執行…」看過這些警告、再選「確定執行」（§12「警告與確認」）
    confirmed_with_warnings: list[str] = field(default_factory=list)

    @staticmethod
    def now() -> str:
        return now()


@dataclass(frozen=True)
class RoutingRecord:
    ts: str
    query: str
    fts: list[tuple[str, float]]
    sem: list[tuple[str, float]] | None
    stage1: dict[str, Any]
    judge: dict[str, Any] | None
    outcome: dict[str, Any]
    fallback: dict[str, Any] | None = None


class JsonlLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def append(self, record: ActionRecord | RoutingRecord) -> None:
        line = json.dumps(asdict(record), ensure_ascii=False) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)  # 句子與路徑是個人資料
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(line)


class StderrLog:
    """pod-dev serve --dry-run 的路由紀錄：印到 daemon 的 stderr，不寫進使用者的 routing.jsonl（情境測試時看得到工具軌跡，#72）。"""

    def append(self, record: ActionRecord | RoutingRecord) -> None:
        import sys
        print("route " + json.dumps(asdict(record), ensure_ascii=False), file=sys.stderr, flush=True)
