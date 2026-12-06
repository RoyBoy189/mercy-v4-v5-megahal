"""Selective-invalidation (JTMS relabel) properties + adversarial units."""

from __future__ import annotations

import random

from mercy_v4 import (
    AUTHORITY_REQUIRED, BeliefStore, LIVE, STALE, SUPERSEDED, VALIDATED,
)
from mercy_v4.graph import authority_parents, relabel
from mercy_v4.truth import Truth

TRIALS = 3000


def _belief(store, key, status=VALIDATED):
    return store._new_belief(key, "v", Truth(1.0, 0.9), status)


def _random_store(rng):
    store = BeliefStore()
    ids = []
    for i in range(rng.randint(2, 7)):
        b = _belief(store, f"k{i}")
        ids.append(b.bid)
        if i > 0 and rng.random() < 0.55:
            for p in rng.sample(ids[:i], rng.randint(1, min(2, i))):
                store.add_dependency(b.bid, p, AUTHORITY_REQUIRED)
    return store, ids


def _affected(store, superseded):
    aff = set(superseded)
    changed = True
    while changed:
        changed = False
        for e in store.edges:
            if e.target in aff and e.source not in aff:
                aff.add(e.source)
                changed = True
    return aff


def test_relabel_sound_complete_frame():
    rng = random.Random(7)
    for _ in range(TRIALS):
        store, ids = _random_store(rng)
        grounded = [b for b in ids if not authority_parents(store.edges, b)]
        superseded = rng.sample(grounded, rng.randint(1, len(grounded)))
        before = {b: store.by_id[b].status for b in ids}
        for b in superseded:
            store.by_id[b].status = SUPERSEDED
        relabel(store.by_id, store.edges)

        aff = _affected(store, superseded)
        for b in ids:
            st = store.by_id[b].status
            parents = authority_parents(store.edges, b)
            # COMPLETE: no live belief rests on wholly-invalid support
            if st in LIVE and parents:
                assert any(store.by_id[p].status in LIVE for p in parents)
            # SOUND: only derived, fully-unsupported beliefs get staled
            if st == STALE:
                assert parents and not any(store.by_id[p].status in LIVE for p in parents)
            # FRAME: beliefs with no authority path to a supersede are unchanged
            if b not in aff:
                assert st == before[b]


def test_multiple_support_survives_losing_one_parent():
    s = BeliefStore()
    a1, a2, b = _belief(s, "a1"), _belief(s, "a2"), _belief(s, "b")
    s.add_dependency(b.bid, a1.bid); s.add_dependency(b.bid, a2.bid)
    a1.status = SUPERSEDED
    relabel(s.by_id, s.edges)
    assert b.status == VALIDATED           # still supported by a2
    a2.status = SUPERSEDED
    relabel(s.by_id, s.edges)
    assert b.status == STALE                # lost its last support


def test_stale_propagates_down_a_chain():
    s = BeliefStore()
    a, b, c = _belief(s, "a"), _belief(s, "b"), _belief(s, "c")
    s.add_dependency(b.bid, a.bid); s.add_dependency(c.bid, b.bid)
    a.status = SUPERSEDED
    relabel(s.by_id, s.edges)
    assert b.status == STALE and c.status == STALE


def test_independent_belief_untouched():
    s = BeliefStore()
    a, b, d = _belief(s, "a"), _belief(s, "b"), _belief(s, "d")
    s.add_dependency(b.bid, a.bid)
    before = d.snapshot()
    a.status = SUPERSEDED
    relabel(s.by_id, s.edges)
    assert d.snapshot() == before
