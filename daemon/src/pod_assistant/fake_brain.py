"""Scripted stand-in for the router: query substring -> canned turn.

A script is data. `opening` plays on a matching query; `choices` maps an
option id to the steps played on `choose`. A float step is a delay in seconds.
`Say.turn` is overwritten with the live turn id when played.
"""

from dataclasses import dataclass, field

from .protocol import Option, Say, Segment, ServerMessage, State

Step = ServerMessage | float

THINK_SECONDS = 1.0
WORK_SECONDS = 1.5

PROPOSAL_OPTIONS = [Option(id="run", label="執行"), Option(id="explain", label="解說"), Option(id="cancel", label="取消")]


def say(*segments: tuple[str, str], options: list[Option] | None = None) -> Say:
    return Say(turn="", segments=[Segment(tag=t, text=x) for t, x in segments], options=options)  # type: ignore[arg-type]


@dataclass(frozen=True)
class Script:
    keywords: tuple[str, ...]
    opening: list[Step]
    choices: dict[str, list[Step]] = field(default_factory=dict)


SCRIPTS = [
    Script(
        keywords=("png",),
        opening=[
            State(pod="thinking"),
            THINK_SECONDS,
            say(
                ("report", "已確認檔案 logo.svg。SVG 是向量圖，轉成 PNG 需要先決定輸出的像素大小。"),
                ("proposal", "建議使用 rsvg-convert，輸出 logo.png。是否執行？"),
                options=PROPOSAL_OPTIONS,
            ),
            State(pod="report"),
        ],
        choices={
            "run": [
                State(pod="working"),
                WORK_SECONDS,
                say(("report", "已輸出 logo.png。")),
                State(pod="idle"),
            ],
            "explain": [
                say(
                    ("report", "rsvg-convert 是 librsvg 附的轉檔工具，專門把 SVG 畫成點陣圖。"),
                    ("report", "-o 指定輸出檔名；不給 -w 時，大小取自 SVG 內的宣告。"),
                    ("proposal", "是否執行？"),
                    options=[o for o in PROPOSAL_OPTIONS if o.id != "explain"],
                ),
            ],
            "cancel": [say(("report", "已取消。")), State(pod="idle")],
        },
    ),
    Script(
        keywords=("累",),
        opening=[
            State(pod="thinking"),
            THINK_SECONDS,
            say(("report", "已確認使用者疲勞狀態。"), ("proposal", "休息。")),
            State(pod="idle"),
        ],
    ),
    Script(
        keywords=("wifi", "網路"),
        opening=[
            State(pod="thinking"),
            THINK_SECONDS,
            State(pod="alert"),
            say(("alert", "偵測到無線網卡被 rfkill 封鎖。"), ("proposal", "建議執行 rfkill unblock wifi。")),
            State(pod="idle"),
        ],
    ),
]

FALLBACK: list[Step] = [
    State(pod="thinking"),
    THINK_SECONDS,
    say(("query", "尚未理解該需求。請換個說法，或指定要使用的工具。")),
    State(pod="idle"),
]


def pick_script(text: str) -> Script | None:
    lowered = text.lower()
    return next((s for s in SCRIPTS if any(k in lowered for k in s.keywords)), None)
