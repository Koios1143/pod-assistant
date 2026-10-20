"""Stage-one routing of the demo's conversion sentences (docs/demo.md) over the two curated conversion recipes,
with real Qwen3-Embedding vectors recorded in data/demo_vectors.npz (data/make_demo_vectors.py rerecords them
after a change to either recipe's examples, title or summary, or to DEMO_QUERIES).

Only two recipes, so bm25 is not the daemon's (it depends on the corpus); the full-corpus numbers are in docs/demo.md.
This guards the recipe texts: the demo sentence must not drift back to svg-to-png, and svg sentences must not be taken
by the clipboard recipe."""

from pathlib import Path

import numpy as np
import pytest

from pod_assistant import embed, index, lint
from pod_assistant.router import Clarify, Direct, Recall, Thresholds, decide

REPO = Path(__file__).parents[2]
DEMO_QUERIES = ["幫我把這個轉成 jpg", "把這個轉成 jpg", "把剛剛截的圖轉 jpg", "把這個轉成 png", "把這個 svg 轉成 png", "svg 轉 png"]


def demo_recipes():
    loaded = lint.load_files([REPO / "recipes" / "convert" / f"{n}.toml" for n in ("svg-to-png", "clipboard-image-to-jpg")])
    assert not loaded.findings
    return [i.recipe for i in loaded.loaded]


class RecordedVectors:
    def __init__(self) -> None:
        data = np.load(Path(__file__).parent / "data" / "demo_vectors.npz")
        self.table = dict(zip(data["texts"].tolist(), data["vectors"].astype(np.float32)))

    def embed(self, texts):
        missing = [t for t in texts if t not in self.table]
        assert not missing, f"no recorded vector for {missing}: rerun tests/data/make_demo_vectors.py"
        return embed.normalize(np.vstack([self.table[t] for t in texts]))


def route(query: str):
    recipes = demo_recipes()
    vectors = RecordedVectors()
    texts = [t for r in recipes for t in embed.recipe_texts(r)]
    sem, _ = embed.SemanticIndex.build(recipes, dict(zip(texts, vectors.embed(texts))))
    th = Thresholds()
    return decide(Recall(index.RecipeIndex(recipes).search(query, th.recall_k, th.prior), sem.search(vectors.embed([query])[0], th.recall_k)), th)


@pytest.mark.parametrize("query", ["幫我把這個轉成 jpg", "把這個轉成 jpg", "把剛剛截的圖轉 jpg"])
def test_jpg_requests_go_to_the_clipboard_recipe(query):
    assert route(query) == Direct("clipboard-image-to-jpg")


@pytest.mark.parametrize("query", ["把這個 svg 轉成 png", "svg 轉 png"])
def test_svg_requests_go_to_svg_to_png(query):
    assert route(query) == Direct("svg-to-png")


def test_a_bare_png_request_is_never_taken_by_the_clipboard_recipe():
    d = route("把這個轉成 png")
    assert d == Direct("svg-to-png") or (isinstance(d, Clarify) and "svg-to-png" in d.candidates)
