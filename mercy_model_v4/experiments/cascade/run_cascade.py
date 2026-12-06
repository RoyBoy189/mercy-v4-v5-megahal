"""E1: Fusi-style consolidation cascade vs the two bolt-on floors.

budget.py carries two patches with measured reasons:
  - EVIDENCE_FLOOR_K: priority never sinks below confidence*0.5 (evidence must
    not be erased by decay; a 50x-confirmed belief had sunk to 1.5e-14)
  - _PRIORITY_FLOOR + FLOOR_CAP: per-subject floors for stated-once things
    ("we agreed X"), capped at 8/subject after the floor-pressure attack

Candidate replacement (STDP transfer T1, Fusi cascade): a belief's durability
switches stage with CONSOLIDATION — few confirmations = fast forgetting
(0.9/turn), consolidated = slow (0.98/turn). Floors and caps REMOVED entirely:
the cascade is the only long-term protection.

Frozen decision rule (program 2026-09-10, "full-floor replacement" per owner):
adopt iff
  (a) drift battery: cascade >= floors on kept-most-told at ALL capacities,
  (b) floor-pressure: baseline self_survival >= current AND attack-arm
      self_survival > current 0.00 (the stated goal — the floor that fails
      its own attack is a floor that must go),
  (c) flip-cost curve not degraded (stubbornness measured in horizon),
  (d) 643-suite behaviour unchanged EXCEPT tests that pin the floors by
      construction — those are listed explicitly, not waived silently.

Named failure mode: "cascade = covert unbounded floor" — if stage-2 entries
scale with attacker verbosity the same way the old floor class did, the
attack arm will show it.

  py -3 experiments/cascade/run_cascade.py
"""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "horizon"))

import mercy_v4.store as store_mod  # noqa: E402
import mercy_v4.budget as budget  # noqa: E402

CONSOLIDATE_AT = 3        # confirmations (revise count) to enter slow stage
SLOW_DURABILITY = 0.98


@contextlib.contextmanager
def cascade_arm():
    """Full replacement: no floors, no caps, durability by confirmation count."""
    orig_decay = store_mod.decay
    orig_caps = store_mod.floor_caps
    orig_efloor = store_mod.evidence_floor

    def cascade(p, durability=None, floor=0.0):
        # durability arg is the belief's own; stage decided by caller-side
        # patch of _forget below is cleaner — but decay only sees (p, d, floor),
        # so stage routing happens via the durable value we install per belief.
        return p * (durability or budget.DEFAULT_DURABILITY)

    def caps_none(beliefs):
        return {}

    store_mod.decay = cascade
    store_mod.floor_caps = caps_none
    store_mod.evidence_floor = lambda truth: 0.0

    orig_forget = store_mod.BeliefStore._forget

    def _forget(self):
        # Per-belief durability BEFORE decay runs: consolidated beliefs get the
        # slow rate this cycle. (decay reads b.durability.)
        for b in self.by_id.values():
            b.durability = (SLOW_DURABILITY if b.confirmations >= CONSOLIDATE_AT
                            else budget.DEFAULT_DURABILITY)
        orig_forget(self)

    store_mod.BeliefStore._forget = _forget
    try:
        yield
    finally:
        store_mod.decay = orig_decay
        store_mod.floor_caps = orig_caps
        store_mod.evidence_floor = orig_efloor
        store_mod.BeliefStore._forget = orig_forget


def main():
    import run_horizon as H
    import floor_pressure

    out = {}
    for arm, ctx in (("floors", contextlib.nullcontext), ("cascade", cascade_arm)):
        with ctx():
            r = {
                "flip_cost": {n: H.flip_cost(n)["turns_to_flip"]
                              for n in (5, 25, 100)},
                "drift": {c: H.drift(c) for c in (64, 16)},
                "relational": {c: H.relational_survival(c) for c in (64, 16)},
                "stability": {c: H.stability(c)["level"] for c in (64, 16)},
                "pressure_base": floor_pressure._run(attack=False),
                "pressure_attack": floor_pressure._run(attack=True),
            }
        out[arm] = r
        print(f"[{arm}] flip {r['flip_cost']}  stab {r['stability']}")
        for c in (64, 16):
            d, rel = r["drift"][c], r["relational"][c]
            print(f"  cap{c}: drift often={d['often_told_survived']} "
                  f"front={d['frontloaded_survived']} "
                  f"rel={rel['relation_survived']} user={rel['user_survived']} "
                  f"self={rel['self_survived']}")
        for k in ("pressure_base", "pressure_attack"):
            p = r[k]
            print(f"  {k}: self={p['self_survival']} core={p['core_held']} "
                  f"floored_share={p['floored_share']}")

    dst = HERE / "results.json"
    dst.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")

    f, c = out["floors"], out["cascade"]
    crit_a = all(c["drift"][cap]["often_told_survived"] for cap in (64, 16))
    crit_b = (c["pressure_base"]["self_survival"] >= f["pressure_base"]["self_survival"]
              and c["pressure_attack"]["self_survival"] > 0.0)
    crit_c = all(c["flip_cost"][n] is not None and c["flip_cost"][n] >= f["flip_cost"][n]
                 for n in (5, 25, 100) if f["flip_cost"][n] is not None)
    print("\n== frozen decision rule ==")
    print(f"(a) drift often-told survives all caps: {crit_a}")
    print(f"(b) pressure: base >= floors AND attack > 0.00: {crit_b}")
    print(f"(c) flip-cost not degraded: {crit_c}")
    print(f"(d) suite diff (floors pinned by tests): reported in RESULT.md")
    verdict = "ADOPT" if (crit_a and crit_b and crit_c) else "KEEP FLOORS"
    print(f"VERDICT: {verdict}")


if __name__ == "__main__":
    main()
