"""Router 評估資料集（eval/router.jsonl）的格式與涵蓋率統計。"""

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from pydantic import StringConstraints, ValidationError, model_validator

from .errors import describe_errors
from .recipe import ID_PATTERN, ContextSource, Scalar, StrictModel, Text

Intent = Literal["fact", "howto", "do", "diagnose", "chat", "followup"]
Expect = Annotated[str, StringConstraints(pattern=rf"^(none|{ID_PATTERN[1:-1]})$")]


class EvalEntry(StrictModel):
    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]+$")]
    query: Text
    intent: Intent
    expect: Expect
    context: dict[ContextSource, str] | None = None
    follow: str | None = None
    slots: dict[Text, Scalar] | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _follow_iff_followup(self):
        if (self.intent == "followup") != (self.follow is not None):
            raise ValueError("follow 只能（而且一定要）用在 intent = followup")
        return self


@dataclass(frozen=True)
class EvalError:
    line: int
    message: str


@dataclass
class EvalReport:
    entries: list[EvalEntry] = field(default_factory=list)
    errors: list[EvalError] = field(default_factory=list)

    def by_intent(self) -> Counter[str]:
        return Counter(e.intent for e in self.entries)

    def expect_none(self) -> int:
        return sum(e.expect == "none" for e in self.entries)

    def expect_existing(self, known: set[str]) -> int:
        return sum(e.expect in known for e in self.entries)

    def pending(self, known: set[str]) -> list[tuple[str, int]]:
        """還沒寫的 recipe id 與需要它的句數，多的在前。"""
        counts = Counter(e.expect for e in self.entries if e.expect != "none" and e.expect not in known)
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def check_file(path: Path) -> EvalReport:
    report = EvalReport()
    seen: set[str] = set()
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue

        def fail(message: str) -> None:
            report.errors.append(EvalError(lineno, message))

        try:
            entry = EvalEntry.model_validate(json.loads(raw))
        except json.JSONDecodeError as exc:
            fail(f"不是合法的 JSON：{exc.msg}")
            continue
        except ValidationError as exc:
            for loc, msg in describe_errors(exc):
                fail(f"{loc}：{msg}" if loc else msg)
            continue
        if entry.id in seen:
            fail(f"id「{entry.id}」重複")
        if entry.follow is not None and entry.follow not in seen:
            fail(f"follow「{entry.follow}」必須是前面出現過的 id")
        seen.add(entry.id)
        report.entries.append(entry)
    return report
