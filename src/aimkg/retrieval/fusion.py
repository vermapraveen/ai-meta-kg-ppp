def reciprocal_rank_fusion(rankings: list[list[int]], k: int = 60, top_n: int | None = None) -> list[tuple[int, float]]:
    """RRF (Cormack et al. 2009): score(d) = sum over rankings of 1 / (k + rank(d)), rank starting at 1."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking, start=1):
            scores[doc] = scores.get(doc, 0.0) + 1.0 / (k + rank)
    fused = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    return fused[:top_n] if top_n else fused
