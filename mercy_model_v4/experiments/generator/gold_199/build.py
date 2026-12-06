"""The 199-item human adjudication — built blind, frozen, hashed.

Metamorphic catches EXTENT errors. It is structurally blind to RELATION errors
(`advisor -> Norway` is a faithful, perfectly stable copy of a wrong reading);
no property can decide that class, so a person must.

Protocol, designed against anchoring (handoff §4):

  * The worksheet carries ONLY the sentence and the extracted key. The
    candidate value is never written into the file — not hidden by discipline,
    omitted by construction. The parser is deterministic, so a scoring pass can
    recompute the candidate from the sentence; the adjudicator cannot see it,
    now or ever.
  * Two questions per item:
      1. Is the key reasonable?  yes / no -> better key
         (also captures the clause-as-key defect, e.g. a key ending in "storm")
      2. What is the correct value?  mark the span in the sentence, or "not stated"
  * Adjudicate ONCE; every arm is scored against the same file forever.
    Freeze and hash; neither arm may edit it after freezing.

    py -3 experiments/generator/gold_199/build.py          # build + freeze + hash
    py -3 experiments/generator/gold_199/build.py --render # render the blind sheet
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path
from typing import List

HOME = Path(__file__).resolve().parents[1]          # experiments/generator
sys.path.insert(0, str(HOME))
from metamorphic import extract                     # noqa: E402

GOLD = Path(__file__).resolve().parent
CORPUS = HOME / "out" / "cloud-corpus-v1" / "corpus.jsonl"
WORKSHEET = GOLD / "worksheet.jsonl"
SHEET = GOLD / "adjudicate_blind.txt"

#: The frozen corpus this pool derives from (matches the cloud receipt).
EXPECTED_CORPUS_SHA = "32d5fefd068c3157dbfcabbd18af15343e10a97b2428ed499360f1d0594eae9d"


def pool() -> List[dict]:
    rows = [json.loads(ln) for ln in CORPUS.read_text(encoding="utf-8").splitlines()
            if ln.strip()]
    digest = hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    if digest != EXPECTED_CORPUS_SHA:
        sys.exit(f"corpus drift: {digest[:16]}… != frozen {EXPECTED_CORPUS_SHA[:16]}… — STOP")
    seen: dict = {}
    for r in rows:
        e = extract(r["text"])
        if e is None:
            continue
        key, _value = e
        # the value is discarded HERE — never written anywhere in this file set
        seen.setdefault(r["text"], {"key": key})
    return [{"id": i, **v} for i, v in enumerate(sorted(seen.items()), 1)
            for v in [{"sentence": v[0], "key": v[1]["key"]}]]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--render", action="store_true",
                    help="render the blind adjudication sheet (worksheet must exist)")
    args = ap.parse_args()

    items = pool()
    keys = sorted({it["key"] for it in items})
    print(f"pool: {len(items)} sentences, {len(keys)} distinct keys")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    manifest = {
        "built": stamp,
        "corpus_sha256": EXPECTED_CORPUS_SHA,
        "items": len(items),
        "distinct_keys": len(keys),
        "seed": args.seed,
        "blind_by_construction": "worksheet carries sentence+key only; candidates "
                                 "are recomputed at scoring time, never stored",
    }

    if args.render:
        rng = random.Random(args.seed)
        order = list(range(1, len(items) + 1))
        rng.shuffle(order)
        lines = [
            "BLIND ADJUDICATION — extraction line, handoff §4",
            "=" * 70,
            "For each item answer BOTH questions on the lines provided, then",
            "transcribe answers into gold/adjudications.jsonl. Adjudicate ONCE;",
            "the file is frozen and hashed after the last item.",
            "",
        ]
        for n in order:
            it = next(x for x in items if x["id"] == n)
            lines += [
                f"### {it['id']:03d}",
                it["sentence"],
                f"key: {it['key']}",
                "1. key reasonable? (y / n: better key = ____________)",
                "2. correct value (copy the span from the sentence, or 'not stated'):",
                "",
            ]
        SHEET.write_text("\n".join(lines), encoding="utf-8")
        print(f"blind sheet: {SHEET}  (no candidate values exist in this tree)")
        return

    rng = random.Random(args.seed)
    rng.shuffle(items)
    for i, it in enumerate(items, 1):
        it["order"] = i
    items.sort(key=lambda x: x["order"])
    blob = "".join(json.dumps(it, ensure_ascii=False, sort_keys=True) + "\n"
                   for it in items)
    WORKSHEET.write_text(blob, encoding="utf-8")
    sha = hashlib.sha256(WORKSHEET.read_bytes()).hexdigest()
    manifest["worksheet_sha256"] = sha
    (GOLD / "worksheet.manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"worksheet: {WORKSHEET}")
    print(f"frozen sha256: {sha}")
    print(f"manifest : {GOLD / 'worksheet.manifest.json'}")


if __name__ == "__main__":
    main()
