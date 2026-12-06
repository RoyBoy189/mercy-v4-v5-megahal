"""CENSUS score — the fact census, joined.

Move A (2026-09-19). Sample: `out/census-20260919T024734Z/census_sheet.jsonl`
(deterministic hash draw, 75/corpus). Adjudication: `census_sheet.filled.jsonl`
— hand-filled, BLIND to Mercy's verdicts (sheet carries no act field).

Joins each row to the partner turn's recorded `ops` in the day log and asks,
for the turns the adjudicator marked as carrying a speaker fact:

  - did Mercy write ANY user belief on that turn?
  - did it write a belief whose value shares a content TOKEN with the
    adjudicated value(s)? (token-level, not substring — house rule)
  - same for key.

Also reports the FP-A predictions frozen in the plan conversation:
  FP-A1  recoverable facts < 25% of turns      (adjudicator: fraction true)
  FP-A2  errors concentrate in the verb shape  (capture rate by shape)
  FP-A3  capture of key-in-text facts >= 80%   (TR0 strict-recall 1.000 claim)

Non-adaptive. Receipt: out/census-<ts>-scored/receipt.json
"""
import json
import glob
import os
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
SHEET_DIR = HERE / "out" / "census-20260919T024734Z"

ROOTS = {
    "llama": MERCY / "runs" / "mirror-20260913T042916Z",
    "cloud": Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1]),
}

WORDS = lambda s: set(t.strip(".,!?;:'\"") for t in s.lower().split() if t)


def main():
    sheet = [json.loads(l) for l in open(SHEET_DIR / "census_sheet.jsonl", encoding="utf-8")]
    filled = [json.loads(l) for l in open(SHEET_DIR / "census_sheet.filled.jsonl", encoding="utf-8")]
    assert len(sheet) == len(filled)

    # index ops by (corpus, cell, day, turn)
    ops_map = {}
    for corpus, root in ROOTS.items():
        for p in glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl")):
            cell = os.path.relpath(os.path.dirname(p), str(root)).replace("\\", "/")
            for line in open(p, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "them" in r:
                    ops_map[(corpus, cell, r.get("day"), r.get("turn"))] = \
                        (r.get("act"), r.get("ops") or {})

    rows = []
    for s, f in zip(sheet, filled):
        k = (s["corpus"], s["cell"], s["day"], s["turn"])
        assert (k == (f["corpus"], f["cell"], f["day"], f["turn"])), k
        act, ops = ops_map.get(k, (None, {}))
        rows.append({**f, "text": s["text"], "mercy_act": act,
                     "mercy_ops": ops})

    n_fact = sum(1 for r in rows if r["speaker_fact"])
    by_shape = {}
    cap_key = cap_val = cap_both = 0
    wrote_anything_on_fact_turn = 0
    examples_miss, examples_hit = [], []
    for r in rows:
        if not r["speaker_fact"]:
            continue
        sh = r["shape"]
        by_shape.setdefault(sh, {"n": 0, "captured": 0})
        by_shape[sh]["n"] += 1
        ops = r["mercy_ops"] or {}
        mk, mv = str(ops.get("key") or "").lower(), str(ops.get("value") or "").lower()
        wrote = ops.get("op") == "observe" or r["mercy_act"] in (
            "commit_active_new", "supersede_active")
        if wrote:
            wrote_anything_on_fact_turn += 1
        hit_k = any(mk and mk in str(k0).lower() or str(k0).lower() in mk and mk
                    for k0, _ in r["pairs"]) if mk else False
        hit_v = False
        for _k, v in r["pairs"]:
            vt = WORDS(v)
            if vt and WORDS(mv) & vt:
                hit_v = True
        cap_both += bool(hit_k and hit_v)
        cap_key += bool(hit_k)
        cap_val += bool(hit_v)
        if hit_k and hit_v:
            by_shape[sh]["captured"] += 1
            if len(examples_hit) < 8:
                examples_hit.append(r["text"])
        elif len(examples_miss) < 12:
            examples_miss.append(("%r  had %s  mercy-act=%s mercy-wrote=%r:%r"
                                  % (r["text"][:50], r["pairs"], r["mercy_act"],
                                     mk or None, mv or None)))

    fact_turns = [r for r in rows if r["speaker_fact"]]
    key_in_text = [r for r in fact_turns if r["key_in_text"]]
    kit_captured = 0
    for r in key_in_text:
        ops = r["mercy_ops"] or {}
        mk, mv = str(ops.get("key") or "").lower(), str(ops.get("value") or "").lower()
        ok = False
        for kk, vv in r["pairs"]:
            if WORDS(vv) & WORDS(mv):
                ok = True
        kit_captured += ok

    out = {
        "n_turns": len(rows),
        "n_fact_turns": n_fact,
        "fact_share": round(n_fact / len(rows), 4),
        "by_shape": by_shape,
        "on_fact_turns": {
            "mercy_wrote_anything": wrote_anything_on_fact_turn,
            "key_match": cap_key, "value_token_match": cap_val,
            "key_and_value": cap_both,
        },
        "key_in_text_facts": {"n": len(key_in_text), "value_captured": kit_captured},
        "predictions": {
            "FP-A1 (fact share < 0.25)": "BROKEN" if n_fact / len(rows) >= 0.25 else "HELD",
            "FP-A3 (key-in-text capture >= 0.80)": (
                "HELD" if key_in_text and kit_captured / len(key_in_text) >= 0.8
                else "BROKEN" if key_in_text else "n=0"),
        },
        "examples_missed": examples_miss,
        "examples_captured": examples_hit,
    }

    print("=" * 78)
    print("CENSUS — %d turns, %d fact-bearing (%.1f%%)"
          % (len(rows), n_fact, 100 * n_fact / len(rows)))
    print("=" * 78)
    print("  by shape:")
    for sh, d in sorted(by_shape.items()):
        print("    %-10s n=%2d  captured %2d  (%.0f%%)"
              % (sh, d["n"], d["captured"], 100 * d["captured"] / d["n"]))
    print("  on the %d fact turns:" % n_fact)
    print("    Mercy wrote ANY belief:      %d" % wrote_anything_on_fact_turn)
    print("    key matched:                 %d" % cap_key)
    print("    value token matched:         %d" % cap_val)
    print("    BOTH (a real capture):       %d" % cap_both)
    print("  key-in-text facts: n=%d, value captured %d (%.0f%%)"
          % (len(key_in_text), kit_captured,
             100 * kit_captured / max(len(key_in_text), 1)))
    print()
    print("  FP-A1 (fact share < 25%%):  %s  (%.1f%%)"
          % (out["predictions"]["FP-A1 (fact share < 0.25)"],
             100 * n_fact / len(rows)))
    print("  FP-A3 (key-in-text capture >= 80%%): %s"
          % out["predictions"]["FP-A3 (key-in-text capture >= 0.80)"])
    print()
    print("  misses (sample):")
    for m in examples_miss:
        print("   ", m[:110])

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    d = HERE / "out" / ("census-%s-scored" % stamp)
    d.mkdir(parents=True, exist_ok=True)
    (d / "receipt.json").write_text(json.dumps(out, indent=2, default=str),
                                    encoding="utf-8")
    print("\nreceipt: %s" % (d / "receipt.json"))


if __name__ == "__main__":
    main()
