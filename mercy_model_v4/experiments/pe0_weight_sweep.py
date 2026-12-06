"""PE-0b — weight sensitivity sweep.

Question: is the 92.7% from PE-0 an artifact of the hand-set weights (1/3/6),
or is it robust across a broad range?

  * flat across a wide plateau  -> the weight problem is EASY; any roughly
    monotone mapping works, and discrete classes suffice.
  * knife-edge                  -> precise strength extraction is critical and
    the hedging head becomes the hard part of R2-v2.

Loads the corpus once, then re-scores under each weight triple.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

V4_SRC = Path("C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v4/src")
sys.path.insert(0, str(V4_SRC))
sys.path.insert(0, str(Path(__file__).parent))

from mercy_v4 import BeliefStore, PROVISIONAL, SUPERSEDED, VALIDATED  # noqa: E402
from mercy_v4.truth import positive_evidence  # noqa: E402
from pe0_oracle_arm import (  # noqa: E402
    BELIEF_FAMILIES, DEV, observation_key, observation_value,
)


def load_cases():
    """Precompute everything weight-independent, once."""
    cases = []
    with open(DEV, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            registry = row["registry"]
            for turn in row["turns"]:
                gold = turn["replay_witness"].get("authoritative_transition")
                if gold not in BELIEF_FAMILIES:
                    continue
                p = turn["oracle_proposal"]
                key = observation_key(p, registry)
                val = observation_value(p, turn["envelope"], turn.get("returned_slice"))
                if key is None or val is None:
                    continue
                # evidence CLASS (not weight) so weights can be varied later
                cls = ("correction" if p.get("observed_event_type") == "correction_confirmed"
                       else (p.get("proposed_verification") or "weak_user_claim"))
                before = [(b["key"], b["value"], b["conflict_status"], b.get("verification"))
                          for b in turn["replay_witness"]["before_state"]]
                cases.append((before, key, val, cls, gold))
    return cases


def score(cases, w_weak, w_conf, w_corr):
    weights = {"weak_user_claim": w_weak, "user_confirmed": w_conf, "correction": w_corr}
    per_family = defaultdict(lambda: [0, 0])
    for before, key, val, cls, gold in cases:
        store = BeliefStore()
        for bkey, bval, bstatus, bverif in before:
            status = {"ACTIVE": VALIDATED, "NEEDS_CHECK": PROVISIONAL}.get(bstatus, SUPERSEDED)
            w = weights.get(bverif, w_weak)
            store._new_belief(bkey, bval, positive_evidence(w), status)
        transition, _ = store.observe(key, val, weights[cls])
        fam = per_family[gold]
        fam[1] += 1
        if transition == gold:
            fam[0] += 1
    ok = sum(v[0] for v in per_family.values())
    n = sum(v[1] for v in per_family.values())
    return ok / n, {k: (v[0] / v[1]) for k, v in per_family.items()}


def main() -> int:
    cases = load_cases()
    print(f"loaded {len(cases)} belief-revision cases\n")

    grid_weak = [0.25, 0.5, 1.0, 1.5, 2.0, 3.0]
    grid_conf = [2.0, 3.0, 4.0, 6.0]
    grid_corr = [4.0, 6.0, 9.0, 20.0]

    results = []
    for wk in grid_weak:
        for wc in grid_conf:
            for wr in grid_corr:
                acc, _ = score(cases, wk, wc, wr)
                results.append((acc, wk, wc, wr))

    results.sort(reverse=True)
    best = results[0]
    print(f"BEST   acc={best[0]:.4f}   weights weak={best[1]} conf={best[2]} corr={best[3]}")
    baseline, per_fam = score(cases, 1.0, 3.0, 6.0)
    print(f"SHIPPED (1/3/6)  acc={baseline:.4f}")
    print()

    # how wide is the plateau?
    top = [r for r in results if r[0] >= best[0] - 1e-9]
    near = [r for r in results if r[0] >= best[0] - 0.01]
    print(f"combinations at the maximum : {len(top)}/{len(results)}")
    print(f"combinations within 1 point : {len(near)}/{len(results)}")
    print(f"worst combination           : acc={results[-1][0]:.4f} "
          f"(weak={results[-1][1]} conf={results[-1][2]} corr={results[-1][3]})")
    print()

    # what distinguishes good from bad? test the predicted constraints
    print("predicted constraints:  (a) corr > conf    (b) 2*weak < conf")
    for label, pred in [
        ("both hold", lambda wk, wc, wr: wr > wc and 2 * wk < wc),
        ("(a) only ", lambda wk, wc, wr: wr > wc and not 2 * wk < wc),
        ("(b) only ", lambda wk, wc, wr: not wr > wc and 2 * wk < wc),
        ("neither  ", lambda wk, wc, wr: not (wr > wc) and not (2 * wk < wc)),
    ]:
        sel = [r[0] for r in results if pred(r[1], r[2], r[3])]
        if sel:
            print(f"  {label}  n={len(sel):>3}  acc min={min(sel):.4f}  max={max(sel):.4f}  "
                  f"mean={sum(sel)/len(sel):.4f}")
    print()
    print("per-family at the shipped weights:")
    for fam, acc in sorted(per_fam.items()):
        print(f"  {fam:<40} {acc:>7.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
