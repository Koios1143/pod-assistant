"""Writes demo_vectors.npz: real Qwen3-Embedding vectors (float16) for test_demo_routing (needs llama-swap's qwen3-embedding):

  uv run --project daemon python daemon/tests/data/make_demo_vectors.py
"""

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

from test_demo_routing import DEMO_QUERIES, demo_recipes  # noqa: E402

from pod_assistant import embed  # noqa: E402

texts = sorted({*(t for r in demo_recipes() for t in embed.recipe_texts(r)), *DEMO_QUERIES})
vectors = embed.HttpEmbedder().embed(texts)
np.savez_compressed(HERE / "demo_vectors.npz", texts=np.array(texts), vectors=vectors.astype(np.float16))
print(f"{len(texts)} texts → {HERE / 'demo_vectors.npz'}")
