import math

import pytest

from aimkg.evaluation.metrics import mean, percentile, recall_at_k
from aimkg.retrieval.bm25 import BM25
from aimkg.retrieval.dense import DenseIndex, HashingEncoder
from aimkg.retrieval.fusion import reciprocal_rank_fusion
from aimkg.retrieval.rerank import OverlapReranker, rerank

DOCS = ["error code E1234 restart worker", "laptop temperature too high", "battery charge advice", "error E5678"]


def test_bm25_ranks_exact_identifier_first():
    assert BM25().fit(DOCS).search("E1234", 2)[0][0] == 0


def test_bm25_idf_is_non_negative_and_rare_terms_weigh_more():
    bm = BM25().fit(DOCS)
    assert all(v > 0 for v in bm.idf.values())
    assert bm.idf["e1234"] > bm.idf["error"]


def test_bm25_term_frequency_saturates():
    bm = BM25(k1=1.2, b=0).fit(["x", "x x", "x x x", "x " * 100, "y"])
    s = bm.scores("x")
    assert s[0] < s[1] < s[2] < s[3]
    assert s[2] - s[1] < s[1] - s[0]  # each extra occurrence adds less
    assert s[3] < bm.idf["x"] * (1.2 + 1)  # upper bound idf * (k1 + 1)


def test_bm25_unknown_terms_score_nothing():
    assert BM25().fit(DOCS).search("zebra", 5) == []


def test_rrf_matches_formula_and_breaks_ties_by_id():
    fused = dict(reciprocal_rank_fusion([[1, 2], [2, 3]], k=60))
    assert math.isclose(fused[2], 1 / 62 + 1 / 61)
    assert reciprocal_rank_fusion([[5], [4]], k=60)[0][0] == 4


def test_dense_index_returns_sorted_top_n():
    idx = DenseIndex(HashingEncoder()).fit(DOCS)
    hits = idx.search("battery charge", 3)
    assert hits[0][0] == 2 and [s for _, s in hits] == sorted((s for _, s in hits), reverse=True)


def test_rerank_only_reorders_candidates():
    out = rerank(OverlapReranker(), "battery charge", [0, 1, 2], DOCS, 3)
    assert {i for i, _ in out} == {0, 1, 2} and out[0][0] == 2


@pytest.mark.parametrize(("ranked", "relevant", "k", "expected"), [
    (["a", "b", "c"], {"a", "z"}, 2, 0.5),
    (["a", "b"], set(), 10, None),
    (["b", "a"], {"a"}, 1, 0.0),
])
def test_recall_at_k(ranked, relevant, k, expected):
    assert recall_at_k(ranked, relevant, k) == expected


def test_mean_excludes_missing_and_percentile_is_linear():
    assert mean([1.0, None, 0.0]) == 0.5
    assert percentile(list(range(1, 101)), 95) == pytest.approx(95.05)
    assert percentile([], 95) is None
