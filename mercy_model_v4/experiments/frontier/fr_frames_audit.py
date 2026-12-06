"""Is the frames_seed 22% coverage lever made of TRUE beliefs?

`experiments/frames_seed/coverage_probe.py` reports 21.9% (290/1323) of real mirror
abstentions converted to a belief write by a 20-frame first-person pack. Its metric,
frozen in its own docstring, is "percentage of turns that had abstained and now produce
ANY belief write" - a process metric with no gold, no judge and no correctness check.

`DO_NOT_REPEAT` §7: state the success metric in units of TRUE beliefs. This adds that
check and changes nothing else. `experiments/frames_seed/**` is the PROBE lane's; it is
READ here, never written, and the probe's own numbers are reproduced before being
extended (290/1323 = 21.9%).

    py -3 experiments/frontier/fr_frames_audit.py

Scored with tr6.classify against the same seed pack every other instrument in the
measure lane uses - imported, not re-implemented.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "truth"))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

import tr0_correctness as tr0  # noqa: E402
from tr6_open_keys import classify, pack_lines  # noqa: E402

OUT_ROOT = HERE / "out"
FRAMES = REPO / "experiments" / "frames_seed" / "first_person_pack.json"
RUN = REPO / "runs" / "mirror-20260913T042916Z"

TRUE_CLASSES = ("declared-correct", "open-key-true-strict", "open-key-true-loose")


def abstained_turns():
    turns = []
    for f in sorted(RUN.rglob("day_*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("act") == "abstain":
                turns.append(r["them"])
    return turns


def main() -> int:
    pack_frames = json.loads(FRAMES.read_text(encoding="utf-8"))["frames"]
    turns = abstained_turns()

    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = tr0.parse_declared(pack["facts"])
    lines = pack_lines(pack)

    # Same construction as the probe: one agent, pack installed, replay every
    # abstained turn. `speaker="roy"` matches the live run that produced them.
    store = BeliefStore(capacity=4096)
    genesis(store)
    a = Agent(store, speaker="roy")
    for fr in pack_frames:
        a.learn_pattern(fr["surface"], fr["key"])

    covered = 0
    writes = []
    for t in turns:
        # Attribute the frame AT FIRING TIME, not afterwards. `learned_patterns()`
        # filters on truth.frequency >= RETIREMENT_FREQUENCY, so a frame that gets
        # blamed and retired mid-run disappears from a post-hoc attribution - which
        # silently drops the highest-firing frames from the table.
        live_frames = list(a.learned_patterns())
        r = a.handle(t)
        if r.act == "abstain":
            continue
        covered += 1
        which = None
        for surface, key in live_frames:
            if perception.try_learned(t, [(surface, key)]) is not None:
                which = surface
                break
        o = r.ops or {}
        writes.append({"turn": t, "act": r.act, "key": o.get("key"),
                       "value": o.get("value"), "strength": o.get("strength"),
                       "frame": which})

    print("turns measured: %d (all abstained in the live run)" % len(turns))
    print("covered with pack: %d/%d = %.1f%%   <- reproduces the probe"
          % (covered, len(turns), 100.0 * covered / len(turns)))
    print()

    # ---- the check the probe does not make ------------------------------
    cls = Counter()
    rows = []
    for w in writes:
        if not w["key"]:
            cls["no-key-op"] += 1
            continue
        c = classify(str(w["key"]), str(w["value"]), declared, lines)
        cls[c] += 1
        rows.append({**w, "class": c, "true": c in TRUE_CLASSES})

    true_n = sum(1 for r in rows if r["true"])
    print("=" * 78)
    print("WHAT THOSE WRITES ACTUALLY ARE  (tr6.classify, same scorer as TR6)")
    print("=" * 78)
    for c, n in cls.most_common():
        print("  %-26s %5d   %5.1f%%" % (c, n, 100.0 * n / covered))
    print("  " + "-" * 44)
    print("  %-26s %5d   %5.1f%% of writes" % ("TRUE (any tr6 true class)", true_n,
                                               100.0 * true_n / covered))
    print()
    print("  coverage      %5.1f%% of abstentions produced a write" % (100.0 * covered / len(turns)))
    print("  TRUE coverage %5.1f%% of abstentions produced a TRUE belief"
          % (100.0 * true_n / len(turns)))
    print()

    print("=" * 78)
    print("PER-FRAME: firings, and how many produced a true belief")
    print("=" * 78)
    by_frame = Counter()
    by_frame_true = Counter()
    for row in rows:
        s = row.get("frame") or "(no frame — another route fired)"
        by_frame[s] += 1
        by_frame_true[s] += int(row["true"])
    print("  %-34s %7s %7s %9s" % ("frame", "fired", "true", "precision"))
    print("  " + "-" * 62)
    for s, n in by_frame.most_common():
        t = by_frame_true[s]
        print("  %-34s %7d %7d %9.3f" % (s, n, t, t / n if n else 0.0))
    print()

    print("=" * 78)
    print("A SAMPLE OF WHAT IT WROTE")
    print("=" * 78)
    shown = 0
    for row in rows:
        if not row["true"] and shown < 14:
            shown += 1
            print("  %-12s = %-34s [%s]" % (str(row["key"])[:12], str(row["value"])[:34], row["class"]))
            print("      <- %r" % row["turn"][:70])
    print()
    tr = [r for r in rows if r["true"]]
    print("  and the true ones (%d):" % len(tr))
    for row in tr[:10]:
        print("  %-12s = %-34s [%s]" % (str(row["key"])[:12], str(row["value"])[:34], row["class"]))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fr-frames-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_frames_seed_correctness_audit",
        "reproduces": {"covered": covered, "turns": len(turns),
                       "coverage_pct": round(100.0 * covered / len(turns), 1)},
        "classes": dict(cls),
        "true_writes": true_n,
        "true_coverage_pct": round(100.0 * true_n / len(turns), 2),
        "per_frame": {s: {"fired": n, "true": by_frame_true[s]} for s, n in by_frame.items()},
        "rows": rows,
        "note": ("the probe's own metric is 'any belief write'; this adds the "
                 "true-belief check DO_NOT_REPEAT §7 requires. frames_seed is PROBE's "
                 "lane and was read, never modified."),
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
