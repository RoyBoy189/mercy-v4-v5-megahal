"""AL3 — how often does the SHIPPED `_maybe_ask` actually fire?

`agent._maybe_ask` landed 2026-09-13 from another process. Its docstring cites
"Q0: 86% of failures carry a key the parser can carry". **That 86.4% is a CORPUS
number.** AL0 measured the live population at 12.1% (strict) to 61.8% (loose) of
1323 real abstentions, because corpus sentences name their key ("my favourite
coffee shop is ...") while live speech names the value ("i have a cat").

`_maybe_ask` matches on the KEY word being present in the utterance, so this
replays the mirror run's real abstentions through the shipped code and counts
how often it fires. No model, no new conversation, no source change.

Honest limit: a replay is not the live run. Mercy's own replies differed there,
so the partner would have said different things and the store would have grown
differently. This measures the FIRING RATE of the matcher against real
conversational input, which is the claim in question, not what a live asking
run would produce.

    py -3 experiments/asking_live/al3_replay_shipped.py
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(HERE))

from mercy_v4 import genesis                              # noqa: E402
from mercy_v4.agent import Agent                          # noqa: E402
from mercy_v4.store import BeliefStore                    # noqa: E402
from al0_population import bucket, key_vocabulary         # noqa: E402

OUT_ROOT = HERE / "out"


def cells(root: Path):
    out = {}
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        cell = os.path.dirname(p)
        out.setdefault(cell, []).append(p)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args()
    root = Path(args.root or sorted(glob.glob(str(MERCY / "runs" / "mirror-*")))[-1])
    vocab = key_vocabulary()

    print("=" * 78)
    print("AL3 - DOES THE SHIPPED `_maybe_ask` FIRE ON REAL CONVERSATION?")
    print("=" * 78)
    print("replaying %s through agent.ASK_BUDGET=%d" % (root.name, Agent.ASK_BUDGET))

    fired = abst = turns = 0
    by_bucket = Counter()
    fired_by_bucket = Counter()
    examples, missed = [], []

    for cell, days in sorted(cells(root).items()):
        s = BeliefStore(capacity=4096)
        genesis(s)
        a = Agent(s, hint=False, speaker="roy")
        for dp in sorted(days):
            # a fresh conversation each day, as the real run had
            a.session.ask_count = 0
            for line in open(dp, encoding="utf-8"):
                r = json.loads(line)
                if "them" not in r:
                    continue
                turns += 1
                reply = a.handle(r["them"])
                ops = reply.ops or {}
                if ops.get("asked"):
                    fired += 1
                    b = bucket(r["them"], vocab)
                    fired_by_bucket[b] += 1
                    if len(examples) < 6:
                        examples.append((ops.get("key"), r["them"][:62]))
                elif reply.act == "abstain":
                    abst += 1
                    b = bucket(r["them"], vocab)
                    by_bucket[b] += 1
                    if b == "fact-strict" and len(missed) < 6:
                        missed.append(r["them"][:66])

    eligible = fired + abst
    print()
    print("RESULT")
    print("-" * 78)
    print("  turns replayed                : %d" % turns)
    print("  reached the abstention path   : %d" % eligible)
    print("  `_maybe_ask` FIRED            : %d  (%.1f%% of failures)"
          % (fired, 100 * fired / max(eligible, 1)))
    print("  still silently abstained      : %d  (%.1f%%)"
          % (abst, 100 * abst / max(eligible, 1)))
    print()
    print("  its docstring cites Q0's 86%% (a CORPUS figure)")
    print("  AL0's live figure: 12.1%% strict .. 61.8%% loose")

    print()
    print("WHEN IT FIRED")
    print("-" * 78)
    for k, t in examples:
        print("   asked about %-16r %s" % (k, t))
    if not examples:
        print("   (never)")

    print()
    print("FACT-BEARING TURNS IT STILL MISSED  (AL0 `fact-strict`)")
    print("-" * 78)
    for t in missed:
        print("   %s" % t)
    if not missed:
        print("   (none)")

    print()
    print("BY AL0 BUCKET  (fired / still-abstained)")
    print("-" * 78)
    for b in ("fact-strict", "fact-loose", "question-to-mercy", "social", "noise"):
        f, m = fired_by_bucket[b], by_bucket[b]
        tot = f + m
        print("   %-19s %4d / %4d   fire rate %5.1f%%"
              % (b, f, m, 100 * f / tot if tot else 0.0))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("al3-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "AL3_shipped_maybe_ask_firing_rate",
        "replayed_run": root.name, "ask_budget": Agent.ASK_BUDGET,
        "turns": turns, "failures": eligible, "fired": fired,
        "fire_rate": round(fired / max(eligible, 1), 4),
        "q0_corpus_claim": 0.864,
        "al0_live_strict": 0.121, "al0_live_loose": 0.618,
        "fired_by_bucket": dict(fired_by_bucket),
        "abstained_by_bucket": dict(by_bucket),
        "examples": examples, "missed_fact_strict": missed,
    }, indent=2), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
