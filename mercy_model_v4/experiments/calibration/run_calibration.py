"""E2 — does the being know when it is wrong?

NARS attaches an `expectation` to every decision, and we have 3,756 turns with ground
truth. Nobody has asked whether that number is INFORMATIVE ABOUT CORRECTNESS.

This matters more than it sounds. Mercy's designed behaviour is honest abstention, and
that is the central safety claim of the architecture. But abstention is only honest if
the confidence driving it tracks something real. If confidence carries no information
about correctness, "I'm not sure" is a decorative utterance.

Two confidence signals are scored, because they are not the same thing:

  decided   expectation of the belief holding the active slot after the turn
            — "how strongly do I hold the conclusion I reached?"
  margin    |E(incoming) - E(incumbent)| at the moment of choosing
            — "how close was this call?"  A decision made on a hair's-breadth
            margin should be likelier to be wrong; that is the real test.

THE LEAKAGE TRAP, stated before running: evidence weight is derived from Mercy's
verification signal, which correlates with the gold label. A naive AUROC could therefore
look good for entirely the wrong reason. The control is to recompute AUROC WITHIN a
single evidence-weight stratum. If separation survives stratification, confidence
carries information the input weight did not already supply. If it vanishes, confidence
is a relabelled input — a clock register with a probability attached.

PREDICTION (committed before running): AUROC 0.60-0.70 unstratified, ~0.5 within
stratum. I expect confidence to be mostly a repackaging of the input weight.

    py -3 experiments/calibration/run_calibration.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP))
sys.path.insert(0, str(EXP.parent / "src"))

from pe0_oracle_arm import (  # noqa: E402
    BELIEF_FAMILIES, DEV, evidence_weight, observation_key, observation_value, seed_store,
)


def auroc(scores_labels: list[tuple[float, int]]) -> float | None:
    """Rank-based AUROC with proper tie handling (Mann-Whitney U).

    Ties matter enormously here: `positive_evidence` maps a small set of discrete
    weights, so scores are heavily tied. Treating ties as wins would manufacture
    separation that does not exist.
    """
    pos = [s for s, y in scores_labels if y == 1]
    neg = [s for s, y in scores_labels if y == 0]
    if not pos or not neg:
        return None
    ordered = sorted(scores_labels, key=lambda t: t[0])
    ranks: dict[int, float] = {}
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and ordered[j + 1][0] == ordered[i][0]:
            j += 1
        avg = (i + j) / 2 + 1                      # average rank over the tie block
        for k in range(i, j + 1):
            ranks[k] = avg
        i = j + 1
    rank_sum_pos = sum(ranks[k] for k, (_, y) in enumerate(ordered) if y == 1)
    n1, n0 = len(pos), len(neg)
    return (rank_sum_pos - n1 * (n1 + 1) / 2) / (n1 * n0)


def ece(scores_labels: list[tuple[float, int]], bins: int = 10) -> tuple[float, list]:
    """Expected calibration error + the reliability curve it is computed from."""
    buckets: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for s, y in scores_labels:
        buckets[min(int(s * bins), bins - 1)].append((s, y))
    total = len(scores_labels)
    err = 0.0
    curve = []
    for b in sorted(buckets):
        rows = buckets[b]
        conf = sum(s for s, _ in rows) / len(rows)
        acc = sum(y for _, y in rows) / len(rows)
        err += len(rows) / total * abs(conf - acc)
        curve.append({"bin": f"{b/bins:.1f}-{(b+1)/bins:.1f}", "n": len(rows),
                      "mean_confidence": conf, "accuracy": acc})
    return err, curve


def collect() -> list[dict]:
    """One row per scored turn: the two confidence signals, the stratum, and the label."""
    rows: list[dict] = []
    with open(DEV, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            registry = row["registry"]
            for turn in row["turns"]:
                gold = turn["replay_witness"].get("authoritative_transition")
                if gold is None or gold not in BELIEF_FAMILIES:
                    continue
                proposal = turn["oracle_proposal"]
                key = observation_key(proposal, registry)
                value = observation_value(proposal, turn["envelope"], turn.get("returned_slice"))
                if key is None or value is None:
                    continue

                weight = evidence_weight(proposal)
                store = seed_store(turn["replay_witness"]["before_state"], registry)

                # confidence signals must be read AT DECISION TIME, before observing
                from mercy_v4.truth import positive_evidence
                incoming_e = positive_evidence(weight).expectation()
                incumbent = store.active_for_key(key)
                incumbent_e = incumbent.truth.expectation() if incumbent else None
                margin = abs(incoming_e - incumbent_e) if incumbent_e is not None else incoming_e

                transition, _ = store.observe(key, value, weight)
                winner = store.active_for_key(key)
                rows.append({
                    "gold": gold, "correct": int(transition == gold),
                    "weight": weight,
                    "decided": winner.truth.expectation() if winner else incoming_e,
                    "margin": margin,
                    "contested": incumbent_e is not None,
                })
    return rows


def report(name: str, rows: list[dict], signal: str) -> dict:
    sl = [(r[signal], r["correct"]) for r in rows]
    a = auroc(sl)
    e, curve = ece(sl)
    acc = sum(r["correct"] for r in rows) / len(rows) if rows else 0.0
    print(f"  {name:<34} n={len(rows):>5}  acc={acc:>6.1%}  "
          f"AUROC={'n/a' if a is None else f'{a:.3f}'}  ECE={e:.3f}")
    return {"n": len(rows), "accuracy": acc, "auroc": a, "ece": e, "curve": curve}


def main() -> int:
    rows = collect()
    out: dict = {"n": len(rows)}

    print("=" * 78)
    print("E2 — is the being's confidence informative about its correctness?")
    print("=" * 78)
    print(f"scored turns: {len(rows)}   overall accuracy: "
          f"{sum(r['correct'] for r in rows)/len(rows):.1%}\n")

    for signal in ("decided", "margin"):
        print(f"signal = {signal!r}")
        out[signal] = {"all": report("all turns", rows, signal)}

        # THE CONTROL: within a single evidence-weight stratum, the input signal is
        # held constant, so any remaining separation is confidence's own contribution.
        strata = defaultdict(list)
        for r in rows:
            strata[r["weight"]].append(r)
        for w in sorted(strata):
            out[signal][f"weight={w}"] = report(f"  stratum: evidence weight {w}",
                                                strata[w], signal)

        # contested turns only — where a decision was actually made against an incumbent
        contested = [r for r in rows if r["contested"]]
        if contested:
            out[signal]["contested"] = report("  contested turns only", contested, signal)
        print()

    print("per-family accuracy (where the interesting decisions live):")
    fam = defaultdict(lambda: [0, 0])
    for r in rows:
        fam[r["gold"]][0] += 1
        fam[r["gold"]][1] += r["correct"]
    for k in sorted(fam):
        n, ok = fam[k]
        print(f"  {k:<40} {n:>5} {ok/n:>7.1%}")

    (HERE / "e2-calibration-results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("\nwrote e2-calibration-results.json")
    print("\nPREDICTION was: AUROC 0.60-0.70 overall, ~0.5 within-stratum "
          "(confidence merely repackages the input weight).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
