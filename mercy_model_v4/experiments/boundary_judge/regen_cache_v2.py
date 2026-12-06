"""Re-generate judge verdicts under prompt v2 for the SAME frozen 100-instance
sample (registry v2 scope). Writes boundary_judge/out/cache_v2.jsonl.

    py -3 experiments\\boundary_judge\\regen_cache_v2.py --limit 3   # smoke
    py -3 experiments\\boundary_judge\\regen_cache_v2.py              # full
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments" / "fragments"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import f1_f3_candidates                                 # noqa: E402
from judge import PROMPT_VERSION_V2, MODEL_PRIMARY, call_judge_v2  # noqa: E402
sys.path.insert(0, str(REPO / "experiments" / "dream_state"))
from build_audit import instances, SAMPLE_N, SAMPLE_SEED  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=SAMPLE_N)
    args = ap.parse_args()

    pool = list(instances())
    rng = random.Random(SAMPLE_SEED)
    sample_idx = sorted(rng.sample(range(len(pool)), min(args.limit, len(pool))))

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = OUT / f"regen_v2_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_path = out_dir / "cache_v2.jsonl"

    decisions = {}
    with cache_path.open("w", encoding="utf-8") as fh:
        for n, i in enumerate(sample_idx):
            si, ri, row, anchors = pool[i]
            spans = f1_f3_candidates.candidates(row["text"])
            verdict, raw = call_judge_v2(row["text"], spans, anchors)
            rec = {
                "n": n, "session_idx": si, "row_idx": ri,
                "text_sha1": hashlib.sha1(
                    row["text"].encode("utf-8")).hexdigest(),
                "model": MODEL_PRIMARY, "prompt_version": PROMPT_VERSION_V2,
                "temperature": 0.0,
                "text": row["text"], "spans": spans,
                "anchors": [{"key": a["key"], "values": a["values"]}
                            for a in anchors],
                "verdict_raw": raw.strip()[:200], "verdict": verdict,
            }
            fh.write(json.dumps(rec) + "\n")
            decisions[verdict["decision"]] = \
                decisions.get(verdict["decision"], 0) + 1
            print(f"[{n + 1}/{len(sample_idx)}] s{si}r{ri} -> "
                  f"{verdict['decision']}", flush=True)

    print(f"\ndecision counts: {decisions}")
    print(f"cache : {cache_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
