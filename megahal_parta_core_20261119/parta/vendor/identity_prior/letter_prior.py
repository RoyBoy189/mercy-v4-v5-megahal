"""Adaptive letter-level prior (identity prior, step 1).  Stdlib only, integer counts, deterministic.

Model: PPM with escape method C, BLENDED (interpolated), orders 0..5 over the 28-symbol alphabet, with an
order -1 uniform floor.  For a symbol s after context x (the k preceding symbols of the SAME line):

    P_-1(s)   = 1/28
    P_k(s|x)  = ( c_k(x,s) + q_k(x) * P_{k-1}(s|x') ) / ( n_k(x) + q_k(x) )      if context x was seen
              = P_{k-1}(s|x')                                                     otherwise
    n_k(x) = total count after x;  q_k(x) = number of DISTINCT symbols seen after x (method C escape count)

The highest order used at position i is min(i, 5): each line is scored and learned from an empty context
(lines are the units).  This interpolated form is a proper distribution (it sums to 1 at every order) and
never gives a symbol zero probability.  There is NO symbol exclusion (the simplest correct variant: plain
PPM-C with exclusion is also proper, the blend avoids its bookkeeping) and NO update exclusion: update()
adds one count at every order 0..5 for every position.  Counts are integers, so the final table is the same
whatever the update order, and `to_json` (sorted keys, fixed separators) is byte-identical for the same
updates.  Nothing is tuned.
"""
from __future__ import annotations

import json
import math

from alphabet import SIZE, SYMBOLS, normalize

MAX_ORDER = 5
VERSION = 1


class LetterPrior:
    def __init__(self, name: str = "", max_order: int = MAX_ORDER):
        self.name = name
        self.max_order = max_order
        self.counts = [dict() for _ in range(max_order + 1)]     # order k: context -> {symbol: count}
        self.totals = [dict() for _ in range(max_order + 1)]     # order k: context -> n_k(x)
        self.lines = 0
        self.chars = 0

    # ------------------------------------------------------------------ learning
    def update(self, text: str) -> int:
        s = normalize(text)
        for i, ch in enumerate(s):
            for k in range(min(i, self.max_order) + 1):
                ctx = s[i - k:i]
                d = self.counts[k].get(ctx)
                if d is None:
                    d = self.counts[k][ctx] = {}
                d[ch] = d.get(ch, 0) + 1
                self.totals[k][ctx] = self.totals[k].get(ctx, 0) + 1
        self.lines += 1
        self.chars += len(s)
        return len(s)

    # ------------------------------------------------------------------ scoring
    def prob(self, s: str, i: int) -> float:
        """P(s[i] | s[:i]) under the blend (s already normalised)."""
        ch = s[i]
        p = 1.0 / SIZE
        for k in range(min(i, self.max_order) + 1):
            ctx = s[i - k:i]
            d = self.counts[k].get(ctx)
            if not d:
                continue
            q = len(d)
            p = (d.get(ch, 0) + q * p) / (self.totals[k][ctx] + q)
        return p

    def bits(self, text: str) -> dict:
        s = normalize(text)
        total = 0.0
        for i in range(len(s)):
            total -= math.log2(self.prob(s, i))
        return {"bits": total, "chars": len(s), "bpc": (total / len(s)) if s else None}

    def distribution(self, context: str) -> dict:
        """P(symbol | context) for every symbol (sums to 1); used by the tests."""
        base = normalize(context)
        return {sym: self.prob(base + sym, len(base)) for sym in SYMBOLS}

    # ------------------------------------------------------------------ persistence
    def to_json(self) -> str:
        d = {"version": VERSION, "name": self.name, "max_order": self.max_order, "lines": self.lines,
             "chars": self.chars, "counts": [{ctx: dict(sorted(sym.items())) for ctx, sym in sorted(c.items())}
                                             for c in self.counts]}
        return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)

    @classmethod
    def from_json(cls, text: str) -> "LetterPrior":
        d = json.loads(text)
        if d.get("version") != VERSION:
            raise ValueError(f"letter prior version {d.get('version')} != {VERSION}")
        o = cls(d["name"], d["max_order"])
        o.lines, o.chars = d["lines"], d["chars"]
        for k, c in enumerate(d["counts"]):
            o.counts[k] = {ctx: {s: int(n) for s, n in sym.items()} for ctx, sym in c.items()}
            o.totals[k] = {ctx: sum(sym.values()) for ctx, sym in o.counts[k].items()}
        return o

    # ------------------------------------------------------------------ mixture
    @classmethod
    def merged(cls, name: str, *tables: "LetterPrior") -> "LetterPrior":
        """Sum of counts (own voice = seed_own + life_own)."""
        o = cls(name, tables[0].max_order)
        for t in tables:
            o.lines += t.lines
            o.chars += t.chars
            for k in range(o.max_order + 1):
                for ctx, sym in t.counts[k].items():
                    d = o.counts[k].setdefault(ctx, {})
                    for s, n in sym.items():
                        d[s] = d.get(s, 0) + n
                    o.totals[k][ctx] = o.totals[k].get(ctx, 0) + sum(sym.values())
        return o

    def distinct_contexts(self, order: int) -> int:
        return len(self.counts[order])
