"""Stage 1 — revision under an evidence stream (dynamics hold over time)."""

from __future__ import annotations

import random

from mercy_v4 import (
    BeliefStore, PROVISIONAL, STALE, SUPERSEDE_ACTIVE, SUPERSEDED, VALIDATED,
)

TRIALS = 2000


def _active(store, key):
    return store.active_for_key(key)


def test_confidence_monotone_under_agreement():
    s = BeliefStore()
    prev = -1.0
    for _ in range(12):
        s.observe("k", "v", 1.0)
        c = _active(s, "k").truth.confidence
        assert c >= prev - 1e-12
        prev = c
    assert prev > 0.9  # accumulated agreement -> high confidence


def test_stronger_contradiction_eventually_supersedes():
    s = BeliefStore()
    s.observe("k", "X", 1.0)                 # weak active X
    for _ in range(6):                        # weak Y accumulates by revision
        s.observe("k", "Y", 1.0)
    assert _active(s, "k").value == "Y"       # Y eventually wins
    x = next(b for b in s.by_id.values() if b.value == "X")
    assert x.status == SUPERSEDED


def test_active_flips_on_oscillation():
    s = BeliefStore()
    s.observe("k", "blue", 3.0)
    s.observe("k", "grey", 6.0)               # grey supersedes blue
    assert _active(s, "k").value == "grey"
    s.observe("k", "blue", 9.0)               # blue re-asserted, stronger -> supersedes grey
    assert _active(s, "k").value == "blue"
    # superseded beliefs stay superseded (no silent resurrection of the old objects)
    greys = [b for b in s.by_id.values() if b.value == "grey"]
    assert all(b.status == SUPERSEDED for b in greys)


def test_pending_starves_without_enough_evidence():
    s = BeliefStore()
    s.observe("k", "X", 6.0)                   # strong active X
    for _ in range(5):                         # weak Y (cumulative w<=5 < 6) never wins
        t, _ = s.observe("k", "Y", 1.0)
        assert t != SUPERSEDE_ACTIVE
    assert _active(s, "k").value == "X"
    y = next(b for b in s.by_id.values() if b.value == "Y")
    assert y.status == PROVISIONAL             # stays pending, never silently promoted


def test_dependents_relabel_across_stream():
    s = BeliefStore()
    _, _ = s.observe("fact", "A_true", 3.0)
    fact = _active(s, "fact")
    s.observe("action", "do_A", 3.0)
    action = _active(s, "action")
    s.add_dependency(action.bid, fact.bid)     # the action depends on the fact's authority
    s.observe("other", "indep", 3.0)
    indep = _active(s, "other")
    before = indep.snapshot()

    s.observe("fact", "A_false", 6.0)          # a confirmed correction supersedes the fact
    assert fact.status == SUPERSEDED
    assert s.by_id[action.bid].status == STALE  # dependent invalidated
    assert indep.snapshot() == before            # independent untouched


def test_stream_preserves_single_active_and_no_unsupported_live():
    """Over random streams with dependency edges, per-key single-active holds and
    no live belief ever rests on wholly-invalidated support."""
    from mercy_v4.graph import authority_parents
    keys, values = ["k0", "k1", "k2"], ["a", "b", "c"]
    rng = random.Random(21)
    for _ in range(TRIALS):
        s = BeliefStore()
        for step in range(rng.randint(3, 15)):
            s.observe(rng.choice(keys), rng.choice(values), rng.uniform(0.5, 8.0))
            # occasionally wire a dependency between two live beliefs
            live = [b.bid for b in s.by_id.values() if b.status in (VALIDATED, PROVISIONAL)]
            if len(live) >= 2 and rng.random() < 0.3:
                dep, req = rng.sample(live, 2)
                s.add_dependency(dep, req)
        # single active per key
        for key in keys:
            actives = [b for b in s.by_id.values() if b.key == key and b.status == VALIDATED]
            assert len(actives) <= 1
        # no live belief with authority parents where all parents are non-live
        for b in s.by_id.values():
            if b.status in (VALIDATED, PROVISIONAL):
                parents = authority_parents(s.edges, b.bid)
                if parents:
                    assert any(s.by_id[p].status in (VALIDATED, PROVISIONAL) for p in parents)
