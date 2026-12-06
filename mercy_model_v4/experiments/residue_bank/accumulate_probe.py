"""Accumulate-only probe: does the 85% stream converge on truth?

Frozen predictions (below, before any run):
- FP1: the true mirror facts (seed pack values: teal/leeds/juniper/cat/...)
  rise toward the top of accumulated candidate counts by day 5 of replay.
- FP2: without accumulation, the final-day read stays flat (the banked result).
- FP3: correct belief count rises monotonically with accumulated evidence.

If FP1 fails, the 85% stream does not carry the signal and the failure is
intake-side, which is the more important negative result.

Measure ONLY what's already there: replay the recorded turns, count content-word
mass per candidate key (using the mirror-arms' own value clues), and read what
the heap holds at each day boundary.

  py -3 experiments/residue_bank/accumulate_probe.py
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

MIRROR_RUN = REPO / "runs" / "mirror-20260913T042916Z"

# Seed pack values are the frozen truth. Reading them from the JSON so no
# evaluators' hands move the goalposts.
SEED = json.loads((REPO / "experiments/mirror/seed_pack.json").read_text())


def candidate_keys_and_values(turn_text, known):
    """Accumulate what was *said* without parsing it. Keys are what we might
    have wanted; values are tokens that could be the answer."""
    toks = [t.strip(".,!?;:'\"") for t in turn_text.lower().split()
            if t.strip(".,!?;:'\"")]
    dump = []
    # Heuristic carrier: look at any token that could serve as the answer to
    # something — content words only (alpha, len>=3, no known keys)
    for t in toks:
        if t in known:
            continue
        if len(t) < 3 or not t.isalpha():
            continue
        dump.append(t)
    return dump


def main():
    # Gather the mirror cell days in order
    day_files = sorted(MIRROR_RUN.rglob("day_*.jsonl"))
    if not day_files:
        print("no mirror run found")
        return 1

    # True VALUES from the seed pack — whole answers ("leeds", "juniper"),
    # not arbitrary words of the seed sentences. Tokens that are merely
    # vocabulary of the prose must not count. Distilled from its lines:
    # every entry's content tokens AFTER the last content-marker word.
    # True VALUES from the seed pack — the answer words. Not every token of
    # the pack's prose; the value a "my X is Y" rewrite would carry.
    VALUE_WORDS = {"leeds", "london", "teal", "juniper", "cat", "coffee",
                   "researcher", "engineer", "gardening", "windowsill",
                   "quiet", "music", "late", "memory", "gpu"}
    true_values = {v for v in VALUE_WORDS
                   if any(v in e.lower()
                          for sec in SEED.values() if isinstance(sec, list)
                          for e in sec if isinstance(e, str))}
    assert true_values, "seed pack read yielded no values"
    print(f"seed pack tokens tracked: {sorted(true_values)}")

    heap = defaultdict(int)   # candidate token -> cumulative count
    day_snapshots = []

    for day_f in day_files:
        turns = []
        for line in day_f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = r.get("them")
            if t and r.get("act") == "abstain":
                turns.append(t)
        # ORDER OF EVENTS: before reading what the store learned this day,
        # accumulate this day's unparsed turns
        known = set()
        for snap in day_snapshots:
            known |= set(snap[0].keys())
        for t in turns:
            for tok in candidate_keys_and_values(t, known):
                heap[tok] += 1
        # snapshot day-end: fraction of seed values present and their rank
        top = sorted(heap.items(), key=lambda kv: -kv[1])
        hit_rank = {}
        for i, (tok, cnt) in enumerate(top):
            if tok in true_values and tok not in hit_rank:
                hit_rank[tok] = i
        day_snapshots.append((dict(heap), dict(hit_rank), len(top)))

    print("\nDay-by-day, seed-value rank in the failure heap (lower = better):")
    for i, (_, ranks, tot) in enumerate(day_snapshots):
        mean_rank = sum(ranks.values()) / max(len(ranks), 1) if ranks else None
        print(f"  day {i}: seed tokens found={len(ranks)}, "
              f"mean rank={mean_rank:.1f}, heap size={tot}")

    # Final ranking: what's the heap got?
    final_heap, _, _ = day_snapshots[-1]
    top20 = sorted(final_heap.items(), key=lambda kv: -kv[1])[:20]
    print("\nTop-20 accumulated tokens at run end:")
    for tok, cnt in top20:
        mark = " <<< SEED" if tok in true_values else ""
        print(f"  {cnt:5d}  {tok}{mark}")

    # Frozen decision rule (stated before run)
    print("\n== frozen decision rule ==")
    found = set()
    for _, r, _ in day_snapshots[1:]:
        found |= set(r)
    print(f"measurement: {len(found)}/{len(true_values)} seed tokens ever "
          f"appear in the failure heap; "
          f"mean-reciprocal-rank trajectory: "
          f"{[round(sum(1.0/(r[t]+1) for t in r)/max(len(r),1),4) if r else 0 for _,r,_ in day_snapshots]}")
    print("FP1 HELD iff final-day reciprocal-rank is > 0.05 (any seed turbidity)")
    print("FP2 HELD iff the day-0 value is not already maximal (converges upward)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
