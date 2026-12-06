"""CH0 — the truth arithmetic's extractional properties, as tests.

Question frozen 2026-09-23 (series note `docs/KEY_PROB_MATRIX_NOTE_20260923.md`
background; the operator asked CH0-first): is NAL revision Bayesian-shaped
where it claims to be, and where exactly does it stop being so?

"Bayesian-shaped" here means the four properties that a conjugate count-up
operator must have: commutativity, associativity, monotonicity in evidence,
and the (w+, w-) → (f, c) round trip. The places it is NOT that are the
load-bearing seams in store.py (the incumbent's tie advantage, the margin
rule, fixed blame weights) — those are registered in the doc, not tested here,
because they are policy, not arithmetic.
"""
import math
import random
import sys

from mercy_v4.truth import (K_HORIZON, Truth, deduction, evidence_to_truth,
                            positive_evidence, revise, truth_to_evidence)


def _approx(a, b, tol=1e-9):
    return math.isclose(a, b, abs_tol=tol, rel_tol=1e-9)


def test_revision_commutes():
    random.seed(7)
    for _ in range(200):
        a = Truth(random.random(), random.random() * 0.99)
        b = Truth(random.random(), random.random() * 0.99)
        r1, r2 = revise(a, b), revise(b, a)
        assert _approx(r1.frequency, r2.frequency)
        assert _approx(r1.confidence, r2.confidence)


def test_revision_associates():
    random.seed(21)
    for _ in range(200):
        t = [Truth(random.random(), random.random() * 0.99) for _ in range(3)]
        a, b, c = t
        left = revise(revise(a, b), c)
        right = revise(a, revise(b, c))
        assert _approx(left.frequency, right.frequency, 1e-9)
        assert _approx(left.confidence, right.confidence, 1e-9)


def test_evidence_truth_roundtrip():
    for w in (0.1, 0.5, 1.0, 3.0, 7.7):
        for f in (0.0, 0.25, 0.5, 0.75, 1.0):
            t = evidence_to_truth(f * w, (1 - f) * w)
            if t.confidence >= 0.9999:
                continue  # the documented ceiling
            wp, wn = truth_to_evidence(t)
            assert _approx(wp + wn, w, 1e-6), (w, f, t, wp, wn)


def test_confidence_monotone_in_evidence():
    c = [evidence_to_truth(w, 0.0).confidence for w in range(0, 10)]
    assert all(b >= a for a, b in zip(c, c[1:]))


def test_deduction_never_outranks():
    random.seed(3)
    for _ in range(200):
        a = Truth(random.random(), random.random() * 0.99)
        b = Truth(random.random(), random.random() * 0.99)
        d = deduction(a, b)
        assert d.confidence <= min(a.confidence, b.confidence) + 1e-12
        assert 0.0 <= d.frequency <= 1.0
        assert 0.0 <= d.confidence <= 1.0


def test_positive_evidence_and_full_counterbalance():
    t = positive_evidence(2.0)
    assert t.frequency == 1.0 and _approx(t.confidence, 2.0 / 3.0)


def test_nothing_upgrades_by_revision_alone():
    """f is a weighted mean of incoming and resident — it cannot exceed max."""
    a = evidence_to_truth(3.0, 1.0)             # f = 0.75
    b = evidence_to_truth(1.0, 0.0)             # f = 1.0
    r = revise(a, b)
    assert min(a.frequency, b.frequency) - 1e-12 <= r.frequency
    assert r.frequency <= max(a.frequency, b.frequency) + 1e-12
