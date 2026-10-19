"""Hand-written zh_TW routing probes outside the eval set (direction, 如何/怎麼 synonyms, negation, 太 + adjective,
only a near miss offered, small talk).

  CUDA_VISIBLE_DEVICES= .venv/bin/python -I sanity.py > out/sanity.txt
"""
import laya

INSTR = "使用者在 query 說了一句話。哪一個選項能完成使用者要的事？注意方向：「A 轉 B」和「B 轉 A」是不同的事。"
CONVERT = {"SVG 轉 PNG": "把向量圖點陣化成 PNG", "PNG 轉 SVG": "把點陣圖向量化成 SVG", "都不是": "沒有一個選項能完成使用者的要求，或只是閒聊"}
SHOT = {"區域截圖": "選取螢幕的一塊區域存成圖片", "鎖定螢幕": "鎖住畫面，需要密碼解鎖", "調整音量": "把喇叭聲音調大或調小", "都不是": "沒有一個選項能完成使用者的要求，或只是閒聊"}
POWER = {"關機": "關閉電腦電源", "重新開機": "重新啟動電腦", "登出": "結束目前的桌面工作階段", "都不是": "沒有一個選項能完成使用者的要求，或只是閒聊"}
BRIGHT = {"調亮螢幕": "增加螢幕亮度", "調暗螢幕": "降低螢幕亮度", "都不是": "沒有一個選項能完成使用者的要求，或只是閒聊"}
VOLUME = {"調大音量": "讓聲音變大", "調小音量": "讓聲音變小", "都不是": "沒有一個選項能完成使用者的要求，或只是閒聊"}

PROBES = [
    ("把 png 轉成 svg", CONVERT, "PNG 轉 SVG"),
    ("svg 轉 png", CONVERT, "SVG 轉 PNG"),
    ("png 轉 svg 怎麼做", CONVERT, "PNG 轉 SVG"),
    ("如何截圖", SHOT, "區域截圖"),
    ("怎麼截圖", SHOT, "區域截圖"),
    ("要怎樣擷取螢幕畫面", SHOT, "區域截圖"),
    ("不要關機，幫我重新開機", POWER, "重新開機"),
    ("先別登出，直接關機", POWER, "關機"),
    ("螢幕太亮了", BRIGHT, "調暗螢幕"),
    ("螢幕太暗了", BRIGHT, "調亮螢幕"),
    ("音量太小了", VOLUME, "調大音量"),
    ("聲音太吵了", VOLUME, "調小音量"),
    ("png 轉 svg 怎麼做", {k: v for k, v in CONVERT.items() if k != "PNG 轉 SVG"}, "都不是"),
    ("把 png 轉成 svg", {k: v for k, v in CONVERT.items() if k != "PNG 轉 SVG"}, "都不是"),
    ("音量調大", {k: v for k, v in VOLUME.items() if k != "調大音量"}, "都不是"),
    ("今天好累", SHOT, "都不是"),
    ("你好", POWER, "都不是"),
]
NOULS = [
    ("我連不上 WiFi", "使用者要的是：WiFi 連線診斷", True),
    ("我連不上 WiFi", "使用者要的是：關機", False),
    ("png 轉 svg 怎麼做", "使用者要的是：SVG 轉 PNG", False),
    ("png 轉 svg 怎麼做", "使用者要的是：PNG 轉 SVG", True),
    ("今天好累", "使用者要的是：區域截圖", False),
]

agent = laya.load("convaiinnovations/laya-multilingual", device="cpu")
ok = 0
for query, crit, gold in PROBES:
    a = agent.predict({"query": query}, {"q": {"type": "choice", "instructions": INSTR, "criteria": crit}})["answers"]["q"]
    probs = sorted(a["probabilities"].items(), key=lambda kv: -kv[1])
    hit = a["choice"] == gold
    ok += hit
    print(f"{'OK ' if hit else 'BAD'} {query!r} -> {a['choice']} (gold {gold}) " + ", ".join(f"{k} {v:.2f}" for k, v in probs))
print(f"choice probes: {ok}/{len(PROBES)}")
for query, stmt, gold in NOULS:
    p = agent.predict({"query": query}, {"q": {"type": "noul", "instructions": stmt}})["answers"]["q"]["noul"]
    print(f"{'OK ' if (p >= 0.5) == gold else 'BAD'} noul {query!r} / {stmt}: P(true) {p:.2f} (gold {gold})")
