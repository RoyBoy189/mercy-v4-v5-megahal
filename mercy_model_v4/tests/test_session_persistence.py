"""The retraction handle is memory, not conversation.

Focus deliberately does not survive a restart (short-term context, not life
history) — but `last_belief_id` must: without it, "no, i didn't say that"
silently no-ops against a being that otherwise remembers everything.
"""

from __future__ import annotations

import json

from mercy_v4 import BeliefStore, load, load_session, save
from mercy_v4.agent import Agent


def test_repudiation_survives_a_restart(tmp_path):
    path = tmp_path / "being.json"
    a = Agent(BeliefStore(capacity=256))
    a.handle("my favorite color is blue")
    a.handle("actually my favorite color is green")
    save(a.store, path, session={"last_belief_id": a.last_belief_id})

    woke = Agent(load(path))
    woke.last_belief_id = load_session(path).get("last_belief_id")
    r = woke.handle("no, i didn't say that")
    if r.act == "clarify":  # PHASE-A re-pin: a stale repudiation now asks first; the partner confirms
        r = woke.handle("yes")
    assert r.act == "retract"
    # the wrongful supersession is undone: blue is back in force
    assert woke.belief("favorite color").value == "blue"


def test_old_state_files_have_no_session(tmp_path):
    path = tmp_path / "being.json"
    save(BeliefStore(capacity=16), path)          # no session blob
    assert load_session(path) == {}
    assert Agent(load(path)).last_belief_id is None


def test_dangling_last_belief_id_is_dropped(tmp_path):
    path = tmp_path / "being.json"
    s = BeliefStore(capacity=16)
    s.observe("k", "v", 3.0)
    save(s, path, session={"last_belief_id": "b999:gone"})
    assert load_session(path)["last_belief_id"] is None


def test_round_trip_preserves_the_handle(tmp_path):
    path = tmp_path / "being.json"
    s = BeliefStore(capacity=16)
    s.observe("k", "v", 3.0)
    bid = s.active_for_key("k").bid
    save(s, path, session={"last_belief_id": bid})
    assert load_session(path)["last_belief_id"] == bid


def test_focus_is_still_not_persisted(tmp_path):
    """The design boundary: context is volatile, the handle is not."""
    path = tmp_path / "being.json"
    a = Agent(BeliefStore(capacity=256))
    a.handle("my favorite color is blue")
    assert a.focus_key == "favorite color"
    save(a.store, path, session={"last_belief_id": a.last_belief_id})
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert "focus_key" not in raw.get("session", {})
    assert Agent(load(path)).focus_key is None
