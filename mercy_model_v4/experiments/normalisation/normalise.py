"""E2 steps 2-3 — how much of utterance->canonical-value is deterministic?

    py -3 experiments/normalisation/normalise.py

Written AFTER `unpinned.jsonl` was generated and committed (see that commit).
The normaliser is implemented to the spec fixed in the plan -- lowercase, accent
fold, strip leading articles/quantifiers, bind prepositions, number words <->
digits, crude singular/plural -- and deliberately NOT iterated against the
misses. Tuning it until the number looked good would be the circularity this
whole experiment exists to escape.

TWO NUMBERS, always reported together:

  recall     fraction of rows where SOME span of the utterance normalises to the
             gold value.
  ambiguity  how many DISTINCT pool values a single utterance's spans normalise
             to. Recall alone cannot tell a good normaliser from one that maps
             everything to something, and a normaliser with recall 1.0 and
             ambiguity 12 has not solved anything.

PREREGISTERED STOP CONDITIONS (from the plan, quoted verbatim):
  substring rate > 0.95 unpinned -> the pin was doing little
  recall > 0.80, ambiguity low   -> values are largely deterministic; the
                                    learning target collapses to key assignment
  recall < 0.50                  -> normalisation is a genuine learning problem
  0.50-0.80, or high ambiguity   -> partial; report honestly, do not force it
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Dict, List, Set

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.parser import schemata  # noqa: E402

_LEAD = ("a ", "an ", "the ", "two ", "some ")
_PREP = ("by ", "on ", "in ")
_NUMWORD = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11",
    "twelve": "12", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
}


def _fold(s: str) -> str:
    """lowercase, strip accents, collapse whitespace, drop edge punctuation."""
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _numbers(s: str) -> str:
    """spelled numbers -> digits, and glue 'forty 2' -> '42'."""
    toks = [_NUMWORD.get(t, t) for t in s.split()]
    out: List[str] = []
    for t in toks:
        if out and out[-1].isdigit() and t.isdigit() and len(out[-1]) > len(t):
            out[-1] = str(int(out[-1]) + int(t))          # forty + two -> 42
        else:
            out.append(t)
    return " ".join(out)


def _depluralise(s: str) -> str:
    return " ".join(t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss")
                    else t for t in s.split())


def normalise(s: str) -> str:
    """The canonical form both sides are compared in."""
    s = _numbers(_fold(s))
    for lead in _LEAD:
        if s.startswith(lead):
            s = s[len(lead):]
    for prep in _PREP:
        if s.startswith(prep):
            s = s[len(prep):]
    return _depluralise(s).strip()


def _spans(text: str, max_words: int = 4) -> Set[str]:
    toks = _fold(text).split()
    return {" ".join(toks[i:i + n])
            for n in range(1, max_words + 1)
            for i in range(len(toks) - n + 1)}


def main() -> int:
    rows = [json.loads(l) for l in
            (Path(__file__).resolve().parent / "unpinned.jsonl")
            .read_text(encoding="utf-8").splitlines() if l.strip()]

    pool_norm: Dict[str, Set[str]] = {}
    for key, pool in list(schemata.KEY_POOLS.items()) + \
            list(schemata.UNSEEN_KEY_POOLS.items()):
        for v in pool:
            pool_norm.setdefault(normalise(v), set()).add(f"{key}={v}")

    stats: Dict[str, Dict[str, float]] = {}
    for arm in ("awkward", "control"):
        sub = [r for r in rows if r["arm"] == arm]
        hit = amb_total = 0
        for r in sub:
            spans = _spans(r["text"])
            norm_spans = {normalise(s) for s in spans}
            norm_spans.discard("")
            if normalise(r["value"]) in norm_spans:
                hit += 1
            amb_total += len({v for s in norm_spans for v in pool_norm.get(s, ())})
        stats[arm] = {"n": len(sub), "recall": hit / len(sub),
                      "mean_ambiguity": amb_total / len(sub)}

    allr = [r for r in rows]
    hit = sum(1 for r in allr
              if normalise(r["value"]) in {normalise(s) for s in _spans(r["text"])})
    stats["ALL"] = {"n": len(allr), "recall": hit / len(allr),
                    "mean_ambiguity": (stats["awkward"]["mean_ambiguity"] *
                                       stats["awkward"]["n"] +
                                       stats["control"]["mean_ambiguity"] *
                                       stats["control"]["n"]) / len(allr)}

    sub_ci = sum(1 for r in allr if r["value"].lower() in r["text"].lower()) / len(allr)

    print("E2 — deterministic normalisation coverage\n")
    print(f"{'arm':10s} {'n':>5s} {'recall':>8s} {'mean ambiguity':>16s}")
    for arm in ("awkward", "control", "ALL"):
        s = stats[arm]
        print(f"{arm:10s} {int(s['n']):5d} {s['recall']:8.3f} {s['mean_ambiguity']:16.2f}")
    print(f"\nliteral substring rate (no normaliser), unpinned: {sub_ci:.3f}")
    print("corpus rate, pinned: 1.000")

    r = stats["ALL"]["recall"]
    verdict = ("pin was doing little" if sub_ci > 0.95 else
               "LARGELY DETERMINISTIC — target collapses to key assignment"
               if r > 0.80 else
               "GENUINE LEARNING PROBLEM" if r < 0.50 else "PARTIAL — reassess")
    print(f"\nVERDICT (preregistered thresholds): {verdict}")

    dest = Path(__file__).resolve().parent / "results.json"
    dest.write_text(json.dumps({"stats": stats, "substring_rate_unpinned": sub_ci,
                                "substring_rate_corpus_pinned": 1.0,
                                "verdict": verdict}, indent=2, sort_keys=True),
                    encoding="utf-8")
    print(f"wrote {dest.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
