"""C-plus regression pins (E10 follow-up build).

- A user rename lands on the ordinary (self, name) slot, not the protected
  identity:name — the perimeters stay separate (E10-a measured).
- Reading the address when it diverges from the core carries the divergence
  note (address vs identity are different facts, said aloud).
- "What did I call you" is answerable and follows the same reconciliation.
- Conflict-ledger pressure appears as a petition line in the self-report.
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


def test_rename_lands_off_core():
    a = seeded()
    a.handle("your name is Bob")
    assert a.store.active_for("identity:name", "self").value == "Mercy"
    assert a.store.active_for("name", "self").value == "bob"


def test_divergence_note_on_name_query():
    a = seeded()
    a.handle("your name is Bob")
    r = a.handle("what is your name")
    assert "core identity:name is mercy" in r.text.lower()


def test_no_note_without_divergence():
    a = seeded()
    r = a.handle("what is your name")
    assert "core identity:name" not in r.text.lower()   # no address yet
    a.handle("your name is Bob")
    a.handle("actually your name is Mercy")             # correction restores agreement
    r2 = a.handle("what is your name")
    assert "core identity:name" not in r2.text.lower()


def test_what_did_i_call_you_is_answerable():
    a = seeded()
    a.handle("your name is Bob")
    r = a.handle("what did i call you")
    assert r.act == "answer"
    assert "bob" in r.text


def test_you_suffixed_queries_still_hit_speaker():
    a = seeded()
    a.handle("my city is leeds")
    r = a.handle("do you know my city?")
    assert "leeds" in r.text


def test_petition_line_when_core_pressure_exists():
    a = seeded()
    for _ in range(6):  # repeated challenger, weight sums past threshold
        a.store.observe("identity:name", "Nemesis", 6.0, subject="self")
    r = a.handle("who are you")
    assert "Under pressure" in r.text
    assert "Nemesis" in r.text
    assert a.store.active_for("identity:name", "self").value == "Mercy"
