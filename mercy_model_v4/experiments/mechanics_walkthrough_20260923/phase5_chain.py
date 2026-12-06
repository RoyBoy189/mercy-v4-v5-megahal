import sys, importlib.util
import os
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase3_reach.py")
src = open(P, encoding="utf-8").read().split("acts = collections.Counter()")[0]   # reuse loader + wrappers only
g = {"__name__": "x"}; exec(src, g)
Agent, BeliefStore, genesis, SELF = g["Agent"], g["BeliefStore"], g["genesis"], g["SELF"]
from mercy_v4.truth import truth_to_evidence
convs = {}
for s, t in g["utterances"](): convs.setdefault(s, []).append(t)
for s, turns in convs.items():
    st = BeliefStore(capacity=512); genesis(st); a = Agent(st, hint=False, speaker="roy")
    log = []; hit = False
    for i, t in enumerate(turns):
        r = a.handle(t); o = r.ops or {}
        rule = st.active_for("pattern:i'm in x", SELF)
        touched = "i'm in" in t.lower() or o.get("induced") or o.get("key") == "city" or (o.get("provenance") == "taught")
        if touched:
            rs = f"rule f={rule.truth.frequency:.2f} w={sum(truth_to_evidence(rule.truth)):.1f}" if rule else "rule -"
            log.append(f"  t{i:3} {t[:70]!r}\n        -> {r.act} {o.get('key')}={o.get('value')} str={o.get('strength')} prov={o.get('provenance')} induced={o.get('induced')} | {rs}")
        if o.get("induced") == "i'm in x": hit = True
    if hit:
        print("CONVERSATION", s, len(turns), "turns"); print("\n".join(log))
        print("  END learned:", a.learned_patterns(), "\n  retired:", a.retired_patterns())
