"""Split-conformal decision layer for boundary-judge v2 (registry v2).

Calibration: parser-anchored assignments within sessions are positive pairs
by construction; seeded shuffled pairings are negatives. Nonconformity
s = -w(g) (FS log-likelihood ratio). Smoothed p-values follow the same
pattern as conformal_change.py. Sets at epsilon=0.10:
    singleton -> commit; empty -> mint path; multiple -> HOLD.
"""
from __future__ import annotations

import random


def calibrate(positive_scores: list[float], negative_scores: list[float],
              seed: int = 20260823) -> list[float]:
    """The calibration distribution of nonconformity scores is the pooled
    set (positives AND negatives); exchangeability within the fixture
    distribution is the assumption, disclosed in the registry."""
    rng = random.Random(seed)
    pooled = sorted(list(positive_scores) + list(negative_scores))
    # deterministic shuffle to remove any construction-order artifact
    rng.shuffle(pooled)
    return pooled


def smoothed_p(s: float, calibration: list[float], tau: float) -> float:
    n = len(calibration)
    if n == 0:
        return 1.0
    ge = sum(1 for c in calibration if c >= s)
    return (ge + tau * (n + 1)) / (n + 1)


def decide_set(pvals: dict[int, float], epsilon: float = 0.10) -> tuple[str, list[int]]:
    """Gamma = {slots with p > epsilon}. Returns (kind, members)."""
    gamma = sorted(k for k, p in pvals.items() if p > epsilon)
    if len(gamma) == 1:
        return ("commit", gamma)
    if not gamma:
        return ("empty", [])
    return ("multi", gamma)


def instance_rng(sample_seed: int, n: int) -> random.Random:
    """Per-instance tau rng, pinned by registry (instance-seeded draws)."""
    return random.Random(f"{sample_seed}:{n}")
