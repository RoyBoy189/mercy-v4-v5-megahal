"""Fellegi-Sunter scoring layer for boundary-judge v2 (registry v2).

Comparison vector per (judged span, anchor slot):
  c1 exact      : canonical(span) in anchor's canonical values
  c2 containment: token sets overlap either direction
  c3 similarity : max Jaro-Winkler(canonical span, anchor values), bucketed
  c4 mass       : target-slot staged mass vs best competing slot, bucketed

m/u estimation: EM over the pooled pattern counts (labels latent, frozen
Dirichlet priors alpha=1.0 per cell) with convergence check and a disclosed
fallback to frozen default weights. Supervised frequencies from the labeled
pools are reported alongside as a diagnostic.
"""
from __future__ import annotations

import math
from collections import defaultdict


# ------------------------------------------------------------------ Jaro-Winkler
def jaro_winkler(s1: str, s2: str) -> float:
    """Classic Jaro similarity + Winkler prefix boost (p=0.1, max 4)."""
    if s1 == s2:
        return 1.0
    len1, len2 = len(s1), len(s2)
    if not len1 or not len2:
        return 0.0
    match_dist = max(len1, len2) // 2 - 1
    if match_dist < 0:
        match_dist = 0
    m1 = [False] * len1
    m2 = [False] * len2
    matches = 0
    for i in range(len1):
        lo = max(0, i - match_dist)
        hi = min(i + match_dist + 1, len2)
        for j in range(lo, hi):
            if not m2[j] and s1[i] == s2[j]:
                m1[i] = m2[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    k = 0
    transpositions = 0.0
    for i in range(len1):
        if m1[i]:
            while not m2[k]:
                k += 1
            if s1[i] != s2[k]:
                transpositions += 1
            k += 1
    jaro = (matches / len1 + matches / len2
            + (matches - transpositions / 2) / matches) / 3.0
    prefix = 0
    for a, b in zip(s1[:4], s2[:4]):
        if a == b:
            prefix += 1
        else:
            break
    return jaro + prefix * 0.1 * (1.0 - jaro)


# ------------------------------------------------------------------ comparison vector
def comparison_pattern(*, exact: bool, containment: bool,
                       jw_sim: float, mass_ratio: float | None) -> tuple:
    c3 = (0 if jw_sim >= 0.90 else 1 if jw_sim >= 0.70 else 2)
    if mass_ratio is None:
        c4 = 1
    elif mass_ratio >= 1.25:
        c4 = 0
    elif mass_ratio >= 1.0:
        c4 = 1
    else:
        c4 = 2
    return (int(exact), int(containment), c3, c4)


PATTERN_SPACE = [(e, c, s, m)
                 for e in (0, 1) for c in (0, 1) for s in (0, 1, 2)
                 for m in (0, 1, 2)]


# ------------------------------------------------------------------ EM estimation
def em_estimate(patterns_pos: list[tuple], patterns_neg: list[tuple],
                priors: float = 1.0, iters: int = 200,
                tol: float = 1e-6) -> dict:
    """EM over the pooled counts with labels latent (registry v2 spec).

    Returns {"converged": bool, "iters": n, "loglik_final": x,
             "w": {pattern: log(m_g/u_g)}, "m": {...}, "u": {...},
             "supervised_diagnostic": {pattern: (freq_m, freq_u)}}.
    Falls back (converged=False) when LL decreases at any step.
    """
    pos_counts = defaultdict(int)
    neg_counts = defaultdict(int)
    for g in patterns_pos:
        pos_counts[g] += 1
    for g in patterns_neg:
        neg_counts[g] += 1
    cells = sorted(set(PATTERN_SPACE))
    n_cells = len(cells)

    # frozen Dirichlet priors, alpha=1.0 per cell
    m = {g: 1.0 / n_cells for g in cells}
    u = {g: 1.0 / n_cells for g in cells}

    n_pool = len(patterns_pos) + len(patterns_neg)
    pi = len(patterns_pos) / n_pool if n_pool else 0.5

    def loglik():
        ll = 0.0
        for g, cnt in list(pos_counts.items()) + list(neg_counts.items()):
            p = pi * m[g] + (1 - pi) * u[g]
            ll += cnt * math.log(p) if p > 0 else cnt * -1e9
        return ll

    prev = loglik()
    ll_hist = [prev]
    converged = False
    for it in range(1, iters + 1):
        # E-step responsibilities per cell under pooled counts
        resp_m, resp_u = {}, {}
        for g in cells:
            pm = pi * m[g]
            pu = (1 - pi) * u[g]
            tot = pm + pu
            resp_m[g] = pm / tot if tot > 0 else 0.5
            resp_u[g] = 1.0 - resp_m[g]
        # M-step with Dirichlet-MAP smoothing
        for est, resp, counts in ((m, resp_m, pos_counts),
                                  (u, resp_u, neg_counts)):
            denom = sum(resp[g] * counts.get(g, 0) + priors
                        for g in cells)
            for g in cells:
                est[g] = (resp[g] * counts.get(g, 0) + priors) / denom
        cur = loglik()
        ll_hist.append(cur)
        if cur < prev - 1e-9:
            converged = False
            break
        if abs(cur - prev) < tol:
            converged = True
            prev = cur
            break
        prev = cur
    else:
        converged = abs(ll_hist[-1] - ll_hist[-2]) < tol if len(ll_hist) > 1 \
            else False

    w = {}
    floor = 1e-6
    for g in cells:
        mg = max(m[g], floor)
        ug = max(u[g], floor)
        w[g] = math.log(mg / ug)

    sup = {}
    tot_p = sum(pos_counts.values()) or 1
    tot_n = sum(neg_counts.values()) or 1
    for g in cells:
        sup[g] = (pos_counts.get(g, 0) / tot_p, neg_counts.get(g, 0) / tot_n)

    return {"converged": converged, "iters": it, "loglik_final": prev,
            "ll_history_len": len(ll_hist), "w": w, "m": dict(m), "u": dict(u),
            "supervised_diagnostic": sup}


def fallback_weights() -> dict:
    """Frozen defaults from registry v2 (configuration choices, disclosed)."""
    w = {}
    for e in (0, 1):
        for c in (0, 1):
            for s3 in (0, 1, 2):
                for m4 in (0, 1, 2):
                    val = ((2.0 if e else -1.0)
                           + (1.0 if c else 0.0)
                           + (+1.5 if s3 == 0 else 0.5 if s3 == 1 else -1.0)
                           + (+0.5 if m4 == 0 else 0.0 if m4 == 1 else -0.5))
                    w[(e, c, s3, m4)] = val
    return w


def weights_or_fallback(est: dict) -> tuple[dict, str]:
    if est["converged"]:
        return est["w"], "em"
    return fallback_weights(), "frozen_default_disclosed"
