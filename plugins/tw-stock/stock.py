"""tw-stock plugin：python3 -I stock.py 「0050 這一週」。

證交所的 STOCK_DAY（一次一個月的每日成交資訊）與 openapi 的 STOCK_DAY_ALL（名稱 → 代號）。只有上市（TWSE）的股票與 ETF；
上櫃（TPEx）查不到時照實說。輸出 JSON：text 給模型讀，figure 給 UI 畫折線圖。只用標準函式庫。
"""

import datetime as dt
import json
import re
import sys
import urllib.request

UA = "pod-assistant"
DAY_URL = "https://www.twse.com.tw/exchangeReport/STOCK_DAY?response=json&date={ym}01&stockNo={code}"
ALL_URL = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
CN_NUM = {"一": 1, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "半": 0.5}
CODE = re.compile(r"(?<![0-9A-Za-z])(\d{4,6}[A-Z]?)(?![0-9A-Za-z])")


def get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def period_days(text: str) -> int:
    if re.search(r"(這|本|上)\s*(?:一)?\s*(週|周|禮拜|星期)", text):
        return 7
    # 「這個月／本月」：從這個月 1 號開始（#275：原本當成最近 30 天）；1 號前幾天時至少 5 天
    if re.search(r"這個?月|本月", text):
        return max(5, dt.date.today().day - 1)
    if "半年" in text:
        return 182
    if "今年" in text:
        return (dt.date.today() - dt.date(dt.date.today().year, 1, 1)).days or 7
    m = re.search(r"([0-9]+|[一兩二三四五六七八九十])\s*(?:個)?\s*(天|日|週|周|禮拜|星期|月|年)", text)
    if not m:
        return 30
    n = float(m[1]) if m[1].isdigit() else CN_NUM[m[1]]
    unit = {"天": 1, "日": 1, "週": 7, "周": 7, "禮拜": 7, "星期": 7, "月": 30, "年": 365}[m[2]]
    return max(5, min(366, round(n * unit)))


def find_code(text: str) -> tuple[str, str] | None:
    if m := CODE.search(text):
        return m[1], ""
    try:
        rows = get(ALL_URL)
    except (OSError, ValueError):
        return None
    # 長的名稱先比對（「台積電」不要被「台積」之類的短名稱搶走）
    for row in sorted(rows, key=lambda r: -len(r["Name"])):
        if len(row["Name"]) >= 2 and row["Name"] in text:
            return row["Code"], row["Name"]
    return None


def roc_date(s: str) -> dt.date:
    y, m, d = (int(x) for x in s.split("/"))
    return dt.date(y + 1911, m, d)


def number(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[1].strip():
        print("用法：stock.py 「0050 這一週」", file=sys.stderr)
        return 2
    text = argv[1].strip()
    found = find_code(text)
    if found is None:
        print(json.dumps({"text": "句子裡沒有看得懂的上市股票代號或名稱；請使用者說代號（例如 0050、2330）。"}, ensure_ascii=False))
        return 0
    code, name = found
    days = period_days(text)
    today = dt.date.today()
    start = today - dt.timedelta(days)
    months, d = [], start.replace(day=1)
    while d <= today:
        months.append(d)
        d = (d + dt.timedelta(32)).replace(day=1)
    rows, title = [], ""
    try:
        for mth in months:
            data = get(DAY_URL.format(ym=mth.strftime("%Y%m"), code=code))
            if data.get("stat") != "OK":
                continue
            title = title or data.get("title", "")
            rows += data.get("data", [])
    except (OSError, ValueError) as e:
        print(f"連不上證交所：{type(e).__name__}", file=sys.stderr)
        return 4
    if not name and (m := re.search(rf"{re.escape(code)}\s+(\S+)", title)):
        name = m[1]
    points = [(roc_date(r[0]).isoformat(), v) for r in rows if (v := number(r[6])) is not None and roc_date(r[0]) >= start]
    if len(points) < 2:
        print(json.dumps({"text": f"證交所查不到 {code} 最近的成交資料（可能是上櫃股票或代號不對）。照實告訴使用者。"}, ensure_ascii=False))
        return 0
    first, last = points[0], points[-1]
    hi = max(points, key=lambda p: p[1])
    lo = min(points, key=lambda p: p[1])
    change = (last[1] - first[1]) / first[1] * 100
    label = f"{code} {name}".strip()

    def md(s: str) -> str:
        x = dt.date.fromisoformat(s)
        return f"{x.month} 月 {x.day} 日"

    trend = "上漲" if change > 0.5 else "下跌" if change < -0.5 else "大致持平"
    lines = [
        f"{label} 最近一個交易日（{md(last[0])}）收盤 {last[1]:g} 元",
        f"{md(first[0])} 到 {md(last[0])}（{len(points)} 個交易日）：收盤從 {first[1]:g} 到 {last[1]:g}，{trend}（{change:+.1f}%）；"
        f"最高 {hi[1]:g}（{md(hi[0])}），最低 {lo[1]:g}（{md(lo[0])}）",
        "Pod 已經把走勢畫成圖表給使用者看；回答只要一兩句說最近的收盤價與這段期間的走向，不要預測漲跌、不要給投資建議。",
        "資料來源：臺灣證券交易所",
    ]
    figure = {"title": f"{label}　收盤價", "unit": "元", "series": [{"label": label, "points": points}],
              "source": "臺灣證券交易所", "digits": 2}
    say = [f"{label} {md(last[0])}收盤 {last[1]:g} 元。",
           f"{md(first[0])}到現在{trend}（{change:+.1f}%），最高 {hi[1]:g}（{md(hi[0])}），最低 {lo[1]:g}（{md(lo[0])}）；走勢圖在旁邊（資料：證交所）。"]
    print(json.dumps({"text": "\n".join(lines), "figure": figure, "say": say}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
