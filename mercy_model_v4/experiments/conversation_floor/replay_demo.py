"""Replay the 2026-09-12 live-transcript turns through the patched agent.

Pins the fixes against the exact utterances from the failure evidence, and
reports the before/after act. The old behavior is noted in the RESULT doc,
not re-derived here (the cases were recorded verbatim in the shared paste).

  py -3 experiments/conversation_floor/replay_demo.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4 import genesis  # noqa: E402

TURNS = [
    # (verbatim turn, act BEFORE the fix, expected act class after)
    ("morning", "abstain", "social"),
    ("yeah leeds, that's right", "abstain", "not-abstain"),  # after a clarify
    ("still working late", "abstain", "abstain"),   # honest: no key, no store
    ("the cat's still on the keyboard", "abstain", "abstain"),
    ("actually it's not london, it's leeds", "clarify", "supersede_active"),
    ("teal yeah", "abstain", "not-abstain"),        # after a clarify
    ("i think i like quiet music, probably", "abstain", "abstain"),
    ("what do you know about me", "self_query", "self:known"),
    ("coffee's juniper still", "abstain", "abstain"),
    ("ok that's enough for today", "abstain", "social"),
    ("night", "abstain", "social"),
]


def main():
    a = Agent()
    genesis(a.store)
    # set up the state the real day-1 had
    a.handle("my city is london")
    a.handle("my favorite color is blue")

    rows = []
    for text, before_act, want in TURNS:
        # recreate the pending-question context for the two affirmation turns
        if text in ("yeah leeds, that's right", "teal yeah"):
            a.handle("that's wrong")
        r = a.handle(text)
        if want == "not-abstain":
            ok = r.act != "abstain"
        else:
            ok = r.act == want
        rows.append({"text": text, "before": before_act, "after": r.act,
                     "ok": ok})
        print(f"{'OK ' if ok else 'MISS'} {text[:46]:<48} {before_act} -> {r.act}")

    out = HERE / "replay_results.json"
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    fails = [r for r in rows if not r["ok"]]
    print(f"\n{len(rows) - len(fails)}/{len(rows)} recovered as designed")


if __name__ == "__main__":
    main()
