"""2026-11-08 anti-parroting changes: thread is a receipt, partner-scoped repeats, pool pin, retired lanes."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from mercy_v5 import (
    Candidate, ChooserWeights, ConversationContext, DeterministicChooser, Event, EventLog,
    NoFactsRuntime, PoolRow, ProcessMemory, WitnessedPoolSource,
)
from mercy_v5.chooser import CHOOSER_VERSION
from mercy_v5.cli import respond
from mercy_v5.pool_pin import POOL_ROWS, POOL_SHA256, manifest_path, pool_path
from mercy_v5.repetition import ConversationSurfaces, rejection_reason

V5 = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("no network is allowed in partner-scope tests")
    monkeypatch.setattr(socket.socket, "connect", fail)


def candidate(text, identity, score=1.0):
    return Candidate(identity, text, "source context", "witnessed_pool", identity, identity,
                     identity, (identity,), retrieval_score=score)


def threaded_memory():
    memory = ProcessMemory()
    events = [Event(f"p{i}", "partner_turn", "s", i, "partner", float(i), {"text": t}, {"route": "test"})
              for i, t in enumerate(["my garden is full of tomatoes", "the tomatoes are ripe now"])]
    memory.rebuild(events)
    return memory


def test_thread_reading_is_a_receipt_not_a_reward():
    memory = threaded_memory()
    assert any(t.anchor == "tomatoes" for t in memory.state.active_threads("s"))
    context = ConversationContext("s", 3, "what should I cook tonight")
    receipt = DeterministicChooser().choose(context, memory.state, [
        candidate("Tomatoes make a lovely sauce.", "threaded", score=0.95),
        candidate("A quick stir fry is always easy.", "plain", score=1.0),
    ])
    assert ChooserWeights().thread == 0.0
    assert receipt.selected.candidate_id == "plain"
    # 2026-11-08 echo rule: a thread-anchored line reuses a partner word, so it is
    # no longer legal at all; the thread reading stays on the receipt for legal lines.
    assert receipt.exclusions["threaded"] == "partner_word_echo"
    by_id = {s.candidate_id: s for s in receipt.scores}
    assert by_id["plain"].thread == 0.0
    assert receipt.chooser_version == CHOOSER_VERSION == "deterministic-v4-fatigue-receipt"


def test_fatigue_reading_is_a_receipt_not_a_penalty(tmp_path):
    # Roy 2026-11-10: "Keep, but as a receipt only".  A line from a family Mercy
    # has been using still wins on retrieval; its fatigue is reported, not charged.
    memory = ProcessMemory()
    memory.rebuild([
        Event(f"m{i}", "mercy_turn", "s", i, "mercy", float(i),
              {"text": f"earlier line number {i}", "move_identity": f"old{i}", "family_identity": "fam"},
              {"route": "test"})
        for i in range(1, 6)
    ])
    used = Candidate("used", "A quick stir fry is always easy.", "source context", "witnessed_pool",
                     "used", "used", "fam", ("used",), retrieval_score=1.0)
    fresh = candidate("Soup would warm the whole house.", "fresh", score=0.95)
    context = ConversationContext("s", 6, "what should I cook tonight")
    receipt = DeterministicChooser().choose(context, memory.state, [used, fresh])
    by_id = {s.candidate_id: s for s in receipt.scores}
    assert ChooserWeights().fatigue_cost == 0.0
    assert by_id["used"].fatigue_cost > 0.0 == by_id["fresh"].fatigue_cost
    assert receipt.selected.candidate_id == "used"
    # The old weight would have moved the choice, so the receipt is not a no-op by accident.
    charged = DeterministicChooser(ChooserWeights(fatigue_cost=0.15)).choose(context, memory.state, [used, fresh])
    assert charged.selected.candidate_id == "fresh"

    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, _pool("Mine naps in the sun all day."), auto_start_idle=False) as runtime:
        runtime.respond(session="s", turn=1, partner_text="tell me about cats")
    mercy = [e for e in log.replay() if e.kind == "mercy_turn"][0]
    assert mercy.provenance["fatigue"] == 0.0


def _pool(*responses, context="tell me about cats"):
    return WitnessedPoolSource([PoolRow("test", f"r{i}", 1, context, text, "a->b")
                                for i, text in enumerate(responses)])


def test_chooser_version_is_logged_on_the_mercy_turn(tmp_path):
    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, _pool("Mine naps in the sun all day."), auto_start_idle=False) as runtime:
        runtime.respond(session="s", turn=1, partner_text="tell me about cats")
    mercy = [e for e in log.replay() if e.kind == "mercy_turn"][0]
    assert mercy.provenance["chooser_version"] == CHOOSER_VERSION


def test_same_partner_new_session_does_not_hear_the_same_line_again(tmp_path):
    source = _pool("Mine naps in the sun all day.", "Mine purrs when it is content.")
    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, source, auto_start_idle=False) as runtime:
        first = runtime.respond(session="s1", turn=1, partner_text="tell me about cats", partner="casey")
        second = runtime.respond(session="s2", turn=1, partner_text="tell me about cats", partner="casey")
        other = runtime.respond(session="s3", turn=1, partner_text="tell me about cats", partner="dana")
    assert second.text != first.text
    assert second.receipt.exclusions.get(first.receipt.selected.candidate_id) is None  # retrieval drops it first
    assert other.text == first.text  # a different partner may hear it (per-session rule, as before)
    surfaces = ConversationSurfaces.from_state(
        ConversationContext("s4", 1, "tell me about cats", partner="casey"), runtime.memory.state)
    assert rejection_reason(candidate(first.text, "again"), surfaces) == "already_said_to_partner"
    assert rejection_reason(candidate(first.text.upper() + "!", "again2"), surfaces) == "already_said_to_partner"


def test_near_duplicate_to_the_same_partner_is_refused():
    surfaces = ConversationSurfaces((), (), ("I really enjoy watching the rain through the window.",))
    assert rejection_reason(candidate("I really enjoy watching the gentle rain through the window.", "x"),
                            surfaces) == "near_duplicate_to_partner"


def test_partner_scope_survives_restart(tmp_path):
    source = _pool("Mine naps in the sun all day.", "Mine purrs when it is content.")
    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, source, auto_start_idle=False) as runtime:
        first = runtime.respond(session="s1", turn=1, partner_text="tell me about cats", partner="casey")
    with NoFactsRuntime(log, source, auto_start_idle=False) as restarted:
        assert restarted.memory.state.session_partner == {"s1": "casey"}
        second = restarted.respond(session="s2", turn=1, partner_text="tell me about cats", partner="casey")
    assert second.text != first.text


def test_no_partner_keeps_old_payloads_and_per_session_behaviour(tmp_path):
    source = _pool("Mine naps in the sun all day.", "Mine purrs when it is content.")
    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, source, auto_start_idle=False) as runtime:
        first = runtime.respond(session="s1", turn=1, partner_text="tell me about cats")
        runtime.respond(session="s2", turn=1, partner_text="tell me about cats")
        # Without a partner, an earlier session's line is still legal (fatigue may still rank it lower).
        surfaces = ConversationSurfaces.from_state(
            ConversationContext("s3", 1, "tell me about cats"), runtime.memory.state)
        assert surfaces.partner_mercy == ()
        assert rejection_reason(candidate(first.text, "again"), surfaces) is None
    events = list(log.replay())
    assert [e.kind for e in events] == ["partner_turn", "mercy_turn"] * 2
    assert all("partner" not in e.payload for e in events)
    assert runtime.memory.state.session_partner == {}


def test_partner_conflict_in_one_session_is_refused_before_any_append(tmp_path):
    log = EventLog(tmp_path / "events.jsonl")
    with NoFactsRuntime(log, _pool("Mine naps in the sun all day.", "Mine purrs."), auto_start_idle=False) as runtime:
        runtime.respond(session="s1", turn=1, partner_text="tell me about cats", partner="casey")
        before = len(list(log.replay()))
        with pytest.raises(ValueError, match="recorded with partner"):
            runtime.respond(session="s1", turn=2, partner_text="tell me about cats", partner="dana")
    assert len(list(log.replay())) == before


def test_cli_passes_partner_and_reports_pin(tmp_path, capsys):
    pool = tmp_path / "pool.jsonl"
    rows = [{"corpus": "test", "dialogue_id": f"d{i}", "turn_idx": 1, "context": "tell me about rain",
             "response": text, "direction": "a->b"}
            for i, text in enumerate(["Storms against a window sound peaceful.", "I like the smell after a storm."])]
    pool.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    events = tmp_path / "events.jsonl"
    respond(argparse.Namespace(pool=pool, pool_sha256=hashlib.sha256(pool.read_bytes()).hexdigest(),
                               events=events, checkpoints=None, session="s1", turn=1,
                               text="tell me about rain", previous_partner="", previous_mercy="",
                               partner="casey"))
    out = json.loads(capsys.readouterr().out)
    assert out["partner"] == "casey" and out["pool_pinned"] is False
    assert out["chooser_version"] == CHOOSER_VERSION
    logged = [json.loads(line) for line in events.read_text(encoding="utf-8").splitlines()]
    assert all(e["payload"]["partner"] == "casey" for e in logged)


def test_pool_pin_matches_its_manifest():
    manifest = json.loads(manifest_path().read_text(encoding="utf-8"))
    assert manifest["pool"]["sha256"] == POOL_SHA256
    assert manifest["pool"]["rows"] == POOL_ROWS
    if not pool_path().exists():
        pytest.skip("pinned pool file not present on this machine")
    assert pool_path().stat().st_size > 0


def test_src_never_imports_experiment_code():
    for path in (V5 / "src" / "mercy_v5").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            assert not any(n.startswith("experiments") for n in names), path


def test_retired_lanes_have_receipts_and_the_live_runner_refuses(tmp_path):
    index = json.loads((V5 / "experiments" / "RETIRED_LANES.json").read_text(encoding="utf-8"))
    for name, lane in index["lanes"].items():
        assert (V5 / "experiments" / name).is_dir(), name
        if lane["receipt"] == "written":
            receipt = json.loads((V5 / "experiments" / name / "RETIREMENT.json").read_text(encoding="utf-8"))
            assert receipt["status"] == "RETIRED_NO_COLLECTION"
            assert (V5 / "experiments" / name / "RETIRED.md").exists()
    runner = V5 / "experiments" / "assistant_loop_20261030" / "partner" / "run_partner.py"
    out = tmp_path / "live"
    result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(runner), "--out", str(out)],
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 2 and "RETIRED" in result.stderr
    assert not out.exists()
