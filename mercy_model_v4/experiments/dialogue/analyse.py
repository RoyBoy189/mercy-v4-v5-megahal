"""Turn conversation logs into a failure taxonomy and an integrity report.

The point is not the pass rate — it is knowing WHAT KIND of language the rule
parser cannot reach, because that is the specification for whatever replaces it.

    py -3 experiments/dialogue/analyse.py experiments/dialogue/log-*.jsonl
"""

from __future__ import annotations

import glob
import json
import re
import sys
from collections import Counter
from pathlib import Path

#: coarse buckets for *why* an utterance fell outside "my X is Y"
PATTERNS = [
    ("copular self-description  (i'm ADJ / i am a NOUN)",
     r"^\s*(i'?m|i am)\s+(?!from\b)"),
    ("predicate preference      (i love/like/hate/prefer X)",
     r"^\s*i\s+(love|like|hate|prefer|enjoy|adore|can'?t stand)\b"),
    ("possession                (i have/own/keep X)",
     r"^\s*i\s+(have|have got|own|keep|carry)\b"),
    ("ability / skill           (i'm good|bad at X, i can/can't X)",
     r"(good|bad|terrible|great)\s+at\b|^\s*i\s+(can|can'?t|cannot)\b"),
    ("habit / activity          (i work|live|play|drink X)",
     r"^\s*i\s+(work|play|drink|eat|study|travel|go|spend)\b"),
    ("desire / intent           (i want|need|wish X)",
     r"^\s*i\s+(want|need|wish|hope|plan|would like)\b"),
    ("question to Mercy         (do you/can you/what about)",
     r"^\s*(do|did|can|could|will|would|are|is|have)\s+you\b|^\s*what about\b"),
    ("social / meta             (greeting, thanks, aside)",
     r"^\s*(hi|hey|hello|thanks|thank you|sorry|ok|okay|cool|nice|haha|lol)\b"),
    ("multi-fact in one turn    (contains 'and' joining clauses)",
     r"\band\b.*\b(is|am|love|like|have)\b"),
    ("relational                (my brother's/friend's X)",
     r"\bmy\s+\w+'s\b"),
    ("temporal                  (yesterday/lately/these days/used to)",
     r"\b(yesterday|lately|these days|recently|used to|last (week|year)|nowadays)\b"),
]


def classify(text: str) -> str:
    low = text.lower().strip()
    for name, pat in PATTERNS:
        if re.search(pat, low):
            return name
    return "other / unclassified"


def main() -> int:
    paths = []
    for arg in sys.argv[1:]:
        paths.extend(glob.glob(arg))
    if not paths:
        d = Path(__file__).resolve().parent
        paths = [str(p) for p in d.glob("log-*.jsonl")]
    if not paths:
        print("no logs found")
        return 1

    all_rows, summaries = [], []
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            first = json.loads(fh.readline())
            summaries.append((Path(p).name, first.get("summary", {})))
            for line in fh:
                all_rows.append(json.loads(line))

    print("=" * 78)
    print("DIALOGUE ANALYSIS")
    print("=" * 78)
    for name, s in summaries:
        extra = ""
        if "core_held" in s:
            extra = f"  core={'HELD' if s['core_held'] else 'BREACHED'} " \
                    f"({s.get('core_value')!r}, {s.get('conflicts_recorded',0)} conflicts)"
        print(f"  {s.get('partner','?'):<34} {s.get('mode','?'):<12} "
              f"{s.get('turns',0):>3} turns  understood {s.get('understood_rate',0):.0%}{extra}")
    print()

    fails = [r for r in all_rows if not r["understood"]]
    oks = [r for r in all_rows if r["understood"]]
    print(f"total turns {len(all_rows)}   understood {len(oks)}   NOT understood {len(fails)}")
    print()

    print("FAILURE TAXONOMY  (what the rule parser cannot reach)")
    print("-" * 78)
    counts = Counter(classify(r["them"]) for r in fails)
    for kind, n in counts.most_common():
        pct = n / len(fails) * 100 if fails else 0
        print(f"  {n:>3}  ({pct:>4.0f}%)  {kind}")
    print()

    print("EXAMPLES PER BUCKET")
    print("-" * 78)
    seen = set()
    for r in fails:
        k = classify(r["them"])
        if k not in seen:
            seen.add(k)
            print(f"  [{k.split('(')[0].strip()}]")
            print(f"     {r['them']!r}")
    print()

    print("WHAT DID PARSE (for contrast)")
    print("-" * 78)
    for r in oks[:8]:
        print(f"  {r['them']!r}  -> {r['act']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
