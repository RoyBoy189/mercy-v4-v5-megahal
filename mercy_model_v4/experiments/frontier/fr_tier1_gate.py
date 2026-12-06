"""FR-TIER1 gate — candidate intake patterns for INTAKE's reachable 20.2%.

`STATE_INTAKE.md`: of 17,789 missed assertions, 20.2% contain BOTH key and
value in constructions the grammar lacks. Two families:

  INVERTED   value-initial, possessive key tail
             'arabic is actually my language'      [language = arabic]
             'i think cusco might be my city'      [city = cusco]
  INTERPOSED canonical frame broken by material INSIDE it
             'My pet is, like, often a cat.'       [pet = a cat]
             'i think my language might be french' [language = french]

This file is a GATE, run BEFORE touching src/: candidate `assertion_v2` is
evaluated side-by-side with shipped `perception.assertion` over every text in
every corpus file (the same corpus_files()/texts_in enumerations the FIX gate
used). Gold-aware, as FIX-3 made standard:

  REGRESSION   shipped matched gold key+value, candidate does not
  TOWARD GOLD  candidate matches gold key+value, shipped did not
  OTHER FLIP   any other difference (no gold to judge against) — reported,
               eyeball sample printed

Ship rule: 0 regressions AND every OTHER FLIP inspected; the behaviour table
must show each motivating example parsing.

    py -3 experiments/frontier/fr_tier1_gate.py

PURE READ. Writes nothing to src/ or parser_corpus/.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "retract_targeting"))

from mercy_v4 import perception  # noqa: E402

from rt_cue_safety import corpus_files, texts_in  # noqa: E402

OUT_ROOT = HERE / "out"

# ---------------------------------------------------------------- candidates
#: Hedge/modal lead that may precede an INVERTED value ("probably a scientist,
#: my job", "i think cusco might be my city"). Stripped off the value.
_LEAD_STRIP = re.compile(
    r"^(?:(?:i think|i guess|maybe|probably|perhaps|so|well|honestly|actually|"
    r"like|ok|okay|and|but)[,\s]+)*", re.I)

#: Interposed material between the copula and the value.
_INTERPOSED = re.compile(
    r"\bmy ([a-z][a-z ']{0,40}?) (?:is|are)\s*,?\s*"
    r"((?:(?:like|often|always|usually|sometimes|really|actually|kind of|"
    r"sort of|just|mostly|mainly|pretty much|probably|maybe)[,.\s]+)+.+)$", re.I)

#: "my X might/may/could be Y" — a modalised canonical.
_MODAL = re.compile(
    r"\bmy ([a-z][a-z ']{0,40}?) (?:might|may|could|would) be (.+)$", re.I)

#: "<value> is my <key>" — strong possessive tail, optional epistemic adverb
#: between copula and possessive ("arabic is actually my language").
_INVERTED = re.compile(
    r"^(.+?) is (?:actually |really |just |kind of )?my ([a-z][a-z ']{0,40})$",
    re.I)
#: "<value> might be my <key>".
_INVERTED_MODAL = re.compile(r"^(.+?) might be my ([a-z][a-z ']{0,40})$", re.I)
#: "<value>, my <key>" tail-apposition ('probably a scientist, my job').
_APPOSITION = re.compile(r"^(.+?), my ([a-z][a-z ']{0,40})$", re.I)

#: A value candidate that starts with a first/second person subject+verb is a
#: clause, not a noun phrase: "i love my dog" must not give key='dog'.
_PRONOUN_CLAUSE = re.compile(r"^(?:i|you|we|they|he|she|it)\s+\w", re.I)


def _clean_value(v):
    v = _LEAD_STRIP.sub("", v.strip().rstrip(".!")).strip()
    v = perception.strip_cue_leads(v)
    return v


def _emit(key, value):
    key = key.strip()
    value = _clean_value(value)
    if not value or _PRONOUN_CLAUSE.match(value):
        return None
    if not perception.resolvable_value(value):
        return None
    key = re.sub(r"^(favourite|favorite) ", "favorite ", key)
    return key, value


def assertion_v2(text):
    """Shipped patterns first (they own everything they already claim), then
    the SHIPPED Tier-1 implementation.

    Correction 2026-09-20 (Kimi's point, accepted): the first version of this
    gate carried a COPY of the tier-1 patterns, so its "0 regressions"
    certified a parallel re-implementation, not the code in src/. It now calls
    `perception.tier1_assertion` verbatim; the local pattern definitions below
    are retained only as the frozen record of what was measured pre-ship, and
    nothing in this file reads them.
    """
    got = perception.assertion(text)
    if got is not None:
        return got
    return perception.tier1_assertion(text)


# ---- frozen pre-ship reference: none. The pre-ship pattern bodies lived on
# ---- this branch of the function and were deleted with the re-point.


def shipped(text):
    return perception.assertion(text)


MOTIVATING = [
    ("arabic is actually my language", ("language", "arabic")),
    ("so, farmer is the job for me", None),      # Tier-1 shape 2 — not claimed
    ("probably a scientist, my job", ("job", "a scientist")),
    ("i think cusco might be my city", ("city", "cusco")),
    ("my pet is, like, often a cat", ("pet", "a cat")),
    ("i think my language might be french", ("language", "french")),
    ("swap my hobby to painting", None),          # claimed by nothing here
    ("my favorite color is teal", ("favorite color", "teal")),
    ("i have a cat", None),                       # Tier-2: no key in text
    ("flat = leeds", ("flat", "leeds")),
    ("i love my dog", None),                      # clause guard
    ("the roaster's name is juniper", None),      # bare x is y stays out
]


def main() -> int:
    rows_t = 0
    stats = {"regressions": 0, "toward_gold": 0, "other_flips": 0}
    examples = {k: [] for k in stats}

    for p in corpus_files():
        for _field, text, row in texts_in(p):
            rows_t += 1
            a, b = shipped(text), assertion_v2(text)
            if a == b:
                continue
            g = row.get("gold") or row.get("gold_fields") or {}
            gk = str(g.get("key") or "").strip().lower()
            gv = str(g.get("value") or "").strip().lower()
            was = bool(a) and a[0] == gk and a[1] == gv
            now = bool(b) and b[0] == gk and b[1] == gv
            if gk:
                if was and not now:
                    stats["regressions"] += 1
                    ex = examples["regressions"]
                    if len(ex) < 10:
                        ex.append((p.name, row.get("gold_op"),
                                   "%r  %r -> %r" % (text[:44], a, b)))
                elif now and not was:
                    stats["toward_gold"] += 1
                    if len(examples["toward_gold"]) < 10:
                        examples["toward_gold"].append(
                            (p.name, row.get("gold_op"),
                             "%r  %r -> %r" % (text[:44], a, b)))
            else:
                stats["other_flips"] += 1
                if len(examples["other_flips"]) < 15:
                    examples["other_flips"].append(
                        (p.name, row.get("gold_op"),
                         "%r  %r -> %r" % (text[:44], a, b)))

    print("=" * 84)
    print("FR-TIER1 GATE — candidate intake patterns vs shipped assertion()")
    print("=" * 84)
    print("  rows scanned: %d" % rows_t)
    print("  REGRESSIONS (gold lost):     %d" % stats["regressions"])
    print("  TOWARD GOLD (gold gained):   %d" % stats["toward_gold"])
    print("  OTHER FLIPS (no gold row):   %d" % stats["other_flips"])
    print()
    for k, ex in examples.items():
        if ex:
            print("  %s:" % k.upper())
            for fn, gold, t in ex:
                print("     %-30s %-14s %s" % (fn, gold, t[:70]))
            print()

    print("=" * 84)
    print("BEHAVIOUR — motivating examples")
    print("=" * 84)
    bad = 0
    for text, want in MOTIVATING:
        got = assertion_v2(text)
        ok = (got is None and want is None) or (
            got is not None and want is not None
            and got[0] == want[0] and got[1] == want[1])
        if not ok:
            bad += 1
        print("  %-38s want=%-26s got=%-26s %s"
              % (repr(text[:36]), want, got, "ok" if ok else "*** MISS ***"))

    ok = stats["regressions"] == 0 and bad == 0
    print()
    print("  GATE: %s" % ("ALL CLEAR" if ok else "NOT CLEAR"))
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-tier1-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_TIER1_gate", "rows": rows_t, "stats": stats,
        "behaviour_misses": bad,
        "examples": {k: [list(x) for x in v] for k, v in examples.items()},
        "all_clear": ok,
    }, indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
