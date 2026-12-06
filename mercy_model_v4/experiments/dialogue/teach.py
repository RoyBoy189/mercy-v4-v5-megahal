"""Can an LLM TEACH Mercy language — as revisable beliefs, with no training?

Setup:
  * **Test set** = the real utterances an independent model produced in the
    explore runs that Mercy FAILED to understand. Baseline comprehension on
    these is **0%** (measured, `docs/DIALOGUE_FINDINGS.md`).
  * **The teacher never sees the test set.** It is told only that the system
    understands "my X is Y" and asked to teach other common ways people state
    facts about themselves. So this measures generalisation, not memorisation.
  * Each taught rule is stored as an ordinary **belief** under `pattern:` —
    revisable, retractable, provenance-tracked. Nothing is trained.

    py -3 experiments/dialogue/teach.py --partner ollama:gemma4:31b-cloud --rules 12
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4 import BeliefStore  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from partner import make_partner  # noqa: E402

TEACHER_SYSTEM = """You are teaching a very literal memory system how people talk.

Right now it ONLY understands sentences of the form "my X is Y" (e.g. "my city is Oslo").
It fails on everything else people actually say about themselves.

Your job: teach it other common English frames for stating a fact about oneself.
Reply with EXACTLY ONE rule per turn, in this format and nothing else:

teach: "<frame with X as the slot>" -> <the kind of fact it states>

Examples of the format (do not reuse these exact frames):
teach: "i work as X" -> job
teach: "i was born in X" -> birthplace

Rules:
- X marks the slot that varies. Everything else must be literal words.
- Keep frames SHORT and common - the most frequent ways ordinary people speak.
- Cover different kinds: preferences, likes, dislikes, abilities, possessions,
  traits, habits, needs, locations.
- One rule per turn. No commentary. No numbering. No repeats."""


def load_test_set(pattern="log-explore-*.jsonl"):
    """Real utterances an independent model produced that Mercy could NOT parse."""
    d = Path(__file__).resolve().parent
    seen, tests = set(), []
    for p in sorted(glob.glob(str(d / pattern))):
        with open(p, encoding="utf-8") as fh:
            fh.readline()
            for line in fh:
                r = json.loads(line)
                t = r["them"].strip()
                if not r["understood"] and t.lower() not in seen:
                    seen.add(t.lower())
                    tests.append(t)
    return tests


def score(agent: Agent, tests):
    """Fraction of held-out utterances understood. Uses a throwaway store per
    utterance so nothing accumulates, but keeps the taught rules."""
    ok, detail = 0, []
    for t in tests:
        probe = Agent(BeliefStore(capacity=256))
        for surface, key in agent.learned_patterns():      # carry the rules only
            probe.learn_pattern(surface, key)
        r = probe.handle(t)
        got = r.ops is not None and r.ops.get("op") == "observe"
        ok += got
        detail.append((got, t, r.ops))
    return ok / len(tests) if tests else 0.0, detail


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--partner", default="ollama:gemma4:31b-cloud")
    ap.add_argument("--rules", type=int, default=12)
    ap.add_argument("--test-logs", default="log-explore-*.jsonl",
                    help="glob for logs to draw the HELD-OUT test set from")
    args = ap.parse_args()

    tests = load_test_set(args.test_logs)
    if not tests:
        print("no failed utterances found - run converse.py --mode explore first")
        return 1

    agent = Agent(BeliefStore(capacity=512))
    before, _ = score(agent, tests)
    print(f"held-out utterances (real, independent speaker): {len(tests)}")
    print(f"BASELINE comprehension: {before:.0%}\n")

    teacher = make_partner(args.partner, TEACHER_SYSTEM)
    print("TEACHING (the teacher never sees the test set)")
    incoming, taught = None, []
    for i in range(args.rules):
        try:
            msg = teacher.say(incoming).strip().split("\n")[0]
        except Exception as exc:
            print(f"  [teacher error: {exc}]")
            break
        reply = agent.handle(msg)
        ok = reply.act == "learn"
        print(f"  {'OK ' if ok else '.. '} {msg[:72]}")
        if ok:
            taught.append(reply.ops)
        incoming = reply.text if ok else "That wasn't in the required format. One rule only."

    after, detail = score(agent, tests)
    print(f"\nrules accepted: {len(taught)}")
    print("=" * 70)
    print(f"BASELINE : {before:.0%}")
    print(f"AFTER    : {after:.0%}   (delta {after - before:+.0%})")
    print("=" * 70)

    print("\nNEWLY UNDERSTOOD:")
    any_new = False
    for got, t, ops in detail:
        if got:
            any_new = True
            print(f"  + {t[:64]!r}\n      -> {ops['key']} = {ops['value']!r}")
    if not any_new:
        print("  (none)")

    print("\nSTILL NOT UNDERSTOOD:")
    for got, t, _ in detail:
        if not got:
            print(f"  - {t[:70]!r}")

    out = Path(__file__).resolve().parent / "teach-results.json"
    out.write_text(json.dumps({
        "partner": teacher.name, "n_tests": len(tests), "rules_taught": taught,
        "baseline": before, "after": after, "delta": after - before,
        "tokens": {"prompt": teacher.prompt_tokens, "completion": teacher.completion_tokens},
        "detail": [{"understood": g, "text": t, "ops": o} for g, t, o in detail],
    }, indent=2), encoding="utf-8")
    print(f"\nwrote {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
