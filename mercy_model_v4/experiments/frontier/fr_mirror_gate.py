"""MIRROR gate — does INTAKE SHAPE predict error better than CONFIDENCE does?

Move 2's gate, run BEFORE any `src/` change, so a failure costs the measurement and
not the integration.

WHY NOT "BEAT 0.178" LITERALLY. The plan said gate on beating E2's AUROC 0.178.
That number was measured against **PE-0 gold transition labels**. Scoring a shape
signal against **conversational outcome** is a different target, and claiming to
have beaten 0.178 across that gap would be exactly the apples-to-oranges move this
lane spent the week correcting in other people's work. So the gate is run
HEAD-TO-HEAD: both signals, same beliefs, same outcome measure, same data.
E2's finding is the motivation; the comparison is internal and fair.

  signal A  entry CONFIDENCE          -- what `self:unsure` uses today (agent.py:1112)
  signal B  INTAKE SHAPE risk         -- the shape's measured error rate, LEAVE-ONE-OUT

LEAVE-ONE-OUT IS NOT OPTIONAL. A shape's error rate computed from the belief being
scored is circular and would manufacture a pass. Each belief is scored against the
error rate of its shape computed from every OTHER belief.

OUTCOME is gold-free, reusing `fr_calibration.py`'s AGM-aware rule: a belief
displaced by a MARKED correction or retracted = `erred`; displaced by a plain
restatement = `revised`, ambiguous, EXCLUDED; never revisited = `untested`,
excluded. Only survived-vs-erred is scored.

    py -3 experiments/frontier/fr_mirror_gate.py

READ-ONLY. Nothing under src/ is written. Shapes are recomputed offline from the
utterance, not by instrumenting the agent.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "tca"))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

from tca1_replay import complete_cells, transcript  # noqa: E402

OUT_ROOT = HERE / "out"


def classify_shape(text: str) -> str:
    """Which surface produced this? Recomputed offline, in the agent's own order.

    `_handle_inner` tries self_assertion -> assertion -> tier1_assertion, and the
    ellipsis/learned-rule paths need conversational state this cannot see, so those
    land in `other`. That bucket is therefore heterogeneous and is reported as such.
    """
    if perception.self_assertion(text) is not None:
        return "self_assert"
    if perception.assertion(text) is not None:
        return "canonical"
    if perception.tier1_assertion(text) is not None:
        return "tier1"
    if perception.bare_key_value(text) is not None:
        return "bare_kv"
    return "other"


def auroc(scores, labels):
    """P(score(positive) > score(negative)), ties counted as 0.5. `labels` is 1 for
    the event being predicted (here: erred). Rank-based, no dependencies."""
    pos = [s for s, y in zip(scores, labels) if y == 1]
    neg = [s for s, y in zip(scores, labels) if y == 0]
    if not pos or not neg:
        return float("nan")
    wins = 0.0
    for p in pos:
        for n in neg:
            wins += 1.0 if p > n else (0.5 if p == n else 0.0)
    return wins / (len(pos) * len(neg))


def main() -> int:
    rows = []
    for root in sorted(REPO.glob("runs/mirror*")):
        for cell, days in sorted(complete_cells(root).items()):
            store = BeliefStore(capacity=512)
            genesis(store)
            a = Agent(store, speaker="roy")
            seen, entry, shape_of, born_cued = set(), {}, {}, {}
            slot_hist = defaultdict(list)
            for r in transcript(days):
                text = str(r.get("them") or "")
                low = text.lower()
                cued = any(c in low for c in perception.CORRECTION_CUES)
                a.handle(text)
                for bid, b in store.by_id.items():
                    if bid in seen or not b.subject.startswith("user:"):
                        continue
                    seen.add(bid)
                    entry[bid] = b.truth.confidence
                    shape_of[bid] = classify_shape(text)
                    born_cued[bid] = cued
                    slot_hist[(b.subject, b.key)].append(bid)
            for _slot, bids in slot_hist.items():
                for i, bid in enumerate(bids):
                    b = store.by_id[bid]
                    later = bids[i + 1:]
                    if later or b.status in ("SUPERSEDED", "REJECTED"):
                        nxt = later[0] if later else None
                        out = ("erred" if (nxt and born_cued.get(nxt))
                               or b.status == "REJECTED" else "revised")
                    elif b.status in ("VALIDATED", "PROVISIONAL"):
                        out = "survived" if len(bids) > 1 else "untested"
                    else:
                        out = "untested"
                    rows.append({"cell": "%s|%s" % (root.name, cell), "bid": bid,
                                 "confidence": entry[bid], "shape": shape_of[bid],
                                 "outcome": out})

    scored = [r for r in rows if r["outcome"] in ("survived", "erred")]
    print("=" * 84)
    print("MIRROR GATE — does intake SHAPE predict error better than CONFIDENCE?")
    print("Head-to-head, same beliefs, same gold-free outcome. LEAVE-ONE-OUT shape risk.")
    print("=" * 84)
    print("  beliefs formed %d   scorable (survived|erred) %d   excluded %d"
          % (len(rows), len(scored), len(rows) - len(scored)))
    print()
    by = defaultdict(Counter)
    for r in rows:
        by[r["shape"]][r["outcome"]] += 1
    print("  %-12s %9s %7s %9s %9s %9s" %
          ("shape", "survived", "erred", "revised", "untested", "err rate"))
    print("  " + "-" * 62)
    for s, c in sorted(by.items(), key=lambda kv: -(kv[1]["survived"] + kv[1]["erred"])):
        n = c["survived"] + c["erred"]
        er = ("%.2f" % (c["erred"] / n)) if n else "   -"
        print("  %-12s %9d %7d %9d %9d %9s"
              % (s, c["survived"], c["erred"], c["revised"], c["untested"], er))

    # ---- shape risk, held out BY CELL --------------------------------------
    # CORRECTION 2026-09-19, before scoring: leave-one-BELIEF-out is degenerate
    # here. Within a shape it hands an erred belief risk (err-1)/(n-1) and a
    # survived one err/(n-1) -- systematically LOWER risk to exactly the beliefs
    # being predicted. With two shapes at near-identical rates that adjustment
    # dominates and manufactures a perfect inversion (it produced AUROC 0.000).
    # That is the same defect CORE_PROBES' E2 amendment describes: "mechanically
    # entailed by the label, not an empirical discovery."
    #
    # Held out by CELL instead: a belief's shape risk is estimated from beliefs in
    # OTHER cells only, so nothing about the scored belief enters its own estimate.
    tot = defaultdict(Counter)
    err = defaultdict(Counter)
    for r in scored:
        tot[r["cell"]][r["shape"]] += 1
        err[r["cell"]][r["shape"]] += int(r["outcome"] == "erred")
    g_tot = Counter()
    g_err = Counter()
    for c in tot:
        g_tot.update(tot[c])
        g_err.update(err[c])
    global_rate = sum(g_err.values()) / len(scored)

    conf_scores, shape_scores, labels = [], [], []
    for r in scored:
        s, c = r["shape"], r["cell"]
        n_other = g_tot[s] - tot[c][s]
        e_other = g_err[s] - err[c][s]
        risk = (e_other / n_other) if n_other > 0 else global_rate
        shape_scores.append(risk)
        conf_scores.append(-r["confidence"])      # LOW confidence should predict error
        labels.append(int(r["outcome"] == "erred"))

    a_conf = auroc(conf_scores, labels)
    a_shape = auroc(shape_scores, labels)
    base = sum(labels) / len(labels)

    print()
    print("  predicting `erred`   (base rate %.2f, n=%d)" % (base, len(labels)))
    print("  %-34s %s" % ("signal", "AUROC"))
    print("  " + "-" * 46)
    print("  %-34s %.3f" % ("CONFIDENCE (what self:unsure uses)", a_conf))
    print("  %-34s %.3f" % ("INTAKE SHAPE (leave-one-out)", a_shape))
    print("  %-34s %.3f" % ("chance", 0.5))

    passed = a_shape > a_conf and a_shape > 0.5
    print()
    print("=" * 84)
    print("GATE: shape must beat BOTH confidence and chance   ->  %s"
          % ("PASS" if passed else "FAIL"))
    print("=" * 84)
    if not passed:
        print("  Per the plan's frozen rule, the mirror is NOT built. It is written up")
        print("  as a negative: a measured lean that does not predict which beliefs are")
        print("  wrong is decoration, and `self:unsure` keeps the signal it has.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-mirror-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "MIRROR_gate_shape_vs_confidence",
        "n_beliefs": len(rows), "n_scored": len(scored), "base_rate": base,
        "auroc_confidence": a_conf, "auroc_shape": a_shape, "passed": passed,
        "by_shape": {s: dict(c) for s, c in by.items()},
        "rows": rows,
    }, indent=2, default=str), encoding="utf-8")
    print("\nreceipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
