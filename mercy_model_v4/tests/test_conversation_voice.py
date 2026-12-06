"""Voice ladder pins (2026-09-12, live-transcript finding).

- The format-lecture abstain appears at most ONCE per conversation; later
  misses are short and honest.
- When a topic is under discussion, later abstains reference it.
- The existing learn-by-rephrasing channel (`_induce_from_unparsed`) remains
  intact: failed-unparsed -> user rephrases -> rule learned.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4.agent import Agent
from mercy_v4 import genesis


def test_first_abstain_teaches_second_does_not_lecture():
    a = Agent()
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    genesis(a.store)
    r1 = a.handle("the cat's still on the keyboard")
    r2 = a.handle("still raining outside maybe")
    assert r1.act == "abstain"
    assert "my <thing> is <value>" in r1.text          # teach once
    assert r2.act == "abstain"
    assert "my <thing> is <value>" not in r2.text      # never twice
    assert len(r2.text) < 90


def test_later_abstain_references_current_topic():
    a = Agent()
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    genesis(a.store)
    a.handle("something unparsable first")         # consumes the ONCE lecture
    a.handle("my favorite color is blue")          # sets focus and RESETS the run
    a.handle("and then something else entirely unrelated happened")  # miss #1
    r = a.handle("still not getting it, are we")
    assert r.act in ("abstain",)
    assert "favorite color" in r.text              # references the live topic
    assert "my <thing>" not in r.text              # and never re-lectures


def test_rephrase_after_miss_still_teaches():
    a = Agent()
    genesis(a.store)
    a.handle("yer shade is teal")                  # fails
    r = a.handle("my favorite color is teal")      # rephrase teaches
    # induced rule exists as a revisable taught belief
    keys = [b.key for b in a.store.by_id.values() if b.key.startswith("pattern:")]
    assert keys, "rephrase-after-failure should induce a pattern rule"
    assert r.act in ("commit_active_new", "no_write", "create_needs_check_preserve_active")
