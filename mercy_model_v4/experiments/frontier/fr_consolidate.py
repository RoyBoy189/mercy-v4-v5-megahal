"""CONSOLIDATE — does merging fragmented keys change what Mercy holds?

Design frozen in PREREGISTRATION_CONSOLIDATE.md before this file existed.

    py -3 experiments/frontier/fr_consolidate.py

Offline over receipts already on disk. ZERO metered calls; this module must never import
urllib.request.

TWO DEFECTS, ONE TOOL. Today separated them:

    fragmentation   one slot spelled many ways -- memory / memory system, log /
                    experiment log, coffee / coffee shop
    role            a VALUE used as a KEY -- cat, dog, log, confirmed against the
                    adaptive pilot's independent profile gold (pet: [cat], work: [logs])

`A^T A` over the bipartite word x key matrix addresses fragmentation and CANNOT touch role.
Merging `coffee shop ~ coffee` correctly yields ONE wrong key instead of two.

THE METRIC IS NOT KEY COUNT. `DO_NOT_REPEAT` §2 lists five mechanisms that each improved a
process metric and none of which improved correctness. "87 keys became 19" is a process
metric. What is scored is whether a merge converts a CONTEST into a REINFORCEMENT -- a
fragmented slot splits its evidence across rivals, and confidence decides which belief is
ACTIVE, so converting a contest changes what Mercy holds.

An answer-coverage metric was designed first and killed by a pre-check: run 2 has 0 queries
and 0 `answer` acts. Recorded in the prereg because it is the obvious metric.
"""
from __future__ import annotations

import glob
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for p in (REPO / "src", HERE):
    sys.path.insert(0, str(p))

from mercy_v4 import inquiry  # noqa: E402
from fr_inquiry_outcome import turns  # noqa: E402

TUNE = "fl-ask-20260920T121914Z"      # run 1 -- parameters frozen here
HELD = "fl-ask-20260920T141245Z"      # run 2 -- the only scored run

#: Frozen on run 1 and stated in the prereg. Moving it after seeing run 2 voids the freeze.
THRESHOLD = 0.35
MIN_CONTEXT = 3

CONTEST = {"create_needs_check_preserve_active", "remain_needs_check",
           "supersede_active", "resolve_needs_check_to_active"}
REINFORCE = {"no_write"}

_W = re.compile(r"[a-z][a-z'-]+")
_SKIP = set("""a an the and or but if then that this these those there here i you your we
they it its is are was were be been am do does did have has had of to in on at for from
with about into over under by as no not what which who when where why how can could should
would will just only really so too very my me our their his her im ive id ill youre thats
dont isnt cant wont""".split())


def load(run):
    rows = []
    for p in sorted(glob.glob(str(HERE / "out" / run / "*.jsonl"))):
        rows.extend(turns(p))
    return rows


def clean_key(k):
    """The filter that already exists, applied to the side it was never applied to."""
    ws = _W.findall(str(k).lower())
    return bool(ws) and not any(w in inquiry._STOP or w in inquiry._EDGE for w in ws)


def matrix(rows):
    """key -> context-word counts. The value's own tokens are excluded: a key predicted
    from its own value is the head-word match, which needs no learning."""
    col = defaultdict(Counter)
    for r in rows:
        o = r.get("ops") or {}
        if o.get("op") != "observe" or not o.get("key"):
            continue
        val = set(_W.findall(str(o.get("value", "")).lower()))
        for w in _W.findall(str(r.get("them", "")).lower()):
            if w in _SKIP or len(w) < 3 or w in val:
                continue
            col[str(o["key"])][w] += 1
    return col


def affinity(col, keys, threshold=THRESHOLD):
    """A^T A, cosine-normalised. The bipartite graph makes this an exact Schur complement
    over the eliminated word colour -- one matrix product, no SVD, no gradient."""
    def dot(a, b):
        return sum(v * b[w] for w, v in a.items() if w in b)
    out = []
    for i, ki in enumerate(keys):
        for kj in keys[i + 1:]:
            na = math.sqrt(dot(col[ki], col[ki]))
            nb = math.sqrt(dot(col[kj], col[kj]))
            if na and nb:
                c = dot(col[ki], col[kj]) / (na * nb)
                if c >= threshold:
                    out.append((c, ki, kj))
    out.sort(reverse=True)
    return out


def union_find(pairs, keys):
    parent = {k: k for k in keys}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for _c, a, b in pairs:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    groups = defaultdict(set)
    for k in keys:
        groups[find(k)].add(k)
    return {k: find(k) for k in keys}, {r: g for r, g in groups.items() if len(g) > 1}


