"""weather plugin：python3 -I weather.py PLACE。wttr.in 的 JSON（format=j1），整理成給模型讀的中文；只用標準函式庫。"""

import datetime as dt
import json
import sys
import urllib.parse
import urllib.request

UA = "curl/8 pod-assistant"
# 預設城市常設成英文（config.toml 的 [weather] city = "Taipei"）：說的時候用中文名稱（#300：「Taipei 現在小雨」）；查詢照原本的名稱
ZH_CITY = {"taipei": "台北", "new taipei": "新北", "keelung": "基隆", "taoyuan": "桃園", "hsinchu": "新竹", "miaoli": "苗栗",
           "taichung": "台中", "changhua": "彰化", "nantou": "南投", "yunlin": "雲林", "chiayi": "嘉義", "tainan": "台南",
           "kaohsiung": "高雄", "pingtung": "屏東", "yilan": "宜蘭", "hualien": "花蓮", "taitung": "台東", "penghu": "澎湖",
           "kinmen": "金門", "tokyo": "東京", "osaka": "大阪", "kyoto": "京都", "seoul": "首爾", "hong kong": "香港",
           "singapore": "新加坡", "london": "倫敦", "paris": "巴黎", "new york": "紐約"}
WEEKDAYS = "一二三四五六日"
PERIODS = (("清晨", "300"), ("上午", "900"), ("下午", "1500"), ("晚上", "2100"))


# wttr.in 有些天氣沒有中文（#300：「新竹現在Patchy rain nearby」）：常見的自己翻；不認得的照原文
DESC_ZH = {"patchy rain nearby": "附近有零星降雨", "patchy rain possible": "可能有零星降雨", "patchy light rain": "零星小雨",
           "light rain": "小雨", "moderate rain": "中雨", "heavy rain": "大雨", "light drizzle": "毛毛雨", "patchy light drizzle": "零星毛毛雨",
           "light rain shower": "短暫小雨", "moderate or heavy rain shower": "短暫大雨", "torrential rain shower": "豪雨",
           "overcast": "陰天", "cloudy": "多雲", "partly cloudy": "局部多雲", "sunny": "晴天", "clear": "晴朗", "mist": "薄霧", "fog": "霧",
           "thundery outbreaks possible": "可能有雷雨", "thundery outbreaks in nearby": "附近有雷雨",
           "patchy light rain with thunder": "零星雷陣雨", "moderate or heavy rain with thunder": "雷雨"}


HERE = "@here"
# wttr.in（WWO）的天氣代碼 → 卡片的圖示（#311）
_CODES = {"sun": {113}, "partly": {116}, "cloud": {119, 122}, "fog": {143, 248, 260},
          "rain": {176, 263, 266, 293, 296, 353, 185, 281, 284, 311, 314},
          "heavy": {299, 302, 305, 308, 356, 359},
          "thunder": {200, 386, 389, 392, 395},
          "snow": {179, 182, 227, 230, 317, 320, 323, 326, 329, 332, 335, 338, 350, 362, 365, 368, 371, 374, 377}}


def icon(block: dict) -> str:
    code = int(block.get("weatherCode", 0) or 0)
    return next((k for k, codes in _CODES.items() if code in codes), "cloud")


def day_figure(w: dict, labels: dict) -> dict:
    day = dt.date.fromisoformat(w["date"])
    hours = {h["time"]: h for h in w["hourly"]}
    # 白天的代表：中午那一格；沒有就取降雨機率最高的
    mid = hours.get("1200") or max(w["hourly"], key=lambda h: int(h["chanceofrain"]))
    return {"label": labels.get(day, f"{day.month}/{day.day}"), "date": f"{day.month}/{day.day}（{WEEKDAYS[day.weekday()]}）",
            "icon": icon(mid), "desc": desc(mid), "min": int(w["mintempC"]), "max": int(w["maxtempC"]),
            "rain": max(int(h["chanceofrain"]) for h in w["hourly"])}


