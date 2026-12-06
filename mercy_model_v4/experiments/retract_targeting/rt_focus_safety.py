"""The gate for the `^no ...` focus-pattern change. Run BEFORE recommending it.

`perception.FOCUS_PATTERNS` is read by BOTH `agent.py:564` and the parser gate's rule
baseline `parser/rule_backend.py:104`, and `parser/corpus_build.py:188-202` vets
paraphrase candidates by rule parse-back — so a pattern edit can move a frozen battery
hash. RT-e (the cue change) failed exactly this gate; do not skip it.

Compares `focus_assertion(text, key)` under the shipped patterns and under the variant
where the `^no` alternative REQUIRES the copula, over every text in every corpus file.

    py -3 experiments/retract_targeting/rt_focus_safety.py

REQUIRED: 0 flips. Pure read; `src/mercy_v4/**` is never written.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import perception  # noqa: E402

from rt_cue_safety import corpus_files, texts_in  # noqa: E402

OUT_ROOT = HERE / "out"

SHIPPED = list(perception.FOCUS_PATTERNS)
REQUIRED = [((r"^no,?\s+(?:it'?s |it is |make it )(.+)$", f)
             if p.startswith(r"^no,?") else (p, f))
            for p, f in SHIPPED]

#: focus_assertion needs a focus key; the KEY it returns is just that argument echoed
#: back, so the only thing that can differ between variants is whether it fires and
#: what VALUE it captures. A fixed sentinel isolates that.
SENTINEL = "zzfocus"


def outcome(text, patterns):
    old = perception.FOCUS_PATTERNS
    perception.FOCUS_PATTERNS = patterns
    try:
        r = perception.focus_assertion(text, SENTINEL)
    finally:
        perception.FOCUS_PATTERNS = old
    return None if r is None else (r[1], r[2])


def main() -> int:
    per_file, rows_t, flips_t, flip_rows = [], 0, 0, []
    for p in corpus_files():
        rows = flips = 0
        for field, text, row in texts_in(p):
            rows += 1
            a, b = outcome(text, SHIPPED), outcome(text, REQUIRED)
            if a != b:
                flips += 1
                flip_rows.append({"file": p.name, "text": text, "shipped": a,
                                  "required": b, "gold_op": row.get("gold_op"),
                                  "id": row.get("id")})
        rows_t += rows
        flips_t += flips
        per_file.append({"file": p.name, "rows": rows, "flips": flips})

    print("=" * 78)
    print("RT-f   `^no ...` focus-pattern corpus safety gate")
    print("=" * 78)
    print("  shipped : %s" % [p for p, _ in SHIPPED if p.startswith("^no")][0])
    print("  required: %s" % [p for p, _ in REQUIRED if p.startswith("^no")][0])
    print()
    print("  %-46s %8s %7s" % ("file", "rows", "flips"))
    print("  " + "-" * 63)
    for r in per_file:
        print("  %-46s %8d %7d%s"
              % (r["file"], r["rows"], r["flips"], "" if not r["flips"] else "   <<< FLIP"))
    print("  " + "-" * 63)
    print("  %-46s %8d %7d" % ("TOTAL", rows_t, flips_t))
    print()
    if flip_rows:
        print("  FLIPPED ROWS:")
        for r in flip_rows[:30]:
            print("    %-30s %-13s %r" % (r["file"], r["gold_op"], r["text"][:46]))
            print("       shipped -> %s" % (r["shipped"],))
            print("       required-> %s" % (r["required"],))
        print()

    ok = flips_t == 0
    print("  RT-f  0 flips across every battery and paraphrase pool   %s   %d flips"
          % ("HELD" if ok else "BROKEN", flips_t))
    if not ok:
        print("  GATE NOT CLEAR — do not recommend this change as-is.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("rt-focus-safety-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "RT_focus_pattern_corpus_safety",
        "rows": rows_t, "flips": flips_t, "per_file": per_file,
        "flip_rows": flip_rows, "scored": {"RT-f": ok},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
