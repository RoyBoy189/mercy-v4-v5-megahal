"""BM25 retrieval, dense NumPy implementation (ENA plan section 2.1).

Standard Okapi BM25 (k1=1.5, b=0.75) with Robertson idf
    idf = ln(1 + (N - df + 0.5) / (df + 0.5)).
"""
from __future__ import annotations

from typing import List, Sequence

import numpy as np

from .text import tokenize


class BM25Index:
    def __init__(self, docs_tokens: Sequence[Sequence[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.n_docs = len(docs_tokens)
        vocab: dict = {}
        rows: List[dict] = []
        for toks in docs_tokens:
            counts: dict = {}
            for t in toks:
                counts[t] = counts.get(t, 0) + 1
            rows.append(counts)
            for t in counts:
                vocab.setdefault(t, len(vocab))
        self.vocab = vocab
        n_v = max(len(vocab), 1)
        tf = np.zeros((self.n_docs, n_v), dtype=np.float32)
        for i, counts in enumerate(rows):
            for t, c in counts.items():
                tf[i, vocab[t]] = c
        df = (tf > 0).sum(axis=0).astype(np.float64)
        n = float(self.n_docs)
        self.idf = np.log(1.0 + (n - df + 0.5) / (df + 0.5)).astype(np.float32)
        doc_len = tf.sum(axis=1)
        avgdl = float(doc_len.mean()) if self.n_docs else 1.0
        denom_scale = k1 * (1.0 - b + b * (doc_len / max(avgdl, 1e-9)))
        self.denom = tf + denom_scale[:, None].astype(np.float32)
        self.tf = tf

    def score(self, query_tokens: Sequence[str]) -> np.ndarray:
        counts: dict = {}
        for t in query_tokens:
            if t in self.vocab:
                counts[t] = counts.get(t, 0) + 1
        if not counts:
            return np.zeros(self.n_docs, dtype=np.float32)
        cols = np.array([self.vocab[t] for t in counts], dtype=np.int64)
        qcounts = np.array([counts[t] for t in counts], dtype=np.float32)
        weights = self.idf[cols] * (self.k1 + 1.0) * qcounts
        contrib = self.tf[:, cols] * weights[None, :]
        contrib = contrib / self.denom[:, cols]
        return contrib.sum(axis=1)

    def rank(self, query: str, top: int | None = None) -> List[int]:
        scores = self.score(tokenize(query))
        k = self.n_docs if top is None else min(top, self.n_docs)
        idx = np.argpartition(-scores, k - 1)[:k] if k < self.n_docs else np.arange(self.n_docs)
        idx = idx[np.argsort(-scores[idx], kind="stable")]
        return idx.tolist()
