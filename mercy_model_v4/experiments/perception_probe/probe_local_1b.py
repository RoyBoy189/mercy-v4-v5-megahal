"""Feasibility probe: can llama3.2:1b serve as the perception surface?

Frozen criteria (stated before running, 2026-08-23):
    (a) parsed-key precision >= 0.50
    (b) coverage >= 2x rule-parser coverage (~9% -> >=18%)
    (c) hallucinated-value rate <= 0.10 (value span not derivable from text)
on a seeded n>=60 sample of unpinned.jsonl. Zero-shot JSON extraction,
temperature 0. Rule-parser baseline computed on the same rows.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))

from mercy_v4 import perception as P                    # noqa: E402
from mercy_v4.parser import cascade                     # noqa: E402
from mercy_v4.parser.paraphrase import _ollama_generate  # noqa: E402

ROWS_PATH = REPO / "experiments" / "normalisation" / "unpinned.jsonl"
N = 60
SEED = 20260823
MODEL = "llama3.2:1b"

import argparse

_ap = argparse.ArgumentParser()
_ap.add_argument("--model", default=MODEL)
_ap.add_argument("--limit", type=int, default=N)
_args, _ = ap_parse = _ap.parse_known_args()
MODEL = _args.model
N = _args.limit

SYSTEM = """Extract the durable personal fact from the user utterance.
Return ONE line of JSON only:
{"key":"<short attribute noun phrase like 'favorite color'>","value":"<the value>"}
If the utterance contains no durable personal fact, return exactly
{"abstain":true}
Rules: key is a category ("favorite movie"), never the entity itself;
value should be quoted from or clearly derivable from the text."""

FEWSHOT = """Examples:
TEXT: I'm obsessed with The Roots.
{"key":"favorite band","value":"The Roots"}
TEXT: What's the weather tomorrow?
{"abstain":true}
TEXT: My commute is basically just a walk around the block.
{"key":"commute","value":"walk around the block"}

TEXT: """


def main() -> int:
    rows = [json.loads(l) for l in ROWS_PATH.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    rng_rows = rows[:]  # deterministic slice: first N after seed shuffle
    import random
    random.Random(SEED).shuffle(rng_rows)
    sample = rng_rows[:N]

    res = defaultdict(int)
    details = []
    for i, row in enumerate(sample):
        text = row["text"]
        raw = _ollama_generate(MODEL, FEWSHOT + text, temperature=0.0)
        raw_line = raw.strip().splitlines()[0] if raw.strip() else ""
        try:
            obj = json.loads(raw_line[raw_line.index("{"):
                                      raw_line.rindex("}") + 1])
        except (ValueError, json.JSONDecodeError):
            obj = {"abstain": True}
        p_rule = cascade.rule_predict({"text": text, "context": None})
        rule_hit = p_rule.get("op") == "observe"

        rec = {"i": i, "text": text, "gold_key": row["key"],
               "gold_value": row["value"], "raw": raw_line[:120],
               "rule_hit": rule_hit}
        if obj.get("abstain"):
            res["abstain"] += 1
            rec["verdict"] = "abstain"
        elif "key" in obj and "value" in obj:
            res["parsed"] += 1
            k_ok = P.canonical_key(obj["key"]) == P.canonical_key(row["key"])
            v_ok = P.canonical_key(obj["value"]) == \
                P.canonical_key(row["value"])
            val_in_text = obj["value"].lower() in text.lower()
            res["key_correct"] += int(k_ok)
            res["value_correct"] += int(v_ok)
            res["value_in_text"] += int(val_in_text)
            res["both_correct"] += int(k_ok and v_ok)
            rec.update({"verdict": "parsed", "key": obj["key"],
                        "value": obj["value"], "key_ok": k_ok,
                        "value_ok": v_ok, "val_in_text": val_in_text})
        else:
            res["malformed"] += 1
            rec["verdict"] = "malformed"
        details.append(rec)

    parsed = max(1, res["parsed"])
    out = {
        "n": len(sample),
        "model": MODEL,
        "counts": dict(res),
        "coverage": res["parsed"] / len(sample),
        "rule_coverage_baseline": sum(
            1 for d in details if d.get("rule_hit")) / len(sample),
        "key_precision": res["key_correct"] / parsed,
        "value_precision": res["value_correct"] / parsed,
        "halluc_value_rate": 1 - (res["value_in_text"] / parsed),
        "end_to_end_accuracy": res["both_correct"] / len(sample),
    }
    print(json.dumps(out, indent=2))
    for d in details[:12]:
        print(json.dumps(d)[:200])

    gates = {
        "a_key_prec_ge_050": out["key_precision"] >= 0.50,
        "b_coverage_ge_2x_rules":
            out["coverage"] >= 2 * out["rule_coverage_baseline"],
        "c_halluc_le_010": out["halluc_value_rate"] <= 0.10,
    }
    print("\nPROBE GATES:")
    for k, ok in gates.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {k}")
    verdict = f"{MODEL} SUFFICES (provisional)" if all(gates.values()) \
        else f"{MODEL} DOES NOT SUFFICE"
    print(f"VERDICT: {verdict}")

    OUTDIR = REPO / "experiments" / "perception_probe"
    OUTDIR.mkdir(parents=True, exist_ok=True)
    safe = MODEL.replace(":", "_").replace("/", "_")
    (OUTDIR / f"probe_{safe}_{len(sample)}.json").write_text(
        json.dumps({"gates": gates, "verdict": verdict, "metrics": out,
                    "details": details}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
