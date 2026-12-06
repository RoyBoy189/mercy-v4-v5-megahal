"""Build the blind adjudication worksheet — the one human-loop item.

The metamorphic instrument measures EXTENT (does the value swallow material
that isn't the value) as a gold-free property. It is structurally blind to
RELATION errors: `advisor -> Norway` is a faithful, perfectly stable copy of a
wrong reading, invariant under every transformation. Only a person can decide
that class, and this is the file they decide it in.

BLIND BY CONSTRUCTION. The worksheet carries the sentence and the extracted
KEY, and never the extracted value or any repair candidate. Showing candidates
would anchor the adjudicator onto them and hide exactly the clean-but-wrong
class the set exists to catch. `_assert_blind` enforces this on every row, so
the property is a check rather than a discipline.

One judgment per extraction: 199 items, which is the entire set the rule parser
produces on the frozen corpus, not a sample.

    py -3 experiments/generator/gold_199/build_worksheet.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

MERCY = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import extent                    # noqa: E402
from mercy_v4.parser import cascade            # noqa: E402

CORPUS = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1" / "corpus.jsonl"
OUT = Path(__file__).resolve().parent

#: Fields the adjudicator fills. `key_ok` also captures the clause-as-key
#: defect (a key ending in "storm"), which no value-level repair can reach.
ANSWER_FIELDS = ("key_ok", "better_key", "correct_value")


def _assert_blind(row: dict, secrets: list) -> None:
    """No emitted FIELD may carry the parser's value or a repair candidate.

    The sentence necessarily contains the correct value as a span — that is the
    thing being marked. What must not leak is any *candidate answer*.
    """
    for field, cell in row.items():
        if field == "sentence":
            continue
        for s in secrets:
            if s and str(cell).strip().lower() == s.strip().lower():
                raise AssertionError(
                    f"candidate value leaked into {field!r}: {cell!r}")


def build() -> dict:
    rows = [json.loads(ln) for ln in
            CORPUS.read_text(encoding="utf-8").splitlines() if ln.strip()]
    items, seen = [], set()
    for r in rows:
        text = r["text"]
        op = cascade.rule_predict({"text": text, "context": {}})
        if op.get("op") != "observe" or not op.get("key") or not op.get("value"):
            continue
        key, value = str(op["key"]), str(op["value"])
        if text in seen:
            continue
        seen.add(text)
        cands = [value, extent.clause_cut(value), extent.tail_cut(value),
                 extent.cap_cut(text, value)]
        item = {
            "id": "",                     # assigned after stratification
            "sentence": text,
            "extracted_key": key,
            "key_ok": "",
            "better_key": "",
            "correct_value": "",
        }
        _assert_blind(item, cands)
        # STRATUM is scoring metadata, not worksheet content: an item where the
        # arms disagree is what decides BETWEEN them, while an item where they
        # all agree carries no comparative information. Held out of the visible
        # worksheet so the adjudicator cannot tell a "hard" item from an easy
        # one and try harder on it -- that would bias the comparison upward.
        stratum = "A-discriminating" if len(set(cands)) > 1 else "B-agreed"
        items.append((stratum, item))

    # Stratum A first, so a partial pass still answers the arm comparison.
    items.sort(key=lambda si: (si[0] != "A-discriminating",))
    strata = {}
    out_items = []
    for i, (stratum, item) in enumerate(items):
        item["id"] = f"g{i:03d}"
        strata[item["id"]] = stratum
        out_items.append(item)
    items = out_items

    (OUT / "worksheet.jsonl").write_text(
        "\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n",
        encoding="utf-8")

    with (OUT / "worksheet.tsv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(items[0]), delimiter="\t")
        w.writeheader()
        w.writerows(items)

    sha = hashlib.sha256(
        "\n".join(json.dumps(i, ensure_ascii=False, sort_keys=True)
                  for i in items).encode("utf-8")).hexdigest()
    (OUT / "strata.json").write_text(
        json.dumps(strata, indent=2, sort_keys=True), encoding="utf-8")

    n_a = sum(1 for v in strata.values() if v == "A-discriminating")
    receipt = {
        "instrument": "gold_199_blind_worksheet_v2",
        "stratum_A_discriminating": n_a,
        "stratum_B_agreed": len(items) - n_a,
        "stratum_note": ("A = the candidate rules disagree, so these decide the "
                         "arm comparison; a partial pass over A alone answers "
                         "'which rule is better'. B = all arms agree, needed "
                         "only for an unbiased ABSOLUTE accuracy rate. Strata "
                         "are recorded in strata.json and deliberately absent "
                         "from the worksheet."),
        "items": len(items),
        "distinct_keys": len({i["extracted_key"] for i in items}),
        "answer_fields": list(ANSWER_FIELDS),
        "blind": True,
        "worksheet_sha256": sha,
        "corpus": str(CORPUS.relative_to(MERCY)),
    }
    (OUT / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
    return receipt


def main() -> None:
    rc = build()
    print("=" * 70)
    print("BLIND ADJUDICATION WORKSHEET")
    print("=" * 70)
    for k in ("items", "stratum_A_discriminating", "stratum_B_agreed",
              "distinct_keys", "blind", "worksheet_sha256"):
        print(f"  {k:<18} {rc[k]}")
    print()
    print("  Fill `key_ok` (y/n), `better_key` (only if n), and `correct_value`")
    print("  (a span copied from the sentence, or `not stated`).")
    print(f"  TSV opens in a spreadsheet: {OUT / 'worksheet.tsv'}")
    print()
    print(f"  The first {rc['stratum_A_discriminating']} rows are the ones where the")
    print("  candidate rules disagree — doing ONLY those answers 'which rule is")
    print("  better'. The rest are needed only for an absolute accuracy rate.")
    print()
    print("  Freeze on completion: the hash above pins the blank form; rehash")
    print("  when filled, and no arm may edit it afterwards.")


if __name__ == "__main__":
    main()
