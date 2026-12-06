"""Scripted longitudinal traces that exercise the live regret instrument.

Speaks through Agent with rule-parser-friendly utterances so corrections are
classified (failure_mode / decision context), then writes a traces.jsonl the
offline aggregator can read.

    py -3 experiments/regret/make_traces.py --out experiments/regret/traces_scripted.jsonl
    py -3 experiments/regret/report.py experiments/regret/traces_scripted.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import BeliefStore  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402


#: Multi-session script: establish facts, park rivals, correct, reinforce,
#: misground, first-contact corrections, ignorance corrections. Designed so the
#: rule parser commits (templates it knows) — we are measuring regret modes, not
#: perception.
SCRIPT = [
    # session A — establish
    "my favorite color is blue",
    "my city is bergen",
    "my job is teacher",
    # challenger that loses (weak vs confirmed incumbent) — parks green
    "maybe my favorite color is green",
    # reinforce active
    "my favorite color is blue",
    # correction TO the parked rival (true regret_candidate path)
    "actually my favorite color is green",
    # correction to a NEW value (ignorance)
    "actually my favorite color is red",
    # supersede then restore superseded value (regret_candidate on SUPERSEDED)
    "my city is oslo",
    "actually my city is bergen",
    # first_contact correction (key never seen)
    "actually my pet is a cat",
    # ordinary updates
    "my hobby is hiking",
    "actually my hobby is climbing",
    "maybe my job is nurse",
    "my job is definitely teacher",
    "update my job to baker",
    "my drink is tea",
    "actually my drink is coffee",
    "my team is brann",
    "change my team to arsenal",
    "my season is winter",
    "actually my season is summer",
    "my season is summer",
    "you misheard me",
    "my movie is dune",
    "actually my movie is alien",
]


def log_turn(trace_path: Path, text: str, reply) -> None:
    record = {
        "t": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input": text,
        "act": reply.act,
        "ops": reply.ops,
        "understood": reply.ops is not None,
        "reply": reply.text,
    }
    with open(trace_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path,
                    default=Path("experiments/regret/traces_scripted.jsonl"))
    args = ap.parse_args()
    if args.out.exists():
        args.out.unlink()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    agent = Agent(BeliefStore(capacity=512), speaker="roy")
    modes = {}
    decisions = 0
    for text in SCRIPT:
        reply = agent.handle(text)
        log_turn(args.out, text, reply)
        ops = reply.ops or {}
        if "failure_mode" in ops:
            modes[ops["failure_mode"]] = modes.get(ops["failure_mode"], 0) + 1
        if "decision" in ops:
            decisions += 1
        print(f"you> {text}")
        print(f"     {reply.text[:100]}")
        if ops.get("failure_mode"):
            print(f"     failure_mode={ops['failure_mode']}")

    print(f"\nwrote {args.out}")
    print(f"failure_modes seen: {modes}")
    print(f"ranking decisions logged: {decisions}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
