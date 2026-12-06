"""PHASE5 perception-surface gate runner (charter frozen 2026-08-23).

Five anti-template gates. Model: gpt-oss:20b-cloud, temperature 0.
Writes results.json + prints failure-first summary.

    py -3 experiments\\perception_surface\\run_gates.py [--quick]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import perception as P  # noqa: E402
from mercy_v4.parser.paraphrase import _ollama_generate  # noqa: E402

BATTERIES = REPO / "parser_corpus" / "v1" / "batteries"
OUT = Path(__file__).resolve().parent / "out"
MODEL = "gpt-oss:20b-cloud"
GEN_MODEL = "gemma4:31b-cloud"

SYSTEM_V2P = """You are the perception surface of a memory system. Extract the
durable personal fact from the user utterance so it can be stored.

A KEY is a durable attribute ("favorite movie", "hometown", "wake up time")
-- a category that could be updated later. A VALUE is what fills it. Keys
are never titles, names, or the value itself.

Return ONE line of JSON only:
{"key":"<attribute>","value":"<the value>"}
If the utterance contains no durable personal fact about the speaker,
return exactly {"abstain":true}
The value should be quoted from or clearly derivable from the text."""

SESSION_TMPL = """
SESSION STATE (already-known attributes for this speaker; use these key
names when they match):
{anchors}
TEXT: {text}"""

FEWSHOT = """Examples:
TEXT: I'm obsessed with The Roots.
{"key":"favorite band","value":"The Roots"}
TEXT: What's the weather tomorrow?
{"abstain":true}