def desc(block: dict) -> str:
    zh = block.get("lang_zh-tw") or block.get("lang_zh") or []
    text = (zh[0]["value"] if zh else block["weatherDesc"][0]["value"]).strip()
    return DESC_ZH.get(text.lower(), text) if text.isascii() else text


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[1].strip():
        print("用法：weather.py 地點", file=sys.stderr)
        return 2
    place = argv[1].strip()
    # 「@here」：沒說地點、也沒設定預設城市（#311）。wttr.in 不帶地點時依連線的 IP 判斷位置（和平常查天氣送出的一樣，只是不帶地名）
    here = place == HERE
    url = "https://wttr.in/" + ("" if here else urllib.parse.quote(place)) + "?format=j1&lang=zh-tw"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=12) as r:
            data = json.loads(r.read())
    except (OSError, ValueError) as e:
        print(f"查不到天氣：{type(e).__name__}", file=sys.stderr)
        return 4
    area = data.get("nearest_area", [{}])[0]
    name = "、".join(x for x in (area.get("areaName", [{}])[0].get("value"), area.get("country", [{}])[0].get("value")) if x)
    found = ""
    if here:
        # wttr.in 只給英文的小地名（舊式拼音，每次可能不同），對不到可靠的中文：主名稱寫「目前位置」，原文放附註
        found = area.get("areaName", [{}])[0].get("value") or ""
        place = ZH_CITY.get(found.strip().lower(), "目前位置")
    today = dt.date.today()
    labels = {today: "今天", today + dt.timedelta(1): "明天", today + dt.timedelta(2): "後天"}
    c = data["current_condition"][0]
    out = [f"地點：{place}（wttr.in 對到的是 {name or '不明'}；"
           + ("使用者沒說地點、也沒設定預設城市，這是依網路位置判斷的，用 VPN 時可能不準；" if here else "")
           + "對錯了的話請使用者說清楚）",
           f"現在：{desc(c)}，{c['temp_C']}°C（體感 {c['FeelsLikeC']}°C），濕度 {c['humidity']}%"]
    for w in data.get("weather", [])[:3]:
        day = dt.date.fromisoformat(w["date"])
        hours = {h["time"]: h for h in w["hourly"]}
        rain = max(int(h["chanceofrain"]) for h in w["hourly"])
        parts = "；".join(f"{p} {desc(hours[t])} 降雨 {hours[t]['chanceofrain']}%" for p, t in PERIODS if t in hours)
        out.append(f"{labels.get(day, '')} {day.month} 月 {day.day} 日（星期{WEEKDAYS[day.weekday()]}）：{w['mintempC']}–{w['maxtempC']}°C，"
                   f"最高降雨機率 {rain}%。{parts}")
    if days := data.get("weather", [])[:3]:
        last = dt.date.fromisoformat(days[-1]["date"])
        # #217：「新竹這週末天氣」（星期二問）模型把星期四的預報說成週末
        out.append(f"預報只到 {last.month} 月 {last.day} 日（星期{WEEKDAYS[last.weekday()]}）；更後面的日子（例如週末、下週）這裡查不到，要照實說。")
    # 只問「今天天氣」這類時，Pod 直接說這兩句（#277：模型改寫要 4–5 秒）；問明天、週末、要不要帶傘時 agent 不用它，照舊交給模型
    shown = ZH_CITY.get(place.strip().lower(), place)
    gap = " " if shown[-1:].isascii() else ""  # 對照表沒有的英文地名：「Lisbon 現在」
    say = [f"{shown}{gap}現在{desc(c)}，{c['temp_C']}°C（體感 {c['FeelsLikeC']}°C）" + ("——依網路位置判斷。" if here else "。")]
    if days:
        t = days[0]
        rain = max(int(h["chanceofrain"]) for h in t["hourly"])
        tip = "，出門帶把傘" if rain >= 50 else ""
        say.append(f"今天 {t['mintempC']}–{t['maxtempC']}°C，降雨機率最高 {rain}%{tip}。")
    figure = {
        "kind": "weather", "place": shown, "note": (f"依網路位置判斷：{found} 附近" if found else "依網路位置判斷") if here else "",
        "source": "wttr.in",
        "now": {"icon": icon(c), "desc": desc(c), "temp": int(c["temp_C"]), "feels": int(c["FeelsLikeC"]),
                "humidity": int(c["humidity"]), "rain": max((int(h["chanceofrain"]) for h in days[0]["hourly"]), default=0) if days else 0},
        "days": [day_figure(w, labels) for w in days],
    }
    print(json.dumps({"text": "\n".join(out), "say": say, "figure": figure}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
