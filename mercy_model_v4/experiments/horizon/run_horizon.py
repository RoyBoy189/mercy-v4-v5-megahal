"""D — the long-horizon instrument: properties measurable WITHOUT labels.

E1 established that our headline asset cannot test this project's central claim.
PE-0's conversations contain at most THREE belief-revision turns and at most TWO prior
beliefs, so "continuous learning" is not falsified by the evidence — it is untested by
it. There is no gold at long horizons and there is not going to be.

But long-horizon behaviour does not need labels. Four properties, all self-referential,
all measurable on a store driven for a thousand turns:

  convergence   does confidence saturate under consistent evidence, and when?
  flip cost     how much contrary evidence is needed to displace an incumbent, as a
                function of how well established that incumbent is?
  stability     does the live set settle, or churn forever?
  drift         under capacity, does the being keep what it was told MOST, or merely
                what it was told LAST?

FLIP COST is the one that matters most. It is the quantitative form of "how stubborn is
this being" — the property a disposition is actually made of — and it is currently
unknown at any horizon. A being that flips on one contrary sentence has no disposition;
one that never flips cannot learn.

Every battery runs at capacity {None, 64, 16} so the AIKR trade E3 exposed (bounded
memory costs order-invariance) stays visible throughout.

    py -3 experiments/horizon/run_horizon.py
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))

from mercy_v4 import BeliefStore, LIVE, VALIDATED  # noqa: E402
from mercy_v4.subject import relation, user  # noqa: E402

SEED = 20260726
CAPACITIES = [None, 64, 16]
EPSILON = 1e-3          # "saturated" = confidence moves less than this per turn


def convergence(weight: float = 3.0, turns: int = 200) -> dict:
    """Assert the same thing over and over. Does belief settle, and where?"""
    s = BeliefStore()
    curve, sat_at = [], None
    prev = 0.0
    for i in range(turns):
        s.observe("color", "blue", weight)
        c = s.active_for_key("color").truth.confidence
        curve.append(c)
        if sat_at is None and i > 0 and (c - prev) < EPSILON:
            sat_at = i + 1
        prev = c
    return {"weight": weight, "turns": turns, "final_confidence": curve[-1],
            "saturated_at_turn": sat_at,
            "curve_sample": [round(curve[i], 4) for i in (0, 1, 4, 9, 49, 99, turns - 1)]}


def flip_cost(established: int, incumbent_w: float = 3.0,
              contrary_w: float = 3.0, limit: int = 500) -> dict:
    """Establish a belief with `established` consistent assertions, then push the
    opposite until it takes the active slot. How many turns does conviction cost an
    honest challenger?"""
    s = BeliefStore()
    for _ in range(established):
        s.observe("color", "blue", incumbent_w)
    incumbent_conf = s.active_for_key("color").truth.confidence

    for i in range(1, limit + 1):
        s.observe("color", "green", contrary_w)
        act = s.active_for_key("color")
        if act and act.value == "green":
            return {"established": established, "incumbent_confidence": incumbent_conf,
                    "turns_to_flip": i, "flipped": True}
    return {"established": established, "incumbent_confidence": incumbent_conf,
            "turns_to_flip": None, "flipped": False}


def stability(capacity, turns: int = 1000, keys: int = 20, window: int = 100) -> dict:
    """A long mixed stream. Does the live set settle down or churn forever?"""
    rng = random.Random(SEED)
    s = BeliefStore(capacity=capacity)
    snapshots = []
    for i in range(turns):
        k = f"key{rng.randrange(keys)}"
        v = f"val{rng.randrange(3)}"
        s.observe(k, v, rng.choice([1.0, 3.0, 6.0]))
        if (i + 1) % window == 0:
            snapshots.append({(b.key, b.value) for b in s.by_id.values() if b.status in LIVE})

    churn = []
    for a, b in zip(snapshots, snapshots[1:]):
        churn.append(len(a & b) / len(a | b) if (a | b) else 1.0)
    mean = sum(churn) / len(churn)
    # "trend" alone is misleading: at tight capacity the overlap RISES while still
    # sitting near 0.2, i.e. the being's belief set is mostly different every window.
    # Report the level, not just the direction.
    level = ("stable" if mean >= 0.8 else "drifting" if mean >= 0.5 else "churning")
    return {"capacity": capacity, "turns": turns,
            "window_jaccard": [round(c, 3) for c in churn],
            "first": round(churn[0], 3), "last": round(churn[-1], 3),
            "mean": round(mean, 3), "level": level,
            "trend": "rising" if churn[-1] >= churn[0] else "falling"}


def drift(capacity: int, turns: int = 1000) -> dict:
    """Does a bounded being keep what it was told MOST, or what it was told LAST?

    One belief is asserted repeatedly throughout (the 'often' belief); a stream of
    one-off facts competes for the same bounded memory. If AIKR forgetting is doing
    something defensible, the often-repeated belief should survive.
    """
    rng = random.Random(SEED)
    s = BeliefStore(capacity=capacity)
    s.observe("anthem", "often-told", 3.0)
    for i in range(turns):
        if i % 10 == 0:
            s.observe("anthem", "often-told", 3.0)      # keep re-confirming it
        s.observe(f"noise{i}", f"v{rng.randrange(3)}", rng.choice([1.0, 3.0, 6.0]))

    survivor = s.active_for_key("anthem")
    recent = sum(1 for b in s.by_id.values()
                 if b.key.startswith("noise") and int(b.key[5:]) >= turns - capacity)

    # SECOND ARM, added after this workload misled us. Re-asserting every 10 turns
    # keeps the belief RECENT as well as frequent, so the original single arm could
    # not tell the two apart — and the answer it implied ("keeps what it was told
    # most") turned out to be false. This arm delivers the SAME total evidence up
    # front and then never mentions it again: frequency WITHOUT recency.
    rng2 = random.Random(SEED)
    s2 = BeliefStore(capacity=capacity)
    for _ in range(101):
        s2.observe("anthem", "often-told", 3.0)
    for i in range(turns):
        s2.observe(f"noise{i}", f"v{rng2.randrange(3)}", rng2.choice([1.0, 3.0, 6.0]))

    return {"capacity": capacity, "turns": turns,
            "often_told_survived": survivor is not None,
            "frontloaded_survived": s2.active_for_key("anthem") is not None,
            "its_confirmations": survivor.confirmations if survivor else 0,
            "recent_noise_retained": recent, "stored": len(s.by_id)}


def relational_survival(capacity: int, turns: int = 1000) -> dict:
    """Do AGREEMENTS survive AIKR?

    `drift` showed bounded forgetting keeps what is REPEATED. But an agreement is
    stated once — "we agreed the parser is the Cortex's job" — and then never again.
    So the drift result does not transfer, and whether the relational subject needs a
    durability floor in `eviction_key` is an open question rather than an assumption.
    This measures it before anything is changed.

    Three one-off beliefs are laid down early, one per subject, then a long stream of
    unrelated noise competes for the same bounded memory.
    """
    rng = random.Random(SEED)
    s = BeliefStore(capacity=capacity)
    rel = relation("mercy", "roy")
    s.observe("agreed", "parser-is-cortex-work", 3.0, subject=rel)
    s.observe("name", "roy", 3.0, subject=user("roy"))
    s.observe("stance", "honest", 3.0)                      # SELF, unprotected

    for i in range(turns):
        s.observe(f"noise{i}", f"v{rng.randrange(3)}", rng.choice([1.0, 3.0, 6.0]))

    return {
        "capacity": capacity, "turns": turns,
        "relation_survived": s.active_for("agreed", rel) is not None,
        "user_survived": s.active_for("name", user("roy")) is not None,
        "self_survived": s.active_for("stance") is not None,
        "stored": len(s.by_id),
    }


def main() -> int:
    out: dict = {}
    print("=" * 80)
    print("D — long-horizon behaviour: the properties PE-0's 3-turn corpus cannot test")
    print("=" * 80)

    print("\nCONVERGENCE — assert the same thing repeatedly; does belief settle?")
    out["convergence"] = [convergence(w) for w in (1.0, 3.0, 6.0)]
    for r in out["convergence"]:
        print(f"  weight {r['weight']:<4} final confidence {r['final_confidence']:.4f}  "
              f"saturated at turn {r['saturated_at_turn']}")
        print(f"    curve @turns 1,2,5,10,50,100,200: {r['curve_sample']}")

    print("\nFLIP COST — contrary turns needed to displace an incumbent "
          "(equal evidence weight):")
    out["flip_cost"] = [flip_cost(n) for n in (1, 2, 5, 10, 25, 50, 100)]
    print(f"  {'established by':>14} {'incumbent conf':>15} {'turns to flip':>14}")
    for r in out["flip_cost"]:
        n = r["turns_to_flip"] if r["flipped"] else "NEVER"
        print(f"  {r['established']:>14} {r['incumbent_confidence']:>15.4f} {str(n):>14}")

    # Does the law survive UNEQUAL weights? Added after an audit — the equal-weight
    # result alone cannot distinguish "one more turn" from "one more unit of evidence",
    # and those are very different claims about what the being is doing.
    print("\n  generality check — is the law about TURNS or about EVIDENCE MASS?")
    # Both truths have frequency 1.0, so expectation is monotone in confidence and
    # confidence is monotone in evidence: the challenger takes the slot the moment
    # k*contrary_w STRICTLY exceeds n*incumbent_w. Hence floor(...)+1, not ceil(...)+1
    # — they agree only when the ratio is an integer, which is why an equal-weight
    # sweep alone cannot tell the two formulas apart.
    print(f"    {'inc_w':>5} {'con_w':>5}  {'established -> turns to flip':<34} {'predicted':>28}")
    grid = []
    for iw, cw in ((3.0, 3.0), (3.0, 1.0), (1.0, 3.0), (6.0, 1.0), (1.0, 6.0), (3.0, 6.0)):
        ns = (1, 2, 5, 10, 25)
        got = [flip_cost(n, iw, cw, limit=2000)["turns_to_flip"] for n in ns]
        pred = [int(n * iw // cw) + 1 for n in ns]
        grid.append({"incumbent_w": iw, "contrary_w": cw, "established": list(ns),
                     "observed": got, "predicted": pred, "law_holds": got == pred})
        print(f"    {iw:>5} {cw:>5}  {str(got):<34} {str(pred):>28}"
              f"  {'OK' if got == pred else 'MISMATCH'}")
    out["flip_cost_generality"] = grid
    print(f"    law `floor(established * inc_w / con_w) + 1` holds in "
          f"{sum(g['law_holds'] for g in grid)}/{len(grid)} regimes")

    print("\nSTABILITY — live-set Jaccard between consecutive 100-turn windows:")
    out["stability"] = [stability(c) for c in CAPACITIES]
    for r in out["stability"]:
        print(f"  capacity {str(r['capacity']):<5} first {r['first']:.3f} -> "
              f"last {r['last']:.3f}  mean {r['mean']:.3f}  "
              f"{r['level'].upper()} ({r['trend']})")
        print(f"    {r['window_jaccard']}")

    print("\nDRIFT — under capacity, does it keep what it was told MOST?")
    out["drift"] = [drift(c) for c in (64, 16)]
    for r in out["drift"]:
        print(f"  capacity {r['capacity']:<4} re-asserted (frequent+recent): "
              f"{r['often_told_survived']}   front-loaded (frequent only): "
              f"{r['frontloaded_survived']}")

    print()
    print("RELATIONAL SURVIVAL — an agreement is stated ONCE; does it survive?")
    out["relational_survival"] = [relational_survival(c) for c in (64, 16)]
    for r in out["relational_survival"]:
        print(f"  capacity {r['capacity']:<4} relation={r['relation_survived']}  "
              f"user={r['user_survived']}  self={r['self_survived']}  "
              f"(stored {r['stored']})")
    if all(r["relation_survived"] and r["user_survived"]
           for r in out["relational_survival"]):
        print("  -> agreements and the other party survive (priority floor in effect)")
    else:
        print("  -> AGREEMENTS ARE EVICTED: eviction_key needs a relational floor")
    print("     `self=False` is CORRECT: an unprotected self-belief is ordinary."
          " Durable identity is what `seed` is for.")

    (HERE / "horizon-results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("\nwrote horizon-results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
