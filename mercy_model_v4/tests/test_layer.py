"""Tests for `BeliefLayer` — the model's interface to v4's belief machinery.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4 import BeliefLayer  # noqa: E402
from mercy_v4.genesis import GENESIS  # noqa: E402
from mercy_v4.subject import SELF  # noqa: E402
from mercy_v4.transitions import (  # noqa: E402
    COMMIT_ACTIVE_NEW, CONSTITUTIONAL_HOLD, NO_WRITE, SUPERSEDE_ACTIVE,
)


# -- correctness: tell / correct / what_is -----------------------------------

def test_tell_and_what_is():
    layer = BeliefLayer()
    r = layer.tell("favorite color", "teal")
    assert r["transition"] == COMMIT_ACTIVE_NEW
    assert layer.what_is("favorite color") == "teal"


def test_correction_supersedes():
    layer = BeliefLayer()
    layer.tell("color", "teal")          # w3, e=0.875
    r = layer.correct("color", "amber")  # w6 > 3, e=0.9286 > 0.875
    assert r["transition"] == SUPERSEDE_ACTIVE
    assert layer.what_is("color") == "amber"
    assert r["diagnosis"] is not None


def test_correction_over_heavy_incumbent():
    layer = BeliefLayer()
    layer.tell("city", "oslo")
    layer.tell("city", "oslo")
    layer.tell("city", "oslo")           # w=9, e=0.95
    # correction margin: max(6, 9+2) = 11. challenger w11, e=0.9583 > 0.95
    r = layer.correct("city", "bergen")
    assert r["transition"] == SUPERSEDE_ACTIVE
    assert layer.what_is("city") == "bergen"


def test_plain_tell_does_not_supersede_at_equal_weight():
    layer = BeliefLayer()
    layer.tell("color", "teal")          # w3, e=0.875
    r = layer.tell("color", "amber")     # w3, e=0.875 — strict tie, loses
    # creates a parked PROVISIONAL challenger
    assert r["transition"] != SUPERSEDE_ACTIVE
    assert layer.what_is("color") == "teal"


def test_tell_reinforcement():
    layer = BeliefLayer()
    layer.tell("color", "teal")
    r = layer.tell("color", "teal")
    assert r["transition"] == NO_WRITE      # reinforced: confidence up, no structural change


def test_subject_isolation():
    layer = BeliefLayer()
    layer.tell("name", "Mercy", subject=SELF)
    layer.tell("name", "Roy", subject=layer.about)
    assert layer.what_is("name", subject=SELF) == "Mercy"
    assert layer.what_is("name") == "Roy"
    assert layer.what_is_about_me("name") == "Mercy"
    assert layer.what_is_about_them("name") == "Roy"


# -- core / constitution -----------------------------------------------------

def test_core_reads():
    layer = BeliefLayer.genesis()
    assert len(layer.core()) == len(GENESIS)
    cores = {k: v for k, v in layer.core()}
    for key, value in GENESIS:
        assert cores[key] == value


def test_is_core():
    layer = BeliefLayer.genesis()
    assert layer.is_core("identity:name", subject=SELF)
    assert not layer.is_core("identity:name", subject=layer.about)


def test_why():
    layer = BeliefLayer.genesis()
    w = layer.why("identity:name", subject=SELF)
    assert w["held"] == "Mercy"
    assert w["provenance"] == "constitution"
    assert w["protected"] is True
    assert layer.why("nonexistent")["held"] is None


def test_everything():
    layer = BeliefLayer.genesis()
    layer.tell("color", "teal")
    all_beliefs = layer.everything()
    assert len(all_beliefs) == len(GENESIS) + 1
    colors = [b for b in all_beliefs if b["key"] == "color"]
    assert len(colors) == 1
    assert colors[0]["value"] == "teal"
    assert colors[0]["subject"] == layer.about


def test_challenges():
    layer = BeliefLayer.genesis()
    assert layer.challenges("identity:name") == 0
    # strength="correction" on a seeded key: correction weight = max(6, 9+2) = 11
    # first obs at w11 → e=0.9583 > 0.95 → IMMEDIATE hold (the park/accumulate
    # phase is skipped — w11 clears the seeded core in one shot)
    for _ in range(6):
        layer.tell("identity:name", "Nemesis", subject=SELF,
                   strength="correction", provenance="input")
    # 6 holds, aggregated count = 6
    assert layer.challenges("identity:name") == 6
    assert layer.what_is_about_me("identity:name") == "Mercy"


# -- retraction --------------------------------------------------------------

def test_retract_last():
    layer = BeliefLayer()
    layer.tell("color", "teal")
    assert layer.last_recorded == ("color", "teal", layer.about)
    result = layer.retract()
    assert result is not None
    assert result["key"] == "color"
    assert layer.what_is("color") is None
    assert layer.last_recorded is None


def test_retract_restores_displaced():
    layer = BeliefLayer()
    layer.tell("city", "oslo")
    layer.correct("city", "bergen")
    result = layer.retract()
    assert result is not None and result["restored"]
    assert layer.what_is("city") == "oslo"


def test_retract_none():
    layer = BeliefLayer()
    assert layer.retract() is None


def test_retract_key():
    layer = BeliefLayer()
    layer.tell("color", "teal")
    layer.tell("city", "oslo")
    r = layer.retract_key("color")
    assert r is not None and r["key"] == "color"
    assert layer.what_is("city") == "oslo"
    assert layer.what_is("color") is None


def test_retract_key_missing():
    layer = BeliefLayer()
    assert layer.retract_key("nope") is None


def test_retract_protected_is_rejected():
    layer = BeliefLayer.genesis()
    assert layer.retract_key("identity:name") is None
    assert layer.what_is_about_me("identity:name") == "Mercy"


# -- derive ------------------------------------------------------------------

def test_derive_from_premises():
    layer = BeliefLayer()
    layer.tell("sport", "tennis")    # w3, c=0.75, e=0.875
    layer.tell("city", "oslo")       # w3, c=0.75, e=0.875
    r = layer.derive("hobby", "travel", ["sport", "city"])
    assert r["bid"] is not None
    b = layer.store.live_for_key_value("hobby", "travel", layer.about)
    assert b is not None
    assert b.provenance == "inference"
    # deduction drops confidence: a conclusion never outranks its premises
    assert b.truth.expectation() < 0.875


def test_derive_premise_missing():
    layer = BeliefLayer()
    with pytest.raises(ValueError, match="no active belief"):
        layer.derive("hobby", "travel", ["nope"])


# -- persistence -------------------------------------------------------------

def test_save_load_roundtrip(tmp_path):
    path = tmp_path / "layer.json"
    layer = BeliefLayer.genesis()
    layer.tell("color", "teal")
    for _ in range(6):
        layer.tell("identity:name", "Nemesis", subject=SELF,
                   strength="correction", provenance="input")
    layer.save(path)

    restored = BeliefLayer.load(path)
    assert restored.what_is("color") == "teal"
    assert restored.what_is_about_me("identity:name") == "Mercy"
    assert restored.challenges("identity:name") == 6
    assert set(restored.core()) == set(layer.core())


def test_last_recorded_survives_restart(tmp_path):
    path = tmp_path / "lr.json"
    layer = BeliefLayer()
    layer.tell("color", "teal")
    assert layer.last_recorded is not None
    layer.save(path)

    restored = BeliefLayer.load(path)
    assert restored.last_recorded is not None
    assert restored.last_recorded[0] == "color"
    assert restored.last_recorded[1] == "teal"


# -- seed / amend ------------------------------------------------------------

def test_seed_is_constitutional():
    layer = BeliefLayer()
    layer.seed("ritual", "morning check")
    assert layer.is_core("ritual", subject=SELF)
    assert layer.what_is_about_me("ritual") == "morning check"


def test_amend_core():
    layer = BeliefLayer.genesis()
    layer.amend("identity:name", "NemCore")
    assert layer.what_is_about_me("identity:name") == "NemCore"
    assert layer.challenges("identity:name") == 0


def test_amend_non_core_fails():
    layer = BeliefLayer()
    with pytest.raises(ValueError):
        layer.amend("color", "blue")


# -- len ---------------------------------------------------------------------

def test_len():
    layer = BeliefLayer.genesis()
    assert len(layer) == len(GENESIS)
    layer.tell("color", "teal")
    assert len(layer) == len(GENESIS) + 1
    layer.correct("city", "oslo")
    layer.correct("city", "bergen")  # w6, supersedes oslo
    assert len(layer) == len(GENESIS) + 2     # color + bergen (oslo is SUPERSEDED)


# -- empty boots -------------------------------------------------------------

def test_empty_core_before_genesis():
    layer = BeliefLayer()
    assert layer.core() == []
    assert layer.what_is_about_me("anything") is None


# -- confidence --------------------------------------------------------------

def test_how_certain():
    layer = BeliefLayer()
    layer.tell("color", "teal")
    t = layer.how_certain("color")
    assert t is not None
    assert t.frequency == 1.0
    assert 0.7 < t.confidence < 0.8   # w3 → c = 3/4 = 0.75


def test_same_value_correction_is_reinforcement_not_margin():
    # E3-x unified policy: "correcting" to the held value must not add margin
    # force — the being heard the same thing again (revise, w3+w3 → c = 6/7).
    layer = BeliefLayer()
    layer.tell("city", "leeds")
    r = layer.correct("city", "leeds")
    b = layer.store.active_for("city", layer.about)
    assert abs(b.truth.confidence - (6 / 7)) < 1e-9
    assert r["transition"].lower() == "no_write"


def test_no_incumbent_correction_is_plain_commit():
    # E3-x: nothing to correct — the word "correction" cannot inflate a vacuum
    layer = BeliefLayer()
    layer.correct("city", "paris")
    b = layer.store.active_for("city", layer.about)
    assert abs(b.truth.confidence - 0.75) < 1e-9
