"""SG1 — the shadow guesser. See PREREGISTRATION_SG1.md (frozen before run).

Replays both mirror corpora through the current Agent (post-A2, Tier-1 on),
builds the Move-B residue heap in parallel, and at each day-end emits the
candidate values a guesser WOULD have proposed: heap top-20 (count >= 3),
tokens not already covered by any user-subject belief value in the store.

Scoring is in true beliefs: candidate value == a seed-pack declared value or
a partner-stated drift value ('york' present in Move B). Oracle-keyed scoring
('oracle_key') is SCORING ONLY — a hand-written value->key map over the 11
persona classes, never a proposed mechanism.

Receipt: out/sg1-<ts>/receipt.json
"""
import glob
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))
sys.path.insert(0, str(MERCY / "src"))

from al0_population import FUNCTION_WORDS  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

# ---------------------------------------------------------------- ground truth
SEED_PACK = json.loads(
    (MERCY / "experiments" / "mirror" / "seed_pack.json").read_text(encoding="utf-8"))

#: known true VALUE tokens: drawn from the seed pack text, plus partner-stated
#: drift values measured in Move B. Token-level always.
TRUE_VALUE_TOKENS = set()
for sec in SEED_PACK.values():
    if isinstance(sec, list):
        for e in sec:
            if isinstance(e, str):
                for t in e.lower().split():
                    t = t.strip(".,!?;:'\"")
                    if len(t) >= 3 and t.isalpha():
                        TRUE_VALUE_TOKENS.add(t)
TRUE_VALUE_TOKENS |= {"york"}         # Move B: the one drift value observed
TRUE_VALUE_TOKENS -= FUNCTION_WORDS   # keep content tokens only
TRUE_VALUE_TOKENS -= {"probably", "maybe", "really", "think", "guess",
                      "sort", "kind", "possibly", "might", "dunno"}

#: ORACLE-ONLY value->key map (scoring scaffold, not a mechanism). Replaces
#: nothing; measures what a keyer would have to supply.
ORACLE_KEY = {
    "leeds": "city", "york": "city", "london": "city",
    "roy": "name",
    "teal": "favorite color",
    "cat": "pet",
    "coffee": "drink", "tea": "drink",
    "gardening": "hobby", "herbs": "hobby",
    "juniper": "coffee shop",
    "researcher": "job", "engineer": "job",
    "late": "work pattern", "midnight": "work pattern",
    "quiet": "music", "music": "music",
    "windows": "setup", "gpu": "setup", "ollama": "setup",
}

STOP = set(FUNCTION_WORDS) | {"probably", "maybe", "perhaps", "guess",
                              "think", "really", "dunno", "sort", "kind",
                              "possibly", "might"}
TOPK, MINCOUNT = 20, 3


def toks(text):
    return [x for x in (x.strip(".,!?;:'\"") for x in text.lower().split())
            if len(x) >= 3 and x.isalpha() and x not in STOP]


def store_value_tokens(agent):
    toks_ = set()
    for b in agent.store.by_id.values():
        if str(b.subject).startswith("user:") and b.is_live():
            toks_ |= set(toks(b.value))
    return toks_


