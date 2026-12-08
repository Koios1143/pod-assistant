"""exchange-rate plugin：python3 -I fx.py 「日幣 3個月」。

fawazahmed0/currency-api（jsDelivr 上每天一份的 JSON，免金鑰）。輸出 JSON：text 給模型讀，figure 給 UI 畫折線圖。只用標準函式庫。
台灣銀行的牌告匯率（rate.bot.com.tw）會擋自動抓取；frankfurter 沒有台幣（2026-12-08 試過）。這裡的匯率是市場的參考中價，不是銀行的買賣價。
"""

import concurrent.futures as cf
import datetime as dt
import json
import re
import sys
import urllib.request

UA = "pod-assistant"
URLS = ("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{date}/v1/currencies/{base}.min.json",
        "https://{date}.currency-api.pages.dev/v1/currencies/{base}.min.json")
# 名稱 → ISO 代碼；長的先比對（「港幣」不要被「幣」吃掉）
NAMES = {
    "jpy": ("日幣", "日圓", "日元", "円", "yen", "jpy"),
    "usd": ("美金", "美元", "usd", "dollar"),
    "eur": ("歐元", "eur", "euro"),
    "cny": ("人民幣", "rmb", "cny"),
    "hkd": ("港幣", "港元", "hkd"),
    "krw": ("韓元", "韓幣", "韓圜", "krw", "won"),
    "gbp": ("英鎊", "gbp", "pound"),
    "aud": ("澳幣", "澳元", "aud"),
    "cad": ("加幣", "加元", "cad"),
    "sgd": ("新加坡幣", "新幣", "sgd"),
    "chf": ("瑞士法郎", "法郎", "chf"),
    "thb": ("泰銖", "thb"),
    "vnd": ("越南盾", "vnd"),
    "twd": ("台幣", "臺幣", "新台幣", "新臺幣", "twd", "ntd"),
    "btc": ("比特幣", "bitcoin", "btc"),
    "eth": ("以太幣", "ethereum", "eth"),
}
ZH = {"jpy": "日圓", "usd": "美元", "eur": "歐元", "cny": "人民幣", "hkd": "港幣", "krw": "韓元", "gbp": "英鎊", "aud": "澳幣",
      "cad": "加幣", "sgd": "新加坡幣", "chf": "瑞士法郎", "thb": "泰銖", "vnd": "越南盾", "twd": "新台幣", "btc": "比特幣", "eth": "以太幣"}
CN_NUM = {"一": 1, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "半": 0.5}
MAX_POINTS = 45


def currencies(text: str) -> list[str]:
    low = text.lower()
    found: list[tuple[int, str]] = []
    for code, names in NAMES.items():
        hits = [low.find(n) for n in names if n in low]
        if hits:
            found.append((min(hits), code))
    found.sort()
    return [c for _, c in found]


def amount(text: str) -> float | None:
    """「10 萬日幣」「5000 円」「三千美金」裡的金額（#274：使用者問的金額要直接算好，模型會乘錯）。"""
    m = re.search(r"([0-9][0-9,.]*|[一兩二三四五六七八九十])\s*(萬|千|百)?\s*(?:塊|元)?\s*(?:" + "|".join(n for ns in NAMES.values() for n in ns) + ")",
                  text, re.IGNORECASE)
    if not m:
        return None
    n = float(m[1].replace(",", "")) if m[1][0].isdigit() else CN_NUM[m[1]]
    return n * {"萬": 10000, "千": 1000, "百": 100, None: 1}[m[2]]


def period_days(text: str) -> int:
    # 「這個月／本月」：從這個月 1 號開始（#275：原本當成最近 30 天）；1 號前幾天時至少 5 天
    if re.search(r"這個?月|本月", text):
        return max(5, dt.date.today().day - 1)
    if "半年" in text:
        return 182
    m = re.search(r"([0-9]+|[一兩二三四五六七八九十])\s*(?:個)?\s*(天|日|週|周|禮拜|星期|月|年)", text)
    if not m:
        return 365 if "今年" in text or "一年" in text else 30
    n = float(m[1]) if m[1].isdigit() else CN_NUM[m[1]]
    unit = {"天": 1, "日": 1, "週": 7, "周": 7, "禮拜": 7, "星期": 7, "月": 30, "年": 365}[m[2]]
    return max(7, min(730, round(n * unit)))


