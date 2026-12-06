"""Boundary-judge Phase A: build the 100-row audit sample, run the judge,
and emit (a) a cached-verdicts artifact and (b) a labeling sheet for the
researcher's human audit.

    py -3 experiments\\boundary_judge\\build_audit.py --limit 3   # smoke
    py -3 experiments\\boundary_judge\\build_audit.py              # full n=100
    py -3 experiments\\boundary_judge\\build_audit.py --score out\\...\\labels.json

No scored run happens anywhere in this file. Gold keys are never written to
the sheet; they exist only in the sealed sidecar consumed by --score.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments" / "fragments"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4 import perception as P                    # noqa: E402
from mercy_v4.parser import cascade                     # noqa: E402
import f1_f3_candidates                                 # noqa: E402

from judge import MODEL_PRIMARY, call_judge, structural_audit  # noqa: E402
sys.path.insert(0, str(REPO / "experiments" / "dream_state"))
from run_arms import build_sessions, load_unpinned      # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
SAMPLE_N = 100
SAMPLE_SEED = 20260822


def instances():
    """(session_idx, row_idx, row, anchors) — anchors from parsed turns of
    the same session: [{key, values:set[str]}...] exactly as the judge will
    see them. Deterministic."""
    sessions = build_sessions(load_unpinned())
    for si, sess in enumerate(sessions):
        anchors = {}
        for ri, row in enumerate(sess):
            p = cascade.rule_predict({"text": row["text"], "context": None})
            if p.get("op") == "observe":
                slot = anchors.setdefault(p["key"], set())
                slot.add(P.canonical_key(p["value"]))
        for ri, row in enumerate(sess):
            yield si, ri, row, [
                {"key": k, "values": sorted(v)} for k, v in sorted(anchors.items())]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=SAMPLE_N)
    ap.add_argument("--score", type=str, default=None,
                    help="path to labels.json produced by the researcher")
    args = ap.parse_args()

    pool = list(instances())
    rng = random.Random(SAMPLE_SEED)
    sample_idx = sorted(rng.sample(range(len(pool)), min(args.limit, len(pool))))

    if args.score:
        return score(sample_idx, pool, Path(args.score))

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = OUT / f"audit_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    cache_path = out_dir / "judge_cache_v1.jsonl"
    rows = []
    with cache_path.open("w", encoding="utf-8") as fh:
        for n, i in enumerate(sample_idx):
            si, ri, row, anchors = pool[i]
            spans = f1_f3_candidates.candidates(row["text"])
            verdict, raw = call_judge(row["text"], spans, anchors)
            verdict = structural_audit(verdict, len(anchors),
                                       verdict.get("key_name"))
            rec = {
                "n": n, "session_idx": si, "row_idx": ri,
                "text_sha1": hashlib.sha1(
                    row["text"].encode("utf-8")).hexdigest(),
                "model": MODEL_PRIMARY, "prompt_version": "v1",
                "temperature": 0.0,
                "text": row["text"], "spans": spans,
                "anchors": [{"key": a["key"], "values": a["values"]}
                            for a in anchors],
                "verdict_raw": raw.strip()[:200], "verdict": verdict,
            }
            fh.write(json.dumps(rec) + "\n")
            rows.append(rec)
            print(f"[{n + 1}/{len(sample_idx)}] s{si}r{ri} -> "
                  f"{verdict['decision']}", flush=True)

    stats = defaultdict(int)
    for r in rows:
        stats[r["verdict"]["decision"]] += 1
        if r["verdict"]["decision"] == "link":
            stats[f"link_slot_{r['anchors'][r['verdict']['slot']]['key'] if r['anchors'] else '?'}"] += 1

    sheet = ["# Boundary-judge audit sheet (label BEFORE opening any scored",
             "# sidecar). For each row mark whether the judge's decision is",
             "# CORRECT or WRONG for that utterance given the anchors shown.",
             "",
             f"sample: n={len(rows)} seed={SAMPLE_SEED} model={MODEL_PRIMARY}",
             f"decision counts: {dict(stats)}",
             "",
             "| n | text | fragments | anchors | verdict | your label |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        v = r["verdict"]
        if v["decision"] == "link" and r["anchors"]:
            vs = f"LINK -> {r['anchors'][v['slot']]['key']}"
        elif v["decision"] == "mint":
            vs = f"MINT -> '{v['key_name']}'"
        else:
            vs = "UNRESOLVABLE"
        anch = "; ".join(f"{a['key']}={a['values']}" for a in r["anchors"]) or "(none)"
        sheet.append(f"| {r['n']} | {r['text']} | {', '.join(r['spans'])} | "
                     f"{anch} | {vs} | |")

    (out_dir / "audit_sheet.md").write_text("\n".join(sheet), encoding="utf-8")
    (out_dir / "README.md").write_text(
        "1. Label `audit_sheet.md` (CORRECT/WRONG per row; blank = skip).\n"
        "2. Export labels as JSON: {\"<n>\": \"correct\"|\"wrong\", ...}.\n"
        "3. Run: py -3 experiments\\boundary_judge\\build_audit.py "
        "--score <labels.json> --sample-dir " + out_dir.name + "\n"
        "Gate: precision >= 0.90 over >= 30 proposals.\n", encoding="utf-8")
    print(f"\nsheet : {out_dir / 'audit_sheet.md'}")
    print(f"cache : {cache_path}")
    return 0


def score(sample_idx, pool, labels_path):
    """Score labeled rows. Primary gate: HUMAN-audited precision (charter
    §2.4) — the researcher's correct/wrong labels over judged proposals.
    Diagnostic (reported, not gated): gold-key agreement per registry §Audit
    scoring. Both matter: labels measure judge quality independent of corpus
    phrasing luck; gold agreement predicts downstream yield behaviour."""
    labels = json.loads(Path(labels_path).read_text(encoding="utf-8"))
    cache_files = sorted(OUT.glob("audit_*/judge_cache_v1.jsonl"))
    if not cache_files:
        print("no judge_cache_v1.jsonl found")
        return 1
    recs = {}
    for cf in cache_files:
        for line in cf.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            recs[r["n"]] = r
    proposed = h_correct = unresolved = skipped = 0
    g_proposed = g_correct = 0
    wrong_rows, gold_mismatch_rows = [], []
    for n_str, lab in labels.items():
        n = int(n_str)
        if lab not in ("correct", "wrong"):
            skipped += 1
            continue
        r = recs[n]
        _, _, row, _ = pool[sample_idx[n]]
        d = r["verdict"]["decision"]
        if d == "unresolvable":
            unresolved += 1
            continue
        proposed += 1
        h_ok = lab == "correct"
        h_correct += int(h_ok)
        if not h_ok:
            wrong_rows.append(n)
        # diagnostic: gold-key agreement
        if d == "link":
            g_ok = r["anchors"][r["verdict"]["slot"]]["key"] == row["key"]
        else:
            g_ok = P.canonical_key(r["verdict"]["key_name"]) == \
                P.canonical_key(row["key"])
        g_proposed += 1
        g_correct += int(g_ok)
        if not g_ok:
            gold_mismatch_rows.append(n)
    h_prec = h_correct / proposed if proposed else 0.0
    g_prec = g_correct / g_proposed if g_proposed else 0.0
    print(f"HUMAN precision : {h_correct}/{proposed} = {h_prec:.3f} "
          f"(gate >=0.90 over >=30)")
    print(f"GOLD agreement  : {g_correct}/{g_proposed} = {g_prec:.3f} "
          f"(diagnostic only)")
    print(f"unresolvable={unresolved} skipped={skipped}")
    if wrong_rows:
        print(f"human-WRONG rows: {wrong_rows}")
    if gold_mismatch_rows:
        print(f"gold-MISMATCH rows: {gold_mismatch_rows}")
    passed = h_prec >= 0.90 and proposed >= 30
    print(f"AUDIT GATE: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