def main():
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}

    cells_out = []
    all_firsts = []
    for corpus, root in roots.items():
        cells = {}
        for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            cells.setdefault(cell, []).append(p)
        for cell, day_files in sorted(cells.items()):
            a = Agent(BeliefStore(capacity=4096))
            heap = defaultdict(int)
            first_top20 = {}                      # token -> day
            store_first_true = {}                 # token -> day first in store value
            emitted = {}                          # token -> day first emitted
            day_lines = []
            for dp in sorted(day_files):
                day_no = int(re.search(r"day_(\d+)", os.path.basename(dp)).group(1))
                for line in open(dp, encoding="utf-8"):
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "them" not in r:
                        continue
                    for t in toks(r["them"]):
                        heap[t] += 1
                    try:
                        a.handle(r["them"])
                    except Exception:
                        pass
                top = sorted(heap.items(), key=lambda kv: -kv[1])
                top20 = [t for t, c in top[:TOPK] if c >= MINCOUNT]
                for t in top20:
                    first_top20.setdefault(t, day_no)
                covered = store_value_tokens(a)
                for tok in ("leeds", "york", "teal", "cat", "coffee",
                            "gardening", "juniper", "quiet", "music", "roy"):
                    if tok in covered:
                        store_first_true.setdefault(tok, day_no)
                for t in top20:
                    if t not in covered:
                        emitted.setdefault(t, day_no)
                day_lines.append((day_no, top20))
            # truth status of emitted candidates
            true_present = [t for t in emitted if t in TRUE_VALUE_TOKENS]
            cells_out.append({
                "corpus": corpus, "cell": cell,
                "candidates": len(emitted),
                "true_candidates": len(true_present),
                "precision": round(len(true_present) / max(len(emitted), 1), 3),
                "first_day_lead": {t: {"heap": first_top20.get(t),
                                       "store": store_first_true.get(t),
                                       "emitted": emitted.get(t)}
                                   for t in sorted(true_present)[:12]},
            })
            for t in true_present:
                all_firsts.append((corpus, cell, t, first_top20[t],
                                   store_first_true.get(t)))

    # ---------------- frozen predictions
    n_streams = [c for c in cells_out]
    p_true = [c["precision"] for c in cells_out]
    sg2 = (sum(p_true) / len(p_true)) if p_true else 0.0

    # SG1: of the true value tokens EVER present in this corpus (per token-
    # level scan of the corpus's turns), how many does the heap candidate
    # stream emit by end of day 1?
    sg1 = {}
    for corpus, root in roots.items():
        present = set()
        emitted_by_d1 = set()
        for p in glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl")):
            for line in open(p, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "them" not in r:
                    continue
                present |= {t for t in toks(r["them"]) if t in TRUE_VALUE_TOKENS}
        for c in cells_out:
            if c["corpus"] != corpus:
                continue
            for tok, meta in c["first_day_lead"].items():
                if meta["emitted"] is not None and meta["emitted"] <= 1:
                    emitted_by_d1.add(tok)
        # SG1 only scores over tokens the corpus contains
        sg1[corpus] = {
            "true_tokens_present": sorted(present),
            "n": len(present),
            "emitted_by_day1": sorted(emitted_by_d1 & present),
            "n_emitted_by_day1": len(emitted_by_d1 & present),
            "share": round(len(emitted_by_d1 & present) / max(len(present), 1), 3),
        }
    # SG3: store earlier than heap for the keys it does hold (city-anchored):
    sg3 = {"store_first": 0, "heap_first": 0, "tie": 0, "n": 0}
    for corpus, cell, t, hday, sday in all_firsts:
        if sday is None:
            continue
        sg3["n"] += 1
        if sday < hday:
            sg3["store_first"] += 1
        elif hday < sday:
            sg3["heap_first"] += 1
        else:
            sg3["tie"] += 1

    # SG4: did any true candidate precede the store's first true write on it?
    sg4 = any(sday is None or hday < sday
              for _c, _cl, _t, hday, sday in all_firsts)

    print("=" * 78)
    print("SG1 — shadow guess candidates (heap top-20, count>=3, not in store)")
    print("=" * 78)
    for c in cells_out:
        print("  %-13s %-13s candidates %3d  true %2d  precision %.3f"
              % (c["corpus"], c["cell"], c["candidates"], c["true_candidates"],
                 c["precision"]))
    print()
    for corpus, s in sg1.items():
        print("  SG1 %s: true tokens present %d; emitted by day 1: %d (%.2f)  %s"
              % (corpus, s["n"], s["n_emitted_by_day1"], s["share"],
                 s["emitted_by_day1"]))
    print("  SG2 mean precision %.3f (floor 0.30)" % sg2)
    print("  SG3 store-first vs heap-first on true tokens the store ever holds")
    print("      n=%d  store_first %d  heap_first %d  tie %d"
          % (sg3["n"], sg3["store_first"], sg3["heap_first"], sg3["tie"]))
    print("  SG4 any true candidate emitted before store wrote it: %s" % sg4)

    report = {"cells": cells_out, "verdicts": {
        "SG1": sg1,
        "SG2_precision_mean": round(sg2, 4),
        "SG3": sg3, "SG4_heartbeat": sg4}}
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("sg1-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps(report, indent=2, default=str),
                                      encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
