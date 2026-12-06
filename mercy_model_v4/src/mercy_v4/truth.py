"""NARS evidential truth `(frequency, confidence)` and revision.

Canonical Non-Axiomatic Logic (Wang), evidential horizon k = 1 (verified against
the NAL definitions during the research line):

    f = w+/w,  c = w/(w+k)     with total evidence w = w+ + w-
    (f, c) -> w:  w = k*c/(1-c) ;  w+ = f*w
    revision:     sum independent evidence (w+ , w- componentwise), recompute
    expectation:  e = c*(f - 1/2) + 1/2
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

K_HORIZON = 1.0
_C_MAX = 0.9999  # keep c < 1 so (f,c)->evidence never divides by zero


@dataclass(frozen=True, slots=True)
class Truth:
    frequency: float
    confidence: float

    def expectation(self) -> float:
        return self.confidence * (self.frequency - 0.5) + 0.5


def truth_to_evidence(t: Truth) -> Tuple[float, float]:
    c = min(t.confidence, _C_MAX)
    w = K_HORIZON * c / (1.0 - c)
    return t.frequency * w, (1.0 - t.frequency) * w


def evidence_to_truth(w_pos: float, w_neg: float) -> Truth:
    w = w_pos + w_neg
    f = 0.5 if w == 0 else w_pos / w
    return Truth(f, w / (w + K_HORIZON))


def revise(a: Truth, b: Truth) -> Truth:
    """Merge two independent bodies of evidence (NAL revision)."""
    ap, an = truth_to_evidence(a)
    bp, bn = truth_to_evidence(b)
    return evidence_to_truth(ap + bp, an + bn)


def positive_evidence(w_pos: float) -> Truth:
    """A purely-positive observation of weight ``w_pos`` (f = 1)."""
    return evidence_to_truth(w_pos, 0.0)


def deduction(a: Truth, b: Truth) -> Truth:
    """NAL strong syllogism (deduction): from `S -> M` and `M -> P`, conclude
    `S -> P` with

        f = f1 * f2
        c = f1 * f2 * c1 * c2

    Transcribed from the NAL specification, like `revise`. The conclusion is
    never more confident than either premise (c <= min(c1, c2), since the
    other three factors are all <= 1) — a derived belief cannot outrank what
    it rests on.
    """
    return Truth(a.frequency * b.frequency,
                 a.frequency * b.frequency * a.confidence * b.confidence)


__all__ = [
    "K_HORIZON",
    "Truth",
    "truth_to_evidence",
    "evidence_to_truth",
    "revise",
    "positive_evidence",
    "deduction",
]
