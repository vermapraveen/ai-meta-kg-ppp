import numpy as np


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float | None:
    """|relevant ∩ top-k| / |relevant|; None when the query has no relevant documents (excluded from the mean)."""
    if not relevant:
        return None
    return len(relevant & set(ranked[:k])) / len(relevant)


def mean(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return float(np.mean(present)) if present else None


def percentile(values: list[float], q: float) -> float | None:
    """Percentile with numpy's default 'linear' interpolation (recorded in results)."""
    return float(np.percentile(values, q, method="linear")) if values else None
