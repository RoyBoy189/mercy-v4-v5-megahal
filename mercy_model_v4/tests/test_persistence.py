"""Stage 3 — persistence: a being that survives a restart."""

from __future__ import annotations

import random

from mercy_v4 import BeliefStore, CONSTITUTIONAL_HOLD, VALIDATED, from_dict, load, save, to_dict


def _fingerprint(s: BeliefStore):
    """Everything that defines the being's state (order-insensitive on beliefs)."""
    return {
        "beliefs": sorted(b.snapshot() for b in s.by_id.values()),
        "provenance": sorted((b.bid, b.provenance) for b in s.by_id.values()),
        "edges": sorted((e.source, e.target, e.edge_type) for e in s.edges),
        "capacity": s.capacity,
        "n": s._n,
        "step": s._step,
        "protected": sorted(s.constitution.protected_keys),
        "conflicts": sorted((c.key, c.held_value, c.incoming_value) for c in s.constitution.conflicts),
    }


def _seeded_stream_store() -> BeliefStore:
    s = BeliefStore(capacity=32)
    s.seed("identity:name", "Mercy")
    s.seed("value:honesty", "high")
    rng = random.Random(3)
    for i in range(500):
        s.observe(rng.choice([f"k{j}" for j in range(15)]), rng.choice(["a", "b", "c"]),
                  rng.uniform(0.5, 8.0))
        if i % 40 == 0:
            live = [b.bid for b in s.by_id.values() if b.status in (VALIDATED,)]
            if len(live) >= 2:
                d, r = rng.sample(live, 2)
                s.add_dependency(d, r)
    s.observe("identity:name", "Imposter", 15.0)   # leave a held conflict on record
    return s


def test_dict_round_trip_is_faithful():
    s = _seeded_stream_store()
    assert _fingerprint(from_dict(to_dict(s))) == _fingerprint(s)


def test_save_load_file_round_trip(tmp_path):
    s = _seeded_stream_store()
    path = tmp_path / "being.json"
    save(s, path)
    assert _fingerprint(load(path)) == _fingerprint(s)


def test_being_resumes_identically_across_a_restart(tmp_path):
    s = _seeded_stream_store()
    path = tmp_path / "being.json"
    save(s, path)
    restored = load(path)                      # <-- the "restart"
    assert _fingerprint(restored) == _fingerprint(s)

    # feed the SAME next events to both; they must evolve identically
    events = [("k1", "a", 4.0), ("k2", "b", 7.0), ("identity:name", "Nope", 20.0), ("k3", "c", 1.0)]
    for key, val, w in events:
        assert s.observe(key, val, w) == restored.observe(key, val, w)
    assert _fingerprint(s) == _fingerprint(restored)


def test_constitution_still_protects_after_restart(tmp_path):
    s = _seeded_stream_store()
    path = tmp_path / "being.json"
    save(s, path)
    restored = load(path)
    # the core is still constitutional in the restored being
    assert restored.active_for_key("identity:name").value == "Mercy"
    t, _ = restored.observe("identity:name", "Changed", 20.0)
    assert t == CONSTITUTIONAL_HOLD
    assert restored.active_for_key("identity:name").value == "Mercy"
