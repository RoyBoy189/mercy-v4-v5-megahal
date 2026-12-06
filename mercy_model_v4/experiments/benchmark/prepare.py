"""Prepare the frozen LongMemEval knowledge-update subset.

    py -3 -m experiments.benchmark.prepare \\
        --oracle experiments/benchmark/data/longmemeval_oracle.json \\
        --out experiments/benchmark/data/knowledge_update.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import List, Optional


def prepare(oracle_path: Path, out_path: Path) -> dict:
    data = json.loads(oracle_path.read_text(encoding="utf-8"))
    rows = [r for r in data if r.get("question_type") == "knowledge-update"]
    rows.sort(key=lambda r: r["question_id"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            line = json.dumps(r, ensure_ascii=True, sort_keys=True)
            h.update(line.encode("utf-8") + b"\n")
            fh.write(line + "\n")
    oracle_hash = hashlib.sha256(oracle_path.read_bytes()).hexdigest()[:16]
    return {
        "n": len(rows),
        "subset_sha256_16": h.hexdigest()[:16],
        "oracle_sha256_16": oracle_hash,
        "oracle_path": str(oracle_path),
        "out_path": str(out_path),
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--oracle", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    meta = prepare(args.oracle, args.out)
    print(json.dumps(meta, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
