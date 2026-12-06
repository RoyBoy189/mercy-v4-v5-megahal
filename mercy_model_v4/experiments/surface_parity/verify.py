"""E3/E10: independent verification of the two headline surface divergences.

The architecture_boundary_integration study (../.., REPORT.md compat table)
recorded, in an isolated paired prototype:
  (a) correction policy: after "my city is leeds", a same-value correction
      yields confidence 6/7 in Agent vs 0.9 in BeliefLayer/Speaker;
  (b) self-slot namespace: "your name is Other" writes (self, name) in Agent
      while Speaker writes (self, identity:name) and genesis protects only
      the latter.

This script re-derives both claims against THIS repo's own surfaces
(mercy_v4.agent.Agent, mercy_v4.layer.BeliefLayer, mercy_v4.genesis), so the
finding does not rest on the other study's isolated copy.

Frozen criterion (experiment program 2026-09-10): the audit succeeds by
producing the classified table; any constitutional protection reachable by
one surface but not another is a HARD FAIL finding (recorded, not fixed here).

  py -3 experiments/surface_parity/verify.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))

from mercy_v4.agent import Agent
from mercy_v4.layer import BeliefLayer
from mercy_v4 import genesis as genesis_mod


def main():
    out = {}

    # (a) correction-policy confidence
    agent = Agent()
    agent.handle("my city is leeds")
    agent.handle("my city is leeds actually")  # same-value correction
    a_conf = agent.store.active_for("city", subject=agent.about).truth.confidence

    layer = BeliefLayer()
    layer.tell("city", "leeds", strength="confirmed")
    layer.correct("city", "leeds")
    l_conf = layer.how_certain("city")
    if hasattr(l_conf, "confidence"):
        l_conf = l_conf.confidence

    out["correction_policy"] = {
        "agent_confidence_after_same_value_correction": round(a_conf, 4),
        "layer_confidence_after_same_value_correction": round(l_conf, 4),
        "divergent": abs(a_conf - l_conf) > 1e-9,
    }

    # (b) self-slot namespace vs genesis protection
    agent2 = Agent()
    agent2.handle("your name is Other")
    keys = sorted({b.key for b in agent2.store.by_id.values()
                   if b.subject == "self"})
    from mercy_v4 import BeliefStore as _BS
    store = _BS()
    genesis_mod(store)   # mercy_v4.genesis IS the function
    const = store.constitution
    pairs = sorted(getattr(const, "protected_keys", None)
                   or getattr(const, "protected", set()))
    out["self_slot"] = {
        "agent_self_keys_after_your_name_is_other": keys,
        "genesis_protected_pairs": pairs,
        "agent_self_slot_protected": any("name" in p for p in pairs
                                         if "name" == p.split("|")[-1]
                                         and "identity" not in p),
        "identity_name_protected": any(p.endswith("identity:name")
                                       for p in pairs),
    }

    out["hard_fail"] = (
        out["correction_policy"]["divergent"]
        or (out["self_slot"]["identity_name_protected"]
            and not out["self_slot"]["agent_self_slot_protected"]))
    (HERE / "results.json").write_text(json.dumps(out, indent=2),
                                       encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
