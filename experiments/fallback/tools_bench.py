"""單次呼叫 vs 工具模式（agent.py）：同一組 NoMatch 句子各跑一次，記下回答、工具呼叫與延遲，人工檢查品質用。

句子：eval/router.jsonl 裡現在 router（階段一＋模型判斷）判 NoMatch 的、demo 第 3 步、手寫的作法題與閒聊。
每句的「參考」和 daemon 一樣是兩路召回 RRF 的前 3 名；工具模式的 search_recipes 用同一個召回。
run_readonly 真的會執行（只有 vet 判 Ready 的唯讀指令，nvidia-smi 除外）。

模型的回應快取在 CACHE（以 request body 為 key）：重跑時同一條路徑直接重播，可以重新評分；延遲記的是第一次的牆鐘時間。

  [POD_BENCH_MODEL=hermes-3-8b] [POD_BENCH_SANDBOX=0] POD_PRIVATE_DATA=<private_data 的副本> uv run --project daemon python experiments/fallback/tools_bench.py OUT.jsonl CACHE.json [IDS]

POD_BENCH_WIKI=1：工具模式多了 search_wiki／read_section（要先 `pod-dev wiki build`；索引在 private_data/index/，
用副本時一起複製）。POD_BENCH_FACTS=1：再加上本機事實、三類分類（local／knowledge）、Wiki 的本機對照與沒裝的程式的檢查（和 daemon 一樣）。POD_BENCH_SINGLE=0：不跑單次呼叫。同一個 CACHE 重跑會重播，要量變異就每次用新的 CACHE。

CACHE 與 OUT 的 trace 欄位有這台電腦的指令輸出（Wi-Fi 名稱、檔名、連線），放在 private_data/ 底下；
repo 裡的 out/tools-v4.jsonl 拿掉了 trace，快取與完整輸出在 private_data/experiments/。
評分：tools_summary.py（摘要、逐句對照），人工評分在 out/tools-v4-review.tsv。
"""

import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from pod_assistant import agent, embed, facts, fallback, index, judge, lint, localize, tools, wiki
from pod_assistant.executor import ProcessExecutor
from pod_assistant.sandbox import Sandbox
from pod_assistant.router import Clarify, NoMatch, Thresholds, decide, rrf, Recall

ROOT = lint.find_repo_root()
HOWTO = [
    ("demo3", "關閉獨顯的程式是什麼，語法怎麼做"),
    ("t1", "怎麼用指令連上 wifi"),
    ("t2", "用指令調整音量要怎麼打"),
    ("t3", "怎麼用 hyprctl 看目前有哪些螢幕"),
    ("t4", "截取一個區域的螢幕要用什麼指令"),
    ("t5", "下載 youtube 影片的指令怎麼用"),
    ("t6", "怎麼看現在的預設音訊輸出裝置"),
    ("t7", "pactl 怎麼把某個程式靜音"),
    ("t8", "envycontrol 怎麼查目前的模式"),
]
# 設定方法、故障排除：tldr 與作法庫沒有、Arch Wiki 有的題目（2026-10-24 加入 search_wiki 時）
WIKI = [
    ("w1", "藍牙耳機連得上但是沒有聲音"),
    ("w2", "筆電怎麼設定比較省電"),
    ("w3", "系統時間每次開機都不對"),
    ("w4", "怎麼讓筆電蓋上螢幕的時候休眠"),
    ("w5", "wifi 一直斷線怎麼辦"),
    ("w6", "中文輸入法要怎麼裝"),
    ("w7", "怎麼看硬碟健康狀態"),
    ("w8", "怎麼完全關掉獨顯省電"),
]
# 知識性問題（2026-10-24 加入 local／knowledge 分類時）：答案不取決於這台，Arch Wiki 可以是答案的來源
KNOWLEDGE = [
    ("k1", "A2DP 是什麼"),
    ("k2", "PipeWire 跟 PulseAudio 差在哪"),
    ("k3", "Wayland 和 X11 有什麼不同"),
    ("k4", "GRUB 跟 systemd-boot 有什麼差別"),
    ("k5", "swap 是做什麼用的"),
    ("k6", "envycontrol 是什麼"),
]
CHAT = [("c1", "早安 Pod"), ("c2", "今天好累"), ("c3", "跟我說一個笑話"), ("c4", "謝謝你")]


class Clock:
    """模型呼叫的時間：live 是這次真的花的（含查快取），recorded 是第一次呼叫時記下的牆鐘時間。
    一句的延遲 = 實際經過的時間 − live + recorded：重播快取時仍然是第一次的延遲，工具執行的時間照實算。"""

    live = 0.0
    recorded = 0.0


def caching(post, cache: dict, save, clock: Clock):
    def call(body: dict) -> dict:
        start = time.perf_counter()
        key = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if key not in cache:
            try:
                cache[key] = post(body) | {"_wall_ms": (time.perf_counter() - start) * 1000}
            except Exception:
                if dump := os.environ.get("BENCH_DUMP"):  # 失敗的 request body，除錯用
                    Path(dump).write_text(json.dumps(body, ensure_ascii=False))
                raise
            save()
        clock.live += time.perf_counter() - start
        clock.recorded += cache[key]["_wall_ms"] / 1000
        return cache[key]

    return call


