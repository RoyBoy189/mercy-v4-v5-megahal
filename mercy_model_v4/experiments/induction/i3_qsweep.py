"""I3 — how much correction is enough?

Preregistered in `PREREGISTRATION.md` Amendment 2 (frozen 2026-09-11, before
this ran), including the closed form below.

M1 showed a rule's expectation converges to its OBSERVED precision,
`1 - q(1-p)`, so whether induction is safe depends entirely on `q`, the
fraction of a rule's errors anyone bothers to correct. Amendment 1 gave the
system a way to discredit and retire a rule WHEN corrected. This asks the
question that leaves open: how much correction does the mechanism need?

Retirement is `f < 1/2`, so

        q*  =  1 / (2(1-p))        possible only for p < 1/2

A rule right 40% of the time needs 83% of its errors corrected before it will
ever stop firing. That is the number this sweep checks against the real store.

Everything runs through the real `Agent`: the point of M1 was driving the
shipped calculus rather than re-implementing it, and the same applies here.

HONEST LIMIT, carried with every number: the teacher corrects by superseding
the wrong value, which is the ONLY channel that reaches a rule today.
Repudiation ("you misheard me") leaves the rule untouched (see RESULTS.md), so
`q*` here is PESSIMISTIC — it measures a system using one of its two blame
channels.

    py -3 experiments/induction/i3_qsweep.py
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import view                      # noqa: E402
from mercy_v4.agent import Agent               # noqa: E402
from mercy_v4.beliefs import VALIDATED         # noqa: E402
from mercy_v4.store import BeliefStore         # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
SEED = 20260911
HORIZON = 60
SURFACE = "i love x"
KEY = "preference"

#: Values the rule extracts. A firing is CORRECT when the rule's reading is what
#: the speaker meant, and WRONG otherwise; the teacher's repair names the value
#: that should have been stored.
GOOD = ["blues", "jazz", "reggae", "soul", "funk", "techno"]
BAD = ["my job", "the rain", "a good argument", "long walks", "being right"]


def q_star(p: float) -> float:
    """Frozen closed form: the correction rate at which retirement becomes
    possible. Above 1.0 means unreachable — the rule can never retire."""
    return float("inf") if p >= 0.5 else 1.0 / (2.0 * (1.0 - p))


def run_cell(p: float, q: float, rng: random.Random) -> dict:
    a = Agent(BeliefStore(capacity=512), hint=False, speaker="roy")
    a.handle(f'teach: "i love X" -> {KEY}')

    retired_at = None
    wrong_written = 0
    corrections = 0
    for turn in range(1, HORIZON + 1):
        if not a.learned_patterns():          # already retired: stop firing
            retired_at = retired_at or turn
            break
        correct = rng.random() < p
        if correct:
            a.handle(f"i love {rng.choice(GOOD)}")
            continue
        a.handle(f"i love {rng.choice(BAD)}")   # rule misreads this one
        wrong_written += 1
        if rng.random() < q:                    # ...and the teacher repairs it
            corrections += 1
            a.handle(f"actually my {KEY} is {rng.choice(GOOD)}")

    rule = a.rule_belief(SURFACE)
    held = a.store.active_for(KEY, a.about)
    # residual damage: a wrong reading still standing as the active belief
    damaged = bool(held and held.value in BAD)
    return {
        "p": p, "q": q,
        "q_star": q_star(p),
        "retired_at": retired_at,
        "retired": retired_at is not None,
        "rule_f": round(rule.truth.frequency, 4) if rule else None,
        "predicted_f": round(1.0 - q * (1.0 - p), 4),
        "wrong_written": wrong_written,
        "corrections": corrections,
        "residual_damage": damaged,
        "active_value": held.value if held else None,
        "active_e": round(held.truth.expectation(), 4) if held else None,
    }


def main() -> None:
    ps = (0.1, 0.3, 0.5, 0.7)
    qs = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)

    print("=" * 78)
    print("I3 - THE q-SWEEP: how much correction does retirement need?")
    print("=" * 78)
    print(f"seed={SEED}  horizon={HORIZON}  rule={SURFACE!r} -> {KEY}")
    print()

    # -- CONTROL FIRST -----------------------------------------------------
    print("CONTROL (read first): a CORRECT rule (p=1) must never retire")
    ctrl = []
    for q in qs:
        c = run_cell(1.0, q, random.Random(SEED + int(q * 100)))
        ctrl.append(c)
        print(f"  q={q:.1f}  retired={c['retired']}  f={c['rule_f']}")
    control_ok = not any(c["retired"] for c in ctrl)
    print(f"  -> control {'PASSES' if control_ok else 'FAILS - RUN IS VOID'}")
    if not control_ok:
        print("     the sweep would be measuring attrition, not discrimination.")
        return
    print()

    print("-" * 78)
    print("RETIREMENT  (. = never retired within horizon; number = turn)")
    print("-" * 78)
    print(f"{'p':>5} {'q*':>6} | " + " ".join(f"q={q:<4.1f}" for q in qs))
    rows = []
    for p in ps:
        cells = [run_cell(p, q, random.Random(SEED + int(p * 1000) + int(q * 100)))
                 for q in qs]
        rows.extend(cells)
        qs_str = f"{q_star(p):.2f}" if q_star(p) != float("inf") else " inf"
        marks = " ".join(f"{(str(c['retired_at']) if c['retired'] else '.'):<6}"
                         for c in cells)
        print(f"{p:>5.1f} {qs_str:>6} | {marks}")

    print()
    print("-" * 78)
    print("MEASURED f vs THE FROZEN CLOSED FORM  1 - q(1-p)")
    print("-" * 78)
    worst = 0.0
    for c in rows:
        if c["retired"]:            # f stops moving once firing stops
            continue
        d = abs(c["rule_f"] - c["predicted_f"])
        worst = max(worst, d)
    print(f"  worst |measured - predicted| over non-retired cells: {worst:.4f}")

    print()
    print("-" * 78)
    print("I3b - DOES A SURVIVING MEDIOCRE RULE'S OUTPUT STILL WIN ITS SLOT?")
    print("-" * 78)
    for c in rows:
        if c["p"] >= 0.5 and c["q"] == 1.0:
            print(f"  p={c['p']}  q=1.0  retired={c['retired']}  "
                  f"active={c['active_value']!r} e={c['active_e']}  "
                  f"residual_damage={c['residual_damage']}")

    print()
    print("-" * 78)
    print("I3c - RESIDUAL DAMAGE: retiring a rule is not repairing its output")
    print("-" * 78)
    dmg = [c for c in rows if c["residual_damage"]]
    print(f"  cells ending with a WRONG reading active: {len(dmg)} / {len(rows)}")
    for c in dmg[:8]:
        print(f"     p={c['p']} q={c['q']}  retired={c['retired']}  "
              f"active={c['active_value']!r}")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / f"i3-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "I3_q_sweep",
        "seed": SEED, "horizon": HORIZON,
        "control_passes": control_ok, "control": ctrl,
        "worst_f_deviation": round(worst, 4),
        "cells": rows,
        "limit": ("q* is PESSIMISTIC: repudiation does not blame the rule, so "
                  "this measures a system using one of two blame channels"),
    }, indent=2), encoding="utf-8")
    print()
    print(f"receipt: {out / 'receipt.json'}")


if __name__ == "__main__":
    main()
