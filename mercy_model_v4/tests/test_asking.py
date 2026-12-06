"""Asking channel (Q-series) regression pins.

- A failed parse that names a known key asks ONE clarifying question and
  accepts the bare answer.
- The ask budget is real: past it, the same failure abstains.
- Unknown content (no known key in the turn) never asks.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4.agent import Agent
from mercy_v4 import genesis


def seeded():
    a = Agent()
    genesis(a.store)
    return a


def test_askable_failure_asks_and_lands():
    a = seeded()
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy _maybe_ask contract, run on the gate-off arm (experiments/first_turns)
    a.handle("my favorite color is blue")   # seeds a known key
    r = a.handle("the color thing again")
    assert r.act == "clarify"
    r2 = a.handle("teal")
    assert r2.act != "abstain"
    assert a.store.active_for("favorite color", a.about).value in (
        "teal", "blue")  # supersede or hold, but the answer reached a slot


def test_unaskable_failure_info_stays_out():
    a = seeded()
    r = a.handle("flibberty gibbet womp someday")
    assert r.act == "abstain"


def test_budget_caps_the_interrogation():
    a = seeded()
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy _maybe_ask contract, run on the gate-off arm (experiments/first_turns)
    a.handle("my favorite color is blue")
    seen_clarify = 0
    for i in range(10):
        r = a.handle("something about color")  # always names the known key
        if r.act == "clarify":
            seen_clarify += 1
        else:
            break
    assert 1 <= seen_clarify <= a.ASK_BUDGET
