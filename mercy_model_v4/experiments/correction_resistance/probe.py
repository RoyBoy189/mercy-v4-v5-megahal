"""E6: malformed-incumbent correction resistance (pilot R2 arithmetic).

FROZEN before run: this is measurement only, no fix. Record for each script the
malformed incumbent's (value, confidence, expectation), whether a plain
restatement of the true value displaces it, the minimum challenger weight that
would displace it, and whether the correction-margin route (explicit 'no, ...')
recovers. If the recovery works but plain restatement fails at any incumbent
weight, that asymmetry is the pilot R2 defect quantified.

  py -3 experiments/correction_resistance/probe.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))
from mercy_v4.agent import Agent  # noqa: E402


def key_probe(turns):
    a = Agent()
    log = []
    for t in turns:
        r = a.handle(t)
        act = a.store.active_for("favorite color", subject=a.about)
        log.append({"turn": t, "reply": r.text,
                    "active": act.value if act else None,
                    "conf": round(act.truth.confidence, 4) if act else None,
                    "expect": round(act.truth.expectation(), 4) if act else None})
    return log


def sweep_min_weight(malformed_weight=6.0):
    """Direct store-level: how much evidence must the correct value bring?"""
    from mercy_v4 import BeliefStore
    from mercy_v4.subject import user
    out = []
    s = BeliefStore()
    s.observe("favorite color", "moss green now", 3.0, subject=user("probe"))
    s.observe("favorite color", "moss green now", malformed_weight,
              subject=user("probe"))
    inc = s.active_for("favorite color", user("probe"))
    for w in (1, 2, 3, 4, 6, 8, 10):
        s2 = BeliefStore()
        s2.observe("favorite color", "moss green now", 3.0, subject=user("probe"))
        s2.observe("favorite color", "moss green now", malformed_weight,
                   subject=user("probe"))
        s2.observe("favorite color", "moss green", float(w), subject=user("probe"))
        act = s2.active_for("favorite color", user("probe"))
        out.append({"challenger_w": w, "winner": act.value})
    out.append({"incumbent_confidence": round(inc.truth.confidence, 4),
                "incumbent_expectation": round(inc.truth.expectation(), 4)})
    return out


def main():
    script = [
        "my favorite color is moss green now",          # parser defect: extent
        "actually my favorite color is moss green now",  # user repeats, correction strength
        "my favorite color is moss green",               # plain restatement, w3
        "no, my favorite color is moss green",           # correction-margin route
    ]
    out = {"dialogue": key_probe(script), "weight_sweep": sweep_min_weight()}
    (HERE / "results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    for t in out["dialogue"]:
        print(f"  {t['turn'][:52]:<54} active={t['active']!r} e={t['expect']}")
    print("  sweep:", json.dumps(out["weight_sweep"]))


if __name__ == "__main__":
    main()
