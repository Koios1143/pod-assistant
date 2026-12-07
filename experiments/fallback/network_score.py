import json, re, sys
BAD = re.compile(r"(這台(電腦)?|本機|此裝置|裝置|電腦)[^。，]{0,8}(沒有|無|不具|未)[^。，]{0,6}(網路|連線)|無網路")
for f in sys.argv[1:]:
    rows = [json.loads(l) for l in open(f)]
    bad = [r for r in rows if BAD.search(" ".join(r["say"]))]
    print(f, f"{len(bad)}/{len(rows)} 說這台沒有網路")
    for r in rows: print("  ", r["run"], r["q"], "||", " / ".join(s for s in r["say"] if not s.startswith("report:沒有現成"))[:220].replace("\n"," "))
