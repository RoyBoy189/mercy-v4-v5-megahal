"""Forward and backward context models over alternating word / non-word symbols.

Order is a parameter; the paper's 4 (two words plus two separators) is the
recorded value. Every edge is counted, nothing is generalised. The model never
invents a transition: generation samples only from observed successors, which
is the property layer 2 measures.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Sequence

from .segment import segment

END = "\x00"
END_ID = 0


class Model:
    def __init__(self, order: int = 4) -> None:
        if order < 1:
            raise ValueError("order must be >= 1")
        self.order = order
        self._ids: list[str] = [END]
        self._index: dict[str, int] = {END: END_ID}
        # index by context length k (1..order); value: context tuple -> Counter
        self.fwd: list[dict[tuple[int, ...], Counter]] = [{} for _ in range(order + 1)]
        self.bwd: list[dict[tuple[int, ...], Counter]] = [{} for _ in range(order + 1)]
        self.unigram: Counter[int] = Counter()
        self.total = 0
        # diagnostics: attested n-grams seen in training, n = 2..order+1
        self.attested: dict[int, set[tuple[int, ...]]] = {
            n: set() for n in range(2, order + 2)
        }
        self.lines_learned = 0
        self.lines_skipped_short = 0

    # -- vocabulary ---------------------------------------------------------
    @property
    def ids(self) -> list[str]:
        return self._ids

    @property
    def vocab_size(self) -> int:
        return len(self._ids)

    def intern(self, piece: str) -> int:
        sid = self._index.get(piece)
        if sid is None:
            sid = len(self._ids)
            self._index[piece] = sid
            self._ids.append(piece)
        return sid

    def lookup(self, piece: str) -> int | None:
        return self._index.get(piece)

    def text(self, sid: int) -> str:
        return self._ids[sid]

    def resolve_ci(self, piece: str) -> int | None:
        """Case-insensitive resolution, most frequent variant, lowest id on tie."""
        target = piece.upper()
        best: tuple[int, int] | None = None  # (-count, sid)
        for sid, text in enumerate(self._ids):
            if sid == END_ID:
                continue
            if text.upper() == target:
                key = (-self.unigram.get(sid, 0), sid)
                if best is None or key < best:
                    best = key
        return None if best is None else best[1]

    # -- learning -----------------------------------------------------------
    def learn(self, line: str) -> bool:
        pieces = segment(line)
        if not pieces:
            return False
        syms = [END_ID] + [self.intern(p) for _, p in pieces] + [END_ID]
        if len(syms) <= self.order:          # D4: replicate C's early return
            self.lines_skipped_short += 1
            return False
        self.lines_learned += 1
        self.unigram.update(syms)
        self.total += len(syms)
        self._count(self.fwd, syms)
        self._count(self.bwd, syms[::-1])
        upper = min(self.order + 1, len(syms))
        for n in range(2, upper + 1):
            bucket = self.attested.get(n)
            if bucket is None:
                continue
            for i in range(n - 1, len(syms)):
                bucket.add(tuple(syms[i - n + 1:i + 1]))
        return True

    def _count(self, table: list[dict[tuple[int, ...], Counter]], syms: list[int]) -> None:
        for k in range(1, self.order + 1):
            if len(syms) <= k:
                break
            for i in range(k, len(syms)):
                ctx = tuple(syms[i - k:i])
                dist = table[k].get(ctx)
                if dist is None:
                    dist = Counter()
                    table[k][ctx] = dist
                dist[syms[i]] += 1

    # -- probabilities ------------------------------------------------------
    def prob(self, sym: int, ctx: Sequence[int]) -> float:
        """P(sym | ctx): longest context in which sym was observed, else floor (D5)."""
        n = min(len(ctx), self.order)
        for k in range(n, 0, -1):
            dist = self.fwd[k].get(tuple(ctx[-k:]))
            if dist is not None and dist.get(sym):
                return dist[sym] / sum(dist.values())
        return (self.unigram.get(sym, 0) + 1) / (self.total + self.vocab_size + 1)

    def logprob(self, sym: int, ctx: Sequence[int]) -> float:
        return math.log(self.prob(sym, ctx))

    def raw_prob(self, sym: int, ctx: Sequence[int]) -> float | None:
        """Exact backoff-free probability, None when this context did not produce sym."""
        dist = self.fwd[len(ctx)].get(tuple(ctx))
        if dist is None:
            return None
        count = dist.get(sym)
        if not count:
            return None
        return count / sum(dist.values())

    def successors(self, ctx: Sequence[int], *, backward: bool = False):
        table = self.bwd if backward else self.fwd
        k = min(len(ctx), self.order)
        if k == 0:
            return None
        return table[k].get(tuple(ctx[-k:]))

    # -- reporting ----------------------------------------------------------
    def stats(self) -> dict:
        return {
            "order": self.order,
            "vocab_size": self.vocab_size,
            "unigram_total": self.total,
            "lines_learned": self.lines_learned,
            "lines_skipped_short": self.lines_skipped_short,
            "contexts": {
                str(k): len(self.fwd[k]) for k in range(1, self.order + 1)
            },
            "edges": {
                str(k): sum(len(d) for d in self.fwd[k].values())
                for k in range(1, self.order + 1)
            },
        }
