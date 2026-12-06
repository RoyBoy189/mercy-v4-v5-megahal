"""Earned segmentation from bidirectional branching entropy (identity prior, step 1, plan section 5).

Input: normalised partner lines with every space REMOVED.  Statistics come from the same stripped lines
(unsupervised, transductive, as in the segmentation literature).  For order n:

  forward  H_f(i) = entropy (bits) of the symbol that follows the n symbols ending at gap i,  s[i-n:i]
  backward H_b(i) = entropy of the symbol that precedes the n symbols starting at gap i,   s[i:i+n]

A gap i (between s[i-1] and s[i]) is a boundary when the forward entropy RISES into it
(H_f(i) > H_f(i-1), both contexts complete) or the backward entropy rises into it from the right
(H_b(i) > H_b(i+1), both contexts complete) -- the zero-margin entropy-increase criterion (Jin &
Tanaka-Ishii 2006) applied in both directions, as in Zhikov et al. 2010 without their MDL threshold
pass (left out of step 1).  The primary rule is "or" (the plan's wording); "and" is reported beside it.
The yardstick is the removed whitespace; nothing in the system uses the earned cuts in step 1.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from alphabet import normalize


def _entropy(c: Counter) -> float:
    n = sum(c.values())
    return -sum((v / n) * math.log2(v / n) for v in c.values()) if n else 0.0


def stripped(lines: list) -> tuple:
    """-> (strings without spaces, gold boundary gap sets)."""
    out, gold = [], []
    for ln in lines:
        ws = [w for w in normalize(ln).split(" ") if w]
        s, cuts, pos = "", set(), 0
        for j, w in enumerate(ws):
            if j:
                cuts.add(pos)
            s += w
            pos += len(w)
        out.append(s)
        gold.append(cuts)
    return out, gold


def tables(strings: list, n: int):
    fwd, bwd = defaultdict(Counter), defaultdict(Counter)
    for s in strings:
        for i in range(n, len(s)):
            fwd[s[i - n:i]][s[i]] += 1
        for i in range(0, len(s) - n):
            bwd[s[i + 1:i + 1 + n]][s[i]] += 1
    hf = {k: _entropy(v) for k, v in fwd.items()}
    hb = {k: _entropy(v) for k, v in bwd.items()}
    return hf, hb


def boundaries(s: str, n: int, hf: dict, hb: dict, rule: str = "or") -> set:
    cuts = set()
    for i in range(1, len(s)):
        f = (i - n - 1 >= 0 and i < len(s)
             and hf.get(s[i - n:i], 0.0) > hf.get(s[i - n - 1:i - 1], 0.0))
        b = (i + n + 1 <= len(s) and i >= 1
             and hb.get(s[i:i + n], 0.0) > hb.get(s[i + 1:i + 1 + n], 0.0))
        if (f or b) if rule == "or" else (f and b):
            cuts.add(i)
    return cuts


def tokens(s: str, cuts: set) -> set:
    edges = [0] + sorted(cuts) + [len(s)]
    return {(edges[j], edges[j + 1]) for j in range(len(edges) - 1)}


def score(lines: list, n: int, rule: str = "or") -> dict:
    strings, gold = stripped(lines)
    hf, hb = tables(strings, n)
    tp = fp = fn = ttp = tpred = tgold = 0
    for s, g in zip(strings, gold):
        pred = boundaries(s, n, hf, hb, rule)
        tp += len(pred & g)
        fp += len(pred - g)
        fn += len(g - pred)
        tp_tok = tokens(s, pred) & tokens(s, g)
        ttp += len(tp_tok)
        tpred += len(tokens(s, pred))
        tgold += len(tokens(s, g))
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    tpp = ttp / tpred if tpred else 0.0
    trr = ttp / tgold if tgold else 0.0
    return {"order": n, "rule": rule, "boundary_precision": round(p, 6), "boundary_recall": round(r, 6),
            "boundary_F": round(2 * p * r / (p + r), 6) if p + r else 0.0,
            "token_F": round(2 * tpp * trr / (tpp + trr), 6) if tpp + trr else 0.0,
            "gold_boundaries": tp + fn, "predicted_boundaries": tp + fp, "lines": len(lines),
            "chars": sum(len(s) for s in strings)}
