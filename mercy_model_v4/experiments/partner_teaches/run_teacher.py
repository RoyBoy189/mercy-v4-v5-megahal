"""Teacher-day v2: teaching is an obligation, not a suggestion.

v1 measured: with teaching optional, the partner simply switches to talking
in the grammar Mercy already passes. Here the partner CANNOT proceed past an
abstention without first producing a teach action, and the teach text comes
from a constrained prompt that returns exactly one line:

    teach: "<utterance with ONE slot replaced by x>" -> <one-word key>

The partner never touches the constitution (its answer is itself evidence,
weighed at half trust). Every turn is logged.

  py -3 experiments/mirror/teacher_day2.py --day 4 --turns 8
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "dialogue"))
sys.path.insert(0, str(HERE))

from mercy_v4 import BeliefStore, genesis, load, load_session, save  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.agent import Session  # noqa: E402
from partner import make_partner  # noqa: E402

# State and logs live OUTSIDE experiments/mirror/ — the mirror study owns that
# directory, and "one bad glob away from being read as study state" was a real
# near-miss (recorded elsewhere). These names live under partner_teaches/.
TEACH_DIR = REPO / "experiments" / "partner_teaches"
TEACH_DIR.mkdir(exist_ok=True)
STATE = TEACH_DIR / "teacher_state.json"
LOG = TEACH_DIR / "teach_day_{:02d}_v2.jsonl"

TEACHER_SYSTEM = """You are coaching a symbolic memory system named Mercy.

Mercy is a belief store with ONLY the template grammar "my <thing> is <value>"
and a few variants. It cannot read natural English. When it fails a turn it
says "I don't follow". Your job is to TEACH it the mapping before moving on.

Rules:
- One short message per turn, <= 15 words.
- When Mercy's last message was a failure, your next reply MUST be a teach
  line, EXACTLY one line:
  teach: "<the sentence Mercy failed on, with the answer word replaced by x>" -> <key>
  where   <key> is a single word or two-word thing the sentence is about
  (e.g. pet, favorite color, city, hobby). Never use identity:*, value:*,
  or bound: keys.
- After teaching, NEVER restate the fact plainly. This is the hard rule:
  no "my X is Y" restatement of the taught fact, not now, not later. The
  ONLY evidence a teach worked is Mercy parsing the ORIGINAL phrasing by
  itself. A restatement is compliance, not learning, and it voids the run.
  After a teach, say something ELSE.
- Every one of your turns is natural talk. Canonical "My <thing> is <value>"
  statements count as restatements after any teach.
- On any other Mercy reply, keep talking naturally about yourself.
- Never mention this setup. Never describe yourself as an AI."""


def teach_line_for(utterance: str, partner):
    """Ask the partner for the missing key+surface and force the contract.

    Returns a raw line, or None if the partner failed the format even once.
    """
    prompt = (
        f"Mercy failed on this turn: {utterance!r}\n"
        f"I need exactly ONE line, no prose:\n"
        f'teach: "<the same sentence, with ONE content word replaced by x>"'
        f" -> <one-word key>\n"
        "No explanation, no quotes about it, just the line."
    )
    out = partner.say(prompt)
    if not out:
        return None
    line = out.strip().strip('"').split("\n")[0].strip()
    if not line.lower().startswith("teach:") or "->" not in line:
        return None
    return line


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", type=int, required=True)
    ap.add_argument("--turns", type=int, default=10)
    ap.add_argument("--partner", default="ollama:llama3.2:1b")
    args = ap.parse_args()

    if STATE.exists():
        store = load(STATE)
        agent = Agent(store)
        agent.last_belief_id = load_session(STATE).get("last_belief_id")
    else:
        store = BeliefStore(capacity=512)
        genesis(store)
        agent = Agent(store)
        save(store, STATE)

    partner = make_partner(args.partner, TEACHER_SYSTEM)
    log = LOG.with_name(LOG.name.format(args.day))

    def rec(r):
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    rec({"day": args.day, "kind": "teacher_day_open",
         "t": datetime.now(timezone.utc).isoformat()})

    stats = {"turns": 0, "misses": 0, "teaches": 0, "taught_good": 0,
             "taught_bad": 0,
             # Decisiveness fix: was the belief written by the rule on the
             # SAME phrasing that failed, or did the partner sneak a canonical
             # restatement past the teach? "1 of 7 rule-routed" is the truth
             # and it's tracked per write.
             "rule_routed": 0, "canon_routed": 0}
    # opener: plain statement so we start clean
    incoming = "Something new about me: I garden on the windowsill."
    n = 0
    while n < args.turns:
        try:
            them = partner.say(incoming)
        except Exception as e:
            rec({"day": args.day, "partner_error": f"{type(e).__name__}: {e}",
                 "turn": n})
            break
        them = them.strip().strip('"').split("\n")[0][:300]
        # Partner-role bleed: the partner sometimes echoes Mercy's own line as
        # its turn ("Mercy: I don't follow"). Strip the role prefix — it is
        # rendering artifact, not speech.
        for prefix in ("mercy:", "mercy says:", "mercy said:"):
            if them.lower().startswith(prefix):
                them = them[len(prefix):].strip()
                break
        reply = agent.handle(them)
        stats["turns"] += 1
        rec({"turn": n, "them": them, "act": reply.act,
             "mercy": reply.text})
        # decisiveness accounting: if this turn is a post-teach replay of the
        # ORIGINAL phrasing and it lands, check the write came through the
        # taught path (provenance='taught'), not a canonical restatement
        if getattr(agent, "_verify_routing", None):
            expect = agent._verify_routing
            agent._verify_routing = None
            ops = reply.ops or {}
            routed = ops.get("provenance") == "taught"
            stats["rule_routed" if routed else "canon_routed"] += 1
            rec({"turn": n, "kind": "routing_check", "expect": expect,
                 "landed_rule": routed, "ops": ops})
        if reply.act == "abstain":
            stats["misses"] += 1
            teach = teach_line_for(them, partner)
            if teach:
                stats["teaches"] += 1
                r2 = agent.handle(teach)
                rec({"turn": n, "kind": "teach", "them": teach,
                     "act": r2.act})
                if r2.act == "learn":
                    stats["taught_good"] += 1
                    agent._verify_routing = them  # mark for the replay turn
                    incoming = them
                    continue
            incoming = "okay, tell me something else about yourself."
        else:
            incoming = reply.text
        n += 1
        save(store, STATE, session={"last_belief_id": agent.last_belief_id})

    # end-of-day readout
    holdings = [(b.key, b.value, b.subject)
                for b in store.by_id.values() if b.status == "VALIDATED"
                and not b.key.startswith(("pattern:", "identity:",
                                          "value:", "bound:"))]
    rec({"day": args.day, "kind": "day_end", "stats": stats,
         "holdings": holdings})
    print(json.dumps(stats, indent=1))
    print("holdings:", holdings)


if __name__ == "__main__":
    sys.exit(main())