"""


def jw(a: str, b: str) -> float:
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if not la or not lb:
        return 0.0
    md = max(la, lb) // 2 - 1
    md = md if md > 0 else 0
    ma = [False] * la
    mb = [False] * lb
    m = 0
    for i in range(la):
        lo, hi = max(0, i - md), min(i + md + 1, lb)
        for j in range(lo, hi):
            if not mb[j] and a[i] == b[j]:
                ma[i] = mb[j] = True
                m += 1
                break
    if not m:
        return 0.0
    k = t = 0
    for i in range(la):
        if ma[i]:
            while not mb[k]:
                k += 1
            if a[i] != b[k]:
                t += 1
            k += 1
    jaro = (m / la + m / lb + (m - t / 2) / m) / 3.0
    pre = 0
    for x, y in zip(a[:4], b[:4], strict=False):
        if x == y:
            pre += 1
        else:
            break
    return jaro + pre * 0.1 * (1 - jaro)


def call(text: str, anchors: list[dict] | None = None) -> dict:
    prompt = SYSTEM_V2P + "\n\n" + FEWSHOT
    if anchors:
        lines = "\n".join(f"- {a['key']}" for a in anchors)
        prompt += SESSION_TMPL.format(anchors=lines, text=text)
    else:
        prompt += "TEXT: " + text
    raw = _ollama_generate(MODEL, prompt, temperature=0.0)
    try:
        raw_line = raw.strip().splitlines()[0] if raw.strip() else ""
        obj = json.loads(raw_line[raw_line.index("{"):
                                  raw_line.rindex("}") + 1])
        if obj.get("abstain") is True:
            return {"decision": "abstain", "raw": raw_line}
        if isinstance(obj.get("key"), str) and isinstance(obj.get("value"), str):
            return {"decision": "observe",
                    "key": P.canonical_key(obj["key"]),
                    "value_raw": obj["value"],
                    "value": P.canonical_key(obj["value"]),
                    "raw": raw_line}
    except (ValueError, json.JSONDecodeError):
        pass
    return {"decision": "malformed", "raw": (raw or "")[:160]}


def em(v: dict, gold_key: str, gold_value: str) -> bool:
    if v["decision"] != "observe":
        return False
    return v["key"] == P.canonical_key(gold_key) and \
        v["value"] == P.canonical_key(gold_value)


def load_batt(name: str) -> list[dict]:
    p = BATTERIES / name
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def sample(rows: list[dict], n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    idx = sorted(rng.sample(range(len(rows)), min(n, len(rows))))
    return [rows[i] for i in idx]


# ------------------------------------------------------------------ G1
def g1(quick: bool) -> dict:
    rows = load_batt("b2_paraphrase_holdout.jsonl")
    sub = sample(rows, 30 if quick else 150, 20260823)
    rule_em = []
    llm_em = 0
    details = []
    for r in sub:
        gf = r["gold_fields"]
        ctx = r.get("context") or {}
        anchors = ([{"key": ctx["focus_key"]}] if ctx.get("focus_key")
                   else []) + ([{"key": ctx["awaiting_value_for"]}]
                               if ctx.get("awaiting_value_for") else [])
        v = call(r["text"], anchors or None)
        ok = em(v, gf["key"], gf["value"])
        llm_em += int(ok)
        rok = (P.canonical_key(cascade_rule(r)) ==
               P.canonical_key(gf["key"]) and
               P.canonical_key(cascade_rule_val(r)) ==
               P.canonical_key(gf["value"]))
        rule_em.append(int(rok))
        details.append({"id": r["id"], "ok": ok, "rule_ok": rok})
    n = len(sub)
    return {"n": n, "llm_e2e": llm_em / n,
            "rule_e2e": sum(rule_em) / n,
            "gate_pass": (llm_em / n) >= 0.30 and
                         (llm_em / n) >= 2 * (sum(rule_em) / n),
            "details": details}


def cascade_rule(r):
    p = cascade_predict(r)
    return p.get("key") or ""


def cascade_rule_val(r):
    p = cascade_predict(r)
    return p.get("value") or ""


def cascade_predict(r):
    from mercy_v4.parser import cascade
    return cascade.rule_predict({"text": r["text"], "context":
                                 r.get("context")})


# ------------------------------------------------------------------ G2
def summarize_families(details: list[dict]) -> dict[str, str]:
    """Summarize the already-filtered rows without re-zipping source input."""
    by_fam = defaultdict(lambda: [0, 0])
    for detail in details:
        prefix = detail["family"].split(".")[0]
        by_fam[prefix][0] += int(detail["ok"])
        by_fam[prefix][1] += 1
    return {key: f"{value[0]}/{value[1]}" for key, value in by_fam.items()}


def g2(quick: bool) -> dict:
    rows = load_batt("b4_unseen_key.jsonl")
    sub = sample(rows, 40 if quick else 100, 20260823)
    hit = 0
    details = []
    for r in sub:
        gf = r["gold_fields"]
        if r.get("gold_op") != "observe" or not gf.get("value"):
            continue
        ctx = r.get("context") or {}
        anchors = ([{"key": ctx["focus_key"]}] if ctx.get("focus_key")
                   else []) + ([{"key": ctx["awaiting_value_for"]}]
                               if ctx.get("awaiting_value_for") else [])
        v = call(r["text"], anchors or None)
        ok = em(v, gf["key"], gf["value"])
        hit += int(ok)
        details.append({"id": r["id"], "ok": ok, "family": r["family"]})
    n = len(details)
    return {"n": n, "e2e": hit / n,
            "gate_pass": (hit / n) >= 0.50,
            "by_family_prefix": summarize_families(details),
            "details": details}


# ------------------------------------------------------------------ G3
G3_SOURCE = None  # filled from unpinned probe correct rows


def _load_unpinned_correct():
    """Rows from today's probe with both_correct=True."""
    probes = sorted((REPO / "experiments" / "perception_probe")
                    .glob("probe_gpt_oss_20b_cloud_*.json"))
    if not probes:
        return []
    data = json.loads(probes[-1].read_text(encoding="utf-8"))
    return [d for d in data["details"] if d.get("both_correct")]


