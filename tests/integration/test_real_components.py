"""Exercise real models and the real dataset WITHOUT computing SciFact metrics (that would leak into predictions)."""

import pytest

from aimkg.evaluation import datasets
from aimkg.evaluation.experiment import load_config


@pytest.mark.slow
@pytest.mark.network
def test_real_models_run_on_synthetic_corpus():
    from aimkg.retrieval.dense import DenseIndex, SentenceTransformerEncoder
    from aimkg.retrieval.rerank import CrossEncoderReranker, rerank
    m = load_config("slice-retrieval")["methods"]
    corpus = datasets.load("smoke", "smoke")
    dense = DenseIndex(SentenceTransformerEncoder(m["dense"]["model"])).fit(corpus.texts)
    hot = corpus.doc_ids.index("d2")
    assert hot in [i for i, _ in dense.search("laptop gets hot and slow", 2)]  # paraphrase, no shared terms with d2
    reranked = rerank(CrossEncoderReranker(m["hybrid-rerank"]["model"]), "certificate expired error",
                      list(range(len(corpus.texts))), corpus.texts, 3)
    assert {corpus.doc_ids[i] for i, _ in reranked[:3]} & {"d4", "d7"}


@pytest.mark.network
def test_scifact_downloads_and_loads():
    corpus = datasets.load("beir", "scifact")
    assert len(corpus.doc_ids) > 5000 and len(corpus.queries) == 300 and corpus.sha256
