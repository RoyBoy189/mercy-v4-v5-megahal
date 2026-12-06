from __future__ import annotations

import base64
import copy
import json
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyze import export_reports, summarize, verify_records
from core import FakeEncoder, Journal, Recorder, candidates, canonical, context, digest, verify_menu
from pilot import initialize, run, session
from provider import (Caller, FakeTransport, ProtocolError, Suspended, body,
                      partner_body, picker_body, reversed_body, strict_json, validate_content)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("offline test attempted a network connection")
    monkeypatch.setattr(socket.socket, "connect", forbidden)


def setup(directory, cls=Journal):
    journal = cls(directory)
    initialize(journal, "synthetic_test", {"version": "test-fixture"})
    return journal


def response(content, model="synthetic_test", status=200, headers=None):
    raw = canonical({"model": model, "done": True, "message": {"content": content}}).encode()
    return {"status": status, "headers": headers or {}, "raw": raw}


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, delay):
        self.sleeps.append(delay)
        self.now += delay


def caller(journal, transport=None, **kwargs):
    clock = Clock()
    return Caller(journal, transport or FakeTransport(), sleep=clock.sleep, clock=clock.time, **kwargs), clock


@pytest.mark.parametrize("text", ['{"pick_id":null}', '```json\n{"pick_id":null}\n```', '```\n{"pick_id":null}\n```'])
def test_strict_valid_objects(text):
    assert strict_json(text) == {"pick_id": None}


@pytest.mark.parametrize("text", ['[]', 'prefix {"pick_id":null}', '{"pick_id":null} trailing',
    '{"pick_id":null,"pick_id":"x"}', '{"pick_id":NaN}', '```json\n{}\n```\nextra', '```python\n{}\n```'])
def test_strict_rejects_extra_or_ambiguous_content(text):
    with pytest.raises(ProtocolError):
        strict_json(text)


def test_schema_and_null_are_distinct():
    assert validate_content('{"pick_id":null}', "picker", ["x"]) == {"pick_id": None}
    for text in ('{"pick_id":"unshown"}', '{"pick_id":false}', '{"pick_id":"x","reason":"ok"}'):
        with pytest.raises(ProtocolError):
            validate_content(text, "picker", ["x"])
    assert validate_content('{"text":"  not sure — quoted!  "}', "partner", []) == {"text": "  not sure — quoted!  "}


def test_whole_utterance_sources_and_dedup(tmp_path):
    j = setup(tmp_path)
    r = Recorder(j)
    r.append_utterance("s", 1, "partner", "  café?\nNot sure.  ")
    first = r.prepare_menu("s", 1, FakeEncoder(), "pilot", "work")
    r.record_pick(first, {"status": "valid", "value": {"pick_id": None}, "request_id": "fixture"})
    r.emit(first)
    r.append_utterance("s", 2, "partner", "Other words")
    second = r.prepare_menu("s", 2, FakeEncoder(), "pilot", "work")
    r.emit(second)
    r.append_utterance("s", 3, "partner", "  café?\nNot sure.  ")
    third = r.prepare_menu("s", 3, FakeEncoder(), "pilot", "work")
    assert len(first["candidates"]) == 5
    assert len(third["candidates"]) == 9
    repeated = [c for c in third["candidates"] if len(c["sources"]) == 2]
    assert len(repeated) == 4
    for c in repeated:
        assert c["canonical_source"]["source_offset"] == 0
        assert not c["earlier_source_only"]
        assert c["sources"][0]["span"] == [0, len("  café?\nNot sure.  ")]
        assert c["sources"][0]["text_sha256"] == digest("  café?\nNot sure.  ")
    altered = copy.deepcopy(third)
    altered["candidates"][0]["text"] += "forged"
    with pytest.raises(ValueError):
        verify_menu(altered, r.turns("s"))


def test_baseline_ties_and_feedback_do_not_rewrite_speech(tmp_path):
    class ZeroEncoder(FakeEncoder):
        def vectors(self, texts):
            return [[0., 0.] for t in texts]
    j = setup(tmp_path)
    r = Recorder(j)
    r.append_utterance("s", 1, "partner", "Original words")
    menu = r.prepare_menu("s", 1, ZeroEncoder(), "pilot", "work")
    assert menu["baseline_id"] == min(menu["display_order"])
    alternate = next(i for i in menu["display_order"] if i != menu["baseline_id"])
    pick = {"status": "valid", "value": {"pick_id": alternate}, "request_id": "test"}
    r.record_pick(menu, pick)
    r.record_pick(menu, pick)
    assert len(j.of_kind("pick")) == 1
    r.emit(menu)
    assert j.of_kind("emission")[0]["candidate_id"] == menu["baseline_id"]
    assert len(menu["context"]) == 1
    assert r.prepare_menu("s", 1, None, "pilot", "work") == menu
    with pytest.raises(ValueError):
        r.record_pick(menu, {**pick, "value": {"pick_id": None}})
    assert verify_records(j)["menus_verified"] == 1


