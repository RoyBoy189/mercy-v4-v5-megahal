"""Reply generation: keyword seeding, forward then backward walk, max-surprisal pick.

Every transition sampled here was observed in training, so every adjacent pair
in the output is attested. That is the layer-2 invariant; the join between the
backward part, the seed, and the forward part is the only place it could break,
and the tests check it there.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Sequence

from .keywords import Lexicon, extract
from .model import END_ID, Model
from .segment import segment


@dataclass(frozen=True)
class Reply:
    text: str
    symbols: tuple[int, ...]
    status: str          # "ok" | "empty_model" | "no_candidate"
    truncated: bool
    candidates: int
    score: float
    seed: int | None


class Generator:
    def __init__(
        self,
        model: Model,
        rng: random.Random,
        lex: Lexicon | None = None,
        *,
        k: int = 50,          # D2: fixed candidate count replaces the 1 s clock
        max_len: int = 500,
    ) -> None:
        if k < 1:
            raise ValueError("k must be >= 1")
        self.model = model
        self.rng = rng
        self.lex = lex
        self.k = k
        self.max_len = max_len

    # -- public -------------------------------------------------------------
    def reply(self, text: str) -> Reply:
        input_ids = [
            sid
            for sid in (self.model.lookup(p) for _, p in segment(text))
            if sid is not None
        ]
        if self.model.vocab_size <= 1:
            return Reply("", (), "empty_model", False, 0, 0.0, None)

        ordinary, auxiliary = extract(self.model, input_ids, self.lex)
        pool = ordinary or auxiliary

        best: tuple[float, list[int], bool, int] | None = None
        generated = 0
        for i in range(self.k):
            free = i == self.k - 1 or not pool
            seed = self._seed(pool, free)
            syms, truncated = self._compose(seed)
            generated += 1
            if tuple(syms) == tuple(input_ids):
                continue
            score = self._surprise(syms, set(pool))
            if best is None or score > best[0]:
                best = (score, syms, truncated, seed)

        if best is None:
            return Reply("", (), "no_candidate", False, generated, 0.0, None)

        score, syms, truncated, seed = best
        return Reply(
            text="".join(self.model.text(s) for s in syms),
            symbols=tuple(syms),
            status="ok",
            truncated=truncated,
            candidates=generated,
            score=score,
            seed=seed,
        )

    # -- internals ----------------------------------------------------------
    def _seed(self, pool: list[int], free: bool) -> int:
        if free or not pool:
            return 1 + self.rng.randrange(self.model.vocab_size - 1)
        return pool[self.rng.randrange(len(pool))]

    def _compose(self, seed: int) -> tuple[list[int], bool]:
        forward, f_trunc = self._walk([seed], backward=False)
        backward, b_trunc = self._walk([seed], backward=True)
        syms = list(reversed(backward)) + [seed] + forward
        return syms, (f_trunc or b_trunc)

    def _walk(self, ctx: list[int], *, backward: bool) -> tuple[list[int], bool]:
        out: list[int] = []
        while True:
            if len(out) >= self.max_len:
                return out, True
            dist = self.model.successors(ctx, backward=backward)
            if dist is None:
                return out, False
            nxt = self._sample(dist)
            if nxt == END_ID:
                return out, False
            out.append(nxt)
            ctx = (ctx + [nxt])[-self.model.order:]
        # unreachable

    def _sample(self, dist) -> int:
        items = sorted(dist.items())
        total = sum(c for _, c in items)
        r = self.rng.random() * total
        acc = 0.0
        for sym, count in items:
            acc += count
            if r < acc:
                return sym
        return items[-1][0]

    def _surprise(self, syms: Sequence[int], kws: set[int]) -> float:
        """C's evaluate_reply: mean available-order probability at keyword positions."""
        if not kws:
            return 0.0
        total = 0.0
        hits = 0
        for seq in (list(syms), list(reversed(syms))):
            for i, sym in enumerate(seq):
                if sym not in kws:
                    continue
                probs: list[float] = []
                for j in range(1, min(i, self.model.order) + 1):
                    p = self.model.raw_prob(sym, seq[i - j:i])
                    if p is not None:
                        probs.append(p)
                if probs:
                    total -= math.log(sum(probs) / len(probs))
                    hits += 1
        if hits >= 8:
            total /= math.sqrt(hits - 1)
        if hits >= 16:
            total /= hits
        return total
