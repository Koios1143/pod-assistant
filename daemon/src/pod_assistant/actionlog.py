"""操作紀錄（§11）：Pod 每執行一個有副作用的指令，就在 actions.jsonl 追加一行。"""

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .recipe import RiskLevel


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

    @staticmethod
    def now() -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")


class ActionLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def append(self, record: ActionRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")
