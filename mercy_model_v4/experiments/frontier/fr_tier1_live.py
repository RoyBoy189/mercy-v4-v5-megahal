"""FR-TIER1 live measurement — what did the shipped extension buy?

`tier1_assertion` shipped (2026-09-18) wired at `agent._handle_inner` after the
frozen-corpus gate cleared it (0 regressions / 768 toward gold / 63,562 rows).
This measures what it does on the live mirror replays, per MEASURE_SLOPES:
per-day trajectories, not endpoints.

Arms: T1-ON = shipped Agent; T1-OFF = identical but tier1 never fires.
Counts tier1 firings explicitly so the coverage claim has a denominator.

Non-adaptive replay. Receipt: out/fl-tier1-live-<ts>/receipt.json
"""
import json, os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
TRUTH = MERCY / "experiments" / "truth"
sys.path.insert(0, str(TRUTH))
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent
from mercy_v4.store import BeliefStore
from mercy_v4 import perception

from tr0_correctness import judge, SEED_PACK, parse_declared

DECLARED, _ = parse_declared(json.loads(SEED_PACK.read_text(encoding="utf-8"))["facts"])


class T1On(Agent):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.t1_fires = 0

    def _handle_inner(self, text):
        pre = perception.assertion(text)
        if pre is None and perception.tier1_assertion(text) is not None:
            self.t1_fires += 1
        return super()._handle_inner(text)


class T1Off(Agent):
    def _handle_inner(self, text):
        if perception.assertion(text) is None and \
                perception.tier1_assertion(text) is not None:
            self.last_primitive = None
        return super()._handle_inner(text)

    # the cleanest suppression is at the perception call, so disable globally
    # for this arm instead: patch module attr is global — avoid. Override
    # _assert dispatch by shadowing the lookup is fragile; simplest correct:
    def handle(self, text):
        import mercy_v4.agent as ag
        orig = ag.perception.tier1_assertion
        ag.perception.tier1_assertion = lambda t: None
        try:
            return super().handle(text)
        finally:
            ag.perception.tier1_assertion = orig


def replay(cls, root):
    import glob, os
    cells = {}
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        cells.setdefault(os.path.dirname(p), []).append(p)
    out_days = {}
    fires = 0
    turns = 0
    for _cell, days in sorted(cells.items()):
        a = cls(BeliefStore(capacity=4096))
        for dp in sorted(days):
            for line in open(dp, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "them" in r:
                    turns += 1
                    try:
                        a.handle(r["them"])
                    except Exception:
                        pass
            held = correct = 0
            for b in a.store.by_id.values():
                if not str(b.subject).startswith("user:") or not b.is_live():
                    continue
                held += 1
                v, _ = judge({"key": b.key, "value": b.value}, DECLARED)
                correct += (v == "correct")
            d = len([1 for _ in cells])  # placeholder, unused
            day_no = int(os.path.basename(dp)[4:6])
            agg = out_days.setdefault(day_no, {"held": 0, "correct": 0})
            agg["held"] += held
            agg["correct"] += correct
        fires += getattr(a, "t1_fires", 0)
    return {"turns": turns, "tier1_fires": fires, "days": out_days}


def main():
    import glob as g
    roots = [MERCY / "runs" / "mirror-20260913T042916Z",
             Path(sorted(g.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])]
    out = {}
    for root in roots:
        print(root.name)
        for cls, label in ((T1On, "T1-ON"), (T1Off, "T1-OFF")):
            r = replay(cls, root)
            out.setdefault(label, {})[root.name] = r
            print("  %-7s turns %4d  tier1 fires %3d" % (label, r["turns"], r["tier1_fires"]))
            for d in sorted(r["days"]):
                agg = r["days"][d]
                prec = agg["correct"] / agg["held"] if agg["held"] else float("nan")
                print("    day %d  held %3d  correct %2d  prec %.3f"
                      % (d, agg["held"], agg["correct"], prec))
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    d = HERE / "out" / ("fl-tier1-live-%s" % stamp)
    d.mkdir(parents=True, exist_ok=True)
    (d / "receipt.json").write_text(json.dumps(out, indent=2, default=str),
                                    encoding="utf-8")
    print("receipt: %s" % (d / "receipt.json"))


if __name__ == "__main__":
    main()
