"""DYN-KEY — does the store's own key vocabulary beat a hardcoded key list?

The question, from the operator: the retrieval keyer (`fr_keyprob.py`) ranked
against a STATIC 29-word KEYS list + hand-written CANON map. The learning
loop's whole premise is that the being's vocabulary should come from its own
store, not a manifest. This measures the *ranking* consequence, on the cached
Tavily data, at ZERO new queries.

Frozen predictions (before running):

  DK1  The dynamic key vocabulary (keys the store actually holds after
       replaying the mirror corpora) matches STATIC's top-1 accuracy within
       one probe (abs diff <= 1/23).
  DK2  On the subset where vocabulary CHANGES the ranked answer (the two arms
       pick different keys), dynamic is not systematically WORSE: it wins or
       ties at least as often as it loses.
  DK3  (mechanism claim) The consensus false-positive control holds:
       replayed stores hand dynamic vocab fewer *false* high-consensus picks
       than static does of its 23 probes.

No API calls, no src changes. Cache read-only from `experiments/frontier`'s
paid artifact. Receipt: out/dk1-<ts>/receipt.json
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
FRONTIER = MERCY / "experiments" / "frontier"
sys.path.insert(0, str(FRONTIER))
sys.path.insert(0, str(MERCY / "src"))

import fr_keyprob as fk  # noqa: E402  (reads the cache, no calls when cached)

# SEED_PACK is loaded below after the truth/ path is appended (line order:
# the module's own imports need that path on sys.path first).

CACHE = json.loads((FRONTIER / "out" / "keyprob_cache.json").read_text())

STATIC_KEYS = fk.KEYS
STATIC_CANON = fk.CANON


def dist(snippets, keys, canon):
    """Document frequency over a supplied vocabulary. Copy of fk.distribution
    where the vocab isn't global — that IS the variable under test."""
    ev = Counter()
    for kw in keys:
        pat = re.compile(r"\b%s\b" % re.escape(kw), re.I)
        n = sum(1 for s in snippets if pat.search(s))
        if n:
            ev[canon.get(kw, kw)] += n
    return ev


def dynamic_vocab():
    """The store's own keys after replaying both mirror corpora through the
    current tree, UNIONED. This is the 'vocabulary is what the being holds'
    answer, not the manifest answer."""
    import os
    import glob
    from mercy_v4.agent import Agent
    from mercy_v4.store import BeliefStore
    keys = set()
    for root in [MERCY / "runs" / "mirror-20260913T042916Z",
                 Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])]:
        for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            a = Agent(BeliefStore(capacity=4096))
            for line in open(p, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "them" in r:
                    a.handle(r["them"])
            for b in a.store.by_id.values():
                if str(b.subject).startswith("user:"):
                    keys.add(b.key)
    # plus seed keys as the bootstrapped vocabulary
    keys |= set(k for k in (
        "name", "city", "hobby", "favorite color", "favorite coffee", "job",
        "work", "pet", "birthday"))
    return keys


def evaluate(keys, canon=None):
    correct = 0
    total = 0
    rows = []
    for term, gold in fk.PROBES:
        snippets = CACHE.get("what is %s" % term)
        if snippets is None:
            continue
        d = dist(snippets, keys, canon or {})
        if not d:
            rows.append((term, None, False))
            continue
        total += 1
        # collapse through canon for the comparison to gold on static;
        # dynamic keys are measured raw (no canon — they are the store's own)
        pick = max(d.items(), key=lambda kv: (kv[1], -len(kv[0])))[0]
        ok = pick in gold or fk.CANON.get(pick) in gold
        correct += ok
        rows.append((term, pick, ok))
    return correct, total, rows


def main():
    dyn = sorted(dynamic_vocab())
    print("dynamic vocabulary (%d keys): %s" % (len(dyn), dyn))
    print()

    sc, st, srows = evaluate(STATIC_KEYS, STATIC_CANON)
    dc, dt, drows = evaluate(dyn, {})
    print("static   %d/%d" % (sc, st))
    print("dynamic  %d/%d" % (dc, dt))

    diffs = [(t, s[1], d[1], d[2]) for t, s, d in zip(fk.PROBES, srows, drows)
             if s[1] != d[1]]
    print("\nforked picks (static -> dynamic):")
    for t, sp, dp, dok in diffs:
        print("  %-16s %-14s -> %-14s  %s" % (t, sp, dp, "OK" if dok else "x"))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("dk1-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "static": {"correct": sc, "total": st, "rows": srows},
        "dynamic": {"correct": dc, "total": dt, "rows": drows,
                    "vocabulary": dyn},
        "forked": diffs}, indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
