"""Forensics for the §17 LongMemEval-KU result (v4 -0.022 F1 vs LWW).

Classifies every v4/LWW divergence using the cached extraction stream:
  CLEAN-EQUAL  — v4 kept the FIRST same-key value, LWW the LAST, all
                 same-key observes share one strength class (strict-
                 hysteresis signature)
  STRENGTH-UPD — a correction-weighted later observe exists; both arms
                 should agree -> indicates extractor/key noise
  RIVAL-KEYS   — multiple DISTINCT values compete under the query key
                 (extractor key collision across topics)
  OTHER        — anything else
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from util import load_jsonl  # noqa: E402

BENCH = REPO / "experiments" / "benchmark"


def main() -> int:
    subset = load_jsonl(BENCH / "data" / "knowledge_update.jsonl")
    cache = {r["question_id"]: r
             for r in load_jsonl(BENCH / "cache" / "extractions.jsonl")}
    results = json.loads((BENCH / "results.json").read_text(encoding="utf-8"))

    cls = defaultdict(int)
    details = []
    for pq in results["per_question"]:
        qid = pq["question_id"]
        if pq.get("missing_cache"):
            cls["missing_cache"] += 1
            continue
        rec = cache.get(qid, {})
        ops = [o for o in rec.get("history_ops", [])
               if o.get("op") == "observe"
               and o.get("key") == pq.get("query_key")]
        values_in_order = [o.get("value") for o in ops]
        strengths = [o.get("strength", "confirmed") for o in ops]
        distinct = sorted(set(values_in_order))
        v4em, lwwem = pq["v4_em"], pq["lww_em"]
        if v4em == lwwem:
            kind = "agree"
        elif not v4em and lwwem:
            kind = "v4_wrong_lww_right"
            if len(distinct) >= 2 and len(strengths) >= 2 \
                    and len(set(strengths)) == 1 \
                    and pq["v4_pred"] == values_in_order[0] \
                    and pq["lww_pred"] == values_in_order[-1]:
                kind += ":CLEAN-EQUAL"
            elif "correction" in strengths:
                kind += ":STRENGTH-UPD-LOST"
            else:
                kind += ":RIVAL-OR-OTHER"
        elif v4em and not lwwem:
            kind = "v4_right_lww_wrong"
        else:
            kind = "both_wrong"
        cls[kind.split(":")[0]] += 1
        if ":" in kind:
            cls[kind.split(":", 1)[1].split("-")[0] if False else kind] += 0
            cls[kind] += 1
        if kind != "agree":
            details.append({
                "qid": qid, "kind": kind, "query_key": pq.get("query_key"),
                "values_in_order": values_in_order,
                "strengths": strengths, "gold": pq["gold"],
                "v4": pq["v4_pred"], "lww": pq["lww_pred"],
            })

    print(json.dumps({"classes": dict(cls)}, indent=2))
    print("\nDIVERGENT DETAILS:")
    for d in details:
        print(json.dumps(d, ensure_ascii=False)[:280])

    out = BENCH / "diagnosis_ku.json"
    out.write_text(json.dumps({"classes": dict(cls), "details": details},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