def g3(quick: bool) -> dict:
    src = _load_unpinned_correct()
    rng = random.Random(20260823)
    rng.shuffle(src)
    src = src[:8 if quick else 30]
    retained = 0
    attempted = 0
    details = []
    for d in src:
        text = d["text"]
        gen_prompt = (
            "Rewrite this utterance preserving its meaning EXACTLY but with "
            "a completely different sentence structure and word choices "
            "(synonyms fine). Do not add or drop information.\n\n"
            f"UTTERANCE: {text}\n\n"
            'Reply with ONE line of JSON only: {"paraphrase":"..."}')
        raw = _ollama_generate(GEN_MODEL, gen_prompt, temperature=0.9)
        try:
            # Amendment A: strip fences/prose, then brace-extract
            cleaned = raw.replace("```", "").strip()
            obj = json.loads(cleaned[cleaned.index("{"):
                                     cleaned.rindex("}") + 1])
            para = (obj.get("paraphrase") or "").strip()
            if not para:
                continue
        except (ValueError, KeyError, json.JSONDecodeError):
            continue
        v = call(para)
        ok = em(v, d["gold_key"], d["gold_value"])
        attempted += 1
        retained += int(ok)
        details.append({"orig": text, "para": para, "retained": ok})
    rate = retained / attempted if attempted else 0.0
    return {"attempted": attempted, "retained": retained,
            "retention": rate, "gate_pass": rate >= 0.60 and
            attempted >= (5 if quick else 15),
            "details": details}


# ------------------------------------------------------------------ G4
COMPOUND_FIXTURES = [
    ("Scratch the latte plan -- I've switched to black coffee, no sugar.",
     "coffee", "black"),
    ("Jogging's out; these days I swim laps every morning.",
     "exercise", "swimming"),
    ("The Dispossessed is the book I keep recommending to everyone.",
     "favorite book", "the dispossessed"),
    ("Sushi's my go-to whenever I can afford it.", "favorite food", "sushi"),
    ("Autumn, definitely. Best season by a mile.", "favorite season",
     "autumn"),
    ("Fine, I admit it -- my place is wall-to-wall vinyl records.",
     "hobby", "vinyl records"),
    ("Loud synthesizers are my instrument of choice, always have been.",
     "instrument", "synthesizer"),
    ("Tulips are hands-down my favorite flower.", "favorite flower",
     "tulips"),
    ("I share the flat with two cats, Miso and Pickle.", "pet", "cats"),
    ("Rugby's been my sport since school.", "sport", "rugby"),
    ("I bike over the bridge every day to get to work.", "commute", "bike"),
    ("Ramen's the one dish I can actually cook well.", "dish", "ramen"),
    ("Whisky sour, please. It's the only drink I ever order.", "drink",
     "whisky sour"),
    ("Le Guin is the only author I reread.", "author", "le guin"),
    ("We settled in Portugal last spring and we're staying.", "country",
     "portugal"),
    ("I keep telling everyone my lucky number is seventeen.",
     "lucky number", "seventeen"),
    ("Opal's my birthstone -- October born, always known it.", "birthstone",
     "opal"),
    ("Chess puzzles before bed are how I unwind every night.", "hobby",
     "chess puzzles"),
    ("My ride is an old Vespa and I adore it.", "vehicle", "vespa"),
    ("It's tea for me every single morning, never coffee.", "drink", "tea"),
]


def em_superset(v: dict, gold_key: str, gold_value: str) -> bool:
    """Amendment A scoring: key must match canonically (semantic-sibling
    keys stay visible failures); value scores correct on exact OR
    containment either direction (extraction may be more precise than
    the declaration)."""
    if v["decision"] != "observe":
        return False
    if v["key"] != P.canonical_key(gold_key):
        return False
    g = P.canonical_key(gold_value)
    c = v["value"]
    return bool(g) and (g in c or c in g)


