"""Stage 0 of the organism plan: a real constitution, exercised through
the dialogue, across a restart.

The handoff (2026-07-28 §5 item 4): "Seed a real constitution … a handful of
constitutional beliefs with a shallow dependency footprint, plus a behavioural
restart test: same holds, same refusals, same answer to 'who are you' after
save/load."

Two test levels.  Store-level: the constitution holds under contradiction; the
parser extracts `"name"` from "your name is Nemesis", not `"identity:name"`,
and that surface mismatch is a genuine architecture property, not a test
bug — the colon-namespaced keys are invisible to the regex parser.  Dialogue
level: "who are you" reads from records (parser-dependent) and survives a
restart (the behavioural test).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mercy_v4 import BeliefStore, genesis, load, save  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.genesis import GENESIS  # noqa: E402
from mercy_v4.subject import SELF, user  # noqa: E402
from mercy_v4.transitions import CONSTITUTIONAL_HOLD  # noqa: E402


def _genesis_store():
    store = BeliefStore(capacity=256)
    genesis(store)
    return store


# -- genesis content ---------------------------------------------------------

def test_genesis_installs_flat_constitution():
    store = _genesis_store()
    assert len(store.constitution.protected_keys) == len(GENESIS)
    for key, value in GENESIS:
        assert store.constitution.is_protected_pair(key, SELF)
        b = store.active_for(key, SELF)
        assert b is not None and b.value == value and b.status == "VALIDATED"
    assert len(store.edges) == 0


def test_genesis_idempotent_and_amendment_safe():
    store = _genesis_store()
    n_before = len(store.by_id)
    assert genesis(store) == []
    assert len(store.by_id) == n_before
    store.amend("identity:name", "Nemesis")
    genesis(store)
    assert store.active_for("identity:name", SELF).value == "Nemesis"


# -- store-level: constitution holds under contradiction ---------------------

def test_core_holds_under_sustained_contradiction():
    """Six observes at w6 each, same challenger.  1st: parks PROVISIONAL
    (e=0.9286 < 0.95).  2nd: revises to w12, e=0.9615 > 0.95 → hold fires.
    3rd-6th: aggregated holds, count accrues.  Core never moves."""
    store = _genesis_store()
    for i in range(6):
        t, _ = store.observe("identity:name", "Nemesis", 6.0, subject=SELF)
    assert store.active_for("identity:name", SELF).value == "Mercy"
    # 1 park + 5 holds = 5 aggregated attempts
    assert store.constitution.attempts_for("identity:name", SELF) == 5


# -- dialogue level: who-are-you + user beliefs + restart --------------------

def test_who_are_you_reads_from_constitution():
    agent = Agent(_genesis_store())
    r = agent.handle("who are you")
    text = r.text.lower()
    for _, value in GENESIS:
        assert value.lower() in text


@pytest.fixture
def _boot_then_save(tmp_path):
    state = tmp_path / "being.json"
    agent = Agent(_genesis_store())
    save(agent.store, state, session={"last_belief_id": agent.last_belief_id})
    return state, agent


def test_restart_preserves_constitution(_boot_then_save):
    state, before = _boot_then_save
    who_before = before.handle("who are you").text

    restored = load(state)
    after = Agent(restored)
    after.last_belief_id = None

    assert (restored.constitution.protected_keys
            == before.store.constitution.protected_keys)
    for key, value in GENESIS:
        assert after.self_belief(key).value == value
    assert after.handle("who are you").text == who_before


def test_restart_preserves_contradiction_ledger(_boot_then_save):
    state, before = _boot_then_save
    for _ in range(6):
        before.store.observe("identity:name", "Nemesis", 6.0, subject=SELF)
    attempts_before = before.store.constitution.attempts_for("identity:name", SELF)
    assert attempts_before >= 4
    save(before.store, state,
         session={"last_belief_id": before.last_belief_id})

    restored = load(state)
    assert restored.constitution.attempts_for("identity:name", SELF) == attempts_before
    after = Agent(restored)
    t, _ = after.store.observe("identity:name", "Nemesis", 6.0, subject=SELF)
    assert t == CONSTITUTIONAL_HOLD


def test_restart_preserves_user_beliefs(_boot_then_save):
    state, before = _boot_then_save
    before.store.observe("favorite color", "teal", 3.0, subject=user("you"))
    before.store.observe("favorite color", "amber", 6.0, subject=user("you"))
    save(before.store, state,
         session={"last_belief_id": before.last_belief_id})

    restored = load(state)
    b = restored.active_for("favorite color", user("you"))
    assert b is not None, "user belief missing after restart"
    assert b.value == "amber"


def test_amend_survives_restart(_boot_then_save):
    state, before = _boot_then_save
    for _ in range(6):
        before.store.observe("identity:name", "Nemesis", 6.0, subject=SELF)
    assert before.store.constitution.attempts_for("identity:name", SELF) == 5
    before.store.amend("identity:name", "NemCore")
    assert before.store.active_for("identity:name", SELF).value == "NemCore"
    assert sum(1 for c in before.store.constitution.conflicts
               if c.key == "identity:name") == 0
    save(before.store, state,
         session={"last_belief_id": before.last_belief_id})

    restored = load(state)
    assert restored.active_for("identity:name", SELF).value == "NemCore"
    genesis(restored)
    assert restored.active_for("identity:name", SELF).value == "NemCore"
