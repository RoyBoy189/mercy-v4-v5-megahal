"""RT-e — the hard gate. Does the cue edit move the frozen corpus?

Run this BEFORE any arm. The proposed RT1 change drops `'i said'` from
`perception.REPUDIATION_CUES` and adds `'no such thing'`. The repudiation branch of
the parser's rule baseline (`parser/rule_backend.py:71-77`) reads the SAME lexicon
with the SAME predicate, so a cue edit is a parser-baseline edit:

    if any(c in low for c in perception.REPUDIATION_CUES) and perception.assertion(text) is None:
        return {"op": "retract_last"}

That matters twice. The batteries themselves are literal text and cannot move — but
`parser/corpus_build.py:188-202` vets paraphrase CANDIDATES by rule parse-back
(clause (d): non-observe golds keep only on exact rule parse-back), so a cue change
can in principle flip a keep/drop decision and rebuild a battery differently, which
would move the frozen hashes in `tests/test_corpus_build.py:340-357`.

So this script evaluates the predicate — cue match AND `assertion(text) is None`,
exactly as `rule_backend` composes it — under the old and new lexicons over every
text in every corpus file, and counts rows where the branch FLIPS.

    py -3 experiments/retract_targeting/rt_cue_safety.py

REQUIRED: 0 flips. If it is non-zero, stop and re-scope; do not argue around it.

`src/mercy_v4/**` is read, never written. This is a pure read.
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

from mercy_v4 import perception  # noqa: E402

OUT_ROOT = HERE / "out"

#: The shipped lexicon, read from source at runtime so this cannot drift from it.
OLD_CUES = list(perception.REPUDIATION_CUES)

#: RT1 — WITHDRAWN. Kept so the amendment's evidence is reproducible, never proposed.
#: Broke RT-e with 5 flips: every genuine repudiation of the form "not <adverb> what i
#: said" falls through to the bare cue, because 'not what i said' requires contiguity.
RT1_CUES = [c for c in OLD_CUES if c != "i said"] + ["no such thing"]

#: The nine negated cues, unchanged in every variant.
NEGATED_CUES = [c for c in OLD_CUES if c != "i said"]

#: Token-level negation. Substring `no` matches *know*, *now*, *north*, so this is
#: tested on tokens — the repo has paid for substring matching five times already.
_NEG_WORDS = frozenset({
    "not", "never", "no", "none", "nothing", "nor",
    "dont", "didnt", "doesnt", "wasnt", "isnt", "arent", "werent", "cant",
    "couldnt", "wouldnt", "shouldnt", "havent", "hasnt", "hadnt", "aint",
})
_TOKEN = re.compile(r"[a-z0-9']+")


def _negated(low: str) -> bool:
    """Is there a negation anywhere in this utterance, at token level?"""
    for t in _TOKEN.findall(low):
        if t in _NEG_WORDS or t.endswith("n't"):
            return True
    return False


def rt1p_cue_match(low: str) -> bool:
    """RT1' — the nine negated cues unchanged; `'i said'` only under negation.

    "I said X" is a re-assertion. "That's not what I said" is a repudiation, however
    many words separate the negation from the quote.
    """
    if any(c in low for c in NEGATED_CUES):
        return True
    return "i said" in low and _negated(low)


def branch_fires(text: str, cues=None, matcher=None) -> bool:
    """`rule_backend.py:76`'s predicate, composed exactly as the source composes it."""
    low = (text or "").strip().lower()
    hit = matcher(low) if matcher is not None else any(c in low for c in cues)
    return hit and perception.assertion(text) is None


def corpus_files():
    """Every file whose rows could be affected: the five batteries, the train split,
    and all four paraphrase pools that `corpus_build._vet_paraphrase` reads."""
    v1 = REPO / "parser_corpus" / "v1"
    seen, out = set(), []
    for pat in ("batteries/*.jsonl", "*.jsonl"):
        for p in sorted(v1.glob(pat)):
            if p.is_file() and p not in seen:
                seen.add(p)
                out.append(p)
    return out


def texts_in(path: Path):
    """Every string field a parser row could be keyed on. Deliberately permissive:
    a false alarm here costs a re-read, a miss costs a frozen hash."""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except Exception:
            continue
        if not isinstance(row, dict):
            continue
        for field in ("text", "utterance", "paraphrase", "candidate", "source_text"):
            v = row.get(field)
            if isinstance(v, str) and v:
                yield field, v, row


#: The three measured false positives (dossier §5.2). RT1' must suppress all three.
FALSE_POSITIVES = [
    "i said leeds",
    "i said it twice already",
    "would i be correct if i said something was weird?",
]