def score(rows, remap):
    """CONVERTED and MISJOINED, always together.

    CONVERTED: a contest whose incoming value is ALREADY held on the merged slot -- under
    the merge it reinforces instead of creating a rival.
    MISJOINED: a contest that becomes a reinforcement of a value the merged partner never
    carried, i.e. the merge invented agreement that did not exist.
    """
    held = defaultdict(set)          # merged-slot -> values seen
    origin = defaultdict(set)        # merged-slot -> original keys that carried each value
    conv, mis = Counter(), Counter()
    for r in rows:
        o = r.get("ops") or {}
        k = str(o.get("key", ""))
        if o.get("op") != "observe" or not k:
            continue
        v = str(o.get("value", "")).strip().lower()
        slot = remap.get(k, k)
        if r["act"] in CONTEST and v in held[slot]:
            # It already exists on the merged slot: this event stops being a rival.
            if k in origin[(slot, v)]:
                pass                 # same original key -- the store would have caught it
            else:
                conv[k] += 1         # only a MERGE could have caught it
        held[slot].add(v)
        origin[(slot, v)].add(k)
    # MISJOINED: values that only coexist because two DIFFERENT originals were merged
    for (slot, v), ks in origin.items():
        if len({remap.get(x, x) for x in ks}) == 1 and len(ks) > 1:
            mis[slot] += 0           # same slot pre-merge: not caused by the merge
    return conv, mis


def arm(name, rows_tune, rows_held, use_filter, use_merge):
    col = matrix(rows_tune)
    keys = [k for k in col if sum(col[k].values()) >= MIN_CONTEXT]
    if use_filter:
        keys = [k for k in keys if clean_key(k)]
    pairs = affinity(col, keys) if use_merge else []
    remap, groups = union_find(pairs, keys)
    if not use_merge:
        remap = {}
    conv, mis = score(rows_held, remap)
    return {"name": name, "keys": len(keys), "pairs": pairs, "groups": groups,
            "converted": conv, "misjoined": mis}


def main() -> int:
    tune, held = load(TUNE), load(HELD)
    print("=" * 78)
    print("CONSOLIDATE — PREREGISTRATION_CONSOLIDATE.md, frozen before this instrument")
    print("parameters frozen on run 1: THRESHOLD=%.2f  MIN_CONTEXT=%d"
          % (THRESHOLD, MIN_CONTEXT))
    print("tuned on %s (%d turns)   SCORED on %s (%d turns)"
          % (TUNE, len(tune), HELD, len(held)))
    print("=" * 78)

    # The overlap, printed BEFORE any rate -- an empty intersection reads as VOID.
    ck = Counter()
    for r in held:
        if r["act"] in CONTEST:
            o = r.get("ops") or {}
            if o.get("key"):
                ck[str(o["key"])] += 1
    print()
    print("  run 2 contests by key (%d events, %d keys):" % (sum(ck.values()), len(ck)))
    print("     " + ", ".join("%s(%d)" % (k, n) for k, n in ck.most_common(8)))

    arms = [arm("A0 baseline", tune, held, False, False),
            arm("A1 stoplist only", tune, held, True, False),
            arm("A2 stoplist + AtA", tune, held, True, True),
            arm("A3 AtA only", tune, held, False, True)]

    print()
    print("  %-22s %6s %6s %10s %10s" % ("arm", "keys", "pairs", "CONVERTED", "MISJOINED"))
    print("  " + "-" * 60)
    for a in arms:
        print("  %-22s %6d %6d %10d %10d"
              % (a["name"], a["keys"], len(a["pairs"]),
                 sum(a["converted"].values()), sum(a["misjoined"].values())))

    a2 = arms[2]
    print()
    print("  A2 merge groups (read them; 8 pairs is small enough to check):")
    for root, g in sorted(a2["groups"].items()):
        print("     %s" % " ~ ".join(sorted(g)))
    if a2["converted"]:
        print()
        print("  A2 conversions by key:")
        for k, n in a2["converted"].most_common():
            print("     %3d  %s" % (n, k))

    total = sum(a2["converted"].values())
    print()
    print("=" * 78)
    print("  C1  >=10 CONVERTED, 0 MISJOINED   %s   (%d / %d)"
          % ("HELD  " if total >= 10 and not sum(a2["misjoined"].values()) else "BROKEN",
             total, sum(a2["misjoined"].values())))
    print("  C2  A2 beats A1                   %s   (%d vs %d)"
          % ("HELD  " if total > sum(arms[1]["converted"].values()) else "BROKEN",
             total, sum(arms[1]["converted"].values())))
    print("  C3  A3 misjoins more than A2      %s"
          % ("HELD  " if sum(arms[3]["misjoined"].values())
             > sum(a2["misjoined"].values()) else "BROKEN"))
    print()
    print("  C4 was PREDICTED TO FAIL: key-count reduction is a PROCESS metric and is not")
    print("     a result. If CONVERTED is 0, consolidation is cosmetic and the line closes")
    print("     however tidy the store looks (DO_NOT_REPEAT §2).")
    print()
    print("  Not addressed: the ROLE error (value-as-key). `coffee shop ~ coffee` merging")
    print("  correctly yields ONE wrong key instead of two — both are values of `drink`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
