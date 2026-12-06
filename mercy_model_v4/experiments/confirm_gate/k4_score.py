"""K4 scorer for a live CONFIRM-GATE run (prereg §4 K4). Written before the run.

    py -3 experiments/confirm_gate/k4_score.py experiments/frontier/out/fl-ask-<stamp>

Reads the receipt's per-turn records and never calls a model. For every displacement
(supersede / resolve), the (key, value) that won is scored with the shared TR6
`classify`, imported and not edited. Partner = seed_pack persona, so TR6 applies.

Harness self-check: the agent is deterministic given its inputs, so replaying the logged
partner turns through a fresh gate-on agent must reproduce every logged act. If it
does not, the receipt was not produced by this tree and every number is void.
"""
import collections, glob, json, os, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "truth"))
from mercy_v4 import BeliefStore, genesis
from mercy_v4.agent import Agent
from tr0_correctness import SEED_PACK, parse_declared
from tr6_open_keys import classify, pack_lines

TRUE = {"declared-correct", "open-key-true-strict"}
FALSE = {"declared-wrong", "metalanguage", "discourse", "hedge"}
DISPLACE = {"supersede_active", "resolve_needs_check_to_active"}


def main(root: str) -> int:
    pack = json.loads(SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = parse_declared(pack["facts"])
    lines = pack_lines(pack)
    c = collections.Counter()
    disp = []
    mismatches = 0
    for f in sorted(glob.glob(os.path.join(root, "cell*.jsonl"))):
        store = BeliefStore(capacity=512); genesis(store)
        agent = Agent(store, hint=False, speaker="roy")
        assert agent.CONFIRM_GATE, "K4 is the gate-on arm"
        for line in open(f, encoding="utf-8"):
            r = json.loads(line)
            if "them" not in r:
                continue
            c["turns"] += 1
            replay = agent.handle(r["them"])
            if replay.act != r["act"]:
                mismatches += 1
            ops = r.get("ops") or {}
            if ops.get("parked") == "awaiting_confirmation":
                c["confirm_asked"] += 1
            if r["act"] == "dispute":
                c["disputes"] += 1
            if ops.get("gate") == "authoritative_correction":
                c["authoritative_writes"] += 1
            if ops.get("disposition") == "kept":
                c["confirm_declined"] += 1
            if ops.get("gate") == "implicit_correction":
                c["implicit_writes"] += 1
            if r["act"] in DISPLACE and ops.get("key"):
                cls = classify(ops["key"], str(ops["value"]), declared, lines)
                disp.append((os.path.basename(f), r["turn"], ops.get("gate"), ops["key"], ops["value"], cls))
    t = c["turns"] or 1
    print(f"receipt {root}")
    print(f"HARNESS SELF-CHECK: replay act mismatches = {mismatches} "
          f"({'OK' if mismatches == 0 else 'VOID - receipt not from this tree'})")
    print(f"turns {c['turns']}")
    print(f"K4b confirm questions {c['confirm_asked']} = {100 * c['confirm_asked'] / t:.2f}% of turns "
          f"(kill line 10%) -> {'HELD' if c['confirm_asked'] / t <= 0.10 else 'BROKEN'}")
    print(f"K4c reach: implicit writes {c['implicit_writes']} · asked {c['confirm_asked']} · "
          f"declined {c['confirm_declined']} · authoritative writes {c['authoritative_writes']} · disputes {c['disputes']}")
    tr = [d for d in disp if d[5] in TRUE]; fa = [d for d in disp if d[5] in FALSE]
    n = len(tr) + len(fa)
    rate = len(tr) / n if n else float("nan")
    verdict = ("DESCRIPTIVE (n<10)" if n < 10 else ("HELD" if rate > 0.25 else "BROKEN"))
    print(f"K4d displacements {len(disp)}; scorable {n}; true {len(tr)} false {len(fa)}; "
          f"true-rate {rate:.2f} vs 0.25 -> {verdict}")
    for d in disp:
        print("   ", d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
