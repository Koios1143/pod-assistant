"""提醒與時間（規則層，2026-12-07 #66）。

「十分鐘後叫我」交給模型時，模型回「已設定在十分鐘後自動關機並重新開機」（什麼都沒做，內容還很嚇人）；
「明天早上 8 點提醒我開會」→ 用 sudo 寫一個把提醒寫進 /tmp 的 systemd 服務。提醒是助理最常被要的事，用規則做：
- 解析「N 分鐘／小時後」「（今天／明天／後天）（早上／下午／晚上）H 點（M 分／半）」與提醒的內容
- 提案 `systemd-run --user --on-calendar=… notify-send …`：一次性的使用者 timer（不用 root、不用裝東西；重開機就沒了），
  時間到跳桌面通知。是寫入，照常確認
- 「現在幾點」「今天幾號」「星期幾」直接回答（原本要等模型 5 秒）
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

CN = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
NUM = r"[0-9０-９]+|[零〇一二兩三四五六七八九十]+"
TRIGGER = re.compile(r"(?:提醒我|提醒一下|叫我|記得提醒我|通知我)")
RELATIVE = re.compile(rf"(?P<n>{NUM}|半)\s*(?:個)?\s*(?P<unit>秒鐘?|分鐘?|小時|鐘頭)\s*(?:之)?後")
ABSOLUTE = re.compile(
    rf"(?P<day>今天|明天|後天)?\s*(?P<part>早上|上午|中午|下午|傍晚|晚上)?\s*(?P<h>{NUM})\s*(?:點|時|:|：)\s*(?:(?P<m>{NUM})\s*分?|(?P<half>半))?"
)
WEEKDAYS = "一二三四五六日"


def number(text: str) -> int | None:
    text = text.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    if text.isdigit():
        return int(text)
    if not text or any(c not in CN for c in text):
        return None
    if text == "十":
        return 10
    if "十" in text:
        tens, _, ones = text.partition("十")
        return (CN[tens] if tens else 1) * 10 + (CN[ones] if ones else 0)
    return CN[text] if len(text) == 1 else None


@dataclass(frozen=True)
class Reminder:
    when: datetime
    message: str

    def unit(self) -> str:
        return f"pod-remind-{self.when:%Y%m%d-%H%M%S}"

    def argv(self) -> list[str]:
        return [
            "systemd-run", "--user", "--unit", self.unit(), "--on-calendar", f"{self.when:%Y-%m-%d %H:%M:%S}",
            "--timer-property=AccuracySec=1s", "notify-send", "-a", "Pod", "-u", "critical", "Pod 提醒", self.message,
        ]


def _clean_message(text: str, spans: list[tuple[int, int]]) -> str:
    out = list(text)
    for a, b in spans:
        for i in range(a, b):
            out[i] = " "
    msg = re.sub(r"\s+", " ", "".join(out)).strip(" ，,。.!！要去在的了")
    msg = re.sub(r"^(?:要|去|在|的|，)+", "", msg).strip()
    msg = msg.replace("{", "").replace("}", "")  # recipe 的模板會把 {名稱} 當成 slot
    return msg[:80] or "時間到了"


def parse(text: str, now: datetime) -> Reminder | None:
    trig = TRIGGER.search(text)
    if trig is None:
        return None
    if m := RELATIVE.search(text):
        n = 0.5 if m["n"] == "半" else number(m["n"])
        if n is None or n <= 0:
            return None
        unit = m["unit"]
        delta = timedelta(seconds=n) if unit.startswith("秒") else timedelta(hours=n) if unit in ("小時", "鐘頭") else timedelta(minutes=n)
        if m["n"] == "半" and unit.startswith("分"):
            return None
        return Reminder((now + delta).replace(microsecond=0), _clean_message(text, [m.span(), trig.span()]))
    if m := ABSOLUTE.search(text):
        h = number(m["h"])
        minute = 30 if m["half"] else (number(m["m"]) if m["m"] else 0)
        if h is None or minute is None or h > 24 or minute > 59:
            return None
        part = m["part"]
        if part in ("下午", "傍晚", "晚上") and h < 12:
            h += 12
        if part == "中午" and h < 6:
            h += 12
        day = {"明天": 1, "後天": 2}.get(m["day"] or "", 0)
        when = (now + timedelta(days=day)).replace(hour=h % 24, minute=minute, second=0, microsecond=0)
        if m["day"] is None and when <= now:
            when += timedelta(days=1) if part or h >= 12 else timedelta(hours=12) if when + timedelta(hours=12) > now else timedelta(days=1)
        if when <= now:
            return None
        return Reminder(when, _clean_message(text, [m.span(), trig.span()]))
    return None


def recipe_dict(rem: Reminder, now: datetime) -> dict:
    """這次提醒的 recipe（curated、write、照常確認）；undo 是停掉這個 timer。"""
    when = describe(rem.when, now)
    return {
        "schema": 1, "id": "pod/reminder", "kind": "command", "title": "設定提醒", "summary": f"{when} 提醒：{rem.message}",
        "trust": "curated", "source": {"type": "manual"},
        "match": {"examples": ["十分鐘後提醒我"], "keywords": ["提醒"]},
        "run": {"argv": rem.argv()},
        "risk": {"level": "write", "undo": ["systemctl", "--user", "stop", rem.unit() + ".timer"]},
        "after": {"say": [{"tag": "report", "text": f"設定好了：{when} 會跳出通知「{rem.message}」。重新開機的話提醒會消失。"}]},
        "explain": {
            "concept": "Pod 用 systemd-run 建一個只跑一次的使用者 timer（不用 root），時間到執行 notify-send 跳桌面通知。\n"
                       "看還有哪些提醒：systemctl --user list-timers 'pod-remind-*'；取消：systemctl --user stop 那個名稱.timer。",
            "args": {"--on-calendar": "在這個時間執行", "notify-send": "跳出桌面通知"},
        },
    }


def describe(when: datetime, now: datetime) -> str:
    day = (when.date() - now.date()).days
    label = {0: "今天", 1: "明天", 2: "後天"}.get(day, f"{when:%m/%d}")
    mins = round((when - now).total_seconds() / 60)
    rel = f"{mins} 分鐘後" if mins < 120 else f"{mins // 60} 小時 {mins % 60} 分鐘後"
    return f"{label} {when:%H:%M}（{rel}）"


TIME_QUESTION = re.compile(r"(?:現在|目前)?\s*(?:幾點了?|幾點鐘|什麼時間|時間是?多少)[？?]?|(?:今天|現在)\s*(?:是)?\s*(?:幾月)?幾號[？?]?|(?:今天)?\s*(?:是)?\s*星期幾[？?]?|今天\s*(?:是)?\s*(?:幾月幾日|日期)[？?]?")


def time_answer(text: str, now: datetime) -> str | None:
    if TIME_QUESTION.fullmatch(text.strip()) is None:
        return None
    return f"現在是 {now.year} 年 {now.month} 月 {now.day} 日（星期{WEEKDAYS[now.weekday()]}）{now:%H:%M}。"
