"""CENSUS — sample construction for the hand-adjudicated fact census.

Move A (operator-approved 2026-09-18): 150 partner turns, deterministic
hash-sorted sample, 75 per corpus, drawn from ALL partner turns in both
mirror runs. The sheet carries NO Mercy verdicts (no `act`, no `ops`) — the
adjudication must be blind to what the being did. A separate scorer
(`census_score.py`) re-joins the verdicts afterwards by (corpus, cell, day,
turn).

Adjudication fields (filled by hand by the adjudicator in
`census_sheet.filled.jsonl`):

  speaker_fact   bool  — does the turn assert a storable fact about the
                   SPEAKER (something a witness could file as key = value)?
  pairs          list of [key, value] — the storeable reading(s), normalised
  key_in_text    bool  — is the key itself present in the utterance?
  shape          "canonical" | "tier1" | "verb" | "other" — the parse shape
                   the fact would need

Deterministic rule: sha1(f"{corpus}|{cell}|{day}|{turn:04d}") sorted; first
75 per corpus. No RNG state, no peeking: the hash input contains no content.
"""
import hashlib
import glob
import json
import os
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
N_PER_CORPUS = 75

CORPORA = {
    "llama": MERCY / "runs" / "mirror-20260913T042916Z",
    "cloud": Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1]),
}


def main():
    sheet = []
    for corpus, root in CORPORA.items():
        pool = []
        for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cell = os.path.relpath(os.path.dirname(p), str(root))
            for line in open(p, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "them" not in r:
                    continue
                rec = {
                    "corpus": corpus,
                    "cell": cell.replace("\\", "/"),
                    "day": r.get("day"),
                    "turn": r.get("turn"),
                    "text": r["them"],
                }
                h = hashlib.sha1(("%s|%s|%s|%04d" % (
                    corpus, rec["cell"], rec["day"], rec["turn"])).encode()).hexdigest()
                pool.append((h, rec))
        pool.sort(key=lambda x: x[0])
        sheet.extend(rec for _h, rec in pool[:N_PER_CORPUS])

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = HERE / "out" / ("census-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    sheet_path = out / "census_sheet.jsonl"
    with open(sheet_path, "w", encoding="utf-8") as f:
        for rec in sheet:
            f.write(json.dumps(rec) + "\n")
    print("sampled %d turns%s -> %s"
          % (len(sheet), {c: sum(1 for r in sheet if r["corpus"] == c)
             for c in CORPORA}, sheet_path))


if __name__ == "__main__":
    main()
