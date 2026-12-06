"""Residue read channel (2026-09-15): parked rivals must surface in answers.

The defect WP measured: the store records contested values and nothing reads
them with intent. `_answer` now names a parked challenger ("earlier: had oslo
under this") rather than leaving it invisible.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4.agent import Agent
from mercy_v4 import genesis, residue


def test_answer_names_parked_rival():
    a = Agent()
    genesis(a.store)
    a.handle("my city is leeds")
    a.handle("my city is oslo")          # same weight -> parked as PROVISIONAL
    r = a.handle("what is my city?")
    assert "leeds" in r.text
    assert "oslo" in r.text              # the rival is read out, not hidden


def test_uncontested_answer_carries_no_residue_note():
    a = Agent()
    genesis(a.store)
    a.handle("my hobby is gardening")
    r = a.handle("what is my hobby?")
    assert "earlier" not in r.text


def test_pressure_report_empty_vs_loaded():
    a = Agent()
    genesis(a.store)
    assert residue.pressure_report(a.store) == "Nothing is contested."
    a.handle("my city is leeds")
    a.handle("my city is oslo")
    assert "city" in residue.pressure_report(a.store)
