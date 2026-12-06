"""M2 — how does a wrong induced rule actually die?

Preregistered in `PREREGISTRATION.md` (frozen 2026-09-10, before this ran).

`learn_pattern` writes `observe("pattern:<surface>", <target>, 3.0, subject=SELF)`
and `learned_patterns()` returns only `status == VALIDATED`. So "death" means
leaving VALIDATED, and there are exactly three routes:

    A  negative evidence   observe(..., frequency=0.0) drives f down
    B  rival target        a different target for the same surface supersedes
    C  forgetting          eviction under budget pressure

Frozen predictions:
  M2a  Route A ALONE will not remove a rule from learned_patterns(). Negative
       evidence lowers e (0.875 -> 0.500 on one equal-weight contradiction) but
       a belief stays VALIDATED unless something outranks it. A discredited rule
       with no rival should KEEP FIRING at e ~ 0.35.
  M2b  Route B needs TWO consistent rival corrections: the first ties at 0.875
       and parks PROVISIONAL under strict-`>`; the second reaches ~0.929.
  M2c  Induced rules are the LEAST protected beliefs in the store.
       `budget._PRIORITY_FLOOR` is {"relation": 0.90, "user": 0.80} with no
       `self` entry, and patterns live under SELF.

Driven through the real `Agent`, so `learned_patterns()` is the actual predicate
that decides whether a rule still fires.

    py -3 experiments/induction/m2_mortality.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import budget, view                # noqa: E402
from mercy_v4.agent import Agent                 # noqa: E402
from mercy_v4.store import BeliefStore           # noqa: E402
from mercy_v4.subject import SELF, user          # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
SURFACE = "i live in {x}"
PKEY = "pattern:" + SURFACE
WEIGHT = 3.0


def _state(a: Agent):
    """(is the rule still live for firing?, its expectation, its status)"""
    live = any(s == SURFACE for s, _k in a.learned_patterns())
    b = a.store.active_for(PKEY, SELF)
    if b is None:
        rivals = [x for x in a.store.by_id.values()
                  if x.subject == SELF and x.key == PKEY]
        return live, None, (rivals[0].status if rivals else "GONE")
    return live, b.truth.expectation(), b.status


def route_a() -> dict:
    """Negative evidence only. Does the rule stop firing?"""
    a = Agent(hint=False, speaker="roy")
    a.learn_pattern(SURFACE, "city")
    rows = []
    live, e, st = _state(a)
    rows.append({"contradictions": 0, "fires": live, "e": round(e, 4), "status": st})
    for i in range(1, 7):
        a.store.observe(PKEY, "city", WEIGHT, subject=SELF, frequency=0.0)
        live, e, st = _state(a)
        rows.append({"contradictions": i, "fires": live,
                     "e": round(e, 4) if e is not None else None, "status": st})
    return {"rows": rows, "still_fires_at_end": rows[-1]["fires"]}


def route_b() -> dict:
    """A rival target for the same surface. How many corrections to supersede?"""
    a = Agent(hint=False, speaker="roy")
    a.learn_pattern(SURFACE, "city")
    rows = []
    for i in range(0, 4):
        if i:
            a.store.observe(PKEY, "dwelling", WEIGHT, subject=SELF)
        active = a.store.active_for(PKEY, SELF)
        rows.append({"rival_corrections": i,
                     "active_target": active.value if active else None,
                     "e": round(active.truth.expectation(), 4) if active else None,
                     "fires_as": dict(a.learned_patterns()).get(SURFACE)})
    flipped = next((r["rival_corrections"] for r in rows
                    if r["active_target"] == "dwelling"), None)
    return {"rows": rows, "corrections_to_supersede": flipped}


def route_c() -> dict:
    """Budget pressure. Is a SELF pattern evicted before a user belief?"""
    ROY = user("roy")
    s = BeliefStore(capacity=12)
    s.observe(PKEY, "city", WEIGHT, subject=SELF)          # no priority floor
    s.observe("city", "leeds", WEIGHT, subject=ROY)         # floor 0.80
    for i in range(60):                                     # pressure
        s.observe(f"filler{i}", f"v{i}", WEIGHT, subject=ROY)
    pattern_alive = s.active_for(PKEY, SELF) is not None
    user_alive = s.active_for("city", ROY) is not None
    return {
        "capacity": 12,
        "pressure_beliefs": 60,
        "self_floor": budget.floor_for(SELF),
        "user_floor": budget.floor_for(ROY),
        "pattern_survived": pattern_alive,
        "user_belief_survived": user_alive,
    }


def main() -> None:
    print("=" * 78)
    print("M2 - how a wrong induced rule dies")
    print("=" * 78)

    a = route_a()
    print("\nROUTE A - negative evidence only (M2a: should NOT stop firing)")
    print(f"  {'contradictions':>15} {'fires?':>7} {'e':>8}  status")
    for r in a["rows"]:
        print(f"  {r['contradictions']:>15} {str(r['fires']):>7} "
              f"{r['e']:>8}  {r['status']}")
    m2a = "HELD" if a["still_fires_at_end"] else "BROKEN"
    print(f"  M2a: {m2a} - rule still fires after 6 contradictions: "
          f"{a['still_fires_at_end']}")

    b = route_b()
    print("\nROUTE B - a rival target (M2b: should take TWO)")
    for r in b["rows"]:
        print(f"  rival corrections={r['rival_corrections']}  "
              f"active={r['active_target']!r:12} e={r['e']}  fires_as={r['fires_as']!r}")
    m2b = "HELD" if b["corrections_to_supersede"] == 2 else "BROKEN"
    print(f"  M2b: {m2b} - superseded after {b['corrections_to_supersede']} corrections")

    c = route_c()
    print("\nROUTE C - budget pressure (M2c: pattern least protected)")
    print(f"  priority floor  SELF={c['self_floor']}   user={c['user_floor']}")
    print(f"  pattern survived      : {c['pattern_survived']}")
    print(f"  user belief survived  : {c['user_belief_survived']}")
    m2c = ("HELD" if (not c["pattern_survived"] and c["user_belief_survived"])
           else "BROKEN")
    print(f"  M2c: {m2c}")

    print()
    print("=" * 78)
    print(f"M2a {m2a}   M2b {m2b}   M2c {m2c}")
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / f"m2-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "M2_rule_mortality",
        "verdicts": {"M2a": m2a, "M2b": m2b, "M2c": m2c},
        "route_a": a, "route_b": b, "route_c": c,
    }, indent=2), encoding="utf-8")
    print(f"receipt: {out / 'receipt.json'}")


if __name__ == "__main__":
    main()
