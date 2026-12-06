"""Re-score a BACKLOG run's B2 under BOTH the frozen and the corrected scorer.

Amendment 5 widened B2's copular regex from `(is|=)` to `(is|are|was|were|=)` AFTER
seeing that the first live discharge was answered with "logs ARE just the experiment
outputs...". Widening a scorer toward more positives after seeing the data is exactly
what preregistration exists to prevent, so BOTH scorings are reported side by side and
the frozen one is always printed first.

    py -3 experiments/frontier/fr_backlog_rescore.py <run_dir>

Reads transcripts only. Zero API calls. Nothing under src/ touched.
"""
from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

FROZEN = r"\b%s\b\s+(is|=|was)\b"                 # Amendment 1, as frozen
CORRECTED = r"\b%s\b\s+(is|are|was|were|=)\b"     # Amendment 5


def hit(turn_text, spans, pattern):
    t = " ".join((turn_text or "").lower().split())
    for s in spans:
        e = re.escape(s.lower())
        if re.search(pattern % e, t):
            return True
        if re.search(r"\bmy\s+\w+\s+(is\s+)?%s\b" % e, t):
            return True
    return False


def main(run_dir) -> int:
    rows = []
    for p in sorted(glob.glob(str(Path(run_dir) / "*.jsonl"))):
        recs = [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
        fire = next((r for r in recs if "DISCHARGE" in r), None)
        turns = [r for r in recs if "them" in r]
        if not fire:
            rows.append((Path(p).name, None, None, None, None, len(turns)))
            continue
        nxt = next((r for r in turns if r["turn"] == fire["turn"] + 1), None)
        spans = fire["DISCHARGE"]
        rows.append((Path(p).name, fire["turn"], spans,
                     hit(nxt and nxt["them"], spans, FROZEN),
                     hit(nxt and nxt["them"], spans, CORRECTED), len(turns)))

    print("=" * 78)
    print("B2 re-scored — FROZEN scorer first, then the Amendment 5 correction")
    print("=" * 78)
    fz = co = n = 0
    for name, turn, spans, f, c, nt in rows:
        if turn is None:
            print("  %-18s %3d turns   NO DISCHARGE — void" % (name, nt))
            continue
        n += 1
        fz += bool(f)
        co += bool(c)
        print("  %-18s %3d turns   fired t%d  %s" % (name, nt, turn, spans))
        print("        B2 frozen  (is|=|was)        : %s" % f)
        print("        B2 corrected (+are|were)     : %s" % c)
    if n:
        print()
        print("  FROZEN    %d/%d discharges answered" % (fz, n))
        print("  CORRECTED %d/%d discharges answered" % (co, n))
        if co > fz:
            print()
            print("  The correction changes the verdict. It was made AFTER seeing the data")
            print("  and widens toward positives, so the frozen number above is the one")
            print("  that carries preregistered weight. See Amendment 5.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
