"""Stage 2 — long-running stability under bounded resources (AIKR)."""

from __future__ import annotations

import random

import pytest

from mercy_v4 import BeliefStore, PROVISIONAL, STALE, SUPERSEDED, VALIDATED
from mercy_v4.graph import authority_parents
from mercy_v4.subject import user

CAP = 64


def _live(b):
    return b.status in (VALIDATED, PROVISIONAL)


def _check_survivor_invariants(s, keys):
    # single active per key among survivors
    for key in keys:
        actives = [b for b in s.by_id.values() if b.key == key and b.status == VALIDATED]
        assert len(actives) <= 1, f"two actives on {key}"
    # no LIVE belief rests on wholly-non-live authority support
    for b in s.by_id.values():
        if _live(b):
            parents = authority_parents(s.edges, b.bid)
            if parents:
                assert any(s.by_id[p].status in (VALIDATED, PROVISIONAL) for p in parents)
    # no dead edges left behind
    for e in s.edges:
        assert e.source in s.by_id and e.target in s.by_id


def test_memory_stays_bounded_over_a_long_stream():
    rng = random.Random(101)
    s = BeliefStore(capacity=CAP)
    keys = [f"k{i}" for i in range(30)]
    values = ["a", "b", "c", "d"]
    for step in range(30_000):
        s.observe(rng.choice(keys), rng.choice(values), rng.uniform(0.5, 8.0))
        if step % 50 == 0:                            # wire a (sparse) dependency now and then
            live = [b.bid for b in s.by_id.values() if _live(b)]
            if len(live) >= 2:
                dep, req = rng.sample(live, 2)
                s.add_dependency(dep, req)
        assert len(s.by_id) <= CAP                    # belief count never exceeds capacity
        assert len(s.edges) <= CAP * CAP              # edges bounded (dedup + dead-edge cleanup)
        assert len(s.trace) <= 512                    # debug trace bounded (ring buffer)
    _check_survivor_invariants(s, keys)


def test_edges_are_deduped():
    """Adding the same dependency repeatedly must not grow the edge list
    (the audit found edges leaking past C^2 without dedup)."""
    s = BeliefStore()
    a = s._new_belief("a", "v", __import__("mercy_v4").Truth(1.0, 0.9), VALIDATED)
    b = s._new_belief("b", "v", __import__("mercy_v4").Truth(1.0, 0.9), VALIDATED)
    for _ in range(100):
        s.add_dependency(b.bid, a.bid)
    assert len(s.edges) == 1


def test_oscillation_is_bounded():
    s = BeliefStore(capacity=8)
    for i in range(5_000):
        value = "blue" if i % 2 == 0 else "grey"
        s.observe("sky", value, 3.0 + (i % 7))        # alternating stronger evidence -> flips
        assert len(s.by_id) <= 8                       # was unbounded before Stage 2
    assert s.active_for_key("sky") is not None         # still has a current belief


def test_forgetting_a_ground_cascades_to_dependents():
    # Construct so the WEAK ground is the eviction victim while the STRONG
    # dependent survives — then it must be observably STALE (not dangling-live,
    # not merely evicted). (This is the case the first version missed.)
    s = BeliefStore(capacity=4)
    s.observe("fact", "A", 1.0)          # weak ground -> lowest priority
    fact = s.active_for_key("fact")
    s.observe("act", "do_A", 8.0)        # strong dependent -> high priority, survives
    act = s.active_for_key("act")
    s.add_dependency(act.bid, fact.bid)
    s.observe("f1", "v", 8.0)
    s.observe("f2", "v", 8.0)            # store now at capacity {fact, act, f1, f2}
    s.observe("f3", "v", 8.0)            # forces eviction of the lowest = the weak fact
    assert fact.bid not in s.by_id          # the ground was forgotten
    assert act.bid in s.by_id               # the dependent survived the eviction...
    assert s.by_id[act.bid].status == STALE  # ...and cascaded to STALE (the real safety check)
    for e in s.edges:                        # no edges to forgotten beliefs
        assert e.source in s.by_id and e.target in s.by_id


def test_deterministic_under_capacity():
    def run():
        rng = random.Random(7)
        s = BeliefStore(capacity=16)
        for _ in range(2_000):
            s.observe(rng.choice(["k0", "k1", "k2"]), rng.choice(["a", "b", "c"]),
                      rng.uniform(0.5, 8.0))
        return sorted(b.snapshot() for b in s.by_id.values())
    assert run() == run()


def test_unbounded_capacity_never_evicts():
    s = BeliefStore()  # capacity None
    for i in range(200):
        s.observe("k", f"v{i}", 3.0)  # 200 distinct contradictions
    assert len(s.by_id) == 200        # nothing forgotten when unbounded


