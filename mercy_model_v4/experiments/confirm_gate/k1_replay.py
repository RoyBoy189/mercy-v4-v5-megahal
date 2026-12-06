"""K1: run the walkthrough's 5,390-turn reach replay with CONFIRM_GATE on or off.
    py -3 experiments/confirm_gate/k1_replay.py on|off
Non-adaptive replay: what Mercy would EMIT on recorded inputs, not what the talk would become.

Adds, via a wrapper on Agent.handle (no src change): every displacement carrying the
correction label or a gate tag, every blame with the turn that caused it, and SELF
displacements (K1b). Printed after the walkthrough's own report.
"""
import runpy, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from mercy_v4.agent import Agent
from mercy_v4.subject import SELF
Agent.CONFIRM_GATE = (sys.argv[1] == "on")
print("CONFIRM_GATE =", Agent.CONFIRM_GATE)

DISPLACE = {"supersede_active", "resolve_needs_check_to_active"}
events = {"forced": [], "self_displace": [], "blame": []}

_blame = Agent._blame_premise_rules
def blame(self, prior, weight):
    out = _blame(self, prior, weight)
    if out:
        events["blame"].append((out, prior.key, prior.value, getattr(self, "_turn_text", "")[:70]))
    return out
Agent._blame_premise_rules = blame

_handle = Agent.handle
def handle(self, text, **k):
    r = _handle(self, text, **k)
    ops = r.ops or {}
    if r.act in DISPLACE and ops.get("op") == "observe":
        if ops.get("strength") == "correction" or ops.get("gate"):
            events["forced"].append((ops.get("gate"), ops.get("key"), ops.get("value"), text[:70]))
        if ops.get("subject") == SELF and not str(ops.get("key", "")).startswith(("identity:", "value:", "bound:")):
            events["self_displace"].append((ops.get("key"), ops.get("value"), text[:70]))
    return r
Agent.handle = handle

runpy.run_path(str(REPO / "experiments/mechanics_walkthrough_20260923/phase3_reach.py"), run_name="__main__")

print("\n== K1 detail")
print(f"correction-labelled or gated displacements: {len(events['forced'])}")
for e in events["forced"]:
    print("   ", e)
print(f"SELF displacements (K1b): {len(events['self_displace'])}")
for e in events["self_displace"]:
    print("   ", e)
print(f"blames that retired/discredited a rule: {len(events['blame'])}")
for e in events["blame"]:
    print("   ", e)