def test_journal_chain_conflicts_and_interrupted_temp(tmp_path):
    j = setup(tmp_path)
    j.append("fixture", "fixture", {"x": 1})
    (j.records_dir / ".uncommitted.tmp").write_text("partial", encoding="utf-8")
    assert len(Journal(tmp_path).rows) == 2
    with pytest.raises(ValueError):
        j.append("fixture", "fixture", {"x": 2})
    path = sorted(j.records_dir.glob("*.json"))[-1]
    row = json.loads(path.read_text())
    row["payload"]["x"] = 5
    path.write_text(canonical(row))
    with pytest.raises(ValueError):
        Journal(tmp_path)


def test_menu_prefix_is_exact_and_picker_has_no_private_profile(tmp_path):
    j = setup(tmp_path)
    c, _ = caller(j)
    session(j, c, FakeEncoder(), "smoke", "work", 4)
    for req in j.of_kind("request"):
        public = json.loads(req["body"]["messages"][1]["content"])
        if req["role"] == "picker":
            assert set(public) == {"conversation", "options"}
            assert "private_profile" not in canonical(public)
            assert "baseline" not in canonical(public)
        if req["role"] == "partner" and public["exchange"] > 1:
            actual = [t for t in j.of_kind("utterance") if t["session"] == "smoke:work:01"
                      and t["decision"] < public["exchange"]]
            assert public["conversation"] == context(actual)["context"]


def test_reversed_audit_only_changes_option_order(tmp_path):
    j = setup(tmp_path)
    c, _ = caller(j)
    session(j, c, FakeEncoder(), "smoke", "work", 1)
    menu = j.of_kind("menu")[0]
    original = picker_body(menu)
    reverse = reversed_body(original)
    assert original["options"] == reverse["options"]
    a = json.loads(original["messages"][1]["content"])
    b = json.loads(reverse["messages"][1]["content"])
    assert a["conversation"] == b["conversation"]
    assert a["options"] == list(reversed(b["options"]))
    assert reversed_body(reverse) == original


def test_parse_failure_is_never_retried(tmp_path):
    j = setup(tmp_path)
    c, clock = caller(j, lambda p: response('explanation {"pick_id":null}'))
    result = c.call("x", body("picker", 1, "system", {}), "picker", [])
    assert result["status"] == "parse_failure"
    assert c.used() == 1 and clock.sleeps == []
    assert c.call("x", body("picker", 1, "system", {}), "picker", []) == result
    assert c.used() == 1


@pytest.mark.parametrize("raw", [b'[]', b'null', b'{"model":NaN}', b'{"message":null}'])
def test_malformed_http_envelope_is_terminal_parse_failure(tmp_path, raw):
    j = setup(tmp_path)
    c, _ = caller(j, lambda p: {"status": 200, "headers": {}, "raw": raw})
    result = c.call("malformed", body("picker", 1, "system", {}), "picker", [])
    assert result["status"] == "parse_failure"
    assert c.used() == 1


def test_retry_identity_delays_and_budget(tmp_path):
    j = setup(tmp_path)
    seen = []
    def transport(p):
        seen.append(copy.deepcopy(p))
        if len(seen) < 3:
            raise TimeoutError("fixture timeout")
        return response('{"pick_id":null}')
    c, clock = caller(j, transport)
    payload = body("picker", 1, "system", {})
    assert c.call("x", payload, "picker", [])["status"] == "valid"
    assert clock.sleeps == [10, 30] and seen[0] == seen[1] == seen[2]
    capped, _ = caller(j, cap=3)
    with pytest.raises(Suspended, match="cap"):
        capped.call("new", payload, "picker", [])
    assert capped.used() == 3


def test_retry_after_suspends_and_resumes_without_duplicate_request(tmp_path):
    j = setup(tmp_path)
    seen = []
    def transport(p):
        seen.append(1)
        return response("rate limited", status=429, headers={"Retry-After": "120"}) if len(seen) == 1 else response('{"pick_id":null}')
    c, clock = caller(j, transport)
    payload = body("picker", 1, "system", {})
    with pytest.raises(Suspended, match="delay"):
        c.call("x", payload, "picker", [])
    clock.now += 121
    assert c.call("x", payload, "picker", [])["status"] == "valid"
    assert c.used() == 2 and len(j.of_kind("request")) == 1


def test_auth_pause_can_resume_after_service_is_fixed(tmp_path):
    j = setup(tmp_path)
    responses = [response("authentication", status=401), response('{"pick_id":null}')]
    c, _ = caller(j, lambda p: responses.pop(0))
    payload = body("picker", 1, "system", {})
    with pytest.raises(Suspended, match="authentication"):
        c.call("x", payload, "picker", [])
    assert c.call("x", payload, "picker", [])["status"] == "valid"
    assert c.used() == 2