def nomatch_queries(recipes, by_id, fts_index, sem_leg, post) -> list[tuple[str, str, dict]]:
    th = Thresholds()
    judging = judge.HttpJudge(transport=post)
    out = []
    for e in map(json.loads, (ROOT / "eval" / "router.jsonl").read_text().splitlines()):
        q, ctx = e["query"], e.get("context") or {}
        stage1 = decide(Recall(fts_index.search(q, th.recall_k, th.prior), sem_leg.search(q, th.recall_k)), th)
        if isinstance(stage1, Clarify):
            stage1 = judge.resolve(stage1, judging.judge(q, ctx, [by_id[i] for i in stage1.pool]))
        if isinstance(stage1, NoMatch):
            out.append((e["id"], q, ctx))
    return out


async def main(out_path: str, cache_path: str, only: str | None) -> None:
    cache_file = Path(cache_path)
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    http = judge.http_transport(fallback.DEFAULT_URL, 60.0)
    clock = Clock()

    def save():
        cache_file.write_text(json.dumps(cache, ensure_ascii=False))

    post = caching(http, cache.setdefault("single", {}), save, clock)
    tools_post = caching(http, cache.setdefault("tools", {}), save, clock)
    # 工具輪和 daemon 一樣用串流（模型開始直接寫回答就中止）
    step_post = caching(agent.stream_transport(fallback.DEFAULT_URL, 60.0, agent.ToolConfig().calls_per_round), cache.setdefault("steps", {}), save, clock)
    last: dict = {}

    def remember(body: dict) -> dict:
        last["body"] = body
        return tools_post(body)

    recipes = index.router_corpus(ROOT)
    by_id = {r.id: r for r in recipes}
    th = Thresholds()
    fts_index = index.RecipeIndex(recipes)
    embedder = embed.HttpEmbedder(timeout=10.0)
    sem_index, _ = embed.load_index(recipes, embedder.model, embed.VectorCache(embed.cache_path(ROOT)))
    sem_leg = embed.SemanticLeg(embedder, sem_index)

    def recall_now(q: str, k: int):
        fused = rrf([fts_index.search(q, th.recall_k, th.prior), sem_leg.search(q, th.recall_k) or []], th.rrf_k)
        return [by_id[rid] for rid, _ in fused[:k]]

    async def recall(q: str, k: int):
        return recall_now(q, k)

    queries = nomatch_queries(recipes, by_id, fts_index, sem_leg, post) + [(i, q, {}) for i, q in HOWTO + WIKI + KNOWLEDGE + CHAT]
    if only:
        queries = [x for x in queries if x[0] in only.split(",")]
    executor = ProcessExecutor()
    spec = fallback.MODELS[os.environ.get("POD_BENCH_MODEL", fallback.DEFAULT.name)]
    sandbox = Sandbox.find() if os.environ.get("POD_BENCH_SANDBOX", "1") == "1" else None
    wiki_index = wiki.WikiIndex.open(ROOT, embedder) if os.environ.get("POD_BENCH_WIKI") == "1" else None
    if os.environ.get("POD_BENCH_WIKI") == "1" and wiki_index is None:
        sys.exit("沒有 Arch Wiki 索引：先跑 pod-dev wiki build")
    local = (
        {"collector": facts.Collector(), "packages": localize.PackageVectors(embedder, embed.VectorCache(embed.cache_path(ROOT)))}
        if os.environ.get("POD_BENCH_FACTS") == "1" else {}
    )
    modes = ("tools",) if os.environ.get("POD_BENCH_SINGLE") == "0" else ("single", "tools")
    tool_leg = fallback.FallbackLeg(
        fallback.HttpModel(spec, transport=tools_post), deadline=spec.deadline,
        tools=agent.Agent(tools.Toolbox(recall, executor, sandbox=sandbox, wiki_index=wiki_index, **local), spec, transport=remember, step_transport=step_post),
    )
    single_leg = fallback.FallbackLeg(fallback.HttpModel(spec, transport=post), deadline=spec.deadline)
    with open(out_path, "w", encoding="utf-8") as out:
        for qid, q, ctx in queries:
            refs = recall_now(q, 3)
            for mode, leg in ((m, {"single": single_leg, "tools": tool_leg}[m]) for m in modes):
                start, live, recorded = time.perf_counter(), clock.live, clock.recorded
                last.clear()
                a = await leg.ask(q, ctx, refs)
                ms = (time.perf_counter() - start - (clock.live - live) + (clock.recorded - recorded)) * 1000
                row = {"id": qid, "query": q, "mode": mode, "ms": round(ms)}
                if isinstance(a, fallback.FallbackFailure):
                    row["error"] = a.reason
                else:
                    row |= {
                        "kind": a.kind, "route": a.route, "say": [f"{s.tag}:{s.text}" for s in a.say], "command": a.command, "explain": a.explain,
                        "tools": [{"name": t.name, "args": t.args, "chars": t.chars, "ok": t.ok, "ms": round(t.latency_ms)} for t in a.tools],
                    }
                    if a.tools and last:  # 最後一次呼叫看到的工具結果
                        row["trace"] = [m.get("content") or m.get("tool_calls") for m in last["body"]["messages"] if m["role"] in ("tool", "assistant") and (m.get("tool_calls") or m["role"] == "tool")]
                    if a.command:
                        row["vet"] = fallback.vetted_json(fallback.vet(a.command, executor.has_command, q, ctx))
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                print(qid, mode, row.get("kind", row.get("error")), row["ms"], len(row.get("tools", [])), file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
