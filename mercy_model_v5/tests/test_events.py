from __future__ import annotations

import json

import pytest

from mercy_v5 import Actor, Event, EventLog


def event(event_id: str = "e1") -> Event:
    return Event(
        event_id=event_id,
        kind="partner_turn",
        session="s1",
        turn=2,
        actor=Actor.PARTNER,
        observed_at=10.5,
        payload={"text": "olá"},
        provenance={"source": "test"},
        authorization="explicit_partner_assertion",
    )


def test_event_log_round_trip_and_fsync(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("mercy_v5.events.os.fsync", calls.append)
    log = EventLog(tmp_path / "events.jsonl")
    sent = event()
    assert log.append(sent) is sent
    assert list(EventLog(log.path).replay()) == [sent]
    assert len(calls) == 1
    assert calls[0] >= 0


def test_duplicate_is_rejected_in_memory_and_on_restart(tmp_path):
    path = tmp_path / "events.jsonl"
    log = EventLog(path)
    log.append(event())
    with pytest.raises(ValueError, match="duplicate event id"):
        log.append(event())
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event().to_dict()) + "\n")
    with pytest.raises(ValueError, match="duplicate event id"):
        EventLog(path)


@pytest.mark.parametrize(
    ("bad_line", "line"),
    [("{broken\n", 2), ("\n", 2), ('{"schema_version": 1}\n', 2)],
)
def test_corruption_reports_exact_line(tmp_path, bad_line, line):
    path = tmp_path / "events.jsonl"
    EventLog(path).append(event())
    with path.open("a", encoding="utf-8") as handle:
        handle.write(bad_line)
    with pytest.raises(ValueError, match=rf"line {line}"):
        list(EventLog(path).replay())


def test_event_contract_rejects_non_json_and_unknown_fields(tmp_path):
    with pytest.raises(ValueError, match="finite JSON"):
        event().__class__(
            event_id="bad",
            kind="x",
            session="s",
            turn=0,
            actor="system",
            observed_at=0,
            payload={"not_json": object()},
        )
    raw = event().to_dict()
    raw["surprise"] = True
    path = tmp_path / "events.jsonl"
    path.write_text(json.dumps(raw) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown fields"):
        EventLog(path)
