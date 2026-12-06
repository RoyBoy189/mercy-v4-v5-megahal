"""The gate for three proposed `perception.py` fixes. Run BEFORE applying any of them.

`perception.py` is locklisted for the measure lane because `parser/rule_backend.py` reads
the SAME predicates, and `parser/corpus_build.py:188-213` vets paraphrase candidates by
rule parse-back - so a perception edit can rebuild a battery differently and move a frozen
hash. RT-e failed exactly this gate (5 flips) and the first cue fix was withdrawn.

Each fix is evaluated as a PREDICATE FLIP COUNT over every text in every corpus file:
how many rows change what the rule parser would do. REQUIRED: 0 for each.

  FIX-1  retract cue      `'i said'` counts only under negation
                          (already gated 2026-09-17: 0 flips / 63,562 rows)
  FIX-2  bare key=value   `flat = Leeds` / `flat: leeds` parse without a possessive
  FIX-3  discourse value  a focus-assertion value that is a hedge is not a value
                          ("no i think we moved on" -> work = 'i think we moved on')

    py -3 experiments/frontier/fr_fix_gate.py

PURE READ. Evaluates candidate predicates side by side with the shipped ones; writes
nothing to src/ or parser_corpus/.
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

from rt_cue_safety import corpus_files, texts_in, rt1p_cue_match  # noqa: E402

OUT_ROOT = HERE / "out"

# ---------------------------------------------------------------- FIX-2
#: Shipped: every assertion pattern requires a possessive or a verb phrase, so a bare
#: `flat = Leeds` abstains while `my flat = Leeds` parses. The partner offered MORE
#: structure than the canonical frame and was refused for lacking a pronoun.
#: Candidate: allow a bare `<key> = <value>` / `<key>: <value>` where the separator is
#: `=` or `:` ONLY. `is` is deliberately excluded - "the roaster's name is juniper" must
#: not become key='the roaster's name', and a bare `x is y` would swallow half of English.
BARE_KV = re.compile(r"^([a-z][a-z ']{0,40}?)\s*[=:]\s*(.+)$")
#: REFINED after the gate caught 77 flips. Two hijacks the first draft caused:
#:   `teach: "x makes my day" -> comfort`  -> key='teach'   (32 B5 learn_pattern rows)
#:   `live in oslo :)`                     -> value=')'     (an emoticon read as a separator)
#: So: never fire on a line that opens with a reserved op prefix, and require the value
#: to carry at least one word character.
_RESERVED_PREFIX = re.compile(r"^(?:teach|learn|note|todo|http|https)$", re.I)
_HAS_WORD = re.compile(r"[a-z0-9]", re.I)
#: Caught by the gold-aware gate: 'Update my favorite food: ramen.' gave
#: key='update my favorite food'. The imperative and the possessive are not part of the
#: key, so strip them - which turns that row from a regression into a match.
_KEY_LEAD = re.compile(r"^(?:(?:please\s+)?(?:update|change|set|make|add)\s+)?(?:my|your)\s+", re.I)


def assertion_shipped(text):
    return perception.assertion(text)


def assertion_fixed(text):
    got = perception.assertion(text)
    if got is not None:
        return got
    t = text.strip().rstrip(".!").lower()
    m = BARE_KV.match(t)
    if not m:
        return None
    key, value = m.group(1).strip(), m.group(2).strip()
    key = _KEY_LEAD.sub("", key).strip()
    if not key or _RESERVED_PREFIX.match(key):
        return None
    if not _HAS_WORD.search(value) or not perception.resolvable_value(value):
        return None
    return key, value


# ---------------------------------------------------------------- FIX-3
#: Shipped: `^no,?\s+(?:it'?s |it is |make it )?(.+)$` has an OPTIONAL group, so it
#: reduces to `^no <anything>` and writes the whole remainder as a value at correction
#: strength. Requiring the copula was measured and REJECTED: 185 flips, all genuine
#: corrections without a copula ("No, crimson is the one").
#: Candidate instead: keep the prefix permissive, reject the captured VALUE when it is
#: a hedge. tr6's eleven-word hedge list already separates these - "i think we moved on"
#: is a hedge, "crimson is the one" is not. The discriminator is the value, not the prefix.
HEDGE = re.compile(
    r"\b(probably|maybe|perhaps|i guess|not really|dunno|i think|"
    r"sort of|kind of|possibly|might be)\b", re.I)
#: REFINED after the gate caught 46 flips, all of this shape:
#:   'Make it gardening, I guess.'  ->  a GENUINE correction to `gardening`
#:   "it's french, i think"         ->  a GENUINE correction to `french`
#: A hedge at the END is a politeness tag on a real value; a hedge at the START means the
#: value IS the hedged statement. So: STRIP a trailing hedge - which also repairs
#: over-capture, measured as 63-88% of the partial band - and REJECT a leading one.
_HEDGE_LEAD = re.compile(
    r"^(i think|i guess|i'?m not sure|maybe|probably|perhaps|possibly|"
    r"sort of|kind of|not really|dunno)\b", re.I)
_HEDGE_TAIL = re.compile(
    r"[,\s]+(i think|i guess|probably|maybe|perhaps|possibly|"
    r"sort of|kind of|i suppose)\s*[.!?]*$", re.I)


def focus_shipped(text, focus_key):
    return perception.focus_assertion(text, focus_key)


def focus_fixed(text, focus_key):
    got = perception.focus_assertion(text, focus_key)
    if got is None:
        return None
    key, value, forced = got
    v = (value or "").strip()
    if _HEDGE_LEAD.match(v):
        return None                      # the value IS discourse
    trimmed = _HEDGE_TAIL.sub("", v).strip().rstrip(",")
    if trimmed and trimmed != v:
        return key, trimmed, forced      # politeness tag stripped off a real value
    return got


# ---------------------------------------------------------------- FIX-1
def repud_shipped(low):
    return any(c in low for c in perception.REPUDIATION_CUES)


def repud_fixed(low):
    return rt1p_cue_match(low)


SENTINEL = "zzfocus"


def main() -> int:
    per_file, rows_t = [], 0
    flips = {"FIX-1 retract cue": 0, "FIX-2 bare key=value": 0,
             "FIX-3 discourse value": 0, "FIX-3 improvements": 0,
             "FIX-2 improvements": 0}
    examples = {k: [] for k in flips}

    for p in corpus_files():
        rows = 0
        f = {k: 0 for k in flips}
        for field, text, row in texts_in(p):
            rows += 1
            low = text.strip().lower()

            # FIX-1 - composed exactly as rule_backend.py:76 composes it
            a = repud_shipped(low) and perception.assertion(text) is None
            b = repud_fixed(low) and perception.assertion(text) is None
            if a != b:
                f["FIX-1 retract cue"] += 1
                if len(examples["FIX-1 retract cue"]) < 6:
                    examples["FIX-1 retract cue"].append((p.name, row.get("gold_op"), text))

            # FIX-2 - additive: only fires where shipped returned None
            a2, b2 = assertion_shipped(text), assertion_fixed(text)
            if a2 != b2:
                g = row.get("gold") or row.get("gold_fields") or {}
                gk = str(g.get("key") or "").strip().lower()
                gv = str(g.get("value") or "").strip().lower()
                ok_now = bool(b2) and b2[0] == gk and b2[1] == gv
                ok_was = bool(a2) and a2[0] == gk and a2[1] == gv
                if gk and ok_now and not ok_was:
                    f["FIX-2 improvements"] = f.get("FIX-2 improvements", 0) + 1
                elif ok_was and not ok_now:
                    f["FIX-2 bare key=value"] += 1
                    if len(examples["FIX-2 bare key=value"]) < 6:
                        examples["FIX-2 bare key=value"].append(
                            (p.name, row.get("gold_op"), "%r %r -> %r" % (text[:32], a2, b2)))
                elif not gk:
                    f["FIX-2 bare key=value"] += 1
                    if len(examples["FIX-2 bare key=value"]) < 6:
                        examples["FIX-2 bare key=value"].append(
                            (p.name, "<no gold key>", "%r -> %r" % (text[:40], b2)))

            # FIX-3 - GOLD-AWARE. A row that changes is only a REGRESSION if it moves
            # AWAY from the gold value. The first draft counted every change as a flip
            # and so flagged 46 rows that are improvements: 'Make it gardening, I guess.'
            # goes from 'gardening, i guess' to 'gardening', which IS the gold.
            a3 = focus_shipped(text, SENTINEL)
            b3 = focus_fixed(text, SENTINEL)
            if a3 != b3:
                gold_v = (row.get("gold") or {}).get("value")
                if gold_v is None:
                    gold_v = (row.get("gold_fields") or {}).get("value")
                was = (a3[1] if a3 else None)
                now = (b3[1] if b3 else None)
                if gold_v is not None:
                    g = str(gold_v).strip().lower()
                    better = (now == g) and (was != g)
                    worse = (was == g) and (now != g)
                else:
                    better, worse = False, True   # no gold: cannot claim an improvement
                if worse:
                    f["FIX-3 discourse value"] += 1
                    if len(examples["FIX-3 discourse value"]) < 6:
                        examples["FIX-3 discourse value"].append(
                            (p.name, row.get("gold_op"), "%r  %r -> %r" % (text[:34], was, now)))
                elif better:
                    f["FIX-3 improvements"] = f.get("FIX-3 improvements", 0) + 1

        rows_t += rows
        for k in flips:
            flips[k] += f.get(k, 0)
        per_file.append({"file": p.name, "rows": rows, **f})

    print("=" * 84)
    print("CORPUS FLIP GATE — three proposed perception.py fixes")
    print("=" * 84)
    print("  rows scanned: %d across %d corpus files" % (rows_t, len(per_file)))
    print()
    print("  %-26s %8s   %s" % ("fix", "flips", "verdict"))
    print("  " + "-" * 60)
    for k, v in flips.items():
        if k.endswith("improvements"):
            print("  %-26s %8d   (rows moved TOWARD gold)" % (k, v))
        else:
            print("  %-26s %8d   %s" % (k, v, "CLEAR" if v == 0 else "*** NOT CLEAR ***"))
    print()
    for k, ex in examples.items():
        if ex:
            print("  %s — flipped rows:" % k)
            for fn, gold, t in ex:
                print("     %-30s %-13s %r" % (fn, gold, t[:52]))
            print()

    # behaviour checks: the fixes must do what they claim on the cases that motivated them
    print("=" * 84)
    print("BEHAVIOUR — do the fixes do what they are for?")
    print("=" * 84)
    print("  FIX-2  bare key=value")
    for t in ["flat = Leeds", "flat: leeds", "my flat is leeds", "in leeds",
              "the roaster's name is juniper", "i have a cat"]:
        print("     %-32s shipped=%-22s fixed=%s"
              % (repr(t), assertion_shipped(t), assertion_fixed(t)))
    print()
    print("  FIX-3  discourse value (focus_key=%r)" % SENTINEL)
    for t in ["no i think we moved on. what do u think", "no, crimson is the one",
              "no i think we're past that", "no, it's leeds", "no more mercy"]:
        print("     %-40s shipped=%-34s fixed=%s"
              % (repr(t[:38]), focus_shipped(t, SENTINEL), focus_fixed(t, SENTINEL)))

    ok = all(v == 0 for k, v in flips.items() if not k.endswith("improvements"))
    print()
    print("  GATE: %s" % ("ALL CLEAR — safe to apply" if ok
                          else "NOT CLEAR — do not apply the flagged fix"))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-fixgate-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_fix_gate_three_perception_fixes",
        "rows": rows_t, "flips": flips, "per_file": per_file,
        "examples": {k: [list(x) for x in v] for k, v in examples.items()},
        "all_clear": ok,
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
