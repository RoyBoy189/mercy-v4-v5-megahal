"""Extraction faults that key-aliasing cannot fix.

Key PROLIFERATION ("favorite coffee shop" vs "favorite spot for coffee") is an
alias problem: several defensible names for one slot. Merging them is hard but
well-posed.

These are not that. Two classes named from the corpus:

  CLAUSE-AS-KEY   "My knees ache whenever a storm is rolling in" is not a
                  slot-value assertion at all, but the parser finds one and mints
                  a key out of a subordinate clause. No alias table repairs this,
                  because there is no correct key to alias TO.

  BOUNDARY        "I live in a flat near the Royal Armouries in Leeds city
                  centre" IS an assertion, and the key `city` may even be right,
                  but the value swallows the whole predicate. Aliasing the key
                  does nothing; the extent is what is wrong.

The first is a PRECISION failure (a non-fact admitted). The second is an EXTENT
failure (a fact admitted with the wrong span). Recall work — reading more turns —
makes both MORE common, not less.

Structural characterisation only: the corpus carries the generator's FACT/CHAT
label, not gold (key, value) pairs, so this cannot report scored precision. It
reports shape, and shows the turns.

    py -3 experiments/generator/extraction_faults.py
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

CORPUS = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1" / "corpus.jsonl"

#: Words that make a key a CLAUSE rather than a slot name. A slot is a thing you
#: have; these introduce a proposition about circumstances.
CLAUSE_MARKERS = {"whenever", "when", "because", "since", "while", "after",
                  "before", "unless", "although", "though", "if", "that",
                  "ache", "aches", "hurt", "hurts", "feel", "feels", "rolling"}


def load() -> List[Dict]:
    return [json.loads(l) for l in CORPUS.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def main() -> None:
    rows = load()
    print("=" * 78)
    print("EXTRACTION FAULTS — what aliasing cannot fix")
    print("=" * 78)
    print(f"corpus: {len(rows)} turns")

    parsed: List[Tuple[str, str, str, str]] = []     # (type, text, key, value)
    for r in rows:
        op = cascade.rule_predict({"text": r["text"], "context": {}})
        if op.get("op") == "observe" and op.get("key") and op.get("value"):
            parsed.append((r["type"], r["text"], str(op["key"]), str(op["value"])))

    print(f"parsed as observe: {len(parsed)} ({len(parsed)/len(rows):.1%})")
    from_chat = sum(1 for t, *_ in parsed if t == "chat")
    print(f"  of which the generator labelled CHAT, not fact: {from_chat}"
          f"  <- admitted non-facts")

    # ---------------------------------------------------------- clause-as-key
    clause = [p for p in parsed
              if set(re.findall(r"[a-z']+", p[2].lower())) & CLAUSE_MARKERS
              or len(p[2].split()) >= 5]
    print()
    print("-" * 78)
    print(f"CLASS 1 · CLAUSE-AS-KEY — {len(clause)} of {len(parsed)} "
          f"({len(clause)/max(len(parsed),1):.1%} of parsed)")
    print("-" * 78)
    for _t, text, key, value in clause[:12]:
        print(f"  {text!r}")
        print(f"      key={key!r}  value={value!r}")

    # ------------------------------------------------------------- boundary
    long_val = [p for p in parsed if len(p[3].split()) >= 5]
    print()
    print("-" * 78)
    print(f"CLASS 2 · OVERLONG VALUE (extent failure) — {len(long_val)} of "
          f"{len(parsed)} ({len(long_val)/max(len(parsed),1):.1%})")
    print("-" * 78)
    for _t, text, key, value in long_val[:12]:
        print(f"  {text!r}")
        print(f"      key={key!r}  value={value!r}")

    # ------------------------------------------------- the "I live" family
    live = [p for p in parsed if re.search(r"\bi live\b|\bi'm from\b|\bi am from\b",
                                           p[1].lower())]
    print()
    print("-" * 78)
    print(f'CLASS 2a · THE "I live…" FAMILY — {len(live)} turns, all keyed alike')
    print("-" * 78)
    for _t, text, key, value in live[:14]:
        flag = "  <- dwelling, not a city" if len(value.split()) >= 4 else ""
        print(f"  key={key:<8} value={value!r}{flag}")
        print(f"      from: {text!r}")

    # -------------------------------------------------------------- summary
    print()
    print("-" * 78)
    print("SHAPE OF WHAT GETS STORED")
    print("-" * 78)
    kl = Counter(len(p[2].split()) for p in parsed)
    vl = Counter(len(p[3].split()) for p in parsed)
    print("  key length (words) :", dict(sorted(kl.items())))
    print("  value length (words):", dict(sorted(vl.items())))
    suspect = {p[1] for p in clause} | {p[1] for p in long_val}
    print()
    print(f"  turns parsed              : {len(parsed)}")
    print(f"  structurally suspect      : {len(suspect)} "
          f"({len(suspect)/max(len(parsed),1):.1%})")
    print(f"  plausibly clean           : {len(parsed) - len(suspect)} "
          f"({1 - len(suspect)/max(len(parsed),1):.1%})")


if __name__ == "__main__":
    main()