def g4() -> dict:
    hit = 0
    details = []
    for text, key, val in COMPOUND_FIXTURES:
        v = call(text)
        ok = em_superset(v, key, val)
        hit += int(ok)
        details.append({"text": text, "got_key": v.get("key"),
                        "got_value": v.get("value"), "ok": ok})
    n = len(COMPOUND_FIXTURES)
    return {"n": n, "e2e": hit / n, "gate_pass": (hit / n) >= 0.40,
            "details": details}


# ------------------------------------------------------------------ G5
G5_GEN_PROMPT = """Produce ONE natural, casual utterance a person might say
stating a durable personal fact about themselves (their favorite something,
where they live, a pet they own, their job, an instrument they play...).

Requirements:
- Vary the structure WILDLY between utterances. Never use the pattern
  "my X is Y".
- Use indirect phrasing, enthusiasm, asides, hedging -- how people
  actually talk.
- The durable fact must be clear from the utterance itself.

Reply with ONE line of JSON only:
{"key":"<attribute>","value":"<value>","text":"<utterance>"}"""


def g5(quick: bool) -> dict:
    n = 8 if quick else 30
    hit = 0
    attempted = 0
    details = []
    seen_texts = set()
    for _ in range(n):
        raw = _ollama_generate(GEN_MODEL, G5_GEN_PROMPT, temperature=0.9)
        try:
            obj = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
            text, key, val = obj["text"], obj["key"], obj["value"]
            if text in seen_texts:
                continue
            seen_texts.add(text)
        except (ValueError, KeyError, json.JSONDecodeError):
            continue
        v = call(text)
        ok = em_superset(v, key, val)
        attempted += 1
        hit += int(ok)
        details.append({"text": text, "declared_key": key,
                        "declared_value": val, "got": v.get("key"),
                        "got_v": v.get("value"), "ok": ok})
    comp = hit / attempted if attempted else 0.0
    return {"attempted": attempted, "comprehension": comp,
            "gate_pass": comp >= 0.25 and attempted >= (5 if quick else 20),
            "details": details}


# ------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()

    report = {"model": MODEL, "generated_at_utc": datetime_iso(),
              "quick": args.quick}
    print("=== G1 heldout-paraphrase ===", flush=True)
    report["G1"] = g1(args.quick)
    print(json.dumps({k: v for k, v in report["G1"].items()
                      if k != "details"}), flush=True)
    print("=== G2 open-vocab ===", flush=True)
    report["G2"] = g2(args.quick)
    print(json.dumps({k: v for k, v in report["G2"].items()
                      if k != "details"}), flush=True)
    print("=== G3 rephrase-retention ===", flush=True)
    report["G3"] = g3(args.quick)
    print(json.dumps({k: v for k, v in report["G3"].items()
                      if k != "details"}), flush=True)
    print("=== G4 compound ===", flush=True)
    report["G4"] = g4()
    print(json.dumps({k: v for k, v in report["G4"].items()
                      if k != "details"}), flush=True)
    print("=== G5 first-contact ===", flush=True)
    report["G5"] = g5(args.quick)
    print(json.dumps({k: v for k, v in report["G5"].items()
                      if k != "details"}), flush=True)

    gates = {
        "G1_heldout": report["G1"]["gate_pass"],
        "G2_openvocab": report["G2"]["gate_pass"],
        "G3_retention": report["G3"]["gate_pass"],
        "G4_compound": report["G4"]["gate_pass"],
        "G5_firstcontact": report["G5"]["gate_pass"],
    }
    report["gates"] = gates
    report["verdict"] = ("ANTI-TEMPLATE VIABLE" if all(gates.values())
                         else "TEMPLATE REGRESSION DETECTED")

    out_dir = OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = "quick" if args.quick else "full"
    (out_dir / f"gates_{tag}_{stamp()}.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8")
    print("\nGATES:")
    for k, ok in gates.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {k}")
    print(f"VERDICT: {report['verdict']}")
    print(f"artifacts: {out_dir}")
    return 0


def stamp():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def datetime_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


if __name__ == "__main__":
    raise SystemExit(main())
