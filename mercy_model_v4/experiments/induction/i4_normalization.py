"""I4 — the normalization ceiling on span-only extraction.

Preregistered in `PREREGISTRATION.md` Amendment 3 (frozen 2026-09-11, before
this ran).

`extent.repair` can only NARROW a captured span, so it can never produce a
canonical value the speaker did not utter verbatim: "i take the tram to work"
cannot yield `by tram` by any amount of cutting. Everything built this week sits
under that ceiling. This measures where it is.

TWO SCOPES, and the difference is the point:

  * CORPUS  — a positive CONTROL, not a measurement. `value ⊆ utterance` was
    enforced at generation AND vetting (1.000 across 29,033 rows; the 2026-08
    research calls it "not discovered, manufactured"), so this must read ~100%.
    If it does not, the instrument is broken and the pool number below is not
    readable.

  * POOLS   — the answerable question. The canonical value vocabulary in
    `parser/schemata.py`, classified by the four normalization classes that
    research named. Reported PER CLASS: they fail differently and one blended
    figure hides which.

HONEST SCOPE: this measures the DESIGNED VALUE VOCABULARY, not speech. The pools
are what this corpus decided a value should look like. The real-text version
needs the adjudicated gold_199, which is unadjudicated and out of scope.

    py -3 experiments/induction/i4_normalization.py
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.parser import schemata            # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
BATTERIES = MERCY / "parser_corpus" / "v1" / "batteries"

#: Prepositions that BIND a value to its frame. A speaker says "i take the tram";
#: the canonical value is "by tram". No span of the utterance contains it.
_PREP_BOUND = re.compile(r"^(by|on|in|at|to|with|from)\s+\S", re.IGNORECASE)

#: Spelled-out numbers. A speaker says "42" or "half past six"; the canonical
#: form is "forty two" / "six thirty".
_NUMBER_WORDS = {
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
    "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred",
    "half", "quarter",
}

#: Leading articles a speaker utters but the canonical form drops (or vice
#: versa) — "i have a parrot" vs canonical "a parrot" is fine, but the class is
#: tracked because `strip_cue_leads` acts on exactly this.
_ARTICLE = re.compile(r"^(a|an|the)\s+\S", re.IGNORECASE)

#: Plural canonical forms a speaker may utter singular ("two cats" / "a cat").
_PLURAL_COUNTED = re.compile(r"^(two|three|four|several|many)\s+\S", re.IGNORECASE)


def classify(value: str) -> list[str]:
    """Which normalization classes does this canonical value fall into?"""
    v = value.strip()
    out = []
    if _PREP_BOUND.match(v):
        out.append("preposition_binding")
    if any(w in _NUMBER_WORDS for w in re.findall(r"[a-z]+", v.lower())):
        out.append("number_spelling")
    if _ARTICLE.match(v):
        out.append("article")
    if _PLURAL_COUNTED.match(v):
        out.append("plural_counted")
    return out


#: A value is NOT verbatim-utterable when a speaker would say it differently.
#: Articles are excluded: "a parrot" IS utterable verbatim ("i have a parrot"),
#: so that class is tracked but does not count against the ceiling.
_BLOCKING = {"preposition_binding", "number_spelling", "plural_counted"}


def corpus_control() -> dict:
    """Must read ~100%: the corpus MANUFACTURED value ⊆ utterance."""
    rows, inside = 0, 0
    for name in ("b1_scaffold_replay", "b2_paraphrase_holdout", "b4_unseen_key"):
        path = BATTERIES / f"{name}.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            g = r.get("gold_fields") or {}
            val = g.get("value")
            if r.get("gold_op") != "observe" or not val:
                continue
            rows += 1
            if str(val).lower() in str(r.get("text", "")).lower():
                inside += 1
    return {"rows": rows, "inside": inside,
            "rate": round(inside / rows, 4) if rows else None}


def main() -> None:
    print("=" * 78)
    print("I4 - THE NORMALIZATION CEILING ON SPAN-ONLY EXTRACTION")
    print("=" * 78)

    # -- CONTROL FIRST -----------------------------------------------------
    ctrl = corpus_control()
    print("\nCONTROL (read first): corpus rows, value ⊆ utterance")
    print(f"  {ctrl['inside']} / {ctrl['rows']} = {ctrl['rate']:.4f}")
    ok = ctrl["rate"] is not None and ctrl["rate"] >= 0.99
    print(f"  -> {'PASSES' if ok else 'FAILS - instrument broken, pool number NOT readable'}")
    print("     (this is the manufactured constraint, not a measurement)")
    if not ok:
        return

    # -- the answerable question -------------------------------------------
    pools = {"KEY_POOLS": schemata.KEY_POOLS,
             "UNSEEN_KEY_POOLS": schemata.UNSEEN_KEY_POOLS}
    per_class: dict[str, int] = {}
    blocked, total, rows = [], 0, []
    for pool_name, pool in pools.items():
        for key, values in pool.items():
            for v in values:
                total += 1
                classes = classify(v)
                for c in classes:
                    per_class[c] = per_class.get(c, 0) + 1
                is_blocked = bool(set(classes) & _BLOCKING)
                if is_blocked:
                    blocked.append((pool_name, key, v, classes))
                rows.append({"pool": pool_name, "key": key, "value": v,
                             "classes": classes, "blocked": is_blocked})

    verbatim = total - len(blocked)
    print()
    print("-" * 78)
    print("POOL VALUES — the designed value vocabulary")
    print("-" * 78)
    print(f"  total canonical values        : {total}")
    print(f"  NOT verbatim-utterable        : {len(blocked)}")
    print(f"  ceiling on span-only          : {verbatim}/{total} = "
          f"{verbatim / total:.1%}")

    print()
    print("  per class (a value may fall in more than one):")
    for c in sorted(per_class, key=lambda k: -per_class[k]):
        mark = "  <- blocking" if c in _BLOCKING else "  (tracked, not blocking)"
        print(f"    {c:<22} {per_class[c]:>4}{mark}")

    print()
    print("  where the blocking values live:")
    by_pool: dict[str, int] = {}
    for pool_name, _k, _v, _c in blocked:
        by_pool[pool_name] = by_pool.get(pool_name, 0) + 1
    for pn, n in by_pool.items():
        print(f"    {pn:<20} {n}")
    print()
    for pool_name, key, v, classes in blocked[:14]:
        print(f"    {key:<16} {v!r:<22} {classes}")

    rate = verbatim / total
    print()
    print("=" * 78)
    print(f"I4a control       : {'HELD' if ok else 'BROKEN'}  ({ctrl['rate']:.4f})")
    print(f"I4b ceiling >=85% : {'HELD' if rate >= 0.85 else 'BROKEN'}  ({rate:.1%})")
    top = max(per_class, key=lambda k: per_class[k]) if per_class else None
    print(f"I4c prep largest  : {'HELD' if top == 'preposition_binding' else 'BROKEN'}"
          f"  (largest = {top})")
    print(f"stop condition <60%: {'TRIGGERED' if rate < 0.60 else 'not triggered'}")
    print("=" * 78)
    print("SCOPE: the designed value vocabulary, NOT speech. Real text needs the")
    print("       adjudicated gold_199, which is unadjudicated.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / f"i4-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "I4_normalization_ceiling",
        "control": ctrl, "control_passes": ok,
        "total_pool_values": total, "not_verbatim_utterable": len(blocked),
        "ceiling": round(rate, 4), "per_class": per_class,
        "blocked_by_pool": by_pool, "rows": rows,
        "scope": "designed value vocabulary, not speech",
    }, indent=2), encoding="utf-8")
    print(f"receipt: {out / 'receipt.json'}")


if __name__ == "__main__":
    main()
