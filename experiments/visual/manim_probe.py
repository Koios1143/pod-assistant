import json, sys, time, urllib.request, re, subprocess, pathlib
topics = sys.argv[2:]
model = sys.argv[1]
SYS = """你會用 manim（Community Edition 0.19，`from manim import *`）寫一段 5–15 秒的說明動畫。
規則：只寫一個 class GenScene(Scene)；只用 manim 內建的物件（Text、MathTex、Circle、Square、Arrow、Line、Axes、NumberPlane、VGroup、Dot、Rectangle…）；
中文用 Text(..., font="Noto Sans CJK TC")；這台沒有 LaTeX：不要用 MathTex、Tex，公式也用 Text；self.play() 裡只放動畫（Create、Write、FadeIn、FadeOut、Transform、ReplacementTransform、物件.animate.…），不要直接放物件；不要讀寫檔案、不要 import 其他模組、不要用網路；畫面 16:9。
只輸出 Python 程式碼，不要說明。"""
out = pathlib.Path(__file__).resolve().parent
for i, t in enumerate(topics):
    body = {"model": model, "temperature": 0.3, "max_tokens": 1500, "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": f"用動畫說明：{t}"}]}
    t0 = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=300))
    code = r["choices"][0]["message"]["content"]
    code = re.sub(r"^.*?```(?:python)?\n|```.*$", "", code, flags=re.S) if "```" in code else code
    gen = time.time() - t0
    f = out / f"s{i}.py"; f.write_text(code)
    t1 = time.time()
    p = subprocess.run(["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--bind", str(out), str(out), "--unshare-net", "--die-with-parent",
                        str(pathlib.Path.home() / ".local/share/pod-assistant/manim-venv/bin/manim"), "-ql", "--media_dir", str(out / f"m{i}"), str(f), "GenScene"],
                       capture_output=True, text=True, timeout=180, cwd=str(out))
    tries = 1
    while p.returncode != 0 and tries < 3:
        err = "\n".join(p.stderr.strip().splitlines()[-6:])
        body["messages"] += [{"role": "assistant", "content": code}, {"role": "user", "content": f"執行失敗：\n{err}\n修正後輸出完整的程式碼。"}]
        r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=300))
        code = r["choices"][0]["message"]["content"]
        code = re.sub(r"^.*?```(?:python)?\n|```.*$", "", code, flags=re.S) if "```" in code else code
        f.write_text(code); tries += 1
        p = subprocess.run(["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--bind", str(out), str(out), "--unshare-net", "--die-with-parent",
                        str(pathlib.Path.home() / ".local/share/pod-assistant/manim-venv/bin/manim"), "-ql", "--media_dir", str(out / f"m{i}"), str(f), "GenScene"],
                       capture_output=True, text=True, timeout=180, cwd=str(out))
    ok = p.returncode == 0
    err = "" if ok else (p.stderr.strip().splitlines() or ["?"])[-1][:160]
    print(f"{t} | tries {tries} | gen {gen:.1f}s | render {time.time()-t1:.1f}s | {'OK' if ok else 'FAIL: ' + err}", flush=True)
