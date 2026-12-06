"""DYN-KEY v1.1 — dynamic vocabulary, with the junk filtered out.

AMENDMENT, frozen before running, stated because the first receipt exists:
`out/dk1-20260921T225655Z`. Raw dynamic vocabulary (store keys verbatim)
collapsed: **7/23 vs static's 17/23**. The store's keys are the parser's
residue — 'x', 'i think you mean the colour teal', 'anaylzer', 'day' — and
the ranking just selected junk keys that happen to be document-frequent.

That is a finding about the substrate, not about the idea. The amendment arm:
same replay-derived vocabulary, minus obvious junk — alpha tokens only,
1–3 tokens per key, stopword/hedge-free, and minimum occurrence-informed:
a key must appear in the store at least ONCE (it did, all of them), which
carries no information, so the only extra rule is linguistic shape.

Frozen prediction for v2 (written before running it):
  DK-v2  Cleaning the dynamic vocabulary closes *most of* the static gap:
         recovered accuracy >= 14/23 (one less than static), and at least one
         forked pick beats static's pick.
"""
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
FRONTIER = MERCY / "experiments" / "frontier"
sys.path.insert(0, str(MERCY / "experiments" / "frontier"))
sys.path.insert(0, str(MERCY / "experiments" / "asking_live"))

import fr_keyprob as fk  # noqa: E402
from al0_population import FUNCTION_WORDS  # noqa: E402

from dk1_dynamic_vocab import dynamic_vocab, STATIC_KEYS, STATIC_CANON, dist  # noqa


def clean_vocab(raw):
    out = set()
    for k in raw:
        k = k.strip().lower()
        toks = k.split()
        if not (1 <= len(toks) <= 3):
            continue
        if any(not t.isalpha() for t in toks):
            continue
        if any(t in FUNCTION_WORDS or len(t) < 3 for t in toks):
            continue
        if k in ("x",):
            continue
        out.add(k)
    return out


def main():
    raw = dynamic_vocab()
    dyn = sorted(clean_vocab(raw))
    print("raw %d -> clean %d" % (len(raw), len(dyn)))
    print("clean:", sorted(dyn))
    print()
    correct = 0
    total = 0
    static_scores = {}
    for term, gold in fk.PROBES:
        snippets = json.loads(
            (FRONTIER / "out" / "keyprob_cache.json").read_text(encoding="utf-8")
        ).get("what is %s" % term)
        if snippets is None:  # pragma: no cover
            continue
        total += 1
        d = dist(snippets, dyn, {})
        pick = max(d.items(), key=lambda kv: (kv[1], -len(kv[0])))[0] if d else None
        ok = pick is not None and fk.CANON.get(pick, pick) in gold
        correct += ok
        static_d = dist(snippets, STATIC_KEYS, STATIC_CANON)
        spick = (
            max(static_d.items(), key=lambda kv: (kv[1], -len(kv[0])))[0]
            if static_d else None)
        if spick != pick:
            print("  %-18s static=%-14s clean=%-12s %s"
                  % (term, spick, pick, "OK" if ok else "x"))
    print("clean dynamic: %d/%d" % (correct, total))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("dk2-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "vocabulary": sorted(dyn), "correct": correct, "total": total},
        indent=2), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    main()
