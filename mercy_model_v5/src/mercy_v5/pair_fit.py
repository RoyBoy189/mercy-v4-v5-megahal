"""Pair fit: does a stored reply fit the line it answered?  (PAIR-FIT-1, 2026-11-09)

Roy 2026-11-09, answering whether low-fit pool rows may rank lower:
"Receipt only for now".  And whether a pool-computed score is a hint:
"Not a hint".  So this score is computed once from the pinned pool, never
looks at the partner, and is only LOGGED -- it does not change what Mercy says.

Method (connectivity, after Akama et al. 2020, arXiv:2004.14008, simplified):
across the pool's own (context, reply) rows, the normalised PMI between each
context n-gram and each reply n-gram (unigrams + bigrams, function words kept,
since "why"->"because" and "how is"->"good" carry the signal).  Pairs whose two
n-grams share any word are dropped, so repeating a word never earns credit.
A row's score is the mean of its top-3 kept nPMI values; its kept-pair count is
stored beside it.  Derived from the pinned pool by counting; not new data.

Build once:  python -B -X utf8 -m mercy_v5.pair_fit
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

from .pool_pin import PAIR_FIT_SHA256, POOL_ROWS, POOL_SHA256, pair_fit_path, pool_path
from .text import tokens

PAIR_FIT_VERSION = "connectivity-npmi-v1"
MIN_DF = 200
MIN_JOINT = 20
TOP_K = 3


def grams(text: str) -> frozenset[str]:
    words = tokens(text)
    return frozenset(words) | frozenset(f"{a} {b}" for a, b in zip(words, words[1:]))


class PairFitTable:
    """nPMI between context n-grams and reply n-grams, counted over (context, reply) rows."""

    def __init__(self, contexts: Sequence[str], replies: Sequence[str], *,
                 min_df: int = MIN_DF, min_joint: int = MIN_JOINT, top_k: int = TOP_K):
        import numpy as np
        import scipy.sparse as sp

        if len(contexts) != len(replies) or not contexts:
            raise ValueError("pair fit needs equal, non-empty context and reply lists")
        self.min_df, self.min_joint, self.top_k = min_df, min_joint, top_k
        ctx_grams = [grams(t) for t in contexts]
        rep_grams = [grams(t) for t in replies]
        df_c = Counter(g for s in ctx_grams for g in s)
        df_r = Counter(g for s in rep_grams for g in s)
        self.ctx_vocab = {g: i for i, g in enumerate(sorted(g for g, n in df_c.items() if n >= min_df))}
        self.rep_vocab = {g: i for i, g in enumerate(sorted(g for g, n in df_r.items() if n >= min_df))}
        n = len(contexts)

        def matrix(sets, vocab):
            indices, indptr = [], [0]
            for s in sets:
                indices.extend(sorted(vocab[g] for g in s if g in vocab))
                indptr.append(len(indices))
            data = np.ones(len(indices), dtype=np.float32)
            return sp.csr_matrix((data, indices, indptr), shape=(len(sets), len(vocab)))

        x = matrix(ctx_grams, self.ctx_vocab)
        y = matrix(rep_grams, self.rep_vocab)
        joint = np.asarray((x.T @ y).todense(), dtype=np.float64)
        p_c = np.asarray(x.sum(axis=0), dtype=np.float64).ravel() / n
        p_r = np.asarray(y.sum(axis=0), dtype=np.float64).ravel() / n
        p_j = joint / n
        with np.errstate(divide="ignore", invalid="ignore"):
            npmi = np.log(p_j / np.outer(p_c, p_r)) / -np.log(p_j)
        ctx_words = [set(g.split()) for g in sorted(self.ctx_vocab, key=self.ctx_vocab.get)]
        rep_words = [set(g.split()) for g in sorted(self.rep_vocab, key=self.rep_vocab.get)]
        shares = np.array([[bool(c & r) for r in rep_words] for c in ctx_words], dtype=bool).reshape(
            len(ctx_words), len(rep_words))
        keep = (joint >= min_joint) & ~shares & np.isfinite(npmi)
        self.npmi = np.where(keep, npmi, np.nan).astype(np.float32)
        self.kept_pairs = int(keep.sum())

    def row(self, context: str, reply: str) -> tuple[float, int]:
        """(score, kept-pair count) for one stored row; (0.0, 0) when no pair is kept."""
        import numpy as np

        a = [self.ctx_vocab[g] for g in grams(context) if g in self.ctx_vocab]
        b = [self.rep_vocab[g] for g in grams(reply) if g in self.rep_vocab]
        if not a or not b:
            return 0.0, 0
        values = self.npmi[np.ix_(a, b)].ravel()
        values = values[~np.isnan(values)]
        if values.size == 0:
            return 0.0, 0
        top = np.sort(values)[::-1][: self.top_k]
        return float(top.mean()), int(values.size)

    def pair_value(self, context_gram: str, reply_gram: str) -> float | None:
        i, j = self.ctx_vocab.get(context_gram), self.rep_vocab.get(reply_gram)
        if i is None or j is None:
            return None
        value = float(self.npmi[i, j])
        return None if value != value else value

    def scores(self, contexts: Iterable[str], replies: Iterable[str]):
        import numpy as np

        out = [self.row(c, r) for c, r in zip(contexts, replies)]
        return (np.asarray([s for s, _ in out], dtype=np.float32),
                np.asarray([k for _, k in out], dtype=np.int32))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def build(pool: Path | None = None, out: Path | None = None) -> str:
    import numpy as np

    from .retrieval import load_adjacency_pool

    pool = pool or pool_path()
    out = out or pair_fit_path()
    if _sha256(pool) != POOL_SHA256:
        raise SystemExit("pool hash does not match the pin")
    rows = load_adjacency_pool(pool)
    table = PairFitTable([r.context for r in rows], [r.response for r in rows])
    score, count = table.scores((r.context for r in rows), (r.response for r in rows))
    out.parent.mkdir(parents=True, exist_ok=True)
    np.save(out, score)
    np.save(out.with_name(out.stem + "_count.npy"), count)
    digest = _sha256(out)
    out.with_suffix(".json").write_text(json.dumps({
        "version": PAIR_FIT_VERSION, "pool_sha256": POOL_SHA256, "rows": len(rows),
        "min_df": MIN_DF, "min_joint": MIN_JOINT, "top_k": TOP_K,
        "context_vocab": len(table.ctx_vocab), "reply_vocab": len(table.rep_vocab),
        "kept_pairs": table.kept_pairs, "no_support_rows": int((count == 0).sum()),
        "score_sha256": digest,
        "count_sha256": _sha256(out.with_name(out.stem + "_count.npy")),
        "rulings": {"use": "Receipt only for now", "hint": "Not a hint"},
    }, indent=1), encoding="utf-8")
    print("pair fit sha256", digest)
    return digest


def load(path: Path | None = None, expected_sha256: str | None = PAIR_FIT_SHA256):
    """The pinned per-row score array (float32, one value per pool row)."""
    import numpy as np

    path = path or pair_fit_path()
    if not path.is_file():
        raise FileNotFoundError(f"pair fit scores missing: {path} (build: python -m mercy_v5.pair_fit)")
    if expected_sha256 is None:
        raise ValueError("no pair fit hash is pinned")
    if _sha256(path) != expected_sha256:
        raise ValueError("pair fit scores do not match the pinned hash")
    scores = np.load(path)
    if scores.shape != (POOL_ROWS,):
        raise ValueError(f"unexpected pair fit shape {scores.shape}")
    return scores


if __name__ == "__main__":
    build()
