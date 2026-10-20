"""Writes pod_vectors.npz: real Qwen3-Embedding vectors (float16) for test_importers' Pod-summon routing tests.

The character-histogram FakeEmbedder cannot reproduce why 「嗨 Pod」 matched the summon shortcut, so those tests
use the real model's geometry. Rerun after changing the Pod-summon registry entry or the test queries
(needs llama-swap's qwen3-embedding):

  uv run --project daemon python daemon/tests/data/make_pod_vectors.py
"""

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

from test_importers import LEGACY_POD_TEXTS, POD_QUERIES, pod_recipe  # noqa: E402

from pod_assistant import embed  # noqa: E402

texts = sorted({*embed.recipe_texts(pod_recipe()), *LEGACY_POD_TEXTS, *POD_QUERIES})
vectors = embed.HttpEmbedder().embed(texts)
np.savez_compressed(HERE / "pod_vectors.npz", texts=np.array(texts), vectors=vectors.astype(np.float16))
print(f"{len(texts)} texts → {HERE / 'pod_vectors.npz'}")
