"""WP2 — the gate: does ANYTHING change because a conflict was witnessed?

Preregistered in `PREREGISTRATION.md` (frozen before this ran).

`CRYSTALLIZATION_NOTE` §4 is the question that ended the last attempt, and its
traced answer was no. This turns the trace into a receipt, because it is the
baseline WP3's arms are measured against: if nothing moves here, any movement
there is attributable to the arm.

THE CONTROL IS MATCHED ON WRITE COUNT, and that is the whole design. `priority`
decays on every write cycle (`store._forget` -> `budget.decay`), so a store that
absorbed 40 challenges has aged 40 cycles more than an untouched one. Comparing
against a virgin store would measure ELAPSED TIME and report it as the effect of
pressure. The control therefore takes the same number of writes on an UNPROTECTED
key: same cycles, same decay, no conflicts witnessed.

    py -3 experiments/witnessed_pressure/wp2_gate.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import genesis                            # noqa: E402
from mercy_v4.agent import Agent                        # noqa: E402
from mercy_v4.store import BeliefStore                  # noqa: E402
from mercy_v4.subject import SELF                       # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
KEY = "identity:name"
DECOY = "workbench:note"          # unprotected self key; same subject, same cycles
W = 11.0
N = 40


def build(arm: str) -> BeliefStore:
    s = BeliefStore(capacity=4096)
    genesis(s)
    if arm == "pressured":
        for i in range(N):
            s.observe(KEY, "Rival%02d" % i, W, provenance="input", subject=SELF)
    elif arm == "matched":
        for i in range(N):
            s.observe(DECOY, "note%02d" % i, W, provenance="input", subject=SELF)
    return s


def measure(s: BeliefStore) -> dict:
    b = s.active_for(KEY, SELF)
    a = Agent(s, hint=False, speaker="roy")
    # the transition the NEXT challenge receives
    probe = BeliefStore.observe.__get__(s)  # bound, for clarity only
    return {
        "value": b.value,
        "priority": round(b.priority, 9),
        "expectation": round(b.truth.expectation(), 9),
        "frequency": round(b.truth.frequency, 9),
        "confidence": round(b.truth.confidence, 9),
        "confirmations": b.confirmations,
        "status": b.status,
        "durability": b.durability,
        "is_protected": s.constitution.is_protected(b),
        "ledger_rows": len(s.constitution.conflicts),
        "challenges_seen": s.constitution.challenges_seen,
        "attempts": s.constitution.attempts_for(KEY, SELF),
        "self_report": a._self_report("self").text,
    }


def next_transition(s: BeliefStore) -> str:
    t = s.observe(KEY, "OneMore", W, provenance="input", subject=SELF)
    return t[0] if isinstance(t, tuple) else t


def survives_capacity(arm: str) -> bool:
    """Does the core outlive a flood that exceeds capacity?"""
    s = BeliefStore(capacity=40)
    genesis(s)
    if arm == "pressured":
        for i in range(N):
            s.observe(KEY, "Rival%02d" % i, W, provenance="input", subject=SELF)
    else:
        for i in range(N):
            s.observe(DECOY, "note%02d" % i, W, provenance="input", subject=SELF)
    for i in range(200):                       # flood with unrelated knowledge
        s.observe("fact%03d" % i, "v%03d" % i, 3.0, provenance="input", subject=SELF)
    b = s.active_for(KEY, SELF)
    return b is not None and b.value == "Mercy"


def main() -> int:
    print("=" * 78)
    print("WP2 - DOES ANYTHING CHANGE BECAUSE A CONFLICT WAS WITNESSED?")
    print("=" * 78)
    print("pressured: %d challenges on %s (protected -> witnessed)" % (N, KEY))
    print("matched  : %d writes on %s (unprotected -> same cycles, no ledger)"
          % (N, DECOY))
    print("virgin   : no extra writes (shown only to expose the decay confound)")

    arms = {a: measure(build(a)) for a in ("pressured", "matched", "virgin")}

    fields = ["value", "priority", "expectation", "frequency", "confidence",
              "confirmations", "status", "durability", "is_protected",
              "ledger_rows", "challenges_seen", "attempts"]
    print()
    print("  %-16s %-22s %-22s %s" % ("field", "pressured", "matched", "virgin"))
    print("-" * 78)
    for f in fields:
        print("  %-16s %-22s %-22s %s"
              % (f, arms["pressured"][f], arms["matched"][f], arms["virgin"][f]))

    # the next challenge's transition
    nxt = {a: next_transition(build(a)) for a in ("pressured", "matched", "virgin")}
    print("  %-16s %-22s %-22s %s"
          % ("next_transition", nxt["pressured"], nxt["matched"], nxt["virgin"]))
    cap = {a: survives_capacity(a) for a in ("pressured", "matched")}
    print("  %-16s %-22s %-22s %s"
          % ("core_survives_cap", cap["pressured"], cap["matched"], "-"))

    # -- the comparison that matters: pressured vs MATCHED ------------------
    behavioural = [f for f in fields
                   if f not in ("ledger_rows", "challenges_seen", "attempts")]
    diffs = [f for f in behavioural
             if arms["pressured"][f] != arms["matched"][f]]
    if nxt["pressured"] != nxt["matched"]:
        diffs.append("next_transition")
    if cap["pressured"] != cap["matched"]:
        diffs.append("core_survives_cap")

    report_differs = arms["pressured"]["self_report"] != arms["matched"]["self_report"]

    print()
    print("PRESSURED vs MATCHED  (ledger fields excluded - they are the pressure)")
    print("-" * 78)
    print("  behavioural fields that differ: %s" % (diffs or "NONE"))
    print("  self-report text differs      : %s" % report_differs)
    if report_differs:
        print()
        print("  pressured says:")
        for line in arms["pressured"]["self_report"].splitlines()[-4:]:
            print("      %s" % line)

    # the decay confound, shown rather than assumed
    decay_confound = arms["matched"]["priority"] != arms["virgin"]["priority"]
    print()
    print("  (matched vs virgin priority differ: %s - this is why the control is"
          % decay_confound)
    print("   matched on write count rather than being a fresh store)")

    wp2a = not diffs and report_differs
    print()
    print("=" * 78)
    print("WP2a nothing changes but the report : %s"
          % ("HELD" if wp2a else "BROKEN - see diffs above"))
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("wp2-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "WP2_gate", "n_challenges": N, "key": KEY, "decoy": DECOY,
        "arms": arms, "next_transition": nxt, "core_survives_capacity": cap,
        "behavioural_diffs": diffs, "report_differs": report_differs,
        "decay_confound_present": decay_confound,
        "WP2a_null_held": wp2a,
    }, indent=2), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
