"""Deduction — the first derived-belief producer.

The hooks (DERIVED_FROM support edges, provenance="inference" half-trust,
cascade/revive on relabel) existed and were tested only through
AUTHORITY_REQUIRED; nothing ever created a derived belief. These tests pin the
wiring end to end, including the two semantics corrections found while
validating the claim that motivated this work:

  * revival works through the supersede-then-retract-the-displacer chain
    (the displaced premise returns under its ORIGINAL bid, which the
    DERIVED_FROM edge still points at);
  * a REJECTED premise is terminal — re-asserting the same (key, value) mints
    a NEW bid the old edge does not point at, so the conclusion stays STALE.
"""

from __future__ import annotations

import random

import pytest

from mercy_v4 import (
    BeliefStore, COMMIT_ACTIVE_NEW, CONSTITUTIONAL_HOLD, DERIVED_FROM, NO_WRITE,
    PROVISIONAL, REJECTED, STALE, SUPERSEDE_ACTIVE, VALIDATED,
)
from mercy_v4.truth import Truth, deduction

EPS = 1e-9


# --- the truth function ------------------------------------------------------

def test_deduction_pinned_values():
    r = deduction(Truth(1.0, 0.9), Truth(1.0, 0.9))
    assert abs(r.frequency - 1.0) < EPS and abs(r.confidence - 0.81) < EPS
    r = deduction(Truth(0.8, 0.9), Truth(0.5, 0.6))
    assert abs(r.frequency - 0.4) < EPS and abs(r.confidence - 0.216) < EPS


def test_deduction_never_outranks_a_premise():
    rng = random.Random(11)
    for _ in range(3000):
        a = Truth(rng.random(), rng.uniform(0.01, 0.95))
        b = Truth(rng.random(), rng.uniform(0.01, 0.95))
        r = deduction(a, b)
        assert r.confidence <= min(a.confidence, b.confidence) + EPS
        assert r.frequency <= min(a.frequency, b.frequency) + EPS


# --- derive(): wiring --------------------------------------------------------

def _tweety_store():
    s = BeliefStore()
    s.observe("tweety kind", "bird", 3.0)
    s.observe("birds", "fly", 3.0)
    kind = s.active_for("tweety kind")
    rule = s.active_for("birds")
    return s, kind, rule


def test_derive_commits_with_inference_provenance_and_edges():
    s, kind, rule = _tweety_store()
    tr, bid = s.derive("tweety", "flies", [kind.bid, rule.bid])
    assert tr == COMMIT_ACTIVE_NEW and bid is not None
    b = s.by_id[bid]
    assert b.status == VALIDATED
    assert b.provenance == "inference"
    # deduction of two c=0.75 premises: c=0.5625 -> w=9/7; half-trust -> 9/14;
    # c = (9/14)/(1+9/14) = 9/23. The discount is the point: a derivation must
    # weigh less than the direct statements it rests on.
    assert abs(b.truth.confidence - 9 / 23) < 1e-9
    assert b.truth.confidence < kind.truth.confidence
    edges = [e for e in s.edges if e.source == bid and e.edge_type == DERIVED_FROM]
    assert {e.target for e in edges} == {kind.bid, rule.bid}


def test_rederiving_same_conclusion_revises_and_dedupes_edges():
    s, kind, rule = _tweety_store()
    _, bid = s.derive("tweety", "flies", [kind.bid, rule.bid])
    c1 = s.by_id[bid].truth.confidence
    tr, bid2 = s.derive("tweety", "flies", [kind.bid, rule.bid])
    assert tr == NO_WRITE and bid2 == bid
    assert s.by_id[bid].truth.confidence > c1
    assert len([e for e in s.edges if e.source == bid]) == 2  # deduped


def test_derive_rejects_bad_premises():
    s, kind, rule = _tweety_store()
    with pytest.raises(ValueError):
        s.derive("tweety", "flies", [])
    with pytest.raises(KeyError):
        s.derive("tweety", "flies", ["b999:nope"])
    s.retract(kind.bid)
    with pytest.raises(ValueError):
        s.derive("tweety", "flies", [kind.bid, rule.bid])


# --- the non-monotonic chain -------------------------------------------------

def test_conclusion_stales_when_premise_superseded_and_revives_on_restore():
    s, kind, rule = _tweety_store()
    _, bid = s.derive("tweety", "flies", [kind.bid, rule.bid])

    # "actually tweety is a penguin" (as far as the rule belief is concerned)
    tr, _ = s.observe("birds", "fall", 6.0)
    assert tr == SUPERSEDE_ACTIVE
    assert s.by_id[bid].status == STALE          # rested on "birds fly"

    # the displacer was a misparse: retracting it restores "birds fly" under
    # its original bid, so the derived conclusion revives
    displacer = s.active_for("birds")
    s.retract(displacer.bid, reason="misheard")
    assert s.by_id[rule.bid].status == VALIDATED
    assert s.by_id[bid].status in (VALIDATED, PROVISIONAL)
    assert s.active_for("tweety").value == "flies"


def test_rejected_premise_is_terminal_for_the_conclusion():
    s, kind, rule = _tweety_store()
    _, bid = s.derive("tweety", "flies", [kind.bid, rule.bid])
    s.retract(rule.bid)                           # "birds fly" was never valid
    assert s.by_id[rule.bid].status == REJECTED
    assert s.by_id[bid].status == STALE
    # re-asserting the same sentence mints a NEW belief; the DERIVED_FROM edge
    # still points at the rejected bid, so the conclusion does NOT come back
    s.observe("birds", "fly", 3.0)
    assert s.by_id[bid].status == STALE


def test_premises_are_conjunctive_either_death_stales():
    """DERIVED_FROM is a premise SET: unlike AUTHORITY_REQUIRED (alternative
    justifications), losing ANY premise stales the conclusion."""
    for victim in ("tweety kind", "birds"):
        s, kind, rule = _tweety_store()
        _, bid = s.derive("tweety", "flies", [kind.bid, rule.bid])
        s.retract(s.active_for(victim).bid)
        assert s.by_id[bid].status == STALE, f"survived losing {victim!r}"


def test_retracting_the_conclusion_leaves_premises_untouched():
    s, kind, rule = _tweety_store()
    _, bid = s.derive("tweety", "flies", [kind.bid, rule.bid])
    s.retract(bid)
    assert s.by_id[bid].status == REJECTED
    assert s.by_id[kind.bid].status == VALIDATED
    assert s.by_id[rule.bid].status == VALIDATED


# --- the constitution outranks a derivation ----------------------------------

def test_derivation_against_the_core_is_held_not_applied():
    s = BeliefStore()
    s.seed("species", "canary")                   # e = 0.95
    for _ in range(20):
        s.observe("p1", "v1", 3.0)                # c = 60/61 each
        s.observe("p2", "v2", 3.0)
    p1 = s.active_for("p1")
    p2 = s.active_for("p2")
    # deduced c = (60/61)^2 -> after half-trust, e ~ 0.968 > 0.95: would win
    tr, bid = s.derive("species", "penguin", [p1.bid, p2.bid])
    assert tr == CONSTITUTIONAL_HOLD and bid is None
    assert s.active_for("species").value == "canary"
    assert s.constitution.challenges_seen == 1
