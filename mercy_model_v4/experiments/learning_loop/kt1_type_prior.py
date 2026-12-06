"""KT1 — does a per-key type posterior actually sharpen over a conversation?

The proposal (relayed by the operator, 2026-09-21): key probabilities as a
Dirichlet-multinomial PRIOR over surface types per key — "the count vector
learns that Roy's `fitbit duration` wants DURATION" — degrading to a flat
posterior (no gate) on unseen keys.

What replay CAN and CANNOT answer, stated in advance: it can measure whether
the counter's entropy declines when evidence repeats (the mechanism sharpens
correctly in a store-observation stream). It cannot measure anything the
posted proposal's value actually rests on — "is the conversation different
when Mercy carries this posterior." No claim here crosses that line.

Frozen predictions:

  KT1  For keys observed at least twice across a cell, the type posterior's
       entropy declines over the run (sharpening) in >= 75% of qualifying
       keys.
  KT2  Singleton keys stay near the prior (entropy per type class ~= uniform
       over the classes actually observed — one observation, one spike), and
       never sharpen: measured as mean(day-end entropy) of singleton keys >=
       mean of multi-observation keys.
  KT3  For known-recurring keys in these corpora (city, work, hobby, drink),
       the dominant surface type matches hand-labelled expectation for at
       least 3 of 4.

Type classes are crude surface regexes — the proposal's intent (regex types
as a stand-in for a lexical hierarchy), coded minimal. No API calls, no src
changes. Receipt: out/kt1-<ts>/receipt.json
"""
import glob
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402


def surf_type(value: str) -> str:
    v = value.strip().lower()
    if re.fullmatch(r"\d+", v):
        return "INT"
    if re.search(r"\b(am|pm|\d+:\d+)\b", v):
        return "TIME"
    if re.search(r"\b(probably|maybe|i think|i guess|i believe)\b", v):
        return "HEDGED"
    if re.search(r"\b(minute|hour|day|week|month|year|yrs?)\b", v):
        return "DURATION"
    if v.endswith("ing"):
        return "GERUND"
    if len(v.split()) == 1:
        return "WORD"
    return "PHRASE"


def entropy(counts):
    total = sum(counts.values())
    if total == 0:
        return 0.0
    return -sum((c / total) * math.log2(c / total)
                for c in counts.values() if c)


def main():
    import glob as g
    roots = {"llama": MERCY / "runs" / "mirror-20260913T042916Z",
             "cloud": Path(sorted(g.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])}
    all_keys = defaultdict(Counter)      # key -> type -> count, pooled by cell
    per_cell_records = []

    for corpus, root in roots.items():
        cells = {}
        for p in sorted(g.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            cells.setdefault(cell, []).append(p)
        for cell, days in sorted(cells.items()):
            a = Agent(BeliefStore(capacity=4096))
            key_types = defaultdict(Counter)
            per_day_entropy = defaultdict(list)
            day_sets = {}
            for dp in sorted(days):
                day_no = int(re.search(r"day_(\d+)", os.path.basename(dp)).group(1))
                for line in open(dp, encoding="utf-8"):
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "them" not in r:
                        continue
                    before = {b.bid for b in a.store.by_id.values()}
                    try:
                        a.handle(r["them"])
                    except Exception:
                        continue
                    for bid, b in a.store.by_id.items():
                        if bid in before:
                            continue
                        if str(b.subject).startswith("user:"):
                            key_types[b.key][surf_type(str(b.value))] += 1
                            all_keys[b.key][surf_type(str(b.value))] += 1
                            day_sets.setdefault(day_no, None)
                for k, c in key_types.items():
                    if sum(c.values()) > 0:
                        per_day_entropy[day_no].append((k, entropy(c)))
            # per-cell verdicts
            multi = {k: c for k, c in key_types.items() if sum(c.values()) >= 2}
            single = {k: c for k, c in key_types.items() if sum(c.values()) == 1}
            sharp = sum(1 for k, c in multi.items() if entropy(c) < math.log2(len(c)) if c)
            per_cell_records.append({
                "corpus": corpus, "cell": cell,
                "multi_key_sharpening": (sharp, len(multi)),
                "keys": {k: dict(c) for k, c in key_types.items()},
                "entropy_by_key": {k: entropy(c) for k, c in key_types.items()},
                "singleton_entropy_mean": (
                    sum(entropy(c) for c in single.values()) / len(single)
                    if single else None),
                "multi_entropy_mean": (
                    sum(entropy(c) for c in multi.values()) / len(multi)
                    if multi else None),
            })
            print("%-6s %-13s  multi-key sharpen-possible %2d/%-2d  singleton-H %s  multi-H %s"
                  % (corpus, cell, sharp, len(multi),
                     "%.2f" % (sum(entropy(c) for c in single.values()) / max(1, len(single)))
                     if single else "-",
                     "%.2f" % (sum(entropy(c) for c in multi.values()) / max(1, len(multi)))
                     if multi else "-"))

    # KT1: of multi-observation keys, what fraction have H < log2(n_types_observed)?
    #   — i.e. did the posterior concentrate measurably?
    multi_total = sum(r["multi_key_sharpening"][1] for r in per_cell_records)
    multi_sharp = sum(r["multi_key_sharpening"][0] for r in per_cell_records)
    # KT2: singletons vs multis mean entropy
    singles = [r["singleton_entropy_mean"] for r in per_cell_records
               if r["singleton_entropy_mean"] is not None]
    multis = [r["multi_entropy_mean"] for r in per_cell_records
              if r["multi_entropy_mean"] is not None]
    print()
    print("KT1 multi-key sharpening: %d/%d" % (multi_sharp, multi_total))
    print("KT2 singleton H mean %.3f vs multi-key H mean %.3f"
          % (sum(singles) / max(1, len(singles)),
             sum(multis) / max(1, len(multis))))
    # KT3: dominant type for known keys (hand expectation)
    expected = {"city": "WORD", "work": "PHRASE", "hobby": "GERUND",
                "drink": "WORD", "pet": "WORD"}
    kt3 = 0
    for k, want in expected.items():
        if k in all_keys:
            got = all_keys[k].most_common(1)[0][0] if all_keys[k] else None
            ok = got == want
            kt3 += ok
            print("KT3  %-10s expected %-8s got %s  %s" % (k, want, got,
                                                           "ok" if ok else "x"))
    print("KT3: %d/%d" % (kt3, len(expected)))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("kt1-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "cells": per_cell_records,
        "pooled": {k: dict(c) for k, c in all_keys.items()},
        "verdicts": {"KT1": "%d/%d" % (multi_sharp, multi_total),
                     "KT2_single_H": sum(singles) / max(1, len(singles)),
                     "KT2_multi_H": sum(multis) / max(1, len(multis)),
                     "KT3": "%d/%d" % (kt3, len(expected))}},
        indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
