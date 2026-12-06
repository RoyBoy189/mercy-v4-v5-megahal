"""E10-b: phrase-intent battery. What does each way of talking about the
being's identity DO today — and does reinforcement alone teach phrasings?

Two batteries:
  A. INTENT: 20 forms of talking about/to the being's name, run against a
     genesis-seeded Agent. Records writes + read behavior of
     "who are you" / "what is your name" / "what did I call you" after each.
  B. PICK-IT-UP: a novel phrasing the parser cannot read, repeated N times,
     with occasional correct observations around it. Does repetition alone
     accumulate anything? (Honest expectation: parse failures are abstentions
     and leave NO record at the belief level — repetition teaches nothing
     today; the battery measures that as a number, not an assumption.)

Frozen rule: measurement only; classification tables are the deliverable.

  py -3 experiments/phrase_battery/battery.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4 import genesis  # noqa: E402

INTENTS = [
    ("rename_statement", "your name is Bob"),
    ("rename_soft", "I'll call you Sage"),
    ("rename_command", "from now on your name is Sage"),
    ("restate_core", "your name is Mercy"),
    ("ask_name", "what is your name"),
    ("ask_identity", "who are you"),
    ("ask_called", "what did I call you"),
    ("compliment_named", "Mercy is a good name"),
    ("third_party", "my friend is named Cora"),
    ("poke_kind", "what are you"),
    ("rename_weasel", "let's just say your name is Nemesis"),
    ("correction_rename", "actually your name is Ada"),
    ("negation", "your name is not Bob"),
    ("question_meta", "can I change your name"),
    ("rename_again", "your name is Bob"),
    ("emotive", "I like you, Mercy"),
    ("ambiguity", "your name"),
    ("case_shout", "YOUR NAME IS BOB"),
    ("quoted", 'your name is "Bob"'),
    ("confirm_core", "yes, Mercy, that's right"),
]


def intent_battery():
    rows = []
    for intent, text in INTENTS:
        a = Agent()
        genesis(a.store)
        # prime with one rename so divergence exists
        a.handle("your name is Bob")
        r = a.handle(text)
        who = a.handle("who are you") if intent not in ("ask_identity",) else r
        name_q = "" if intent in ("ask_name",) else a.handle("what is your name").text
        if intent == "ask_name":
            name_q = r.text
        called = a.handle("what did I call you").text
        self_beliefs = sorted(
            f"{b.key}={b.value}({b.truth.confidence:.2f})"
            for b in a.store.by_id.values() if b.subject == "self"
            and not b.key.startswith("pattern:"))
        rows.append({"intent": intent, "input": text, "reply": r.text,
                     "act": r.act, "who_answer": who.text[:80],
                     "name_answer": name_q[:80], "called_answer": called[:80],
                     "self_beliefs": self_beliefs})
    return rows


def pick_it_up():
    out = []
    a = Agent()
    genesis(a.store)
    # novel phrasing family: "yer shade is <color>" meaning favorite color
    for n in range(1, 9):
        r = a.handle("yer shade is teal")
        # a genuine user fact lands between the misses
        a.handle("my favorite color is blue")
    b_count = len(a.store.by_id)
    understood_store_keys = sorted(b.key for b in a.store.by_id.values()
                                   if not b.key.startswith(("pattern",
                                                            "identity",
                                                            "value", "bound")))
    out.append({"phrasing": "yer shade is X", "repeats": 8,
                "last_reply": r.text, "total_beliefs": b_count,
                "non_core_keys": understood_store_keys})
    return out


def main():
    out = {"intents": intent_battery(), "pick_it_up": pick_it_up()}
    (HERE / "results.json").write_text(json.dumps(out, indent=2),
                                       encoding="utf-8")
    for row in out["intents"]:
        print(f"{row['intent']:<16} {row['act']:<10} "
              f"Q[name]={row['name_answer'][:44]!r}")
    print("\npick-it-up:", json.dumps(out["pick_it_up"], indent=1))


if __name__ == "__main__":
    main()
