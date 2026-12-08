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
# 「幫我記一下明天要繳電費」（#248：模型回「已記錄」，什麼都沒記）也是提醒
TRIGGER = re.compile(r"(?:提醒我|提醒一下|叫我|記得提醒我|通知我|幫我記(?:一下|著|住)?|記一下|別忘了|不要忘記)")
RELATIVE = re.compile(rf"(?P<n>{NUM}|半)\s*(?:個)?\s*(?P<unit>秒鐘?|分鐘?|小時|鐘頭)\s*(?:之)?後")
ABSOLUTE = re.compile(
    rf"(?P<day>今天|明天|後天)?\s*(?P<part>早上|上午|中午|下午|傍晚|晚上)?\s*(?P<h>{NUM})\s*(?:點|時|:|：)\s*(?:(?P<m>{NUM})\s*分?|(?P<half>半))?"
)
WEEKDAYS = "一二三四五六日"
DESCRIPTION = "Pod 提醒："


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


# 只說了哪天、沒說幾點（「明天要繳電費」）：照時段給一個時間，提案時說是自己定的
DAY_ONLY = re.compile(r"(?P<day>明天|後天)\s*(?P<part>早上|上午|中午|下午|傍晚|晚上)?")
DEFAULT_HOUR = {None: 9, "早上": 9, "上午": 9, "中午": 12, "下午": 14, "傍晚": 18, "晚上": 20}


