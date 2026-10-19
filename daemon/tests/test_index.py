import pytest

from pod_assistant import index
from pod_assistant.recipe import RECIPE_ADAPTER

TEMPLATE = """\
schema = 1
id = "{id}"
kind = "answer"
title = "{title}"
summary = "{summary}"
trust = "curated"

[source]
type = "manual"

[match]
examples = {examples}
keywords = {keywords}

[answer]
data = {{ k = "v" }}
say = [{{ tag = "report", text = "ok" }}]
"""


def recipe(id: str, title: str, summary: str, examples: list[str], keywords: list[str]):
    import json
    import tomllib

    text = TEMPLATE.format(
        id=id, title=title, summary=summary, examples=json.dumps(examples, ensure_ascii=False),
        keywords=json.dumps(keywords, ensure_ascii=False),
    )
    return RECIPE_ADAPTER.validate_python(tomllib.loads(text))


@pytest.fixture
def corpus():
    return [
        recipe("shot", "截圖", "選取區域截圖並存檔", ["怎麼截圖", "螢幕擷取", "存圖"], ["screenshot", "grim"]),
        recipe("net", "網路診斷", "檢查連線", ["我連不上網路", "WiFi 一直斷線", "上不了網"], ["wifi", "network"]),
        recipe("zip", "壓縮資料夾", "打包成 zip", ["把資料夾壓成 zip", "打包這個", "壓縮檔案"], ["zip", "archive"]),
    ]


def top(tokenizer: str, corpus, query: str) -> str | None:
    hits = index.RecipeIndex(corpus, tokenizer).search(query)
    return hits[0][0] if hits else None


def test_two_char_chinese_query_hits_under_bigram(corpus):
    assert top("bigram", corpus, "截圖") == "shot"
    assert top("bigram", corpus, "網路") == "net"


def test_two_char_chinese_query_cannot_hit_under_trigram(corpus):
    assert top("trigram", corpus, "截圖") is None


def test_ascii_keyword_hits_in_every_tokenizer(corpus):
    for name in index.TOKENIZERS:
        assert top(name, corpus, "Screenshot") == "shot", name
        assert top(name, corpus, "ZIP") == "zip", name


def test_partial_match_still_recalls(corpus):
    assert top("bigram", corpus, "請問怎麼截圖才對呢 foo") == "shot"


def test_scores_are_ranked_descending(corpus):
    scores = [s for _, s in index.RecipeIndex(corpus, "bigram").search("wifi 網路 連線", k=3)]
    assert scores == sorted(scores, reverse=True) and scores[0] > 0


@pytest.mark.parametrize("name", list(index.TOKENIZERS))
@pytest.mark.parametrize("query", ['"unterminated', "a-b", "wifi*", "NEAR(a b)", "col:val", "AND OR NOT", "'; DROP", "()", "", "   ", "😀"])
def test_fts_syntax_characters_do_not_crash(corpus, name, query):
    index.RecipeIndex(corpus, name).search(query)


def test_quoted_operator_words_are_literal(corpus):
    assert top("bigram", corpus, 'wifi "AND" NOT') == "net"


def test_private_recipe_overrides_shared_by_id(tmp_path):
    shared = tmp_path / "recipes" / "a.toml"
    private = tmp_path / "private_data" / "recipes" / "a.toml"
    for path, title in ((shared, "共用版"), (private, "私人版")):
        path.parent.mkdir(parents=True)
        path.write_text(
            TEMPLATE.format(id="same", title=title, summary="s", examples='["一", "二", "三"]', keywords='["k"]'),
            encoding="utf-8",
        )
    loaded = index.load_recipes([tmp_path / "recipes", tmp_path / "private_data" / "recipes"])
    assert [r.title for r in loaded] == ["私人版"]


def test_router_corpus_excludes_schema_examples(tmp_path, monkeypatch):
    monkeypatch.delenv("POD_PRIVATE_DATA")
    for sub in ("recipes", "private_data/recipes", "schema/examples"):
        (tmp_path / sub).mkdir(parents=True)
    assert index.router_roots(tmp_path) == [tmp_path / "recipes", tmp_path / "private_data" / "recipes"]


def test_real_repo_router_corpus_never_includes_documentation_examples():
    from pod_assistant import lint

    root = lint.find_repo_root()
    assert all("examples" not in p.parts for p in index.router_roots(root))


def test_trust_prior_scales_scores_after_bm25():
    curated = recipe("mine", "svg 轉 png", "轉檔", ["svg 轉 png"], ["svg"])
    imported = recipe("tldr/x", "svg 轉 png", "轉檔", ["svg 轉 png"], ["svg"]).model_copy(update={"trust": "imported"})
    idx = index.RecipeIndex([curated, imported])
    plain = dict(idx.search("svg 轉 png"))
    ranked = idx.search("svg 轉 png", prior=index.TrustPrior(imported=0.5))
    assert [rid for rid, _ in ranked] == ["mine", "tldr/x"]
    assert dict(ranked) == pytest.approx({"mine": plain["mine"], "tldr/x": plain["tldr/x"] * 0.5})
