"""Second-stage reranking of a candidate list."""

from typing import Protocol

from .tokenize import tokenize


class Reranker(Protocol):
    name: str

    def score(self, query: str, docs: list[str]) -> list[float]: ...


class OverlapReranker:
    """Model-free reranker for offline tests and smoke runs (query-term overlap ratio). Not a cross-encoder."""

    name = "token-overlap"

    def score(self, query: str, docs: list[str]) -> list[float]:
        q = set(tokenize(query))
        return [len(q & set(tokenize(d))) / (len(q) or 1) for d in docs]


class CrossEncoderReranker:
    def __init__(self, model: str, revision: str | None = None, max_length: int = 512, batch_size: int = 32):
        from sentence_transformers import CrossEncoder
        self.model = CrossEncoder(model, revision=revision, max_length=max_length, device="cpu")
        self.name, self.revision, self.batch_size = model, revision, batch_size

    def score(self, query: str, docs: list[str]) -> list[float]:
        return [float(s) for s in self.model.predict([(query, d) for d in docs], batch_size=self.batch_size,
                                                     show_progress_bar=False)]


def rerank(reranker: Reranker, query: str, candidates: list[int], texts: list[str], top_n: int) -> list[tuple[int, float]]:
    scores = reranker.score(query, [texts[c] for c in candidates])
    ranked = sorted(zip(candidates, scores, strict=True), key=lambda x: (-x[1], x[0]))
    return ranked[:top_n]
