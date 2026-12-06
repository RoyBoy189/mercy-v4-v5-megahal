"""Extent repair — the agent-layer seam for the overlong-value defect.

The metamorphic instrument (experiments/generator/metamorphic.py) measured raw
append invariance at 0.0%: a greedy `(.+)$` capture swallows any trailing
clause, so `city = "a small studio in seoul, but i might move"` reaches the
store. Repair lives here, NOT in perception.py — the `(.+)$` captures are
hash-pinned battery surface. The frozen parser gate must stay byte-identical
across every change in this file.
"""

from __future__ import annotations

from mercy_v4 import BeliefStore
from mercy_v4.agent import Agent
from mercy_v4.extent import cap_cut, clause_cut, repair, tail_cut
from mercy_v4.transitions import COMMIT_ACTIVE_NEW, NO_WRITE


def agent():
    return Agent(BeliefStore(capacity=512))


# -- clause_cut ---------------------------------------------------------------
def test_clause_cut_truncates_at_comma():
    assert clause_cut("a ginger named rufus, but i might move") == "a ginger named rufus"


def test_clause_cut_truncates_at_conjunction():
    assert clause_cut("seoul though it rains a lot") == "seoul"
    assert clause_cut("a small studio in seoul, but i might move") == "a small studio in seoul"


def test_clause_cut_leaves_clean_value_alone():
    assert clause_cut("a ginger named rufus") == "a ginger named rufus"
    assert clause_cut("seoul") == "seoul"
    assert clause_cut("beans on toast") == "beans on toast"


# -- tail_cut -----------------------------------------------------------------
def test_tail_cut_takes_tail_after_last_preposition():
    assert tail_cut("a small studio in seoul") == "seoul"
    assert tail_cut("and which is nice in oslo") == "oslo"


def test_tail_cut_never_fires_without_a_hang_point():
    assert tail_cut("a ginger named rufus") == "a ginger named rufus"
    assert tail_cut("seoul") == "seoul"


# -- cap_cut ------------------------------------------------------------------
def test_cap_cut_keeps_last_capitalized_run_when_casing_exists():
    assert cap_cut("I live in a flat near the Royal Armouries in Leeds city centre",
                   "a flat near the royal armouries in leeds city centre") == "Leeds"


def test_cap_cut_needs_two_runs_and_casing():
    assert cap_cut("My oldest cat is a ginger named Rufus",
                   "a ginger named rufus") == "a ginger named rufus"
    assert cap_cut("my city is a small studio in seoul",
                   "a small studio in seoul") == "a small studio in seoul"


# -- repair (the shipped set) -------------------------------------------------
def test_repair_ships_clause_cut():
    assert repair("My city is seoul, but I might move", "seoul, but i might move") == "seoul"
    assert repair("My city is seoul", "seoul") == "seoul"


# -- the write path -----------------------------------------------------------
def test_trailing_clause_never_reaches_the_store():
    a = agent()
    a.handle("My oldest cat is a ginger named Rufus, but I might move.")
    b = a.belief("oldest cat")
    assert b is not None and b.value == "a ginger named rufus"


def test_repaired_value_reinforces_across_turns():
    a = agent()
    a.handle("my city is seoul, but I might move")
    r = a.handle("my city is seoul")
    # the repaired first turn and the clean second turn are the SAME value:
    # dedup must see the repaired candidate, or this would supersede itself
    assert r.act == NO_WRITE


def test_clean_values_still_write():
    a = agent()
    r = a.handle("my favorite color is blue")
    assert r.act == COMMIT_ACTIVE_NEW
    assert a.belief("favorite color").value == "blue"
