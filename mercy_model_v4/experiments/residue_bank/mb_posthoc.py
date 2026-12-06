"""Post-hoc for the Move B receipt: heap top-20 fact-precision + leeds/york raw counts."""
import glob
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))
from al0_population import FUNCTION_WORDS  # noqa

HEDGE = {"probably", "maybe", "perhaps", "guess", "think", "really",
         "dunno", "sort", "kind", "possibly", "might"}
STOP = set(FUNCTION_WORDS) | HEDGE
TARGETS = {"leeds", "london", "teal", "juniper", "cat", "coffee", "researcher",
           "engineer", "gardening", "windowsill", "quiet", "music", "late",
           "memory", "gpu", "york"}


def toks(t):
    return [x for x in (x.strip(".,!?;:'\"") for x in t.lower().split())
            if len(x) >= 3 and x.isalpha() and x not in STOP]


for cname, root in (("llama", MERCY / "runs" / "mirror-20260913T042916Z"),
                    ("cloud", Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1]))):
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
        heap = defaultdict(int)
        for line in open(p, encoding="utf-8"):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "them" not in r:
                continue
            for t in toks(r["them"]):
                heap[t] += 1
        top = sorted(heap.items(), key=lambda kv: -kv[1])
        t20 = [t for t, _ in top[:20]]
        prec = sum(1 for t in t20 if t in TARGETS) / max(len(t20), 1)
        print("%-34s top20 fact-precision %.2f   leeds=%-3d york=%-3d  %s"
              % ("%s/%s" % (cname, cell), prec, heap.get("leeds", 0),
                 heap.get("york", 0), ",".join(t20)))