@dataclass(frozen=True)
class Reminder:
    when: datetime
    message: str
    guessed: bool = False  # 時間是 Pod 依「明天」「明天晚上」定的

    def unit(self) -> str:
        return f"pod-remind-{self.when:%Y%m%d-%H%M%S}"

    def argv(self) -> list[str]:
        return [
            "systemd-run", "--user", "--unit", self.unit(), "--description", f"{DESCRIPTION}{self.message}", "--on-calendar", f"{self.when:%Y-%m-%d %H:%M:%S}",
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


# 計時器、番茄鐘（#323：「幫我設一個 25 分鐘的番茄鐘」沒有「提醒我」，交給模型寫 sleep 25m && notify-send，5.7 秒）
TIMER = re.compile(rf"(?:(?P<n>{NUM}|半)\s*(?:個)?\s*(?P<unit>秒鐘?|分鐘?|小時|鐘頭)\s*(?:的)?\s*)?(?P<what>番茄鐘|計時器?|倒數計時|倒數|timer)", re.I)
TIMER_AFTER = re.compile(rf"(?P<what>計時|倒數)\s*(?P<n>{NUM}|半)\s*(?:個)?\s*(?P<unit>秒鐘?|分鐘?|小時|鐘頭)")
TIMER_VERB = re.compile(r"設|開|來|啟動|幫我|開始|計時|倒數|一個|個|timer", re.I)


def parse_timer(text: str, now: datetime) -> Reminder | None:
    m = TIMER_AFTER.search(text) or TIMER.search(text)
    if m is None or not TIMER_VERB.search(text) or re.search(r"怎麼|如何|是什麼|取消|關掉|停", text):
        return None
    tomato = m["what"] == "番茄鐘"
    if m["n"] is None:
        if not tomato:
            return None
        n, unit = 25.0, "分鐘"  # 番茄鐘的標準長度
    else:
        n, unit = (0.5 if m["n"] == "半" else number(m["n"])), m["unit"]
    if n is None or n <= 0:
        return None
    delta = timedelta(seconds=n) if unit.startswith("秒") else timedelta(hours=n) if unit in ("小時", "鐘頭") else timedelta(minutes=n)
    label = f"{n:g} {'秒' if unit.startswith('秒') else '小時' if unit in ('小時', '鐘頭') else '分鐘'}"
    message = f"番茄鐘 {label}到了，起來休息一下" if tomato else f"{label}的計時到了"
    return Reminder((now + delta).replace(microsecond=0), message)


def parse(text: str, now: datetime) -> Reminder | None:
    trig = TRIGGER.search(text)
    if trig is None:
        return parse_timer(text, now)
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
    if m := DAY_ONLY.search(text):
        day = {"明天": 1, "後天": 2}[m["day"]]
        when = (now + timedelta(days=day)).replace(hour=DEFAULT_HOUR[m["part"]], minute=0, second=0, microsecond=0)
        return Reminder(when, _clean_message(text, [m.span(), trig.span()]), guessed=True)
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
    label = {0: "今天", 1: "明天", 2: "後天"}.get(day, f"{when:%m/%d}" if when.year == now.year else f"{when:%Y/%m/%d}")
    mins = round((when - now).total_seconds() / 60)
    rel = f"{mins} 分鐘後" if mins < 120 else f"{mins // 60} 小時 {mins % 60} 分鐘後" if mins < 48 * 60 else f"{day} 天後"
    return f"{label} {when:%H:%M}（{rel}）"


_TIME_PART = (r"(?:(?:現在|目前)?\s*(?:幾點(?:幾分)?了?|幾點鐘|什麼時間|時間是?多少)|(?:現在|目前)\s*的?\s*時間(?:是)?(?:幾點)?|(?:今天|現在)?\s*(?:是)?\s*(?:幾月)?幾號|(?:今天)?\s*(?:是)?\s*(?:星期|禮拜)幾"
              r"|今天\s*(?:是)?\s*(?:幾月幾日|日期))")
# 「今天幾號是星期幾」「今天幾月幾號，星期幾」：幾個問法串在一起也算（#180：之前交給模型，6 秒）。
# 「現在時間」（#198：使用者實際的句子，被 desktop/copy-datetime 接走、把時間複製到剪貼簿）
TIME_QUESTION = re.compile(rf"{_TIME_PART}(?:\s*[，,、]?\s*(?:又|而且|然後)?\s*{_TIME_PART})*\s*[？?]?")


# 「今天是第幾週」（#243：交給模型 6.9 秒）：ISO 週（週一開始）
WEEK_QUESTION = re.compile(r"(?:今天|現在|這週)?\s*(?:是)?\s*(?:今年)?\s*(?:的)?\s*第\s*幾\s*(?:週|周|個禮拜|個星期)[？?]?")


def time_answer(text: str, now: datetime) -> str | None:
    if WEEK_QUESTION.fullmatch(text.strip()):
        year, week, _ = now.isocalendar()
        monday = now - timedelta(days=now.weekday())
        sunday = monday + timedelta(days=6)
        return f"今天是 {year} 年第 {week} 週（ISO 週，{monday:%m/%d}（一）到 {sunday:%m/%d}（日））。"
    if TIME_QUESTION.fullmatch(text.strip()) is None:
        return None
    return f"現在是 {now.year} 年 {now.month} 月 {now.day} 日（星期{WEEKDAYS[now.weekday()]}）{now:%H:%M}。"


# ── 列出與取消（#67）──────────────────────────────────────────────────────────

LIST_ARGV = ["systemctl", "--user", "show", "pod-remind-*.timer", "-p", "Id", "-p", "Description", "-p", "ActiveState"]
LIST_Q = re.compile(r"(?:我)?(?:有|還有|設了|設定了|現在有)?\s*(?:哪些|什麼|幾個)\s*提醒[？?]?|提醒(?:清單|列表|有哪些)[？?]?|(?:列出|看看?)(?:我的)?提醒")
CANCEL_Q = re.compile(r"(?:把)?(?:取消|刪掉|刪除|關掉|停掉)\s*(?P<what>.{0,12}?)\s*(?:的)?提醒(?:取消|刪掉)?[。！!]?|不用(?:再)?提醒我了?|(?:把)?(?P<what2>.{1,12}?)的提醒(?:取消|刪掉|關掉)[。！!]?")
ALL = re.compile(r"全部|所有|都")
UNIT = re.compile(r"^pod-remind-(\d{8}-\d{6})\.timer$")


@dataclass(frozen=True)
class Active:
    unit: str
    when: datetime
    message: str


def active(show_output: str, now: datetime) -> list[Active]:
    """`systemctl --user show 'pod-remind-*.timer'` 的輸出 → 還沒到時間的提醒（依時間排序）。"""
    out = []
    for block in show_output.strip().split("\n\n"):
        props = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        m = UNIT.match(props.get("Id", ""))
        if m is None or props.get("ActiveState") != "active":
            continue
        when = datetime.strptime(m[1], "%Y%m%d-%H%M%S")
        if when <= now:
            continue
        desc = props.get("Description", "")
        out.append(Active(props["Id"], when, desc.removeprefix(DESCRIPTION) if desc.startswith(DESCRIPTION) else "時間到了"))
    return sorted(out, key=lambda a: a.when)


def wants_list(text: str) -> bool:
    return LIST_Q.fullmatch(text.strip()) is not None


# 「我今天要做什麼」（#238：模型列出今天改過的檔案、說沒有在播音樂）：Pod 沒有行事曆或待辦清單，照實說，再列 Pod 的提醒
AGENDA_Q = re.compile(r"(?:我)?(?:今天|明天|後天|等一下|待會|這週|這禮拜|這星期|本週|下週|下禮拜|週末|這個月)?(?:要做什麼|要幹嘛|有什麼(?:事|行程|安排|計畫)|的行程|的待辦|的計畫)[？?]?|(?:我的)?(?:行程|行事曆|待辦(?:事項|清單)?)(?:是什麼|有哪些)?[？?]?")
AGENDA_NOTE = "Pod 沒有接你的行事曆或待辦清單，只看得到 Pod 自己設定的提醒。要記事情可以說「下午三點提醒我交報告」。"


def wants_agenda(text: str) -> bool:
    return AGENDA_Q.fullmatch(text.strip()) is not None


def cancel_target(text: str) -> str | None:
    """取消提醒的要求 → 要取消哪個（"" 表示沒指定、"*" 表示全部）；不是取消提醒就 None。"""
    t = text.strip()
    if re.search(r"怎麼|如何|為什麼", t):
        return None
    m = CANCEL_Q.fullmatch(t)
    if m is None:
        return None
    what = (m["what"] or m["what2"] or "").strip(" 那個這個一下")
    if ALL.search(what) or ALL.search(t):
        return "*"
    return re.sub(r"^(?:要|去)", "", what)


def pick(items: list[Active], target: str) -> list[Active]:
    if target == "*":
        return items
    if not target:
        return items if len(items) == 1 else []
    return [a for a in items if target in a.message or a.message in target]


def cancel_recipe_dict(chosen: list[Active], now: datetime) -> dict:
    names = "、".join(f"{describe(a.when, now).split('（')[0]} 的「{a.message}」" for a in chosen)
    return {
        "schema": 1, "id": "pod/reminder-cancel", "kind": "command", "title": "取消提醒", "summary": f"取消 {names}",
        "trust": "curated", "source": {"type": "manual"},
        "match": {"examples": ["取消提醒"], "keywords": ["提醒"]},
        "run": {"argv": ["systemctl", "--user", "stop", *(a.unit for a in chosen)]},
        "risk": {"level": "write"},
        "after": {"say": [{"tag": "report", "text": f"取消了：{names}。"}]},
        "explain": {"concept": "Pod 的提醒是 systemd 的使用者 timer；停掉 timer 就不會跳通知。"},
    }


def listing(items: list[Active], now: datetime) -> str:
    if not items:
        return "目前沒有 Pod 設定的提醒。"
    return "還有這些提醒：\n" + "\n".join(f"  {describe(a.when, now)}　{a.message}" for a in items)


HOWTO = re.compile(r".{0,6}(?:怎麼|如何|要怎樣)\s*(?:用\s*Pod\s*)?(?:設定?|取消|刪除?|關掉|看|列出|查)?\s*(?:一個)?\s*提醒[？?]?")
USAGE = ("跟我說「十分鐘後提醒我關火」或「明天早上 8 點提醒我開會」就會設定（確認後才建立）；"
         "「有哪些提醒」列出還沒到的；「取消開會的提醒」或「取消全部提醒」取消。")


def howto(text: str) -> bool:
    return HOWTO.fullmatch(text.strip()) is not None


def cancel_summary(chosen: list[Active], now: datetime) -> str:
    return "要取消 " + "、".join(f"{describe(a.when, now)}的「{a.message}」" for a in chosen) + "。"


# ── 世界時鐘與倒數（#114）：「東京現在幾點」交給模型 13 秒、只說「UTC+9」；「離聖誕節還有幾天」5 秒 ─────────

CITIES = {
    "東京": "Asia/Tokyo", "大阪": "Asia/Tokyo", "日本": "Asia/Tokyo", "首爾": "Asia/Seoul", "韓國": "Asia/Seoul",
    "北京": "Asia/Shanghai", "上海": "Asia/Shanghai", "香港": "Asia/Hong_Kong", "新加坡": "Asia/Singapore",
    "曼谷": "Asia/Bangkok", "雪梨": "Australia/Sydney", "墨爾本": "Australia/Melbourne", "印度": "Asia/Kolkata",
    "倫敦": "Europe/London", "英國": "Europe/London", "巴黎": "Europe/Paris", "法國": "Europe/Paris", "柏林": "Europe/Berlin",
    "德國": "Europe/Berlin", "阿姆斯特丹": "Europe/Amsterdam", "莫斯科": "Europe/Moscow",
    "紐約": "America/New_York", "波士頓": "America/New_York", "華盛頓": "America/New_York", "芝加哥": "America/Chicago",
    "洛杉磯": "America/Los_Angeles", "舊金山": "America/Los_Angeles", "西雅圖": "America/Los_Angeles", "溫哥華": "America/Vancouver",
    "多倫多": "America/Toronto", "夏威夷": "Pacific/Honolulu", "台北": "Asia/Taipei", "台灣": "Asia/Taipei",
}
WORLD_Q = re.compile(rf"^(?P<city>{'|'.join(sorted(CITIES, key=len, reverse=True))})\s*(?:現在)?\s*(?:幾點|是幾點|的時間|時間|幾號)(?:了)?[？?]?$")
HOLIDAYS = {"元旦": (1, 1), "新年": (1, 1), "情人節": (2, 14), "愚人節": (4, 1), "勞動節": (5, 1), "國慶日": (10, 10), "雙十節": (10, 10),
            "萬聖節": (10, 31), "聖誕節": (12, 25), "耶誕節": (12, 25), "跨年": (12, 31)}
UNTIL_Q = re.compile(rf"^(?:離|距離|到)\s*(?:(?P<h>{'|'.join(HOLIDAYS)})|(?P<m>\d{{1,2}})\s*(?:/|月)\s*(?P<d>\d{{1,2}})\s*(?:日|號)?)\s*還有\s*(?:幾|多少)\s*天[？?]?$")


def world_time(text: str, now_utc: datetime) -> str | None:
    """「東京現在幾點」→「東京現在是 12/08 03:21（比台灣快 1 小時）」。now_utc 要帶時區。"""
    from zoneinfo import ZoneInfo
    m = WORLD_Q.match(text.strip())
    if m is None:
        return None
    there = now_utc.astimezone(ZoneInfo(CITIES[m["city"]]))
    here = now_utc.astimezone(ZoneInfo("Asia/Taipei"))
    diff = (there.utcoffset() - here.utcoffset()).total_seconds() / 3600
    rel = "和台灣同一個時間" if diff == 0 else f"比台灣{'快' if diff > 0 else '慢'} {abs(diff):g} 小時"
    return f"{m['city']}現在是 {there:%m/%d %H:%M}（星期{WEEKDAYS[there.weekday()]}，{rel}）。"


def days_until(text: str, now: datetime) -> str | None:
    """「離聖誕節還有幾天」「離 12/31 還有幾天」：今年的已經過了就算明年的。"""
    m = UNTIL_Q.match(text.strip())
    if m is None:
        return None
    month, day = HOLIDAYS[m["h"]] if m["h"] else (int(m["m"]), int(m["d"]))
    try:
        target = now.date().replace(month=month, day=day)
        if target < now.date():
            target = target.replace(year=target.year + 1)
    except ValueError:
        return None
    n = (target - now.date()).days
    name = m["h"] or f" {month}/{day}"
    return f"今天就是{name}。" if n == 0 else f"離{name}（{target:%Y/%m/%d}，星期{WEEKDAYS[target.weekday()]}）還有 {n} 天。"
