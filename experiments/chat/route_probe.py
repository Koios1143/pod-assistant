"""Stage-1 routing (FTS + embedding + router.decide) for chit-chat lines, against POD_PRIVATE_DATA.

  POD_PRIVATE_DATA=<private_data> uv run --project daemon python experiments/chat/route_probe.py [query ...]
"""

import sys

from pod_assistant import embed, index, lint
from pod_assistant.router import Recall, Thresholds, decide

CHAT = [
    "Hi", "嗨", "嗨 Pod", "早安 Pod", "Pod 你在嗎", "你好呀", "在嗎", "晚安", "謝謝你", "今天好累",
    "好無聊", "你是誰", "你會做什麼", "哈哈", "好喔", "Pod", "哈囉 Pod", "Pod 早安", "謝啦 Pod", "Pod 你好",
    "晚安 Pod", "辛苦了 Pod",
]
ABOUT_POD = ["怎麼叫出 Pod", "Pod 的快捷鍵是什麼", "叫出 Pod 要按什麼", "按 Super + / 會怎樣"]

root = lint.find_repo_root()
recipes = index.router_corpus(root)
th = Thresholds()
fts_index = index.RecipeIndex(recipes)
embedder = embed.HttpEmbedder(timeout=10.0)
sem_index, missing = embed.load_index(recipes, embedder.model, embed.VectorCache(embed.cache_path(root)))
if missing:
    print(f"warning: {len(missing)} recipes have no cached vector", file=sys.stderr)
leg = embed.SemanticLeg(embedder, sem_index)
for q in sys.argv[1:] or CHAT + ABOUT_POD:
    fts = fts_index.search(q, th.recall_k, th.prior)
    sem = leg.search(q, th.recall_k)
    d = decide(Recall(fts, sem), th)
    f1 = f"{fts[0][0]} {fts[0][1]:.1f}" if fts else "-"
    s1 = " | ".join(f"{i} {c:.3f}" for i, c in (sem or [])[:2])
    print(f"{q}\t{type(d).__name__}{'→' + d.recipe_id if hasattr(d, 'recipe_id') else ''}\tfts={f1}\tsem={s1}")
