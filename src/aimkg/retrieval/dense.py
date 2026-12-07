"""Dense (bi-encoder) retrieval with exact cosine search."""

import hashlib
from typing import Protocol

import numpy as np

from .tokenize import tokenize


class Encoder(Protocol):
    name: str

    def encode(self, texts: list[str]) -> np.ndarray: ...


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


class HashingEncoder:
    """Deterministic, model-free encoder for offline tests and smoke runs. Not semantic."""

    def __init__(self, dim: int = 256):
        self.dim = dim
        self.name = f"hashing-{dim}"

    def encode(self, texts: list[str]) -> np.ndarray:
        m = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            for tok in tokenize(text):
                h = int.from_bytes(hashlib.blake2b(tok.encode(), digest_size=8).digest(), "little")
                m[i, h % self.dim] += 1.0 if (h >> 63) == 0 else -1.0
        return _normalize(m)


class SentenceTransformerEncoder:
    def __init__(self, model: str, revision: str | None = None, batch_size: int = 64):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model, revision=revision, device="cpu")
        self.name, self.revision, self.batch_size = model, revision, batch_size

    def encode(self, texts: list[str]) -> np.ndarray:
        return self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False).astype(np.float32)


class DenseIndex:
    def __init__(self, encoder: Encoder):
        self.encoder = encoder

    def fit(self, docs: list[str]) -> "DenseIndex":
        self.matrix = self.encoder.encode(docs)
        return self

    def search(self, query: str, top_n: int) -> list[tuple[int, float]]:
        sims = self.matrix @ self.encoder.encode([query])[0]
        top_n = min(top_n, len(sims))
        idx = np.argpartition(-sims, top_n - 1)[:top_n]
        idx = idx[np.lexsort((idx, -sims[idx]))]
        return [(int(i), float(sims[i])) for i in idx]
