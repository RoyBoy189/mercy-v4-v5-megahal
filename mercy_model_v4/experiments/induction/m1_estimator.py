"""M1 — what does the truth calculus estimate about a RULE?

Preregistered in `PREREGISTRATION.md` (frozen 2026-09-10, before this ran).

A rule fires `n` times with true precision `p`. The user corrects a fraction `q`
of its errors. An UNCORRECTED error is indistinguishable from an acceptance, so
it registers as positive evidence. Hence

    w+ = n[p + (1-q)(1-p)]      w- = n*q(1-p)      w = n
    f  = 1 - q(1-p)             c  = n/(n+1) -> 1  e -> f

  M1a: e converges to 1 - q(1-p), NOT to p.
  M1b: at q = 0, e -> 1 for every p. Drift is derivable, not just empirical.

The check drives the REAL store through `observe`, so it tests the shipped
calculus and not a re-implementation of it. If the numbers disagree with the
algebra above, the harness is wrong and nothing downstream may be read.

    py -3 experiments/induction/m1_estimator.py
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.store import BeliefStore          # noqa: E402
from mercy_v4.subject import SELF                # noqa: E402
from mercy_v4.truth import evidence_to_truth     # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
SEED = 20260910
SURFACE = "pattern:i live in {x}"
TARGET = "city"
WEIGHT = 3.0          # WEIGHT["confirmed"], what learn_pattern uses


def predicted_e(p: float, q: float) -> float:
    """The frozen algebra, in the limit: e -> f = 1 - q(1-p)."""
    return 1.0 - q * (1.0 - p)


def simulate(p: float, q: float, n: int, rng: random.Random) -> float:
    """Fire a rule n times through the REAL store and read its expectation.

    Each firing is one `observe` on the rule's belief:
      * correct, or wrong-but-uncorrected -> positive evidence (frequency 1.0)
      * wrong and corrected               -> negative evidence (frequency 0.0)
    """
    s = BeliefStore(capacity=4096)
    for _ in range(n):
        correct = rng.random() < p
        if correct:
            freq = 1.0
        else:
            freq = 0.0 if rng.random() < q else 1.0
        s.observe(SURFACE, TARGET, WEIGHT, subject=SELF, frequency=freq)
    b = s.active_for(SURFACE, SELF)
    return b.truth.expectation()


def analytic_e(p: float, q: float, n: int) -> float:
    """Closed form at finite n, for the convergence column."""
    w_pos = n * WEIGHT * (p + (1 - q) * (1 - p))
    w_neg = n * WEIGHT * q * (1 - p)
    return evidence_to_truth(w_pos, w_neg).expectation()


def main() -> None:
    rng = random.Random(SEED)
    print("=" * 78)
    print("M1 - does the calculus estimate a rule's OBSERVED precision?")
    print("=" * 78)
    print(f"seed={SEED}  weight={WEIGHT}  surface={SURFACE!r}")
    print()

    grid = [(p, q) for p in (1.0, 0.9, 0.7, 0.5, 0.3)
            for q in (1.0, 0.5, 0.0)]
    n = 4000
    rows = []
    worst = 0.0
    print(f"{'p':>5} {'q':>5} {'predicted e':>12} {'measured e':>11} {'|diff|':>8}")
    print("-" * 46)
    for p, q in grid:
        pred = predicted_e(p, q)
        meas = simulate(p, q, n, rng)
        d = abs(pred - meas)
        worst = max(worst, d)
        rows.append({"p": p, "q": q, "predicted": round(pred, 4),
                     "measured": round(meas, 4), "abs_diff": round(d, 4)})
        print(f"{p:>5.2f} {q:>5.2f} {pred:>12.4f} {meas:>11.4f} {d:>8.4f}")

    print()
    print("-" * 78)
    print("M1b - the drift case: q = 0 (nobody corrects), across p")
    print("-" * 78)
    drift = []
    for p in (0.9, 0.7, 0.5, 0.3, 0.1):
        meas = simulate(p, 0.0, n, rng)
        drift.append({"p": p, "measured_e": round(meas, 4)})
        print(f"  true precision p={p:.1f}  ->  expectation {meas:.4f}")
    print()
    print("  A rule that is right 10% of the time is held at expectation ~1.0")
    print("  when nobody corrects it. That is semantic drift, derived.")

    print()
    print("-" * 78)
    print("convergence of c toward 1 (why e -> f)")
    print("-" * 78)
    conv = []
    for k in (1, 5, 20, 100, 1000, 4000):
        e = analytic_e(0.7, 1.0, k)
        conv.append({"n": k, "e": round(e, 4)})
        print(f"  n={k:>5}  e={e:.4f}   (limit 0.7000)")

    verdict = "HELD" if worst <= 0.02 else "BROKEN"
    print()
    print("=" * 78)
    print(f"M1a/M1b verdict: {verdict}   (worst |predicted - measured| = {worst:.4f},"
          f" tolerance 0.02)")
    if verdict == "BROKEN":
        print("  -> the HARNESS is wrong, not the calculus. Nothing downstream is readable.")
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / f"m1-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "M1_rule_precision_estimator",
        "seed": SEED, "n_per_cell": n, "weight": WEIGHT,
        "tolerance": 0.02, "worst_abs_diff": round(worst, 4),
        "verdict": verdict, "grid": rows, "drift_q0": drift,
        "convergence_p0.7_q1.0": conv,
    }, indent=2), encoding="utf-8")
    print(f"receipt: {out / 'receipt.json'}")


if __name__ == "__main__":
    main()