def test_constitution_survives_a_floor_flood():
    """Guard pinned by experiments/horizon/floor_pressure.py: an attacker placing
    many stated-once floored beliefs can crowd out old self knowledge (ordinary
    bounded forgetting — measured identical with floors off), but the
    constitutional core is exempt from eviction entirely and must hold
    regardless."""
    rng = random.Random(20260726)
    s = BeliefStore(capacity=64)
    s.seed("identity:name", "Mercy")
    for i in range(40):                          # the flood: floored at 0.80, stated once
        s.observe(f"claim{i}", f"c{i}", 3.0, subject=user("attacker"))
    for _ in range(2_000):
        s.observe(f"churn{rng.randrange(20)}", f"x{rng.randrange(4)}",
                  rng.uniform(0.5, 8.0))
    core = s.active_for("identity:name", "self")
    assert core is not None and core.value == "Mercy"
    assert len(s.by_id) <= 64


def test_floor_class_is_capped_per_subject():
    """The floor protects a FEW stated-once things per subject, not a class that
    scales with verbosity (floor_pressure probe): 20 stated-once floored beliefs
    from one subject, one cycle — exactly FLOOR_CAP keep floor protection."""
    from mercy_v4.budget import FLOOR_CAP
    s = BeliefStore(capacity=64)
    for i in range(20):
        s.observe(f"claim{i}", "c", 3.0, subject=user("attacker"))
    claims = [b for b in s.by_id.values() if b.subject == "user:attacker"]
    assert len(claims) == 20
    floored = [b for b in claims if b.priority == pytest.approx(0.80)]
    assert len(floored) == FLOOR_CAP
    assert all(b.priority < 0.80 for b in claims if b not in floored)


# --- evidence must survive decay (docs/CORE_PROBES.md, drift retraction) ---

def test_evidence_outranks_recency_in_eviction():
    """The measured defect: priority was seeded from confidence but exponential
    decay erased it within ~100 cycles, so eviction ranked by recency ALONE — a
    belief confirmed 50x sank below a once-stated one and was evicted first."""
    import random

    from mercy_v4 import BeliefStore

    s = BeliefStore(capacity=64)
    for _ in range(50):
        s.observe("anthem", "often-told", 6.0)
    rng = random.Random(2)
    for _ in range(300):
        s.observe(f"churn{rng.randrange(30)}", f"x{rng.randrange(4)}", rng.uniform(0.5, 8.0))
    s.observe("trivia", "stated-once", 1.0)

    strong = s.active_for_key("anthem")
    weak = s.active_for_key("trivia")
    assert strong is not None and weak is not None
    # the well-evidenced belief must not be the first thing forgotten
    assert strong.priority > weak.priority


def test_frequency_survives_without_recency():
    """The recency confound that invalidated the drift result: the same 101
    confirmations survived when re-asserted periodically but were EVICTED when
    front-loaded. Frequency alone must now be enough."""
    import random

    from mercy_v4 import BeliefStore

    for capacity in (64, 16):
        rng = random.Random(20260726)
        s = BeliefStore(capacity=capacity)
        for _ in range(101):
            s.observe("anthem", "often-told", 3.0)      # all up front...
        for i in range(1000):                            # ...then never again
            s.observe(f"noise{i}", f"v{rng.randrange(3)}", rng.choice([1.0, 3.0, 6.0]))
        assert s.active_for_key("anthem") is not None, f"evicted at capacity {capacity}"


def test_no_subject_tier_in_eviction():
    """§11 decision, pinned: eviction ranks by `(status_tier, priority)` and NOTHING
    else. A subject-kind tier was benched (`experiments/eviction/policy_bench.py`)
    and rejected — it raised junk survival by exactly as much as knowledge survival,
    because `self` is the default subject and holds mostly ordinary facts. If a
    third component is ever added here, that decision is being reversed and the
    bench should be re-run rather than this test edited away."""
    from mercy_v4 import BeliefStore
    from mercy_v4.budget import eviction_key
    from mercy_v4.subject import user

    NOTE = """Subject DOES already influence eviction — through the per-subject
    priority floor (`user` -> 0.80), which is a separate, already-decided mechanism.
    What §11 rejected is a SECOND subject mechanism inside the sort key itself."""
    assert NOTE

    s = BeliefStore(capacity=32)
    s.observe("mine", "v", 3.0)                       # self
    s.observe("theirs", "v", 3.0, subject=user("roy"))
    a, b = s.active_for("mine"), s.active_for("theirs", user("roy"))

    for belief in (a, b):
        key = eviction_key(belief)
        assert len(key) == 2, f"eviction key grew a third component: {key}"
        assert key == (2, belief.priority)            # (status_tier, priority), nothing else
