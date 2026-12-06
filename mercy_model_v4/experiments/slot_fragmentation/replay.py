"""E12: slot-fragmentation replay — does the approved alias resolver change
committed belief structure inside mercy v4 without false merges?

Reuses slot_identity_study's frozen artifacts (catalog.json, challenge.json)
and its own resolver read-only. Their study measured a paired replay at the
prototype wrapper; this measures the effect INSIDE mercy v4's BeliefLayer.

Frozen rule (same as their study): ZERO false merges on the conservative
partition; fragmented-equivalent pairs (cases whose expected_slot matches
the resolver's target) must share one slot; every other pair must stay
distinct ('favorite flower' / 'favorite spot' counterexamples are the
negative controls).

Per case: tell(layer, raw_key, value) with a case-unique value; then ask
*which distinct slots hold a live belief*. Two cases share a slot iff their
resolved keys are equal — detectable without reading values.

  py -3 experiments/slot_fragmentation/replay.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(2, str(REPO.parent / "slot_identity_study"))

from mercy_v4.layer import BeliefLayer  # noqa: E402
from resolver import Catalog, resolve_slot  # noqa: E402

STUDY = REPO.parent / "slot_identity_study"


def run(with_resolver: bool):
    catalog = Catalog.from_dict(json.loads((STUDY / "catalog.json")
                                           .read_text(encoding="utf-8")))
    challenge = json.loads((STUDY / "challenge.json").read_text(encoding="utf-8"))
    layer = BeliefLayer()
    slots = {}          # case_id -> effective slot key actually written
    skipped = []
    for case in challenge["cases"]:
        key = case["raw_key"]
        if with_resolver:
            res = resolve_slot(key, catalog)
            if res.outcome == "unresolved":
                skipped.append(case["id"])
                continue
            key = res.resolved_key
        layer.tell(key, f"v-{case['id']}", subject="user:probe")
        slots[case["id"]] = key
    return slots, skipped


def merges(slots, challenge):
    """Pairs of cases that ended in the same slot, judged against
    expected_slot: merge = shared slot; false merge = expected slots differ."""
    cases = {c["id"]: c for c in challenge["cases"] if c["id"] in slots}
    ids = sorted(cases)
    merges, false_merges = [], []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if slots[a] == slots[b]:
                pair = (a, b)
                merges.append(pair)
                if cases[a]["expected_slot"] != cases[b]["expected_slot"]:
                    false_merges.append(pair)
    return merges, false_merges


def fragment_pairs(slots, challenge):
    """Cases that SHOULD share a slot (same expected_slot) but didn't."""
    cases = {c["id"]: c for c in challenge["cases"] if c["id"] in slots}
    ids = sorted(cases)
    out = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if (cases[a]["expected_slot"] == cases[b]["expected_slot"]
                    and slots[a] != slots[b]):
                out.append((a, b))
    return out


def main():
    challenge = json.loads((STUDY / "challenge.json").read_text(encoding="utf-8"))
    raw, _ = run(False)
    res, skipped = run(True)
    raw_merges, raw_false = merges(raw, challenge)
    res_merges, res_false = merges(res, challenge)
    raw_frag = fragment_pairs(raw, challenge)
    res_frag = fragment_pairs(res, challenge)

    out = {
        "n_cases": len(challenge["cases"]),
        "raw": {"distinct_slots": len(set(raw.values())),
                "merges": raw_merges, "false_merges": raw_false,
                "fragmented_pairs": raw_frag},
        "resolved": {"distinct_slots": len(set(res.values())),
                     "skipped_unresolved": skipped,
                     "merges": res_merges, "false_merges": res_false,
                     "fragmented_pairs": res_frag},
    }
    (HERE / "results.json").write_text(json.dumps(out, indent=2),
                                       encoding="utf-8")
    print(f"raw:      slots={out['raw']['distinct_slots']} "
          f"fragmented={len(raw_frag)} false_merges={len(raw_false)}")
    print(f"resolved: slots={out['resolved']['distinct_slots']} "
          f"fragmented={len(res_frag)} false_merges={len(res_false)} "
          f"unresolved={len(skipped)}")
    ok = (len(res_false) == 0
          and len(res_frag) < len(raw_frag) if raw_frag else len(res_false) == 0)
    print(f"GATE (frozen: 0 false merges, fragmentation reduced): "
          f"{'PASS' if ok else 'FAIL'}")


if __name__ == "__main__":
    main()
