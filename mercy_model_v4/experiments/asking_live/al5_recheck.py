"""AL5 — the ask channel under the A2 (slot-plain) tree. Re-measure.

AL4 measured the ask path on the PRE-A2 tree: targeted asking beat random on
targeting (rho 0.24 vs 0.083) and still bought 0 correct / 2 wrong. The A2
ship (receipt `experiments/truth/out/a2-20260918T133702Z`) changed exactly the
write path an answered question uses (slot answers no longer inherit the
incumbent's mass), so the AL4 number is stale.

Replay only (no partner budget): for every turn where Mercy's reply was a
clarify ASK, look at the next partner turn: did it resolve, did a belief land
on the asked key, and how does the TR0 judge score that belief? Arms: shipped
(A2 on) vs A0-style (slot answers forced to correction) so the delta is
attributable to A2 and nothing else.

Non-adaptive replay. Receipt: out/al5-<ts>/receipt.json
"""
import glob
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
TRUTH = MERCY / "experiments" / "truth"
sys.path.insert(0, str(TRUTH))
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent
from mercy_v4.store import BeliefStore

sys.path.insert(0, str(TRUTH))
from tr0_correctness import judge, SEED_PACK, parse_declared  # noqa: E402
from a2_decision import A0Agent  # noqa: E402  (the pre-A2 slot behaviour)

DECLARED, _ = parse_declared(json.loads(SEED_PACK.read_text(encoding="utf-8"))["facts"])


def replay(cls, root):
    cells = {}
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        cells.setdefault(os.path.dirname(p), []).append(p)
    asks = answered = written = 0
    verdicts = {"correct": 0, "wrong": 0, "malformed": 0, "unscorable": 0, None: 0}
    for _cell, days in sorted(cells.items()):
        a = cls(BeliefStore(capacity=4096))
        pending_ask_key = None
        for dp in sorted(days):
            for line in open(dp, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "them" not in r:
                    continue
                before_keys = {}
                for b in a.store.by_id.values():
                    if b.is_live() and str(b.subject).startswith("user:"):
                        before_keys[b.bid] = b.value
                prev_alive = {bid for bid, v in before_keys.items()}
                reply = a.handle(r["them"])
                if pending_ask_key is not None:
                    key = pending_ask_key
                    pending_ask_key = None
                    answered += 1
                    wrote = False
                    for bid, b in a.store.by_id.items():
                        if (bid not in prev_alive and b.is_live()
                                and str(b.subject).startswith("user:")
                                and b.key == key):
                            wrote = True
                            v, _ = judge({"key": b.key, "value": b.value},
                                         DECLARED)
                            verdicts[v] += 1
                    written += wrote
                ops = getattr(reply, "ops", None) or {}
                if getattr(reply, "act", None) == "clarify" and ops.get("asked"):
                    asks += 1
                    pending_ask_key = ops.get("key")
    return {"asks": asks, "answer_turns": answered, "writes": written,
            "verdicts": {k: v for k, v in verdicts.items() if v}}


def main():
    roots = [MERCY / "runs" / "mirror-20260913T042916Z",
             Path(sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])]
    out = {}
    for root in roots:
        print(root.name)
        for cls, label in ((Agent, "A2-shipped"), (A0Agent, "A0-forced")):
            r = replay(cls, root)
            out.setdefault(label, {})[root.name] = r
            print("  %-10s asks %3d  answer-turns %3d  writes %3d  verdicts %s"
                  % (label, r["asks"], r["answer_turns"], r["writes"],
                     r["verdicts"]))
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    d = HERE / "out" / ("al5-%s" % stamp)
    d.mkdir(parents=True, exist_ok=True)
    (d / "receipt.json").write_text(json.dumps(out, indent=2, default=str),
                                    encoding="utf-8")
    print("receipt: %s" % (d / "receipt.json"))


if __name__ == "__main__":
    main()
