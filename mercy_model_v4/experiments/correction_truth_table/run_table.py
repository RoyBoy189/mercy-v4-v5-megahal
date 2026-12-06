"""E3-x: complete correction-policy truth table, both surfaces.

Grid: {same-value, value-change, no-incumbent} x {plain, correction,
retract-then-restate} on both Agent (dialogue) and BeliefLayer (API).

Frozen before run: this table is the deliverable. Every cell records the
resulting (active value, confidence, last transition). Divergences between
surfaces and pathologies inside one surface are then enumerated from the
table — not sampled.

  py -3 experiments/correction_truth_table/run_table.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.layer import BeliefLayer  # noqa: E402


def snap_agent(a, key="city"):
    b = a.store.active_for(key, subject=a.about)
    if b is None:
        return {"value": None}
    return {"value": b.value, "confidence": round(b.truth.confidence, 4),
            "confirmations": b.confirmations}


def snap_layer(l, key="city", subject="user:you"):
    b = l.store.active_for(key, subject)
    if b is None:
        return {"value": None}
    return {"value": b.value, "confidence": round(b.truth.confidence, 4),
            "confirmations": b.confirmations}


def cell(surface, scenario, op):
    key, v1, v2 = "city", "leeds", "paris"
    if surface == "agent":
        a = Agent()
        if scenario != "no-incumbent":
            a.handle(f"my {key} is {v1}")
        if op == "plain":
            a.handle(f"my {key} is {v1 if scenario == 'same-value' else v2}")
        elif op == "correction":
            tgt = v1 if scenario == "same-value" else v2
            a.handle(f"actually my {key} is {tgt}")
        elif op == "retract+restate":
            src = v1 if scenario != "same-value" else v1
            a.handle("i didn't say that")
            a.handle(f"my {key} is {src}")
        s = snap_agent(a)
        return {"state": s, "replies_len": len(a.store.trace)}
    layer = BeliefLayer()
    if scenario != "no-incumbent":
        layer.tell(key, v1, subject="user:you")
    if op == "plain":
        layer.tell(key, v1 if scenario == "same-value" else v2,
                   subject="user:you")
    elif op == "correction":
        layer.correct(key, v1 if scenario == "same-value" else v2,
                      subject="user:you")
    elif op == "retract+restate":
        layer.retract()
        layer.tell(key, v1, subject="user:you")
    return {"state": snap_layer(layer)}


def main():
    surfaces = ["agent", "layer"]
    scenarios = ["same-value", "value-change", "no-incumbent"]
    ops = ["plain", "correction", "retract+restate"]
    table = {}
    for surf in surfaces:
        for sc in scenarios:
            for op in ops:
                table[f"{surf}/{sc}/{op}"] = cell(surf, sc, op)
    (HERE / "results.json").write_text(json.dumps(table, indent=2),
                                       encoding="utf-8")
    for k, v in table.items():
        s = v["state"]
        print(f"{k:<40} value={str(s.get('value')):<8} "
              f"c={s.get('confidence')} n={s.get('confirmations')}")

    # divergences: same (scenario, op), both surfaces, different snapshots
    print("\n== divergences ==")
    for sc in scenarios:
        for op in ops:
            a = table[f"agent/{sc}/{op}"]["state"]
            l_ = table[f"layer/{sc}/{op}"]["state"]
            if a != l_:
                print(f"{sc}/{op:<16} agent={a}  layer={l_}")


if __name__ == "__main__":
    main()
