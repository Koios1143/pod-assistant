"""UI/daemon wire protocol (schema/protocol.md): one JSON object per line."""

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

PROTOCOL_VERSION = 1

Tag = Literal["report", "proposal", "alert", "query"]
PodState = Literal["idle", "thinking", "working", "report", "alert"]


class _Message(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class Segment(_Message):
    tag: Tag
    text: str
    # 誰寫的這一段：沒有 = Pod 自己（recipe、規則、提案與警告）；model = 本地模型；bunker = 地堡（遠端 AI）。
    # UI 在前綴旁標出來（design.md §4.5），取代原本整段的「以下是本地模型的回答，未經確認。」
    source: Literal["model", "bunker"] | None = None
    # 前綴旁的小字附註（〔判斷：…〕）：這一段怎麼來的，不另外佔一段
    note: str | None = None
    # 這一段裡的 LaTeX 式子：原文（含 $ 等符號）→ 畫好的 PNG（mathtex.py）；UI 把原文換成圖片
    math: dict[str, str] | None = None
    # 每張公式圖的高度（px）：字比較小的地方（對話紀錄 16 px）照比例縮小（#305）
    math_h: dict[str, int] | None = None


class Option(_Message):
    id: str
    label: str


class Hello(_Message):
    type: Literal["hello"] = "hello"
    client: Literal["ui", "cli"]
    version: int = PROTOCOL_VERSION


class Query(_Message):
    type: Literal["query"] = "query"
    text: str
    context: dict[str, Any] | None = None


class Choose(_Message):
    type: Literal["choose"] = "choose"
    turn: str
    option: str


class Ack(_Message):
    type: Literal["ack"] = "ack"
    turn: str
    index: int = Field(ge=0)


class Dismiss(_Message):
    type: Literal["dismiss"] = "dismiss"


class PanelSubmit(_Message):
    """浮動面板（design.md §4.8）裡使用者確認的內容：目前只有地堡的預覽（可以改過）。"""

    type: Literal["panel_submit"] = "panel_submit"
    id: str
    content: str


class PanelCancel(_Message):
    type: Literal["panel_cancel"] = "panel_cancel"
    id: str


class Say(_Message):
    type: Literal["say"] = "say"
    turn: str
    segments: list[Segment] = Field(min_length=1)
    options: list[Option] | None = None


class State(_Message):
    type: Literal["state"] = "state"
    pod: PodState


class Error(_Message):
    type: Literal["error"] = "error"
    message: str


class Indicator(_Message):
    """連網、錄影的 plugin 工作期間的可見指示（支柱 3）：on 之後一定有同一個 kind 的 off。"""

    type: Literal["indicator"] = "indicator"
    kind: Literal["network", "record"]
    on: bool


class ChartSeries(_Message):
    label: str = Field(max_length=40)
    points: list[tuple[str, float]] = Field(min_length=2, max_length=400)


class Chart(_Message):
    """圖表面板（kind chart）的內容：折線圖，x 是標籤（日期），y 是數值。plugin 的 figure 照這個格式（plugins.py 檢查）。"""

    title: str = Field(max_length=60)
    unit: str = Field(default="", max_length=20)
    series: list[ChartSeries] = Field(min_length=1, max_length=3)
    source: str = Field(default="", max_length=80)
    digits: int = Field(default=2, ge=0, le=6)
    # trend：x 是日期，標出最新值與期間漲跌；function：x 是數值，標出式子與 x 軸（plot plugin）
    style: Literal["trend", "function"] = "trend"


class ImageFigure(_Message):
    """圖片卡片（kind image）的內容：本機的圖片檔（plugin 下載或截圖的，在 $XDG_RUNTIME_DIR/pod-assistant/images），說明與出處。"""

    kind: Literal["image", "video"] = "image"  # video：explain-clips 的說明動畫（mp4，靜音循環播放）
    path: str = Field(max_length=300)
    caption: str = Field(default="", max_length=80)
    source: str = Field(default="", max_length=300)


class WeatherNow(_Message):
    icon: Literal["sun", "partly", "cloud", "fog", "rain", "heavy", "thunder", "snow"]
    desc: str = Field(max_length=30)
    temp: int
    feels: int
    humidity: int
    rain: int = 0       # 今天的最高降雨機率（%）


class WeatherPeriod(_Message):
    """一天裡的一個時段（清晨、上午、下午、晚上）：問「今晚會冷嗎」「明天早上會下雨嗎」時 Pod 用它直接回答（#317）。"""

    name: Literal["清晨", "上午", "下午", "晚上"]
    desc: str = Field(max_length=30)
    temp: int
    feels: int
    rain: int


class WeatherDay(_Message):
    label: str = Field(max_length=10)     # 今天、明天、後天
    date: str = Field(max_length=12)      # 12/9（二）
    icon: Literal["sun", "partly", "cloud", "fog", "rain", "heavy", "thunder", "snow"]
    desc: str = Field(max_length=30)
    min: int
    max: int
    rain: int
    periods: list[WeatherPeriod] = Field(default=[], max_length=4)   # 只有前三天（wttr.in）有


class WeatherFigure(_Message):
    """天氣卡片（kind weather，#311）：現在的天氣與一週預報（前三天 wttr.in、之後 Open-Meteo，#312），UI 用圖示排版。"""

    kind: Literal["weather"] = "weather"
    place: str = Field(max_length=40)
    note: str = Field(default="", max_length=60)   # 例如「依網路位置判斷」
    now: WeatherNow
    days: list[WeatherDay] = Field(max_length=7)
    source: str = Field(default="wttr.in", max_length=40)


class Panel(_Message):
    """開一個浮動面板（design.md §4.8）。kind editor：content 是可以修改的純文字，使用者送出 panel_submit 或 panel_cancel。
    kind document：唯讀的純文字（長的解說），使用者看完關掉，不回任何訊息。kind chart：content 是 Chart 的 JSON，UI 畫成折線圖，不回訊息。kind image：content 是 ImageFigure 的 JSON。"""

    type: Literal["panel"] = "panel"
    id: str
    kind: Literal["editor", "document", "chart", "image", "video", "weather"]
    title: str
    content: str
    # document：內容裡的 LaTeX 式子，原文 → PNG（同 Segment.math，#282）
    math: dict[str, str] | None = None


ClientMessage = Hello | Query | Choose | Ack | Dismiss | PanelSubmit | PanelCancel
ServerMessage = Say | State | Error | Indicator | Panel
Message = ClientMessage | ServerMessage

_adapter: TypeAdapter[Message] = TypeAdapter(Annotated[Message, Field(discriminator="type")])
_known_types = {"hello", "query", "choose", "ack", "dismiss", "panel_submit", "panel_cancel", "say", "state", "error", "indicator", "panel"}


def parse_line(line: str | bytes) -> Message | None:
    """Parse one line. Unknown `type` returns None; malformed JSON or fields raise ValueError."""
    try:
        raw = json.loads(line)
    except json.JSONDecodeError as e:
        raise ValueError(f"not JSON: {e}") from e
    if not isinstance(raw, dict) or "type" not in raw:
        raise ValueError("message needs a `type` field")
    if raw["type"] not in _known_types:
        return None
    try:
        return _adapter.validate_python(raw)
    except ValidationError as e:
        raise ValueError(str(e)) from e


def serialize(msg: Message) -> bytes:
    return msg.model_dump_json(exclude_none=True).encode() + b"\n"
