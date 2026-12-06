from __future__ import annotations

from mercy_v5 import TurnRecord


def test_round_trip_filters_and_sessions_survive_restart(tmp_path):
    record = TurnRecord(tmp_path)
    first = record.add(
        "keep going with what?",
        session="s1",
        turn=1,
        speaker="noor",
        prev_mercy="Mm, go on.",
        t=5.0,
    )
    record.add("later", session="s2", turn=2, speaker="dana", t=9.0)
    restarted = TurnRecord(tmp_path)
    assert list(restarted.replay(speaker="noor")) == [first]
    assert restarted.sessions() == ["s1", "s2"]
    assert [row["text"] for row in restarted.replay(since=8.0)] == ["later"]


def test_twenty_thousand_entries_have_no_count_cap(tmp_path, monkeypatch):
    monkeypatch.setattr("mercy_v5.events.os.fsync", lambda _: None)
    record = TurnRecord(tmp_path)
    for index in range(20_000):
        record.add("x", session="s", turn=index, speaker="partner", t=float(index))
    assert sum(1 for _ in TurnRecord(tmp_path).replay()) == 20_000


def test_prune_appends_cutoff_without_rewriting_history(tmp_path):
    record = TurnRecord(tmp_path)
    day = 86400
    for index in range(10):
        record.add(f"d{index}", session="s", turn=index, speaker="partner", t=index * day)
    before = record.path.read_bytes()
    removed = record.prune(max_age_days=4, now=9 * day)
    after = record.path.read_bytes()
    assert after.startswith(before)
    assert len(after) > len(before)
    assert removed == 5
    assert [row["text"] for row in record.replay()] == [f"d{i}" for i in range(5, 10)]
    assert [row["text"] for row in TurnRecord(tmp_path).replay()] == [f"d{i}" for i in range(5, 10)]


def test_later_prune_only_counts_newly_visible_removals(tmp_path):
    record = TurnRecord(tmp_path)
    record.add("old", session="s", turn=0, speaker="partner", t=0)
    record.add("new", session="s", turn=1, speaker="partner", t=100)
    assert record.prune(max_age_days=0, now=50) == 1
    assert record.prune(max_age_days=0, now=150) == 1
    assert list(record.replay()) == []
