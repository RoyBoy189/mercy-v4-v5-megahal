"""MA1: measure the quiet threshold empirically (owner directive: measure
BEFORE freezing — mercy_v2's N=3 was set on a 5-turn fixture, not on data).

Semantics to measure: on real traces, a belief's key goes quiet after K turns
without being mentioned; if it's typically re-mentioned at >N turns or never,
quieting at N is safe. Compute, over the mirror day's real partner text:
for every key ever focal (or belief-keyed), the sequence of gaps (turns
between its mentions). If the 90th percentile of gaps is small, quieting
bounds safe; if long-tailed, reconsider.

  py -3 experiments/dreamquiesce/measure_threshold.py
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

TOKEN = re.compile(r"[a-z][a-z'-]{2,}")


def gaps_for_key(turns, key):
    idxs = [i for i, t in enumerate(turns) if key in TOKEN.findall(t.lower())]
    return [b - a for a, b in zip(idxs, idxs[1:])]


def main():
    runs_dir = REPO / "runs" / "mirror-20260913T042916Z"
    days = sorted(runs_dir.rglob("day_*.jsonl")) if runs_dir.exists() else \
        sorted(REPO.glob("experiments/mirror/day_*.jsonl"))
    all_gaps = []
    keys_seen = set()
    echo_dropped = 0
    for f in days:
        rows = [json.loads(l) for l in
                f.read_text(encoding="utf-8").splitlines() if l.strip()]
        turns = [r.get("them", "") for r in rows]
        turns = [t for t in turns if t]
        if len(turns) < 10:
            continue
        # Remove echo contamination: a partner turn that immediately follows
        # a focus-tagged mercy reply and contains that focus key is the partner
        # answering Mercy's own question, which inflates short gaps (the other
        # process's measurement noted this — measure again with them out).
        reply_said = [r.get("mercy", "") for r in rows]
        focus_re = re.compile(r"were you still talking about your (\w+)")
        clean = []
        for i, t in enumerate(turns):
            prev = reply_said[i - 1] if i else ""
            m = focus_re.search(prev)
            if m and m.group(1) in t.lower():
                echo_dropped += 1
                continue
            clean.append(t)
        turns = clean
        # keys = content tokens seen more than once across the whole run, so
        # "gap" means "was discussed, went quiet, may return"
        vocab = set()
        cnt = defaultdict(int)
        for t in turns:
            for w in TOKEN.findall(t.lower()):
                cnt[w] += 1
        vocab = {w for w, c in cnt.items() if c >= 2}
        for k in vocab:
            keys_seen.add(k)
            all_gaps.extend(gaps_for_key(turns, k))

    if not all_gaps:
        print("no data")
        return
    all_gaps.sort()
    print(f"keys with >=2 mentions: {len(keys_seen)}; turns-gaps measured: "
          f"{len(all_gaps)}")
    for p in (50, 75, 90, 95):
        v = all_gaps[int(len(all_gaps) * p / 100) - 1]
        print(f"  p{p}: gap = {v} turns")


if __name__ == "__main__":
    main()
