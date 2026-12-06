"""NARS truth-math properties (must hold for arbitrary truths)."""

from __future__ import annotations

import random

from mercy_v4.truth import Truth, evidence_to_truth, revise, truth_to_evidence

EPS = 1e-7
TRIALS = 3000


def _close(a, b):
    return abs(a - b) <= EPS


def _rand_truth(rng):
    return Truth(rng.random(), rng.uniform(0.01, 0.95))


def test_evidence_roundtrip():
    rng = random.Random(1)
    for _ in range(TRIALS):
        t = _rand_truth(rng)
        wp, wn = truth_to_evidence(t)
        t2 = evidence_to_truth(wp, wn)
        assert _close(t2.frequency, t.frequency) and _close(t2.confidence, t.confidence)


def test_revision_commutes():
    rng = random.Random(2)
    for _ in range(TRIALS):
        a, b = _rand_truth(rng), _rand_truth(rng)
        r1, r2 = revise(a, b), revise(b, a)
        assert _close(r1.frequency, r2.frequency) and _close(r1.confidence, r2.confidence)


def test_revision_confidence_nondecreasing():
    rng = random.Random(3)
    for _ in range(TRIALS):
        a, b = _rand_truth(rng), _rand_truth(rng)
        assert revise(a, b).confidence >= max(a.confidence, b.confidence) - EPS


def test_revision_frequency_is_weighted_average():
    rng = random.Random(4)
    for _ in range(TRIALS):
        a, b = _rand_truth(rng), _rand_truth(rng)
        lo, hi = sorted((a.frequency, b.frequency))
        assert lo - EPS <= revise(a, b).frequency <= hi + EPS


def test_expectation_bounds():
    rng = random.Random(5)
    for _ in range(TRIALS):
        e = _rand_truth(rng).expectation()
        assert -EPS <= e <= 1 + EPS
