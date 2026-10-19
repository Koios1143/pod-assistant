import zlib

import numpy as np

from pod_assistant.embed import EmbedError, normalize

DIM = 256


def _vector(text: str) -> np.ndarray:
    """字元的雜湊直方圖：共用的字越多，cosine 越高。"""
    v = np.zeros(DIM, dtype=np.float32)
    for ch in text:
        if not ch.isspace():
            v[zlib.crc32(ch.encode()) % DIM] += 1
    return v


class FakeEmbedder:
    model = "fake"

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.fail = False

    def embed(self, texts):
        if self.fail:
            raise EmbedError("fake embedder is down")
        self.calls.append(list(texts))
        return normalize(np.vstack([_vector(t) for t in texts]))