def test_model_identity_change_is_durable_suspension(tmp_path):
    j = setup(tmp_path)
    responses = [response('{"pick_id":null}', model="one"), response('{"pick_id":null}', model="two")]
    c, _ = caller(j, lambda p: responses.pop(0))
    payload = body("picker", 1, "system", {})
    c.call("one", payload, "picker", [])
    with pytest.raises(Suspended, match="model changed"):
        c.call("two", payload, "picker", [])
    assert j.get("complete:two") is None


def test_failed_smoke_stops_before_pilot(tmp_path):
    j = setup(tmp_path)
    fake = FakeTransport()
    def transport(p):
        public = json.loads(p["messages"][1]["content"])
        return fake(p) if "private_profile" in public else response('{"pick_id":"invalid"}')
    c, _ = caller(j, transport)
    run(j, c, FakeEncoder())
    assert j.get("smoke_failed")
    assert not any(m["phase"] == "pilot" for m in j.of_kind("menu"))
    assert c.used() == 2


def test_picker_failure_emits_baseline_and_partner_failure_leaves_incomplete(tmp_path):
    j = setup(tmp_path)
    fake = FakeTransport()
    def transport(p):
        public = json.loads(p["messages"][1]["content"])
        if "private_profile" in public:
            return fake(p) if public["exchange"] == 1 else response('not JSON')
        return response('{"pick_id":"invalid"}')
    c, _ = caller(j, transport)
    result = session(j, c, FakeEncoder(), "pilot", "work", 8)
    assert not result["complete"] and result["completed_decisions"] == 1
    assert len(j.of_kind("emission")) == 1
    assert j.of_kind("pick")[0]["status"] == "missing"


def test_full_dry_run_has_104_calls_and_no_human_or_gemma_label(tmp_path):
    j = setup(tmp_path)
    c, _ = caller(j)
    run(j, c, FakeEncoder())
    result = export_reports(tmp_path)
    assert c.used() == 104 and result["pilot"]["completed_decisions"] == 32
    assert len(j.of_kind("utterance")) == 72
    assert len(j.get("audit_selection")["menu_ids"]) == 16
    assert result["actor"] == "synthetic_test"
    assert all(row["actor"] == "synthetic_test" for row in j.rows)
    assert "SYNTHETIC TEST ONLY" in (tmp_path / "READOUT.md").read_text(encoding="utf-8")
    assert j.get("run_complete")
    before = len(j.rows)
    run(j, c, FakeEncoder())
    assert len(j.rows) == before and c.used() == 104


@pytest.mark.parametrize("stage", ["request", "attempt", "call_result", "request_complete", "partner_turn",
    "menu", "picker_complete", "pick", "mercy_turn", "emission", "audit_selection", "audit_complete", "audit"])
def test_resume_at_each_durable_request_stage(tmp_path, stage):
    class Crash(BaseException):
        pass
    class CrashJournal(Journal):
        crashed = False
        def append(self, key, kind, payload):
            result = super().append(key, kind, payload)
            matches = kind == stage
            if stage == "partner_turn": matches = kind == "utterance" and payload["speaker"] == "partner"
            if stage == "mercy_turn": matches = kind == "utterance" and payload["speaker"] == "mercy"
            if stage == "picker_complete": matches = kind == "request_complete" and key.startswith("complete:picker:")
            if stage == "audit_complete": matches = kind == "request_complete" and key.startswith("complete:audit:")
            if matches and not self.crashed:
                self.crashed = True
                raise Crash()
            return result
    j = setup(tmp_path, CrashJournal)
    c, _ = caller(j)
    with pytest.raises(Crash):
        run(j, c, FakeEncoder())
    resumed = Journal(tmp_path)
    c2, _ = caller(resumed)
    run(resumed, c2, FakeEncoder())
    result = summarize(resumed)
    assert result["pilot"]["completed_decisions"] == 32
    assert len(resumed.of_kind("utterance")) == 72
    assert len(resumed.of_kind("pick")) == 36
    assert len(resumed.of_kind("audit")) == 32
    assert c2.used() == (105 if stage == "attempt" else 104)
    assert result["verification"]["status"] == "verified"


def test_all_unpicked_cards_and_audit_nulls_have_honest_denominators(tmp_path):
    j = setup(tmp_path)
    fake = FakeTransport()
    def transport(p):
        public = json.loads(p["messages"][1]["content"])
        return fake(p) if "private_profile" in public else response('{"pick_id":null}')
    c, _ = caller(j, transport)
    run(j, c, FakeEncoder())
    result = summarize(j)
    assert result["pilot"]["no_picks"] == 32
    assert result["audit"]["eligible_original_picks"] == 0
    assert result["audit"]["same"]["eligible_agreement"]["rate"] is None
    assert result["audit"]["same"]["inclusive_valid_agreement"]["rate"] == 1
    assert not result["all_screening_met"]
    assert c.used() == 104
