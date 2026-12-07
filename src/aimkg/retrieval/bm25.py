"""Okapi BM25 (Robertson & Zaragoza 2009 formulation, Lucene-style non-negative IDF)."""

import math
from collections import Counter, defaultdict

from .tokenize import tokenize


class BM25:
    def __init__(self, k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b

    def fit(self, docs: list[str]) -> "BM25":
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.doc_len = []
        for i, doc in enumerate(docs):
            tf = Counter(tokenize(doc))
            self.doc_len.append(sum(tf.values()))
            for term, count in tf.items():
                self.postings[term].append((i, count))
        self.n_docs = len(docs)
        self.avg_len = sum(self.doc_len) / max(self.n_docs, 1)
        self.idf = {t: math.log(1 + (self.n_docs - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.postings.items()}
        return self

    def scores(self, query: str) -> dict[int, float]:
        acc: dict[int, float] = defaultdict(float)
        for term in set(tokenize(query)):
            idf = self.idf.get(term)
            if idf is None:
                continue
            for doc, tf in self.postings[term]:
                norm = self.k1 * (1 - self.b + self.b * self.doc_len[doc] / self.avg_len)
                acc[doc] += idf * tf * (self.k1 + 1) / (tf + norm)
        return acc

    def search(self, query: str, top_n: int) -> list[tuple[int, float]]:
        ranked = sorted(self.scores(query).items(), key=lambda x: (-x[1], x[0]))
        return ranked[:top_n]
