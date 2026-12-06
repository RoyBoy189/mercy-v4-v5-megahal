"""Regressions for the external audit findings (all six were real)."""

from __future__ import annotations

import json

import pytest

from mercy_v4 import (
    AUTHORITY_REQUIRED, BeliefStore, PROVISIONAL, STALE, SUPERSEDED, VALIDATED,
    load, save,
)
from mercy_v4.persistence import SCHEMA_VERSION, StateFormatError


def actives(store, key):
    return [b for b in store.by_id.values() if b.key == key and b.status == VALIDATED]


# --- 1. amend must not break the single-active invariant --------------------

def test_amend_to_same_value_keeps_one_active():
    s = BeliefStore()
    s.seed("name", "Mercy")
    s.amend("name", "Mercy")            # same value — used to leave TWO actives
    assert len(actives(s, "name")) == 1
    assert s.active_for_key("name").value == "Mercy"


def test_amend_to_new_value_keeps_one_active():
    s = BeliefStore()
    s.seed("name", "Mercy")
    s.amend("name", "Mercy-v4")
    assert len(actives(s, "name")) == 1
    assert s.active_for_key("name").value == "Mercy-v4"


# --- 2. capacity must bind on every write path ------------------------------

def test_capacity_binds_on_seed_and_amend():
    s = BeliefStore(capacity=2)
    s.seed("k", "v0")
    for i in range(7):
        s.amend("k", f"v{i+1}")
        assert len(s.by_id) <= 2, "amend bypassed the capacity bound"
    assert len(s.by_id) <= 2


def test_capacity_binds_on_many_seeds():
    s = BeliefStore(capacity=3)
    for i in range(20):
        s.seed(f"k{i}", "v")
    # constitutional beliefs are never evicted, so protected count is the floor
    assert len(s.by_id) == len(s.constitution.protected_keys)


# --- 3. relabeling must REVIVE when support returns -------------------------

def test_dependent_is_revived_when_its_support_is_restored():
    s = BeliefStore()
    s.observe("fact", "A", 3.0)
    fact_a = s.active_for_key("fact").bid
    s.observe("plan", "P", 3.0)
    plan = s.active_for_key("plan").bid
    s.add_dependency(plan, fact_a, AUTHORITY_REQUIRED)

    s.observe("fact", "B", 6.0)                 # B supersedes A -> plan goes STALE
    fact_b = s.active_for_key("fact").bid
    assert s.by_id[plan].status == STALE

    s.retract(fact_b, reason="misheard")        # A restored...
    assert s.active_for_key("fact").value == "A"
    assert s.by_id[plan].status in (VALIDATED, PROVISIONAL), \
        "dependent stayed STALE after its support returned"


# --- 4. circular support must not sustain itself ----------------------------

def test_circular_support_cannot_survive_loss_of_its_ground():
    s = BeliefStore()
    s.observe("root", "R", 3.0)
    root = s.active_for_key("root").bid
    s.observe("x", "X", 3.0)
    x = s.active_for_key("x").bid
    s.observe("y", "Y", 3.0)
    y = s.active_for_key("y").bid
    s.add_dependency(x, root)
    s.add_dependency(x, y)          # x <- y
    s.add_dependency(y, x)          # y <- x   (cycle)

    s.retract(root)
    assert s.by_id[x].status == STALE, "circular support kept x alive"
    assert s.by_id[y].status == STALE, "circular support kept y alive"


def test_grounded_belief_is_unaffected_by_a_cycle_elsewhere():
    s = BeliefStore()
    s.observe("ground", "G", 3.0)
    g = s.active_for_key("ground").bid
    before = s.by_id[g].snapshot()
    s.observe("x", "X", 3.0); x = s.active_for_key("x").bid
    s.observe("y", "Y", 3.0); y = s.active_for_key("y").bid
    s.add_dependency(x, y); s.add_dependency(y, x)
    s.observe("z", "Z", 3.0)          # trigger a relabel pass
    assert s.by_id[g].snapshot() == before


# --- 5. persistence: atomic write + schema validation -----------------------

def test_load_rejects_unversioned_or_wrong_version(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"beliefs": []}), encoding="utf-8")
    with pytest.raises(StateFormatError):
        load(p)
    p.write_text(json.dumps({"version": 999, "capacity": None, "n": 0, "step": 0,
                             "beliefs": [], "edges": [],
                             "constitution": {"protected_keys": [], "conflicts": []}}),
                 encoding="utf-8")
    with pytest.raises(StateFormatError):
        load(p)


def test_load_rejects_garbage(tmp_path):
    p = tmp_path / "garbage.json"
    p.write_text("not json at all", encoding="utf-8")
    with pytest.raises(StateFormatError):
        load(p)


def test_save_leaves_no_temp_files_and_round_trips(tmp_path):
    s = BeliefStore()
    s.observe("k", "v", 3.0)
    p = tmp_path / "being.json"
    save(s, p)
    save(s, p)                                   # overwrite path
    assert json.loads(p.read_text(encoding="utf-8"))["version"] == SCHEMA_VERSION
    assert list(tmp_path.glob("*.tmp")) == []    # no temp litter
    assert load(p).active_for_key("k").value == "v"


def test_save_does_not_destroy_the_old_state_on_failure(tmp_path, monkeypatch):
    """A failed write must leave the previous state intact (atomic replace)."""
    s = BeliefStore()
    s.observe("k", "good", 3.0)
    p = tmp_path / "being.json"
    save(s, p)

    s.observe("k2", "later", 3.0)
    monkeypatch.setattr("mercy_v4.persistence.os.replace",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        save(s, p)
    assert load(p).active_for_key("k").value == "good"   # old state survived
    assert list(tmp_path.glob("*.tmp")) == []            # temp cleaned up
