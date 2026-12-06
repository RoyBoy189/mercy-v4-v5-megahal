"""Phase 3 reachability replay. In-process monkeypatch counters only; no file writes
outside stdout, no network. Corpus + fresh-being-per-source rule copied from
experiments/frontier/fr_selfcensus.py so denominators are comparable.
NON-ADAPTIVE REPLAY: measures what Mercy would EMIT on these inputs, not what the
conversation would become.
"""
import collections, glob, json, os, sys, inspect
from pathlib import Path

REPO = Path(r"C:\Users\roypo\OneDrive\Desktop\IdenityExperiments\mercy_model_v4")
WORKSPACE = REPO.parent
sys.path.insert(0, str(REPO / "src"))
from mercy_v4 import BeliefStore, genesis
from mercy_v4.agent import Agent
from mercy_v4.subject import SELF

def corpora():
    pats = [
        (REPO / "experiments/frontier/out", "*/*.jsonl"),
        (WORKSPACE / "adaptive_conversation_pilot_20260920/runs", "*/turns.jsonl"),
        (REPO / "experiments/live_pilot/runs", "*/*/*.jsonl"),
        (REPO / "experiments/mirror/out", "*/*.jsonl"),
        (REPO / "experiments/asking_live/out", "*/*.jsonl"),
    ]
    out = []
    for root, pat in pats:
        if root.exists():
            out.extend(sorted(glob.glob(str(root / pat))))
    return out

def utterances():
    for f in corpora():
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    t = r.get("them") or r.get("input") or ""
                    if t:
                        yield os.path.basename(os.path.dirname(f)), str(t)
        except Exception:
            continue

calls = collections.Counter()      # method -> times entered
nonnull = collections.Counter()    # method -> times it returned something truthy
route_of_assert = collections.Counter()
label_by_route = collections.Counter()
examples = collections.defaultdict(list)

# map _handle_inner caller line -> route name, by reading the source once
src_lines, start = inspect.getsourcelines(Agent._handle_inner)
def route_for(lineno):
    txt = "".join(src_lines[: lineno - start + 1])
    # last route marker seen above the call line
    marks = [("self_assertion", "mine = perception.self_assertion"),
             ("assertion/tier1", "pair = self._plural_assertion"),
             ("value_correction", "vc = perception.value_correction"),
             ("pending_slot_answer", "if pending_key:\n            cand"),
             ("focus_ellipsis", "focus = perception.focus_assertion"),
             ("learned_rule", "for surface, target in self.learned_patterns"),
             ("place_pending", "placed = self._place_pending")]
    best, pos = "other", -1
    for name, m in marks:
        p = txt.rfind(m)
        if p > pos:
            best, pos = name, p
    return best

def wrap(name, record_route=False):
    orig = getattr(Agent, name)
    def w(self, *a, **k):
        calls[name] += 1
        if record_route:
            fr = sys._getframe(1)
            r = route_for(fr.f_lineno) if fr.f_code.co_name == "_handle_inner" else fr.f_code.co_name
            route_of_assert[r] += 1
            self._last_route = r
        out = orig(self, *a, **k)
        if out:
            nonnull[name] += 1
            if len(examples[name]) < 4 and name in ("_blame_premise_rules", "_credit_premise_rules",
                                                    "_induce_from_unparsed"):
                examples[name].append(repr(out)[:100])
        return out
    setattr(Agent, name, w)

wrap("_assert", record_route=True)
for n in ["_refuse", "_maybe_dispute", "_blame_premise_rules", "_credit_premise_rules",
          "_induce_from_unparsed", "_answer", "_maybe_ask", "_abstain_ladder", "_inquire",
          "_place_pending", "learn_pattern", "_divergence_note"]:
    wrap(n)

acts = collections.Counter()
writes_by_route = collections.Counter()
supersede_by_route_label = collections.Counter()
self_writes = []
turns = 0
last_src = None
agent = None
for src, text in utterances():
    if src != last_src:
        store = BeliefStore(capacity=512); genesis(store)
        agent = Agent(store, hint=False, speaker="roy"); last_src = src
    agent._last_route = None
    turns += 1
    try:
        r = agent.handle(text)
    except Exception as exc:
        acts["EXC:" + type(exc).__name__] += 1
        continue
    acts[r.act] += 1
    ops = r.ops or {}
    if ops.get("op") == "observe":
        rt = agent._last_route or "?"
        writes_by_route[rt] += 1
        label_by_route[(rt, ops.get("strength"))] += 1
        if r.act in ("supersede_active", "resolve_needs_check_to_active"):
            supersede_by_route_label[(rt, ops.get("strength"), r.act)] += 1
        if ops.get("subject") == SELF and not str(ops.get("key", "")).startswith(("identity:", "value:", "bound:")):
            self_writes.append((rt, ops.get("key"), ops.get("value"), text[:60]))

def pct(n): return f"{n:6d} {100*n/turns:6.2f}%"
print(f"TURNS {turns}  (non-adaptive replay; hint=False; fresh being per source dir)")
print("\n== acts (top 20)"); [print(f"  {k:36}{pct(v)}") for k, v in acts.most_common(20)]
print("\n== method reach: entered / returned-truthy")
for n in sorted(calls, key=lambda n: -calls[n]):
    print(f"  {n:24} {calls[n]:6d} / {nonnull[n]:6d}")
for n in ["_blame_premise_rules", "_credit_premise_rules", "_induce_from_unparsed", "_divergence_note"]:
    if n not in calls: print(f"  {n:24}      0 /      0   (never entered)")
print("\n== _assert entries by cascade route"); [print(f"  {k:24}{pct(v)}") for k, v in route_of_assert.most_common()]
print("\n== observe WRITES by route x strength label"); [print(f"  {k[0]:22}{str(k[1]):12}{v:6d}") for k, v in sorted(label_by_route.items(), key=lambda kv: -kv[1])]
print("\n== displacements (supersede/resolve) by route x label"); [print(f"  {k[0]:22}{str(k[1]):12}{k[2]:32}{v:5d}") for k, v in sorted(supersede_by_route_label.items(), key=lambda kv: -kv[1])]
print(f"\n== non-constitutional SELF writes: {len(self_writes)}")
for s in self_writes[:12]: print("  ", s)
print("\n== examples"); [print(" ", k, v) for k, v in examples.items()]
