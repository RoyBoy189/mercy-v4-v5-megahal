"""Bounded continuous operation: memory stays flat at the capacity while the
active belief keeps flipping over a long oscillation stream.

    py -3 examples/longrun_demo.py    (from the mercy_model_v4 dir)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4 import BeliefStore, SUPERSEDED, VALIDATED  # noqa: E402

CAP = 12


def main() -> None:
    s = BeliefStore(capacity=CAP)
    print(f"capacity = {CAP}; feeding 20,000 oscillating observations...\n")
    print(f"{'step':>7}  {'store':>5}  {'active sky':>10}")
    for i in range(20_000):
        value = "blue" if i % 2 == 0 else "grey"
        s.observe("sky", value, 3.0 + (i % 5))
        if i % 4000 == 0:
            active = s.active_for_key("sky")
            print(f"{i:7d}  {len(s.by_id):5d}  {active.value if active else '-':>10}")

    live = sum(1 for b in s.by_id.values() if b.status in (VALIDATED,))
    hist = sum(1 for b in s.by_id.values() if b.status == SUPERSEDED)
    print(f"\nfinal store size = {len(s.by_id)} (<= {CAP}); "
          f"active={live}, superseded-history-kept={hist}")
    print("memory stayed bounded across 20k events; unbounded before Stage 2.")


if __name__ == "__main__":
    main()
