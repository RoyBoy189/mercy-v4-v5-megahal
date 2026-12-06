"""PE-0 arm 1 — oracle extraction -> v4 controller, scored against gold transitions.

Isolates the load-bearing question *before* adding model noise:

    Given PERFECT extraction, can v4's evidence-driven controller reproduce
    Mercy's authoritative transitions -- especially the three families R2 failed
    (create_needs_check_preserve_active 0%, remain_needs_check 0%,
     supersede_active 19.9%)?

If this fails, the whole division-of-labor premise fails and running R2 is moot.

Scope: v4 only models BELIEF REVISION. Mercy's governance/query families
(no_write, suppress_shared_promotion, privacy, ambiguity, invalid_key,
missing_evidence, budget_overflow) are deliberately out of v4's scope, so they
are reported separately and excluded from the headline score.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

V4_SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(V4_SRC))

from mercy_v4 import BeliefStore, PROVISIONAL, SUPERSEDED, VALIDATED  # noqa: E402
from mercy_v4.truth import positive_evidence  # noqa: E402

DEV = Path("C:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v3/"
           "data/generated/oracle_v4/development.jsonl")

# families v4 is designed to decide (belief revision)
BELIEF_FAMILIES = {
    "commit_active_new",
    "create_needs_check_preserve_active",
    "supersede_active",
    "remain_needs_check",
    "resolve_needs_check_to_active",
    "conflict_resolution",
}

# ---- the adapter: Mercy evidence flavors -> v4 evidence weights -------------
EVIDENCE = {"weak_user_claim": 1.0, "user_confirmed": 3.0}
CORRECTION_CONFIRMED_W = 6.0


def evidence_weight(proposal) -> float:
    """Map Mercy's discrete verification/event signals onto NARS evidence."""
    event = proposal.get("observed_event_type")
    verification = proposal.get("proposed_verification") or "weak_user_claim"
    if event == "correction_confirmed":
        return CORRECTION_CONFIRMED_W
    return EVIDENCE.get(verification, 1.0)


def seed_store(before_state, registry) -> BeliefStore:
    """Seed a fresh v4 store from Mercy's prior memory snapshot."""
    store = BeliefStore()
    for b in before_state:
        status = {"ACTIVE": VALIDATED, "NEEDS_CHECK": PROVISIONAL}.get(
            b["conflict_status"], SUPERSEDED)
        weight = EVIDENCE.get(b.get("verification"), 1.0)
        store._new_belief(b["key"], b["value"], positive_evidence(weight), status)
    return store


def _key_id(pointer):
    """KeyPointerV3 -> registry_key_id string."""
    if isinstance(pointer, dict):
        return pointer.get("registry_key_id")
    return pointer


def observation_key(proposal, registry):
    """Which key is this turn about? proposed_key, else the correction target."""
    kid = _key_id(proposal.get("proposed_key"))
    if not kid:
        targets = proposal.get("correction_targets") or []
        kid = _key_id(targets[0]) if targets else None
    if not kid:
        return None
    return registry.get(kid, kid)


def observation_value(proposal, envelope, returned_slice):
    """Resolve the value pointer (text span or memory slot) to a concrete string."""
    ptr = proposal.get("value_pointer")
    if not ptr:
        return None
    if ptr.get("kind") == "text_span":
        raw = envelope["raw_turn"]
        return raw[ptr["start"]:ptr["end"]]
    if ptr.get("kind") == "memory_slot":
        for slot in (returned_slice or {}).get("slots", []):
            if slot.get("slot_id") == ptr.get("slot_id"):
                return slot.get("value")
    return None


def main() -> int:
    per_family = defaultdict(lambda: {"n": 0, "v4_ok": 0, "r2_ok": 0, "skipped": 0})
    out_of_scope = defaultdict(int)
    total = 0

    with open(DEV, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            registry = row["registry"]
            for turn in row["turns"]:
                gold = turn["replay_witness"].get("authoritative_transition")
                if gold is None:
                    continue
                total += 1
                if gold not in BELIEF_FAMILIES:
                    out_of_scope[gold] += 1
                    continue

                proposal = turn["oracle_proposal"]
                envelope = turn["envelope"]
                stats = per_family[gold]
                stats["n"] += 1

                # baseline: what R2/oracle *claimed* (here the oracle == gold, so this
                # arm's baseline is trivially 1.0; the real R2 baseline is arm 2)
                if proposal.get("predicted_transition") == gold:
                    stats["r2_ok"] += 1

                key = observation_key(proposal, registry)
                value = observation_value(proposal, envelope, turn.get("returned_slice"))
                if key is None or value is None:
                    stats["skipped"] += 1
                    continue

                store = seed_store(turn["replay_witness"]["before_state"], registry)
                transition, _ = store.observe(key, value, evidence_weight(proposal))
                if transition == gold:
                    stats["v4_ok"] += 1

    # ---- report ----
    print("=" * 74)
    print("PE-0 arm 1 — ORACLE extraction -> v4 controller (vs gold transitions)")
    print("=" * 74)
    print(f"{'family':<40} {'n':>5} {'v4':>8} {'skipped':>8}")
    print("-" * 74)
    tot_n = tot_ok = 0
    R2_PILOT = {  # measured R2 per-family accuracy, for reference
        "commit_active_new": 0.961, "conflict_resolution": 0.987,
        "create_needs_check_preserve_active": 0.0, "remain_needs_check": 0.0,
        "resolve_needs_check_to_active": 0.991, "supersede_active": 0.199,
    }
    for fam in sorted(per_family):
        s = per_family[fam]
        acc = s["v4_ok"] / s["n"] if s["n"] else 0.0
        tot_n += s["n"]; tot_ok += s["v4_ok"]
        print(f"{fam:<40} {s['n']:>5} {acc:>7.1%} {s['skipped']:>8}")
    print("-" * 74)
    print(f"{'TOTAL (belief-revision families)':<40} {tot_n:>5} "
          f"{(tot_ok/tot_n if tot_n else 0):>7.1%}")
    print()
    print("R2's measured accuracy on these same families (from the pilot):")
    for fam in sorted(per_family):
        s = per_family[fam]
        acc = s["v4_ok"] / s["n"] if s["n"] else 0.0
        r2 = R2_PILOT.get(fam)
        if r2 is not None:
            flag = "  <-- R2 FAILED" if r2 < 0.5 else ""
            print(f"  {fam:<40} R2={r2:>6.1%}   v4={acc:>6.1%}{flag}")
    print()
    print(f"out-of-scope (governance/query) turns skipped: {sum(out_of_scope.values())}")
    for k, v in sorted(out_of_scope.items(), key=lambda x: -x[1]):
        print(f"    {k:<44} {v}")
    print(f"total turns seen: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