def fetch(date: str, base: str) -> dict | None:
    for url in URLS:
        try:
            req = urllib.request.Request(url.format(date=date, base=base), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=8) as r:
                return json.loads(r.read())
        except (OSError, ValueError):
            continue
    return None


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[1].strip():
        print("用法：fx.py 「日幣 3個月」", file=sys.stderr)
        return 2
    text = argv[1].strip()
    codes = currencies(text)
    foreign = [c for c in codes if c != "twd"]
    if not foreign:
        print(json.dumps({"text": "句子裡沒有看得懂的幣別（例如日幣、美金、歐元）；請使用者說是哪一種貨幣。"}, ensure_ascii=False))
        return 0
    base = foreign[0]
    quote = foreign[1] if len(foreign) > 1 else "twd"
    days = period_days(text)
    latest = fetch("latest", base)
    if latest is None:
        print("連不上匯率資料（jsDelivr 與 pages.dev 都失敗）", file=sys.stderr)
        return 4
    end = dt.date.fromisoformat(latest["date"])
    step = max(1, -(-days // MAX_POINTS))
    dates = sorted({end - dt.timedelta(d) for d in range(0, days + 1, step)} | {end - dt.timedelta(days)})
    with cf.ThreadPoolExecutor(8) as pool:
        got = dict(zip(dates, pool.map(lambda d: fetch(d.isoformat(), base), dates)))
    got[end] = latest
    points = [(d.isoformat(), float(v[base][quote])) for d, v in sorted(got.items()) if v and quote in v.get(base, {})]
    if len(points) < 2:
        print("匯率資料不完整", file=sys.stderr)
        return 4
    first, last = points[0], points[-1]
    hi = max(points, key=lambda p: p[1])
    lo = min(points, key=lambda p: p[1])
    change = (last[1] - first[1]) / first[1] * 100
    digits = 4 if last[1] < 10 else 0 if last[1] >= 1000 else 2

    def f(v: float) -> str:
        return f"{v:,.0f}" if v >= 1000 else f"{v:.{digits}f}"

    def md(s: str) -> str:
        d = dt.date.fromisoformat(s)
        # 跨年時寫出年份（#274：「最近一年」寫成「12 月 7 日 到 12 月 7 日」）
        return (f"{d.year} 年 " if dt.date.fromisoformat(points[0][0]).year != end.year else "") + f"{d.month} 月 {d.day} 日"

    name, qname = ZH[base], ZH[quote]
    trend = "上漲" if change > 0.5 else "下跌" if change < -0.5 else "大致持平"
    lines = [
        f"1 {name} = {f(last[1])} {qname}（{md(last[0])}，市場參考中價，不是銀行的買賣價）",
        f"最近 {days} 天（{md(first[0])} 到 {md(last[0])}）：從 {f(first[1])} 到 {f(last[1])}，{trend}（{change:+.1f}%）；"
        f"最高 {f(hi[1])}（{md(hi[0])}），最低 {f(lo[1])}（{md(lo[0])}）",
        "Pod 已經把走勢畫成圖表給使用者看；回答只要一兩句說現在多少、這段期間的走向，不用列出每天的數字。",
        "資料來源：fawazahmed0/currency-api",
    ]
    if quote == "twd" and last[1] < 1:
        lines.insert(1, f"換算：1 新台幣 ≈ {1 / last[1]:.2f} {name}；10000 {name} ≈ {last[1] * 10000:.0f} 新台幣")
    if (n := amount(text)) is not None and n > 1:
        # 金額寫在哪個幣別前面，就是從那個幣別換：「10 萬日幣換台幣」、「台幣 3000 換美金」
        asked = next((c for c in codes if re.search(r"(?:[0-9][0-9,.]*|[一兩二三四五六七八九十])\s*(?:萬|千|百)?\s*(?:塊|元)?\s*(?:"
                                                 + "|".join(NAMES[c]) + ")", text, re.IGNORECASE)), base)
        got = n * last[1] if asked == base else n / last[1]
        src, dst = (name, qname) if asked == base else (qname, name)
        lines.insert(1, f"使用者問的金額：{n:,.0f} {src} ≈ {got:,.{2 if got < 100 else 0}f} {dst}（照 {md(last[0])} 的市場中價算，銀行換匯會再差一點）")
    figure = {
        "title": f"{name} → {qname}　最近 {days} 天",
        "unit": qname,
        "series": [{"label": f"1 {name}", "points": points}],
        "source": "fawazahmed0/currency-api（市場參考中價）",
        "digits": digits,
    }
    say = [f"1 {name} = {f(last[1])} {qname}（{md(last[0])}的市場中價，不是銀行的買賣價）。"]
    if (n := amount(text)) is not None and n > 1:
        # 問的是金額：換算放第一句
        say.insert(0, next(x for x in lines if x.startswith("使用者問的金額")).replace("使用者問的金額：", "") + "。")
    say.append(f"最近 {days} 天{trend}（{change:+.1f}%），最高 {f(hi[1])}（{md(hi[0])}），最低 {f(lo[1])}（{md(lo[0])}）；走勢圖在旁邊。")
    print(json.dumps({"text": "\n".join(lines), "figure": figure, "say": say}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
