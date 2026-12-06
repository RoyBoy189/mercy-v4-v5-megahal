"""Confidence-weighted admission — can the STORE repair extraction extent?

The problem (measured, `extraction_faults.py`): 82% of rule-parsed values are 3+
words, because the parser has no notion of value extent — `city` ends up holding
"a small studio in seoul".

The mechanism that makes it PERMANENT is the strict-`>` law. Everything is
admitted at weight 3, so every value has expectation 0.875. When the clean value
arrives later:

    e(clean) > e(garbage)  ->  0.875 > 0.875  ->  FALSE

so the clean value parks as PROVISIONAL and the garbage keeps the active slot
forever. First-write-wins, and nothing can correct it.

The fix needs no better extractor: **admit dubious extractions weakly.** A
predicate fragment enters at weight 1 (e=0.75); a clean value later enters at
weight 3 (e=0.875 > 0.75) and SUPERSEDES it. Being wrong becomes cheap and
self-correcting, which is what `PROVISIONAL` is for.

Extraction certainty is judged from the value's SHAPE, deterministically:

  * a value opening with a preposition or participle ("located in", "funded by",
    "through", "to break") is a predicate fragment, not a value;
  * a long value has usually swallowed the predicate.

Arms: `flat` (today, everything weight 3) vs `weighted`.
Metric: does the store's ACTIVE value end up clean?

    py -3 experiments/generator/admission.py
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.parser import cascade                    # noqa: E402
from mercy_v4.store import BeliefStore                 # noqa: E402
from mercy_v4.subject import user                      # noqa: E402

CORPUS = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1" / "corpus.jsonl"

#: A value starting with one of these is a predicate fragment. Taken from the
#: observed failures, not invented: "located in the plateau", "funded by the
#: national oceanic agency", "through karura forest", "to break four hours".
FRAGMENT_OPENERS = {
    "located", "funded", "situated", "based", "run", "made", "owned", "named",
    "through", "near", "along", "by", "at", "in", "on", "with", "from", "for",
    "to", "into", "over", "under", "around", "right", "just", "completely",
    "absolutely", "currently", "originally",
}

WEIGHT_CLEAN = 3.0        # `confirmed` — takes the slot
WEIGHT_DUBIOUS = 1.0      # `weak` — parks as PROVISIONAL, supersedable


def is_clean(value: str) -> bool:
    """Does this look like a slot VALUE rather than a swallowed predicate?"""
    w = value.strip().split()
    if not w or len(w) > 3:
        return False
    return w[0].lower() not in FRAGMENT_OPENERS


def admission_weight(value: str) -> float:
    return WEIGHT_CLEAN if is_clean(value) else WEIGHT_DUBIOUS


def run(arm: str, rows: List[Dict]) -> Tuple[Dict[Tuple[str, str], str], int]:
    """Ingest the corpus under one admission policy. Returns active values."""
    stores: Dict[str, BeliefStore] = {}
    subjects: Dict[str, str] = {}
    for r in rows:
        op = cascade.rule_predict({"text": r["text"], "context": {}})
        if op.get("op") != "observe" or not op.get("key") or not op.get("value"):
            continue
        persona = r.get("persona", "?")
        subj = subjects.setdefault(persona, user("p%d" % (abs(hash(persona)) % 97)))
        s = stores.setdefault(persona, BeliefStore(capacity=4096))
        key, value = str(op["key"]), str(op["value"])
        w = WEIGHT_CLEAN if arm == "flat" else admission_weight(value)
        s.observe(key, value, w, subject=subj)

    active: Dict[Tuple[str, str], str] = {}
    for persona, s in stores.items():
        subj = subjects[persona]
        for b in s.by_id.values():
            if b.subject == subj and b.status == "VALIDATED":
                active[(persona, b.key)] = b.value
    return active, len(stores)


def main() -> None:
    rows = [json.loads(l) for l in CORPUS.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    print("=" * 74)
    print("CONFIDENCE-WEIGHTED ADMISSION")
    print("=" * 74)
    print(f"corpus: {len(rows)} turns")

    results = {}
    for arm in ("flat", "weighted"):
        active, n = run(arm, rows)
        clean = sum(1 for v in active.values() if is_clean(v))
        results[arm] = (active, clean, len(active))
        print(f"\n  arm={arm:9} stores={n}  active slots={len(active)}  "
              f"clean active values={clean} ({clean/max(len(active),1):.0%})")

    fa, fc, fn = results["flat"]
    wa, wc, wn = results["weighted"]
    print()
    print("-" * 74)
    print("DID THE ACTIVE VALUE IMPROVE?")
    print("-" * 74)
    improved = worsened = same = 0
    examples = []
    for k in set(fa) | set(wa):
        f, w = fa.get(k), wa.get(k)
        if f == w:
            same += 1
        elif f is not None and w is not None:
            if is_clean(w) and not is_clean(f):
                improved += 1
                if len(examples) < 10:
                    examples.append((k[1], f, w))
            elif is_clean(f) and not is_clean(w):
                worsened += 1
            else:
                same += 1
    print(f"  slots where weighting picked a CLEAN value over a fragment : {improved}")
    print(f"  slots where it picked a fragment over a clean value        : {worsened}")
    print(f"  unchanged                                                  : {same}")
    if examples:
        print()
        print("  examples (key: flat -> weighted):")
        for key, f, w in examples:
            print(f"    {key}")
            print(f"        flat     : {f!r}")
            print(f"        weighted : {w!r}")

    print()
    print("-" * 74)
    print("HOW MANY DUBIOUS VALUES NOW PARK INSTEAD OF COMMITTING?")
    print("-" * 74)
    vals = []
    for r in rows:
        op = cascade.rule_predict({"text": r["text"], "context": {}})
        if op.get("op") == "observe" and op.get("value"):
            vals.append(str(op["value"]))
    c = Counter("clean" if is_clean(v) else "dubious" for v in vals)
    print(f"  extractions judged clean   : {c['clean']}")
    print(f"  extractions judged dubious : {c['dubious']}  "
          f"(admitted weak, supersedable)")


if __name__ == "__main__":
    main()