#: Canonical anaphoric repudiations the seven agent tests depend on, plus the five
#: rows RT1 flipped. Every one must KEEP firing.
MUST_KEEP = [
    "no, i didn't say that", "i never said that", "you misheard me",
    "that's not what i said", "scrap that, i didn't say it",
    "i said no such thing",
    "that's not actually what i said", "That's not something I said.",
    "Pretty sure you didn't quite catch what I said",
]

VARIANTS = [
    ("RT1  drop 'i said', add 'no such thing'  [WITHDRAWN]",
     lambda low: any(c in low for c in RT1_CUES)),
    ("RT1' negation-scoped 'i said'",
     rt1p_cue_match),
]


def scan(matcher):
    """Rows where the repudiation branch flips between shipped and `matcher`."""
    per_file, rows_t, flips_t, flip_rows = [], 0, 0, []
    for p in corpus_files():
        rows = flips = 0
        for field, text, row in texts_in(p):
            rows += 1
            a = branch_fires(text, cues=OLD_CUES)
            b = branch_fires(text, matcher=matcher)
            if a != b:
                flips += 1
                flip_rows.append({"file": p.name, "field": field, "text": text,
                                  "old": a, "new": b,
                                  "gold_op": row.get("gold_op"), "id": row.get("id")})
        rows_t += rows
        flips_t += flips
        per_file.append({"file": p.name, "rows": rows, "flips": flips})
    return per_file, rows_t, flips_t, flip_rows


def main() -> int:
    print("=" * 78)
    print("RT-e / RT-e2   cue-edit corpus safety gate")
    print("=" * 78)
    print("  shipped cues (%d): %s" % (len(OLD_CUES), OLD_CUES))
    print()

    results = {}
    for label, matcher in VARIANTS:
        per_file, rows_t, flips_t, flip_rows = scan(matcher)
        fixed = [t for t in FALSE_POSITIVES
                 if branch_fires(t, cues=OLD_CUES) and not branch_fires(t, matcher=matcher)]
        kept = [t for t in MUST_KEEP if branch_fires(t, matcher=matcher)]
        lost = [t for t in MUST_KEEP if not branch_fires(t, matcher=matcher)]
        results[label] = {
            "rows": rows_t, "flips": flips_t, "per_file": per_file,
            "flip_rows": flip_rows,
            "false_positives_fixed": len(fixed), "false_positives_n": len(FALSE_POSITIVES),
            "must_keep_preserved": len(kept), "must_keep_n": len(MUST_KEEP),
            "must_keep_lost": lost,
        }
        print("-" * 78)
        print("  %s" % label)
        print("-" * 78)
        print("    rows scanned              %d" % rows_t)
        print("    FLIPS                     %d%s" % (flips_t, "" if flips_t == 0 else "   <<<"))
        for r in flip_rows[:8]:
            print("      %-30s %-13s old=%-5s new=%-5s %r"
                  % (r["file"], r["gold_op"], r["old"], r["new"], r["text"][:46]))
        print("    false positives fixed     %d of %d" % (len(fixed), len(FALSE_POSITIVES)))
        print("    must-keep preserved       %d of %d" % (len(kept), len(MUST_KEEP)))
        for t in lost:
            print("      *** LOST: %r" % t)
        print()

    rt1p = results["RT1' negation-scoped 'i said'"]
    rt_e2 = (rt1p["flips"] == 0
             and rt1p["false_positives_fixed"] == len(FALSE_POSITIVES)
             and rt1p["must_keep_preserved"] == len(MUST_KEEP))

    print("=" * 78)
    print("SCORED against the prereg + the 2026-09-17 amendment")
    print("=" * 78)
    print("  RT-e   RT1  : 0 flips                                  %s   %d flips"
          % ("HELD" if results[VARIANTS[0][0]]["flips"] == 0 else "BROKEN",
             results[VARIANTS[0][0]]["flips"]))
    print("  RT-e2  RT1' : 0 flips AND 3/3 fixed AND all preserved  %s"
          % ("HELD" if rt_e2 else "BROKEN"))
    if not rt_e2:
        print()
        print("  GATE NOT CLEAR — stop and re-scope. Do not argue around this.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("rt-cue-safety-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "RT_cue_edit_corpus_safety",
        "shipped_cues": OLD_CUES,
        "variants": results,
        "false_positives": FALSE_POSITIVES,
        "must_keep": MUST_KEEP,
        "scored": {"RT-e": results[VARIANTS[0][0]]["flips"] == 0, "RT-e2": rt_e2},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0 if rt_e2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
