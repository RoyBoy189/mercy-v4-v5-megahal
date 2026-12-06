"""Dreams as digestion: typed-consolidation vs the naive residue heap.

The accumulate_probe measured the negative: raw accumulation of everything
unparsed puts truth tokens mid-pack and their rank DECAYS with time. This
probe asks the question the residue line couldn't — what does a digestive
pass do? — with a fixed filter:

- Each failed turn is consumed into typed residue: (key_anchor, value_token)
  whenever a known KEY has been mentioned in the conversation window, and the
  token is neither a stop word nor a number.
- If no key is in scope, the turn either anchors to the last-known focus key
  (within decay) or is dropped entirely. (Naive bank keeps everything.)

Frozen comparison statement (before any run):
  "Typed/anchored residue ranks truth-tokens strictly better than
   naive accumulation on identical material, and keeps its rank."

  py -3 experiments/dream/digest_probe.py
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

MIRROR = REPO / "runs" / "mirror-20260913T042916Z"

STOP = set("""the a an and or but if then that this these those there here
i you he she it we they me him her us them
is are was were be been am do does did done have has had having
of to in on at for from with without about into over under by as
so no not nor never yet too very more most less least much many few
what which who whom whose when where why how
can could should would will shall may might must
like really just only even also still almost quite much many some
""".split())

FOCUS_DECAY = 5   # a focus key stays in scope this many turns


def tokens(t):
    return [w for w in re.findall(r"[a-z][a-z'-]+", t.lower()) if len(w) >= 3]


def main():
    day_files = sorted(MIRROR.rglob("day_*.jsonl"))
    pairs = defaultdict(int)     # (key, value) -> evidence
    naive = defaultdict(int)
    focus = None
    focus_age = 0
    day_snapshots = []

    for df in day_files:
        lines = [json.loads(l) for l in df.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = [l for l in lines if "them" in l]
        for r in rows:
            text = r["them"]
            toks = tokens(text)
            acts = r.get("act")

            # A successful turn names its key directly; the store updates, and
            # focus prunes.
            for w in toks:
                if acts == "abstain" and w not in STOP:
                    naive[w] += 1                 # naive accumulation: no typing

            # The fork: typed residue accumulation only for FAILED turns.
            if acts == "abstain":
                anchor = None
                # key named literally in the turn — longer forms first so
                # "favorite color" wins over "color"
                KNOWN_KEYS = ("favorite color", "favorite coffee", "color",
                              "city", "name", "hobby", "coffee", "job",
                              "work", "pet", "memory", "music", "cat",
                              "flat", "project")
                low = text.lower()
                for k in KNOWN_KEYS:
                    if k in low:
                        anchor = k
                        break
                if anchor is None and focus and focus_age <= FOCUS_DECAY:
                    anchor = focus                # "still working late" etc.
                for w in toks:
                    if w in STOP or w == anchor:
                        continue
                    if anchor and any(w in anchor.split()
                                       for w in [w]):
                        continue
                    if anchor:
                        pairs[(anchor, w)] += 1
                focus, focus_age = (anchor, 0) if anchor else (focus,
                                                               focus_age + 1)

            # successful turns re-anchor the focus to what was written
            else:
                ops = r.get("ops") or {}
                if ops.get("key"):
                    focus, focus_age = ops["key"], 0

        day_snapshots.append((dict(pairs), dict(naive)))

    # comparison: where do the seed values land in each heap?
    seed_vals = {"leeds", "teal", "juniper", "cat", "coffee", "quiet",
                 "music", "engineer", "researcher", "gardening"}
    def ranks(heap):
        return {tok: i for i, (tok, _) in
                enumerate(sorted(heap.items(), key=lambda kv: -kv[1]))}
    p_r, n_r = ranks(pairs), ranks(naive)
    print("rank of each seed value under each heap (day-N snapshot ties print as None):")
    print(f"{'value':12} {'typed':>8} {'naive':>8}")
    for v in sorted(seed_vals):
        p = p_r.get(v, "absent")
        n = n_r.get(v, "absent")
        print(f"  {v:10} {str(p):>8} {str(n):>8}")

    typed_mean = [p_r[v] for v in seed_vals if v in p_r]
    naive_mean = [n_r[v] for v in seed_vals if v in n_r]
    print(f"\ntyped mean rank:   {sum(typed_mean)/len(typed_mean):.1f}"
          f"  (n={len(typed_mean)})")
    print(f"naive mean rank:  {sum(naive_mean)/len(naive_mean):.1f}"
          f"  (n={len(naive_mean)})")
    diff = [n_r[v] - p_r[v] for v in seed_vals if v in p_r and v in n_r]
    print(f"improvement over naive: mean rank shift {sum(diff)/len(diff):+.1f}")

    # the typed heap's surface, for reading
    print("\ntop 15 typed residues:")
    for (k, v), n in sorted(pairs.items(), key=lambda kv: -kv[1])[:15]:
        print(f"  {n:4d}  {v}  (about: {k})")


if __name__ == "__main__":
    main()
