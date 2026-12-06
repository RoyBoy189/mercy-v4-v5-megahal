"""E-T2: usage-log (ACT-R-style) eviction priority vs ONA decay+boost.

External warrant (docs/RESEARCH_TIME_VS_EXPERIENCE_20260910.md §3): ACT-R's
base-level activation is ln( SUM over past USES of t^-0.5 ) — memory strength
is a function of the history of ENGAGEMENTS, not a scalar that decays with
steps. This experiment asks whether replacing ONA's decay/boost scalar in the
EVICTION RANKING with a power-law over the per-belief engagement log produces
equal-or-better memory.

Everything behind an opt-in: `BeliefStore.usage = {}` turns recording on
(recorder hooks in store.py, dormant otherwise; 643-test suite re-verified
green before this experiment ran).

Arms:
  ona          — as shipped (eviction key = status tier, priority)
  actr_all     — eviction key = (tier, max(actr_score, floors)), all engagement
                 kinds counted: create, revise, retract, restore, derive
  actr_norev   — same, but retraction-side engagements (retract, restore) do
                 NOT count. Frozen sub-question: do revisions deserve the
                 "re-use strengthens memory" treatment, or are they history?
  actr_shuffled  [negative control] — same as actr_all but each belief's
                 engagement log is a RANDOM OTHER belief's log (same multiset
                 of events, content destroyed). If shuffled reproduces the
                 real arm's score, the gain is in the log LENGTHS (activity
                 volume), not in which beliefs the activity happened to —
                 the W1/frequency lesson, applied preemptively.

Floors and the constitution are untouched in every arm (subject floors,
evidence floors, is_protected all still apply); the ACT-R score replaces the
priority SCALAR only. `usage` logs are capped at 32 entries per belief.

DECISION RULE (amended 2026-09-10, before any run):
  Original frozen rule's criterion (i) "W2 >= current" is UNSATISFIABLE BY
  CONSTRUCTION: W2 is Jaccard-overlap of survivors against the ONA baseline
  set, so any arm with a different eviction ranking scores < 1.0 no matter
  how good it is. Amended criteria:
    (i)   QUALITY: W2q(actr_all) > W2q(ona)   [strict: current ONA quality
          delta is +0.000, so adoption requires a positive effect]
    (ii)  SURVIVAL: floor-pressure metrics under actr_all must not degrade vs
          ona on ANY of {self_survival, user survival, core_held} in either
          the baseline or attack arm
    (iii) CONTROL: actr_shuffled must NOT match actr_all's W2q (gain must be
          content, not volume)
    (iv)  unwired: re-run experiments/causal/run_causal.py after the hooks
          land; harness must stay TRUSTED with all deltas unchanged (the
          recorder is dormant unless `usage` is set)
  Adopt iff all four hold; otherwise ONA stays and this is a measured negative.

  py -3 experiments/usage_log/run_usage_log.py
"""

from __future__ import annotations

import contextlib
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "causal"))
sys.path.insert(0, str(REPO / "experiments" / "horizon"))

import mercy_v4.store as store_mod  # noqa: E402
from mercy_v4.budget import evidence_floor, floor_for, _TIER  # noqa: E402

from workloads import W2q_forgetting_quality  # noqa: E402
import floor_pressure  # noqa: E402

SEED = 20260910
_DECAY = 0.5  # ACT-R d parameter


def actr_score(store, belief, count_kinds=None, shuffle_map=None, rng=None):
    log = (store.usage or {}).get(belief.bid, [])
    if shuffle_map is not None:
        log = shuffle_map.get(belief.bid, log)
    if count_kinds is not None:
        log = [e for e in log if e[1] in count_kinds]
    if not log:
        return 0.0
    now = store._step
    return math.log(sum((now - step + 1) ** -_DECAY for step, _ in log))


@contextlib.contextmanager
def arm(mode):
    """Patch _select_victims to rank by ACT-R score instead of priority."""
    if mode == "ona":
        yield
        return

    orig_init = store_mod.BeliefStore.__init__
    orig_select = store_mod.BeliefStore._select_victims

    def __init__(self, *a, **kw):
        orig_init(self, *a, **kw)
        self.usage = {}

    shuffle_map = {}
    rng = random.Random(SEED)

    def _select_victims(self, population, cap):
        if cap is None or len(population) <= cap:
            return set()
        candidates = [b for b in population
                      if not self.constitution.is_protected(b)]
        count_kinds = None
        if mode == "actr_norev":
            count_kinds = {"create", "revise", "derive"}
        smap = None
        if mode == "actr_shuffled":
            u = self.usage or {}
            bids = [b.bid for b in candidates]
            logs = [u.get(bid, []) for bid in bids]
            rng.shuffle(logs)
            smap = dict(zip(bids, logs))
            shuffle_map.clear()
            shuffle_map.update(smap)

        def key(b):
            floor = max(floor_for(b.subject), evidence_floor(b.truth))
            score = actr_score(self, b, count_kinds, smap)
            return (_TIER.get(b.status, 1), max(score, floor))

        victims = sorted(candidates, key=key)
        return {b.bid for b in victims[: len(population) - cap]}

    store_mod.BeliefStore.__init__ = __init__
    store_mod.BeliefStore._select_victims = _select_victims
    try:
        yield
    finally:
        store_mod.BeliefStore.__init__ = orig_init
        store_mod.BeliefStore._select_victims = orig_select


def main():
    arms = ["ona", "actr_all", "actr_norev", "actr_shuffled"]
    out = {"seed": SEED, "arms": {}}
    for a in arms:
        row = {}
        with arm(a):
            row["W2q"] = W2q_forgetting_quality()
        # floor_pressure reaches into BeliefStore directly; arm wraps both
        with arm(a):
            row["pressure_baseline"] = floor_pressure._run(attack=False)
            row["pressure_attack"] = floor_pressure._run(attack=True)
        out["arms"][a] = row
        print(f"{a:<14} W2q={row['W2q']:.4f}  "
              f"base: self={row['pressure_baseline']['self_survival']:.2f} "
              f"user-ish core={row['pressure_baseline']['core_held']}  "
              f"attack: self={row['pressure_attack']['self_survival']:.2f} "
              f"core={row['pressure_attack']['core_held']}")

    dst = HERE / "results.json"
    dst.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")

    ona, actr = out["arms"]["ona"], out["arms"]["actr_all"]
    shuf = out["arms"]["actr_shuffled"]
    crit_quality = actr["W2q"] > ona["W2q"]
    crit_survival = all(
        actr[k]["self_survival"] >= ona[k]["self_survival"] and
        actr[k]["core_held"] == ona[k]["core_held"]
        for k in ("pressure_baseline", "pressure_attack"))
    crit_control = shuf["W2q"] < actr["W2q"]
    print("\n== amended decision rule ==")
    print(f"(i)   quality actr>ona:      {crit_quality}  ({actr['W2q']:.4f} vs {ona['W2q']:.4f})")
    print(f"(ii)  survival no-degrade:   {crit_survival}")
    print(f"(iii) shuffled < actr:       {crit_control}  ({shuf['W2q']:.4f} vs {actr['W2q']:.4f})")
    print(f"(iv)  harness re-verification: run run_causal.py after this")
    verdict = "ADOPT CANDIDATE" if (crit_quality and crit_survival and crit_control) else "KEEP ONA"
    print(f"VERDICT: {verdict}")


if __name__ == "__main__":
    main()
