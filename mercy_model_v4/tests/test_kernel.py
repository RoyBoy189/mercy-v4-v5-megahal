"""Stage 3 — the kernel / constitution (protected core, flag & hold, amend)."""

from __future__ import annotations

import pytest

from mercy_v4 import (
    BeliefStore, CONSTITUTIONAL_AMEND, CONSTITUTIONAL_HOLD, SUPERSEDE_ACTIVE,
    SUPERSEDED, VALIDATED,
)


def test_constitutional_beliefs_are_never_evicted():
    s = BeliefStore(capacity=4)
    s.seed("identity:name", "Mercy")
    s.seed("value:honesty", "high")
    for i in range(2000):                        # heavy ordinary churn
        s.observe(f"k{i}", "v", 8.0)
        assert s.active_for_key("identity:name") is not None   # never forgotten...
        assert s.active_for_key("value:honesty") is not None
    assert s.active_for_key("identity:name").value == "Mercy"   # ...and unchanged
    assert s.active_for_key("value:honesty").status == VALIDATED


def test_strong_contradiction_is_held_not_applied():
    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    t, delta = s.observe("identity:name", "NotMercy", 15.0)   # strong enough to have won
    assert t == CONSTITUTIONAL_HOLD
    assert delta == []                                        # no structural change
    assert s.active_for_key("identity:name").value == "Mercy"
    assert s.constitution.conflicts_for("identity:name")     # the tension was witnessed


def test_accumulating_challenger_is_held():
    s = BeliefStore()
    s.seed("x", "A")
    for _ in range(6):
        t, _ = s.observe("x", "B", 8.0)          # B accumulates by revision, eventually would win
    assert t == CONSTITUTIONAL_HOLD
    assert s.active_for_key("x").value == "A"
    assert s.constitution.conflicts_for("x")


def test_weak_contradiction_parks_without_a_conflict():
    # A contradiction too weak to have superseded the core isn't a "constitutional
    # crisis" — it parks as an ordinary provisional challenger, core untouched.
    s = BeliefStore()
    s.seed("x", "A")                             # expectation 0.95
    t, _ = s.observe("x", "B", 2.0)             # weak -> would not have won
    assert t != CONSTITUTIONAL_HOLD
    assert s.active_for_key("x").value == "A"
    assert s.constitution.conflicts == []


def test_amend_changes_the_core_deliberately():
    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    old = s.active_for_key("identity:name")
    s.observe("identity:name", "Other", 15.0)   # a held conflict exists
    assert s.constitution.conflicts_for("identity:name")

    t = s.amend("identity:name", "Mercy-v4")
    assert t == CONSTITUTIONAL_AMEND
    assert old.status == SUPERSEDED                          # old core retired
    new = s.active_for_key("identity:name")
    assert new.value == "Mercy-v4" and new.status == VALIDATED
    assert new.provenance == "self"                          # a deliberate self-change
    assert s.constitution.is_protected_pair("identity:name")  # still constitutional
    assert s.constitution.conflicts_for("identity:name") == []  # conflicts resolved
    # and the amended core is itself protected
    t2, _ = s.observe("identity:name", "Yet-Another", 15.0)
    assert t2 == CONSTITUTIONAL_HOLD


def test_amend_rejects_non_constitutional_key():
    s = BeliefStore()
    s.observe("mood", "calm", 3.0)
    with pytest.raises(ValueError):
        s.amend("mood", "excited")


def test_empty_constitution_leaves_supersession_normal():
    s = BeliefStore()
    s.observe("x", "A", 3.0)
    t, _ = s.observe("x", "B", 6.0)             # nothing protected -> normal supersede
    assert t == SUPERSEDE_ACTIVE
    assert s.active_for_key("x").value == "B"


# --- E4 regressions: the conflict ledger must be bounded (docs/CORE_PROBES.md) ---

def test_repeated_challenger_does_not_grow_the_ledger():
    """The bug E4 found: one Conflict was appended per contradiction, forever, and
    the ledger is persisted. A flood from a single challenger must aggregate."""
    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    for _ in range(10_000):
        t, _ = s.observe("identity:name", "Aurora", 15.0)
        assert t == CONSTITUTIONAL_HOLD

    assert len(s.constitution.conflicts) == 1              # bounded by challengers...
    c = s.constitution.conflicts[0]
    assert c.count == 10_000                               # ...not by attempts
    assert c.incoming_value == "Aurora"
    assert s.constitution.attempts_for("identity:name") == 10_000
    assert s.active_for_key("identity:name").value == "Mercy"


def test_a_flood_cannot_drown_out_a_second_challenger():
    """The epistemic half of the same fix: 10k repeats of one claim must not bury a
    genuine second challenger."""
    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    for _ in range(10_000):
        s.observe("identity:name", "Aurora", 15.0)
    s.observe("identity:name", "Nyx", 15.0)

    challengers = {c.incoming_value for c in s.constitution.conflicts}
    assert challengers == {"Aurora", "Nyx"}
    assert len(s.constitution.conflicts) == 2
    assert s.constitution.attempts_for("identity:name") == 10_001


def test_conflict_keeps_first_step_and_strongest_case():
    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    # both must out-expect the seeded core (E=0.95) to reach the hold path at all;
    # a weaker challenge is an ordinary PROVISIONAL rival and never reaches the ledger
    s.observe("identity:name", "Aurora", 12.0)     # weaker attempt first
    first = s.constitution.conflicts[0]
    s.observe("identity:name", "Aurora", 30.0)     # stronger attempt later
    c = s.constitution.conflicts[0]

    assert c.at_step == first.at_step               # first sighting is preserved
    assert c.last_step > c.at_step                  # recency advances
    assert c.incoming_confidence > first.incoming_confidence   # best case retained


def test_amend_still_clears_an_aggregated_ledger():
    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    for _ in range(50):
        s.observe("identity:name", "Aurora", 15.0)
    assert s.constitution.attempts_for("identity:name") == 50
    s.amend("identity:name", "Mercy-v4")
    assert s.constitution.conflicts_for("identity:name") == []
    assert s.constitution.attempts_for("identity:name") == 0


def test_ledger_is_bounded_against_distinct_challengers_too():
    """AUDIT finding: aggregating repeats is not on its own a bound. An attacker
    sending a DIFFERENT value each turn grew the ledger without limit — 5,000 values
    produced 5,000 rows on a store that may itself hold one belief."""
    from mercy_v4.kernel import _CONFLICTS_MAX

    s = BeliefStore(capacity=32)
    s.seed("identity:name", "Mercy")
    for i in range(5_000):
        s.observe("identity:name", f"Impostor{i}", 15.0)

    assert len(s.constitution.conflicts) <= _CONFLICTS_MAX
    assert s.constitution.challenges_seen == 5_000      # pressure is still counted
    assert s.active_for_key("identity:name").value == "Mercy"


def test_a_weak_flood_cannot_evict_a_strong_challenger():
    """Eviction drops the weakest case, so novelty alone cannot bury the best
    argument ever made against the core."""
    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    s.observe("identity:name", "SeriousChallenger", 60.0)   # strong, early
    for i in range(500):
        s.observe("identity:name", f"Noise{i}", 11.0)       # weak, novel, relentless

    assert "SeriousChallenger" in {c.incoming_value for c in s.constitution.conflicts}


def test_challenges_seen_survives_a_round_trip(tmp_path):
    from mercy_v4.persistence import load, save

    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    for i in range(200):
        s.observe("identity:name", f"Other{i}", 15.0)
    path = tmp_path / "state.json"
    save(s, path)
    assert load(path).constitution.challenges_seen == 200
