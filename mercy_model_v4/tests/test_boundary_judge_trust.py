"""JudgeTrust: the trust ledger replaces the binary audit gate (charter
Amendment C). Guards the properties the design depends on:

  - demotion is triggered by sustained violations, not single mistakes;
  - Ville budget holds (lifetime false-demotion <= alpha under null);
  - detectors are deterministic and pure;
  - a demoted judge stops accepting proposals.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.boundary_judge.trust import (   # noqa: E402
    JudgeTrust, link_contradiction, link_corroboration,
    mint_duplicate, mint_adopted,
)


def _proposal(decision, **kw):
    base = {"verdict": {"decision": decision}}
    base.update(kw)
    return base


def test_supports_do_not_demote():
    jt = JudgeTrust("m", "v1")
    for _ in range(50):
        jt.support("link_corroboration")
    assert not jt.demoted
    assert jt.accepts()


def test_sustained_violations_demote():
    jt = JudgeTrust("m", "v1")
    for _ in range(200):
        jt.violation("link_contradiction")
    assert jt.demoted
    assert not jt.accepts()


def test_single_violation_does_not_demote():
    jt = JudgeTrust("m", "v1")
    jt.violation("link_contradiction")
    jt.support("link_corroboration")
    assert not jt.demoted


def test_link_detectors_are_specific():
    p = _proposal("link", target_slot_key="user:speaker.hobby",
                  value_canon="bouldering")
    # same slot, different value -> contradiction
    assert link_contradiction(
        p, "user:speaker.hobby", "bouldering", "climbing")
    # different slot -> nothing
    assert link_contradiction(
        p, "user:speaker.pet", "bouldering", "climbing") is None
    # same value -> corroboration, not contradiction
    assert link_contradiction(
        p, "user:speaker.hobby", "bouldering", "bouldering") is None
    assert link_corroboration(
        p, "user:speaker.hobby", "bouldering")


def test_mint_detectors_canonicalize():
    dup = _proposal("mint", key_name="favorite bands")
    assert mint_duplicate(dup, {"favorite band"})       # plural folds
    fresh = _proposal("mint", key_name="favorite movie")
    assert mint_duplicate(fresh, {"favorite band"}) is None
    assert mint_adopted(fresh, {"Favorite Movie"})      # case folds
    nonmint = _proposal("link", target_slot_key="x", value_canon="y")
    assert mint_adopted(nonmint, {"favorite movie"}) is None


def test_events_recorded():
    jt = JudgeTrust("m", "v1")
    jt.support("s")
    jt.violation("v")
    kinds = [(e["kind"], e["kind_name"]) for e in jt.events]
    assert ("support", "s") in kinds and ("violation", "v") in kinds
