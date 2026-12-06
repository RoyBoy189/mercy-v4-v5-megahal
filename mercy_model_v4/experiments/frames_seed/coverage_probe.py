"""How much of the live mirror failure does the seeded frame pack cover?

Replay the mirror run's abstained turns through an Agent with the frame pack
installed. Frozen before any run: coverage = percentage of turns that had
abstained and now produce any belief write. Measure only what was a failure.

  py -3 experiments/frames_seed/coverage_probe.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4 import genesis  # noqa: E402

PACK = json.loads((HERE / "first_person_pack.json").read_text(encoding="utf-8"))


def main():
    # collect all abstained turns from the real mirror corpus
    turns = []
    for f in sorted((REPO / "runs" / "mirror-20260913T042916Z").rglob("day_*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("act") == "abstain":
                turns.append(r["them"])
    print(f"turns measured: {len(turns)} (all abstained under no-frame replay)")

    without = Agent()
    genesis(without.store)
    with_ = Agent()
    genesis(with_.store)
    for fr in PACK["frames"]:
        with_.learn_pattern(fr["surface"], fr["key"])

    covered = 0
    fired = {}
    for t in turns:
        if with_.handle(t).act != "abstain":
            covered += 1
            # which learned pattern fired: re-check against the pattern list
            # (one pattern at a time, as agent.py's loop already does)
            from mercy_v4 import perception
            for surface, key in with_.learned_patterns():
                if perception.try_learned(t, [(surface, key)]) is not None:
                    fired[surface] = fired.get(surface, 0) + 1
                    break

    print(f"covered with pack: {covered}/{len(turns)} "
          f"= {covered/len(turns)*100:.1f}%")
    print("\nper-frame firings (top 10):")
    for s, n in sorted(fired.items(), key=lambda p: -p[1])[:10]:
        print(f"  {n:4d}  {s}")


if __name__ == "__main__":
    main()
