"""AGM contraction — `retract`: the belief was never valid (repudiation).

Distinct from SUPERSEDE (it was valid; the world changed). Contraction must
remove the belief *and everything that depended on it*, and must undo any
supersession the never-valid belief wrongly caused.
"""

from __future__ import annotations

import pytest

from mercy_v4 import (
    AUTHORITY_REQUIRED, BeliefStore, PROVISIONAL, REJECTED, STALE, SUPERSEDED,
    VALIDATED,
)


def test_retract_marks_rejected_not_superseded():
    """Repudiation and contradiction must be distinguishable in the record."""
    s = BeliefStore()
    s.observe("color", "blue", 3.0)
    bid = s.active_for_key("color").bid
    s.retract(bid, reason="misparse")
    b = s.by_id[bid]
    assert b.status == REJECTED           # never valid...
    assert b.status != SUPERSEDED         # ...not "was valid, world changed"
    assert "misparse" in b.provenance     # and the reason is on the record
    assert s.active_for_key("color") is None


def test_retract_restores_wrongly_superseded_belief():
    """The core 'getting back up' case: if the displacer was never valid, the
    displaced belief was never truly displaced."""
    s = BeliefStore()
    s.observe("color", "blue", 3.0)              # blue active
    blue = s.active_for_key("color").bid
    s.observe("color", "green", 6.0)             # green supersedes blue
    green = s.active_for_key("color").bid
    assert s.by_id[blue].status == SUPERSEDED
    assert s.by_id[blue].superseded_by == green

    restored = s.retract(green, reason="you misheard me")

    assert restored == [blue]
    assert s.by_id[green].status == REJECTED
    assert s.by_id[blue].status == VALIDATED             # blue is back
    assert s.by_id[blue].superseded_by is None
    assert s.active_for_key("color").value == "blue"


def test_retract_cascades_to_dependents():
    """Contraction removes 'everything implying' the retracted belief."""
    s = BeliefStore()
    s.observe("fact", "A", 3.0)
    fact = s.active_for_key("fact").bid
    s.observe("plan", "do_A", 3.0)
    plan = s.active_for_key("plan").bid
    s.add_dependency(plan, fact, AUTHORITY_REQUIRED)
    s.observe("other", "indep", 3.0)
    indep = s.active_for_key("other")
    before = indep.snapshot()

    s.retract(fact, reason="misparse")

    assert s.by_id[fact].status == REJECTED
    assert s.by_id[plan].status == STALE          # lost its only support
    assert indep.snapshot() == before              # independent untouched


def test_retract_preserves_single_active_invariant():
    s = BeliefStore()
    s.observe("k", "a", 3.0)
    s.observe("k", "b", 1.0)      # pending challenger
    s.observe("k", "c", 6.0)      # c supersedes a
    c = s.active_for_key("k").bid
    s.retract(c)
    live = [b for b in s.by_id.values() if b.key == "k" and b.status in (VALIDATED, PROVISIONAL)]
    actives = [b for b in live if b.status == VALIDATED]
    assert len(actives) == 1                       # exactly one active survivor
    assert actives[0].truth.expectation() == max(b.truth.expectation() for b in live)


def test_constitutional_beliefs_cannot_be_retracted():
    """You can't repudiate the constitution by claiming a misparse; amend it."""
    s = BeliefStore()
    s.seed("identity:name", "Mercy")
    bid = s.active_for_key("identity:name").bid
    with pytest.raises(ValueError):
        s.retract(bid)
    assert s.by_id[bid].status == VALIDATED


def test_retract_unknown_belief_raises():
    s = BeliefStore()
    with pytest.raises(KeyError):
        s.retract("nope")


# --- regressions found by audit ------------------------------------------------

def test_retract_cannot_demote_a_constitutional_incumbent():
    """AUDIT REGRESSION: retracting an unrelated belief on a protected key must not
    hand the active slot to a challenger the kernel is deliberately holding."""
    s = BeliefStore()
    s.seed("x", "A")                       # constitutional
    const = s.active_for_key("x")
    s.observe("x", "B", 2.0)               # weak challenger -> PROVISIONAL
    B = next(b for b in s.by_id.values() if b.value == "B")
    for _ in range(6):                     # accumulate until B outranks A (each held)
        s.observe("x", "B", 6.0)
    assert B.truth.expectation() > const.truth.expectation()   # B *would* win on merit
    assert B.status == PROVISIONAL and const.status == VALIDATED

    s.observe("x", "C", 1.0)               # an unrelated third belief on the same key
    C = next(b for b in s.by_id.values() if b.value == "C")
    s.retract(C.bid)

    assert const.status == VALIDATED       # constitution still holds the slot
    assert B.status == PROVISIONAL         # challenger still held
    assert s.active_for_key("x").value == "A"


def test_rejected_is_evicted_before_other_history():
    """AUDIT REGRESSION: a never-valid belief must rank below merely-superseded
    history for forgetting, not above it."""
    from mercy_v4.beliefs import Belief
    from mercy_v4.budget import _TIER, eviction_key
    from mercy_v4.truth import Truth

    for status in (REJECTED, SUPERSEDED, STALE, PROVISIONAL, VALIDATED):
        assert status in _TIER, f"{status} missing from the eviction tier map"

    mk = lambda st: Belief("b", "k", "v", Truth(1.0, 0.9), st, priority=0.9)
    assert eviction_key(mk(REJECTED)) < eviction_key(mk(SUPERSEDED))
    assert eviction_key(mk(SUPERSEDED)) < eviction_key(mk(PROVISIONAL))


def test_retract_keeps_the_trace_bounded():
    """AUDIT REGRESSION: every entry point that appends to the trace must trim it,
    not just observe()."""
    s = BeliefStore(capacity=16)
    for i in range(2000):
        s.observe(f"k{i % 5}", f"v{i}", 3.0)
        b = s.active_for_key(f"k{i % 5}")
        if b is not None:
            s.retract(b.bid)
        assert len(s.trace) <= 512


def test_retraction_survives_persistence(tmp_path):
    from mercy_v4 import load, save
    s = BeliefStore()
    s.observe("color", "blue", 3.0)
    blue = s.active_for_key("color").bid
    s.observe("color", "green", 6.0)
    green = s.active_for_key("color").bid
    s.retract(green, reason="misparse")

    path = tmp_path / "being.json"
    save(s, path)
    r = load(path)
    assert r.by_id[green].status == REJECTED
    assert r.by_id[blue].status == VALIDATED
    assert r.by_id[blue].superseded_by is None
    assert r.active_for_key("color").value == "blue"


def test_rejected_is_in_the_rsi_schema_vocabulary():
    """REJECTED must be a real RSI claim-lifecycle status, not an invention."""
    import json
    from pathlib import Path
    schema = (Path(__file__).resolve().parents[2] / "RSIResearch" /
              "codex_claim_authority_handoff_full" / "repository" / "schemas" /
              "claim.schema.json")
    if not schema.is_file():
        pytest.skip("RSI schema not present")
    enum = set(json.loads(schema.read_text(encoding="utf-8"))
               ["properties"]["status"]["enum"])
    assert REJECTED in enum
