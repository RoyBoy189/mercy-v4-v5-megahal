"""SG1b post-hoc — SG1 with a fact-value denominator, not a free-text one.

SG1 as frozen measured coverage against EVERY content token that appears in
the seed-pack text — nouns, verbs, adjectives alike ('get', 'keep', 'reading').
That set is much larger than "declared facts", so 27%/20% understates what the
prediction meant. This file recomputes SG1 against the DECLARED persona fact
values only (seed facts + adjudicated drift):

    leeds, teal, cat, coffee, gardening, herbs, juniper, researcher,
    late, quiet, music, roy, york (the measured drift value)

Everything else identical to sg1_shadow_guesser.py. Post-hoc and labelled so.
"""
import glob
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))
from al0_population import FUNCTION_WORDS  # noqa

from sg1_shadow_guesser import toks  # noqa

FACT_VALUES = {"leeds", "teal", "cat", "coffee", "gardening", "herbs",
               "juniper", "researcher", "late", "quiet", "music", "roy",
               "york"}
TOPK, MINCOUNT = 20, 3


def main():
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}
    for corpus, root in roots.items():
        cells = {}
        for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            cells.setdefault(cell, []).append(p)
        hit_d1_total = set()
        per_cell = []
        for cell, day_files in sorted(cells.items()):
            heap = defaultdict(int)
            first_top20 = {}
            for dp in sorted(day_files):
                day = int(os.path.basename(dp)[4:6])
                for line in open(dp, encoding="utf-8"):
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "them" not in r:
                        continue
                    for t in toks(r["them"]):
                        heap[t] += 1
                top = sorted(heap.items(), key=lambda kv: -kv[1])
                for t, c in top[:TOPK]:
                    if c >= MINCOUNT:
                        first_top20.setdefault(t, day)
            d1 = {t: d for t, d in first_top20.items() if d <= 1}
            share = {t: d for t, d in first_top20.items() if t in FACT_VALUES}
            hit_d1_total |= set(t for t in d1 if t in FACT_VALUES)
            per_cell.append((cell, {t: d for t, d in sorted(share.items())}))
        print(corpus)
        for cell, s in per_cell:
            print("  %-13s fact values in heap top20: %s" % (cell, s))
        print("  corpus union by day<=1: %s (n=%d of %d)"
              % (sorted(hit_d1_total), len(hit_d1_total), len(FACT_VALUES)))


if __name__ == "__main__":
    main()
