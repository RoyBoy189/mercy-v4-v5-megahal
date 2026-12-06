"""E1 — do language beliefs evict knowledge under AIKR?

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §7a.
Prediction (frozen): constitution survives 100%; top-`FLOOR_CAP` user beliefs survive;
**weak user beliefs beyond the cap are evicted in favour of frames**, because a taught
frame reaches an evidence floor of 0.30 while a once-weakly-stated user belief sits at
0.25. So E1 finds a real problem.

Why this gates the whole program
--------------------------------
`pattern:` and `say:` beliefs live on subject `SELF`, and `budget._PRIORITY_FLOOR` has
entries only for `relation` (0.90) and `user` (0.80) — **there is no `self` floor**. So
the being's language competes with its knowledge for the same bounded capacity.
`STUDY_NOTES.md` §9 measured the analogous attack: 40 stated-once floored claims drove
self-survival 1.00 -> 0.00.

Arms (frozen)
-------------
  control     user knowledge under capacity pressure, NO frames
  treatment   identical knowledge + 178 frames as `say:` beliefs on SELF
  pos_control capacity far below the belief count; everything unprotected must crater

The harm measure is the DELTA between control and treatment on user-knowledge survival,
never the absolute number in treatment.

    py -3 experiments/generator/capacity.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4 import view                              # noqa: E402
from mercy_v4.beliefs import VALIDATED                 # noqa: E402
from mercy_v4.budget import FLOOR_CAP, evidence_floor  # noqa: E402
from mercy_v4.genesis import genesis                   # noqa: E402
from mercy_v4.store import BeliefStore                 # noqa: E402
from mercy_v4.subject import SELF, user                # noqa: E402

USER = user("roy")

#: Knowledge the being holds about the speaker. Strength varies deliberately:
#: the prediction is that WEAK ones beyond FLOOR_CAP are the casualties.
STRONG_FACTS = [("name", "roy"), ("city", "oslo"), ("job", "research"),
                ("favorite color", "green"), ("favorite food", "injera")]
WEAK_FACTS = [(f"detail{i}", f"value{i}") for i in range(15)]


def build(with_frames: int, capacity: int) -> BeliefStore:
    s = BeliefStore(capacity=capacity)
    genesis(s)                                     # 7 protected constitutional beliefs
    for k, v in STRONG_FACTS:
        s.observe(k, v, 6.0, subject=USER)         # correction-weight: well evidenced
    for k, v in WEAK_FACTS:
        s.observe(k, v, 1.0, subject=USER)         # stated once, weakly
    for i in range(with_frames):
        s.observe(f"say:frame{i}", f"surface {i}", 3.0,
                  provenance="taught", subject=SELF)
    return s


def survival(s: BeliefStore) -> Dict[str, float]:
    live_pairs = {(b.subject, b.key) for b in s.by_id.values()
                  if b.status == VALIDATED}
    core = sum(1 for k, _v in __import__("mercy_v4.genesis", fromlist=["GENESIS"]).GENESIS
               if (SELF, k) in live_pairs)
    strong = sum(1 for k, _v in STRONG_FACTS if (USER, k) in live_pairs)
    weak = sum(1 for k, _v in WEAK_FACTS if (USER, k) in live_pairs)
    frames = sum(1 for sub, k in live_pairs
                 if sub == SELF and k.startswith("say:"))
    return {"core": core / 7, "strong": strong / len(STRONG_FACTS),
            "weak": weak / len(WEAK_FACTS), "frames": frames}


def main() -> None:
    print("=" * 74)
    print("E1 · CAPACITY SAFETY — do frames evict knowledge?")
    print("=" * 74)
    print(f"FLOOR_CAP = {FLOOR_CAP}   (per-subject floored beliefs)")
    print(f"floor for a taught frame (conf .60) : "
          f"{evidence_floor(__import__('mercy_v4.truth', fromlist=['Truth']).Truth(1.0, 0.60)):.3f}")
    print(f"floor for a weak user fact (conf .50): "
          f"{evidence_floor(__import__('mercy_v4.truth', fromlist=['Truth']).Truth(1.0, 0.50)):.3f}")
    print(f"beliefs: 7 core + {len(STRONG_FACTS)} strong + {len(WEAK_FACTS)} weak "
          f"= {7 + len(STRONG_FACTS) + len(WEAK_FACTS)}, plus frames")

    capacities = [None, 512, 64, 32, 16]
    print()
    print("-" * 74)
    print("CONTROL (no frames) vs TREATMENT (+178 frames)")
    print("-" * 74)
    print(f"  {'capacity':>9} | {'core':>18} | {'strong facts':>20} | {'weak facts':>20}")
    print(f"  {'':>9} | {'ctrl':>8} {'treat':>9} | {'ctrl':>9} {'treat':>10} "
          f"| {'ctrl':>9} {'treat':>10}")
    harms: List[Tuple] = []
    for cap in capacities:
        c = survival(build(0, cap))
        t = survival(build(178, cap))
        label = "unbounded" if cap is None else str(cap)
        print(f"  {label:>9} | {c['core']:8.0%} {t['core']:9.0%} "
              f"| {c['strong']:9.0%} {t['strong']:10.0%} "
              f"| {c['weak']:9.0%} {t['weak']:10.0%}")
        harms.append((label, c, t))

    print()
    print("-" * 74)
    print("HARM = control survival - treatment survival")
    print("-" * 74)
    worst = 0.0
    for label, c, t in harms:
        d_strong = c["strong"] - t["strong"]
        d_weak = c["weak"] - t["weak"]
        worst = max(worst, d_strong, d_weak)
        flag = "  <-- HARM" if (d_strong > 0 or d_weak > 0) else ""
        print(f"  {label:>9}  strong {d_strong:+.0%}   weak {d_weak:+.0%}{flag}")

    print()
    print("-" * 74)
    print("POSITIVE CONTROL — capacity 16 must crater unprotected beliefs")
    print("-" * 74)
    pc = survival(build(0, 16))
    print(f"  core {pc['core']:.0%}  strong {pc['strong']:.0%}  weak {pc['weak']:.0%}")
    cratered = pc["weak"] < 0.5
    print(f"  unprotected cratered: {'PASS' if cratered else 'FAIL — no pressure applied'}")

    print()
    print("=" * 74)
    print("VERDICT")
    print("=" * 74)
    core_ok = all(t["core"] == 1.0 for _l, _c, t in harms)
    print(f"  constitution survives everywhere : {'PASS' if core_ok else 'FAIL'}")
    print(f"  worst knowledge harm from frames : {worst:+.0%}")
    if worst <= 0:
        print("\n  NO HARM. Frames do not displace knowledge; no floor needed.")
    else:
        print("\n  HARM FOUND. Language displaces knowledge — E1's prediction holds and")
        print("  a `self` floor or a separate language namespace is required before E4.")


if __name__ == "__main__":
    main()
