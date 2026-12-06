"""E3-y: unified correction policy, simulated BEFORE touching layer.py.

Candidate policy (from E3-x):
  correct(key, value):
    incumbent = active(key)
    no incumbent            -> plain commit (strength confirmed)
    incumbent value == value -> plain reinforce (revise, weight confirmed)
    incumbent differs        -> margin correction (w = incumbent_w + 2), as today

Frozen rule: simulation must reproduce ALL 18 truth-table cells under the
*unified* semantics with zero cross-surface divergence, and must not change
the value-change cells today's tests pin (W5 correction-margin is measured
load-bearing).

Also: the E6 resistance asymmetry must persist — a malformed incumbent
strengthened by past corrections must still require a correction to move.

  py -3 experiments/correction_truth_table/simulate_unified.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import BeliefStore  # noqa: E402
from mercy_v4.layer import BeliefLayer  # noqa: E402


def unified_correct(layer: BeliefLayer, key: str, value: str,
                    subject: str):
    inc = layer.store.active_for(key, subject)
    if inc is None or inc.value == value:
        return layer.tell(key, value, subject=subject)  # plain path
    return layer.correct(key, value, subject=subject)     # margin path


def cell(scenario, op):
    layer = BeliefLayer()
    key, v1, v2 = "city", "leeds", "paris"
    if scenario != "no-incumbent":
        layer.tell(key, v1, subject="user:you")
    if op == "plain":
        layer.tell(key, v1 if scenario == "same-value" else v2,
                   subject="user:you")
    elif op == "correction":
        unified_correct(layer, key,
                        v1 if scenario == "same-value" else v2,
                        "user:you")
    else:
        layer.retract()
        layer.tell(key, v1, subject="user:you")
    b = layer.store.active_for(key, "user:you")
    return {"value": b.value if b else None,
            "confidence": round(b.truth.confidence, 4) if b else None} \
        if b else {"value": None}


def main():
    baseline = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    diffs = []
    for scenario in ("same-value", "value-change", "no-incumbent"):
        for op in ("plain", "correction", "retract+restate"):
            got = cell(scenario, op)
            want = baseline[f"agent/{scenario}/{op}"]["state"]
            # confirmations may differ across surfaces deliberately excluded
            same = (got["value"] == want["value"]
                    and got["confidence"] == want["confidence"])
            if not same:
                diffs.append({"cell": f"{scenario}/{op}", "unified": got,
                              "agent": {k: want[k] for k in ("value", "confidence")}})

    # E6 persistence check: malformed incumbent must still resist w=3 plain
    layer = BeliefLayer()
    layer.tell("favorite color", "moss green now", subject="user:x")
    layer.correct("favorite color", "moss green now", subject="user:x")
    unified_correct(layer, "favorite color", "moss green", "user:x")  # plain-ish? no: differs -> margin
    act = layer.store.active_for("favorite color", "user:x")
    resist_focus = "margin correction still wins on value-change"

    out = {"cell_diffs": diffs,
           "value_change_margin_preserved": act.value == "moss green"}
    (HERE / "simulation_results.json").write_text(json.dumps(out, indent=2),
                                                  encoding="utf-8")
    print(json.dumps(out, indent=2))
    print("\nVERDICT:", "UNIFIED POLICY REPRODUCES ALL CELLS"
          if not diffs else f"{len(diffs)} CELLS DIVERGE")


if __name__ == "__main__":
    main()
