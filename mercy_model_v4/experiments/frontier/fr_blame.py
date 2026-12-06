"""FR-A — is the learning loop's key-blindness real at a rate that matters?

Verified by hand before the prereg was frozen: `_blame_premise_rules` (agent.py:733)
blames only the rules behind THE PRIOR BELIEF ON THE KEY BEING WRITTEN. A rule that
files under the wrong key is never reached by a correction that lands on the right one.
The only thing that retires a rule is SELF-CONTRADICTION - the rule overwriting its own
output on its own key.

That is a property of the code. This measures whether the SETUP arises in real traffic,
because a blindness nothing ever walks into is not worth fixing.

Two populations:
  shipped   the tree as it runs - learned rules are rare (TR7: 7 minted in 2880 turns)
  frames    the same turns with the frames_seed pack installed, which produces ~290
            rule-derived writes and lets the mechanism be measured at volume

    py -3 experiments/frontier/fr_blame.py

READ-ONLY over src/ and runs/. `experiments/frames_seed/**` is PROBE's; it is read.

Prereg: experiments/frontier/PREREGISTRATION_LEARN.md
  FR-A1  cross-key correction-after-rule-write occurs <20 times in 4294 turns
  FR-A2  >80% of blame events that DO fire are self-contradiction, not correction
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import genesis  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.graph import DERIVED_FROM  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

OUT_ROOT = HERE / "out"
FRAMES = REPO / "experiments" / "frames_seed" / "first_person_pack.json"
LOOKAHEAD = 3


def cells():
    out = {}
    for p in sorted(REPO.glob("runs/mirror*/*/*/day_*.jsonl")):
        out.setdefault(p.parent, []).append(p)
    return out


def turns_of(paths):
    rows = []
    for p in sorted(paths):
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if "turn" in r:
                rows.append(r)
    return rows


class WatchAgent(Agent):
    """Records every blame event and its cause. Instrumentation only - it wraps
    `_blame_premise_rules` and calls straight through, changing no behaviour."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.blames = []
        self._writing_key = None

    def _assert(self, text, key, value, **kw):
        self._writing_key = key
        try:
            return super()._assert(text, key, value, **kw)
        finally:
            self._writing_key = None

    def _blame_premise_rules(self, prior, weight):
        out = super()._blame_premise_rules(prior, weight)
        if out:
            self.blames.append({
                "turn": getattr(self, "_turn_no", None),
                "rules": list(out),
                "displaced_key": getattr(prior, "key", None),
                "displaced_value": getattr(prior, "value", None),
                "writing_key": self._writing_key,
                "cause": ("self_contradiction"
                          if self._writing_key == getattr(prior, "key", None)
                          else "cross_key"),
            })
        return out


def run_cell(turns, frames):
    store = BeliefStore(capacity=4096)
    genesis(store)
    a = WatchAgent(store, speaker="roy")
    if frames:
        for fr in frames:
            a.learn_pattern(fr["surface"], fr["key"])
    rule_writes = []          # (turn_index, key, value)
    for i, r in enumerate(turns):
        a._turn_no = i
        reply = a.handle(str(r.get("them") or ""))
        o = reply.ops or {}
        if o.get("op") != "observe" or not o.get("key"):
            continue
        b = store.active_for(o["key"], a.about)
        if b is None:
            continue
        derived = any(e.source == b.bid and e.edge_type == DERIVED_FROM
                      for e in store.edges)
        if derived:
            rule_writes.append({"i": i, "key": o["key"], "value": o.get("value")})
    return a, rule_writes


def cross_key_opportunities(turns, rule_writes, agent_cls_writes):
    """A rule-derived write followed within LOOKAHEAD turns by a correction landing
    on a DIFFERENT key - the setup blame cannot see."""
    by_i = {w["i"]: w for w in rule_writes}
    found = []
    for w in rule_writes:
        for j in range(w["i"] + 1, min(w["i"] + 1 + LOOKAHEAD, len(agent_cls_writes))):
            nxt = agent_cls_writes.get(j)
            if not nxt:
                continue
            if nxt["strength"] == "correction" and nxt["key"] != w["key"]:
                found.append({"rule_write_turn": w["i"], "rule_key": w["key"],
                              "correction_turn": j, "correction_key": nxt["key"],
                              "correction_value": nxt["value"]})
                break
    return found


def main() -> int:
    frames = json.loads(FRAMES.read_text(encoding="utf-8"))["frames"]
    report = {}
    for label, pack in (("shipped", None), ("frames", frames)):
        tot_turns = tot_rule_writes = 0
        blames = []
        cross = []
        for cell, paths in sorted(cells().items()):
            turns = turns_of(paths)
            tot_turns += len(turns)
            a, rule_writes = run_cell(turns, pack)
            tot_rule_writes += len(rule_writes)
            blames.extend(a.blames)
            # re-walk for corrections, recording every observe by turn index
            store = BeliefStore(capacity=4096)
            genesis(store)
            b = Agent(store, speaker="roy")
            if pack:
                for fr in pack:
                    b.learn_pattern(fr["surface"], fr["key"])
            writes = {}
            for i, r in enumerate(turns):
                o = b.handle(str(r.get("them") or "")).ops or {}
                if o.get("op") == "observe" and o.get("key"):
                    writes[i] = {"key": o["key"], "value": o.get("value"),
                                 "strength": o.get("strength")}
            cross.extend(cross_key_opportunities(turns, rule_writes, writes))

        causes = Counter(x["cause"] for x in blames)
        report[label] = {"turns": tot_turns, "rule_derived_writes": tot_rule_writes,
                         "blame_events": len(blames), "causes": dict(causes),
                         "cross_key_opportunities": len(cross),
                         "examples": cross[:10], "blames": blames[:20]}
        print("=" * 84)
        print("  %s" % label.upper())
        print("=" * 84)
        print("  turns replayed                 %d" % tot_turns)
        print("  rule-derived writes            %d" % tot_rule_writes)
        print("  blame events that FIRED        %d   %s" % (len(blames), dict(causes)))
        print("  cross-key correction setups    %d   (rule write, then a correction on a"
              % len(cross))
        print("                                     DIFFERENT key within %d turns)" % LOOKAHEAD)
        for x in cross[:6]:
            print("     t%-4d %-14s -> t%-4d correction on %-14s = %s"
                  % (x["rule_write_turn"], x["rule_key"], x["correction_turn"],
                     x["correction_key"], str(x["correction_value"])[:26]))
        print()

    sh, fr = report["shipped"], report["frames"]
    fr_a1 = fr["cross_key_opportunities"] < 20
    tot_bl = fr["blame_events"]
    self_share = (fr["causes"].get("self_contradiction", 0) / tot_bl) if tot_bl else None
    fr_a2 = self_share is not None and self_share > 0.80

    print("=" * 84)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 84)
    print("  FR-A1  cross-key setups <20            %-6s   shipped %d, frames %d"
          % ("HELD" if fr_a1 else "BROKEN", sh["cross_key_opportunities"],
             fr["cross_key_opportunities"]))
    print("  FR-A2  >80%% of blames self-contradiction %-6s  %s"
          % ("HELD" if fr_a2 else "BROKEN",
             "no blame events" if self_share is None else "%.0f%% of %d" % (100*self_share, tot_bl)))
    print()
    print("  If FR-A1 holds, the blindness is real but INERT: nothing walks into it,")
    print("  and fixing credit assignment buys nothing on this traffic.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-blame-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_A_blame_reachability", "lookahead": LOOKAHEAD,
        "populations": report, "scored": {"FR-A1": fr_a1, "FR-A2": fr_a2},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
