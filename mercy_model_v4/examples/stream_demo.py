"""A narrated evidence stream: a belief revised, superseded, and its dependents
selectively relabeled, while an independent belief is left untouched.

    py -3 examples/stream_demo.py    (from the mercy_model_v4 dir)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4 import BeliefStore, Source  # noqa: E402


def show(store, label):
    print(f"\n# {label}")
    for b in store.by_id.values():
        f, c = b.truth.frequency, b.truth.confidence
        print(f"    {b.key:8s} = {b.value:8s}  f={f:.2f} c={c:.3f}  {b.status}")


def main() -> None:
    s = BeliefStore()

    t, d = s.observe_source("sky", "blue", Source.WEAK_USER_CLAIM)
    print(f"observe sky=blue (weak)        -> {t} {d}")
    fact = s.active_for_key("sky")

    t, d = s.observe_source("plan", "picnic", Source.USER_CONFIRMED)
    print(f"observe plan=picnic            -> {t} {d}")
    plan = s.active_for_key("plan")
    s.add_dependency(plan.bid, fact.bid)   # the plan depends on the sky belief's authority
    print(f"depend  plan --AUTHORITY--> sky")

    t, d = s.observe_source("mood", "calm", Source.USER_CONFIRMED)
    print(f"observe mood=calm (independent)-> {t} {d}")
    show(s, "after setup")

    t, d = s.observe_source("sky", "blue", Source.USER_CONFIRMED)
    print(f"\nobserve sky=blue (confirmed)   -> {t} {d}   (confidence rises, no structural change)")

    t, d = s.observe_source("sky", "grey", Source.CORRECTION_CONFIRMED)
    print(f"observe sky=grey (correction)  -> {t} {d}")
    show(s, "after the correction supersedes sky=blue")

    print("\nresult: sky=blue SUPERSEDED, sky=grey VALIDATED,")
    print("        plan=picnic STALE (it depended on the superseded belief),")
    print("        mood=calm untouched (independent).")


if __name__ == "__main__":
    main()
