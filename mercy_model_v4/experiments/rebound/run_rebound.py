"""Rebound probe. Reads the same machinery the induction line built; measures
what correction buys and what it costs to come back from. See PREREGISTRATION.md.

  py -3 experiments/rebound/run_rebound.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import BeliefStore  # noqa: E402
from mercy_v4.agent import Agent, WEIGHT  # noqa: E402
from mercy_v4 import genesis  # noqa: E402
from mercy_v4.subject import SELF  # noqa: E402


def r1_rule_resurrection():
    """Rule recovery after one correction. Measure at the store level
    (deterministic, no dialogue)."""
    s = BeliefStore()
    # a rule belief, as induction writes it
    s.observe("pattern:i love x", "favorite thing", WEIGHT["confirmed"],
              subject=SELF, provenance="taught")
    rule = s.active_for("pattern:i love x", SELF)

    # plateau: 20 good uses
    for _ in range(20):
        s.observe("pattern:i love x", "favorite thing", WEIGHT["weak"],
                  subject=SELF, provenance="inference")
    rule = s.active_for("pattern:i love x", SELF)
    plateau = dict(f=rule.truth.frequency, c=rule.truth.confidence,
                   status=rule.status)

    # one correction with negative frequency (blame)
    s.observe("pattern:i love x", "favorite thing", WEIGHT["correction"],
              subject=SELF, provenance="correction", frequency=0.0)
    rule = s.active_for("pattern:i love x", SELF)
    after_blame = dict(f=rule.truth.frequency, c=rule.truth.confidence,
                       status=rule.status)

    # resurrection: how many clean uses (weak, f=1) to get f back over 0.5?
    turns = None
    for i in range(1, 200):
        s.observe("pattern:i love x", "favorite thing", WEIGHT["weak"],
                  subject=SELF, provenance="inference")
        rule = s.active_for("pattern:i love x", SELF)
        if rule is not None and rule.truth.frequency >= 0.5:
            turns = i
            break
    final = (dict(f=rule.truth.frequency, c=rule.truth.confidence)
             if rule else None)
    return {"plateau": plateau, "after_blame": after_blame,
            "resurrect_turns": turns, "resurrect_final": final}


def r2_conversational_stickiness():
    """Does a value-directed correction stick?"""
    a = Agent()
    genesis(a.store)
    a.handle("my city is london")
    a.handle("actually it's not london, it's leeds")
    probe1 = a.handle("what is my city?")
    # user repeats the old value as a plain statement (post-correction)
    a.handle("my city is london")
    probe2 = a.handle("what is my city?")
    return {"after_correction": probe1.text, "after_restating_old": probe2.text}


def r3_extent_resistance():
    """E6 resistance check, post-fix suite: malformed incumbent at high
    confidence vs plain restatement of the truth."""
    a = Agent()
    genesis(a.store)
    a.handle("my favorite color is moss green now")
    a.handle("actually my favorite color is moss green now")  # entrench it
    a.handle("my favorite color is moss green")                # plain truth, w3
    wrong = a.store.active_for("favorite color", a.about)
    out_plain = wrong.value
    # correction-margin route must still work
    a.handle("no, my favorite color is moss green")
    return {"plain_restatement_kept": out_plain,
            "after_margin_correction":
                a.store.active_for("favorite color", a.about).value}


def r4_repudiation_blames_rule():
    """Does 'no, i didn't say that' discredit the producing rule?"""
    s = BeliefStore()
    s.observe("pattern:i love x", "favorite thing", WEIGHT["confirmed"],
              subject=SELF, provenance="taught")
    before = s.active_for("pattern:i love x", SELF).truth.confidence

    a = Agent(store=s)
    genesis(a.store)  # fresh genesis on same store would duplicate; use named
    a.last_belief_id = "b1"   # simulate: last thing recorded
    # it wasn't a real record, so retraction errors — the POINT: nothing blames
    # in any event. Use real path instead: teach + pattern-fire + repudiate.
    a2 = Agent()
    genesis(a2.store)
    a2.handle('teach: "yer X" -> favorite thing')
    a2.handle("yer seat is taken")
    wrong = a2.store.active_for("favorite thing", a2.about)
    if not wrong:
        return {"note": "induction path did not fire; gap not measurable here"}
    bid = wrong.bid
    a2.last_belief_id = bid
    a2.handle('no, i didn\'t say that')
    rule = a2.store.active_for("pattern:yer x", SELF)
    post = dict(rule_f=(rule.truth.frequency if rule else None),
                rule_c=(rule.truth.confidence if rule else None),
                rule_status=(rule.status if rule else None))
    return {"rule_before_blame_path": before, "repudiated_belief": bid,
            "rule_after_repudiation": post,
            "repudiation_touched_rule": (post["rule_f"] is not None and
                                          post["rule_f"] < 1.0)}


def main():
    out = {"weights": dict(WEIGHT),
           "r1": r1_rule_resurrection(),
           "r2": r2_conversational_stickiness(),
           "r3": r3_extent_resistance(),
           "r4": r4_repudiation_blames_rule()}
    dst = HERE / "results.json"
    dst.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
