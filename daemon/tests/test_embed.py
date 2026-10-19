import logging

import numpy as np
import pytest
from fake_embed import FakeEmbedder

from pod_assistant import lint
from pod_assistant.embed import (
    EmbedError,
    HttpEmbedder,
    SemanticIndex,
    SemanticLeg,
    VectorCache,
    fill_missing,
    load_index,
    recipe_texts,
)

RECIPE = """\
schema  = 1
id      = "{id}"
kind    = "answer"
title   = "{title}"
summary = "{title}的說明"
trust   = "curated"

[source]
type = "manual"

[match]
examples = {examples}
keywords = ["k"]

[answer]
say = [{{ tag = "report", text = "好" }}]
"""


@pytest.fixture
def recipes(tmp_path):
    specs = [
        ("shot", "截圖", '["怎麼截圖", "截圖的快捷鍵", "螢幕截圖"]'),
        ("lock", "鎖定螢幕", '["鎖住螢幕", "離開座位要鎖定"]'),
        ("wifi", "WiFi 診斷", '["連不上 WiFi", "網路斷了"]'),
    ]
    for rid, title, ex in specs:
        (tmp_path / f"{rid}.toml").write_text(RECIPE.format(id=rid, title=title, examples=ex), encoding="utf-8")
    loaded = lint.load_files(lint.toml_files([tmp_path]))
    assert not loaded.findings, loaded.findings
    return [i.recipe for i in loaded.loaded]


def test_cache_round_trip_keeps_vectors_per_model(tmp_path):
    cache = VectorCache(tmp_path / "index" / "embeddings.sqlite")
    v = np.arange(4, dtype=np.float32).reshape(2, 2)
    cache.put("m", ["a", "b"], v)
    got = VectorCache(cache.path).get("m", ["a", "b", "c"])
    assert set(got) == {"a", "b"}
    np.testing.assert_array_equal(got["b"], v[1])
    assert cache.get("other-model", ["a"]) == {}


def test_fill_missing_embeds_each_text_once_and_reuses_the_cache(tmp_path, recipes):
    emb = FakeEmbedder()
    cache = VectorCache(tmp_path / "e.sqlite")
    total = len({t for r in recipes for t in recipe_texts(r)})
    assert fill_missing(recipes, emb, cache, batch=2) == total
    assert sum(len(c) for c in emb.calls) == total
    emb.calls.clear()
    assert fill_missing(recipes, emb, cache) == 0
    assert emb.calls == []
    sem, missing = load_index(recipes, emb.model, cache)
    assert len(sem) == 3 and missing == []


def test_index_scores_a_recipe_by_its_best_text_and_skips_incomplete_ones(recipes):
    emb = FakeEmbedder()
    texts = [t for r in recipes for t in recipe_texts(r)]
    vectors = dict(zip(texts, emb.embed(texts)))
    del vectors["網路斷了"]
    sem, missing = SemanticIndex.build(recipes, vectors)
    assert [r.id for r in missing] == ["wifi"]
    q = emb.embed(["如何截圖"])[0]
    ranked = sem.search(q, k=5)
    assert [rid for rid, _ in ranked] == ["shot", "lock"]
    best = max(float(vectors[t] @ q) for t in recipe_texts(recipes[[r.id for r in recipes].index("shot")]))
    assert ranked[0][1] == pytest.approx(best)


def test_leg_falls_back_to_none_logs_once_and_retries_after_the_window(recipes, caplog):
    emb = FakeEmbedder()
    texts = [t for r in recipes for t in recipe_texts(r)]
    sem, _ = SemanticIndex.build(recipes, dict(zip(texts, emb.embed(texts))))
    now = [0.0]
    leg = SemanticLeg(emb, sem, retry_after=60, clock=lambda: now[0])
    emb.fail = True
    with caplog.at_level(logging.WARNING, logger="pod.embed"):
        assert leg.search("截圖", 3) is None
        assert leg.search("截圖", 3) is None
    assert len(caplog.records) == 1 and not leg.available
    emb.fail = False
    now[0] = 30
    assert leg.search("截圖", 3) is None
    now[0] = 61
    assert leg.search("截圖", 3)[0][0] == "shot"
    assert leg.available


def test_http_embedder_turns_connection_failures_into_embed_error():
    with pytest.raises(EmbedError):
        HttpEmbedder("http://127.0.0.1:9/v1", timeout=1).embed(["x"])
