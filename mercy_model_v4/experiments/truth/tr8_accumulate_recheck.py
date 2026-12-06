"""TR8 - re-check of `experiments/residue_bank/accumulate_probe.py`.

That probe scored FP1/FP2 BROKEN and its verification receipt
(`residue_bank/out/fp-verify-20260917.json`) banked the result with
`"verified": true`. The numbers reproduce. **The verdict does not survive two
defects in the instrument**, one of which its own disclosure names and one of
which nobody caught:

1. DISCLOSED: the docstring says "content words only" and the filter is
   `len>=3 and isalpha()` with no stopword list -- `the`, `you`, `just`, `what`,
   `and` sit in the top-8 of the heap the verdict was computed over.
2. NOT DISCLOSED, and the larger of the two: `known` is built as the union of
   every previous day's heap KEYS, then `candidate_keys_and_values` does
   `if t in known: continue`. **After day 0 any token already seen is never
   counted again.** `leeds` occurs 131 times in the corpus and increments once.
   The probe measures FIRST-OCCURRENCE ORDER, not accumulation -- so "true
   values sink in rank" is arithmetic: their counts freeze while the heap keeps
   growing. The variable was evidently meant to hold belief KEYS (the comment
   says "no known keys"); it holds every token ever seen.

This file changes NOTHING ELSE: same run, same hand-authored VALUE_WORDS, same
day-boundary snapshots, same MRR formula, so every number is comparable to
theirs. Their file is not edited.

  A  as-built      B  +cumulative      C  +content filter      D  both
"""

import json, sys
from collections import defaultdict
from pathlib import Path
REPO = Path(".").resolve()
sys.path.insert(0, str(REPO / "experiments" / "asking_live"))
from al0_population import FUNCTION_WORDS

RUN = REPO / "runs" / "mirror-20260913T042916Z"
SEED = json.loads((REPO / "experiments/mirror/seed_pack.json").read_text(encoding="utf-8"))
VALUE_WORDS = {"leeds","london","teal","juniper","cat","coffee","researcher",
               "engineer","gardening","windowsill","quiet","music","late","memory","gpu"}
true_values = {v for v in VALUE_WORDS
               if any(v in e.lower() for sec in SEED.values() if isinstance(sec, list)
                      for e in sec if isinstance(e, str))}

def toks(text):
    return [t.strip(".,!?;:'\"") for t in text.lower().split() if t.strip(".,!?;:'\"")]

def run(cumulative, filt):
    heap = defaultdict(int); snaps = []
    for day_f in sorted(RUN.rglob("day_*.jsonl")):
        turns = []
        for line in day_f.read_text(encoding="utf-8").splitlines():
            try: r = json.loads(line)
            except json.JSONDecodeError: continue
            if r.get("them") and r.get("act") == "abstain": turns.append(r["them"])
        seen = set(heap.keys())
        for t in turns:
            for tok in toks(t):
                if len(tok) < 3 or not tok.isalpha(): continue
                if filt and tok in FUNCTION_WORDS: continue
                if not cumulative and tok in seen: continue
                heap[tok] += 1
        top = sorted(heap.items(), key=lambda kv: -kv[1])
        ranks = {}
        for i,(tok,_c) in enumerate(top):
            if tok in true_values and tok not in ranks: ranks[tok] = i
        snaps.append((dict(heap), ranks, len(top)))
    return snaps

print("true values tracked: %d  %s" % (len(true_values), sorted(true_values)))
print()
print("%-26s %9s %9s %9s %9s %8s" % ("variant","rank d0","rank d17","rank d35","MRR end","heap"))
res = {}
for name, cum, flt in (("A as-built",False,False), ("B +cumulative",True,False),
                       ("C +filter",False,True), ("D both",True,True)):
    s = run(cum, flt); res[name] = s
    def mr(i):
        r = s[i][1]; return sum(r.values())/len(r) if r else float("nan")
    def mrr(i):
        r = s[i][1]; return sum(1.0/(v+1) for v in r.values())/max(len(r),1) if r else 0.0
    print("%-26s %9.1f %9.1f %9.1f %9.4f %8d"
          % (name, mr(0), mr(len(s)//2), mr(-1), mrr(-1), s[-1][2]))
print()
print("Top-12 at run end, variant D (cumulative + content filter):")
for tok,c in sorted(res["D both"][-1][0].items(), key=lambda kv:-kv[1])[:12]:
    print("  %5d  %-14s%s" % (c, tok, "  <<< SEED" if tok in true_values else ""))
print()
print("Top-8 at run end, variant A (as built) -- what the BROKEN verdict ranked on:")
for tok,c in sorted(res["A as-built"][-1][0].items(), key=lambda kv:-kv[1])[:8]:
    print("  %5d  %-14s%s" % (c, tok, "  <<< SEED" if tok in true_values else ""))
