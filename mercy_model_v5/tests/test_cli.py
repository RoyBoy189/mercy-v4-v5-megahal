from __future__ import annotations

import argparse
import hashlib
import json

from mercy_v5.cli import respond


def test_cli_respond_requires_hash_and_persists_trace(tmp_path, capsys):
    pool = tmp_path / "pool.jsonl"
    rows = [
        {
            "corpus": "test",
            "dialogue_id": "d1",
            "turn_idx": 1,
            "context": "which view would you choose",
            "response": "I would choose the whole sky.",
            "direction": "a->b",
        },
        {
            "corpus": "test",
            "dialogue_id": "d2",
            "turn_idx": 1,
            "context": "tell me about rain",
            "response": "Rain against a window sounds peaceful.",
            "direction": "a->b",
        },
    ]
    pool.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    expected = hashlib.sha256(pool.read_bytes()).hexdigest()
    events = tmp_path / "events.jsonl"
    respond(
        argparse.Namespace(
            pool=pool,
            pool_sha256=expected,
            events=events,
            checkpoints=tmp_path / "checkpoints.jsonl",
            session="s1",
            turn=1,
            text="Would you choose one planet or the whole sky?",
            previous_partner="",
            previous_mercy="",
        )
    )
    output = json.loads(capsys.readouterr().out)
    assert output["text"]
    assert output["provenance"]
    assert len(events.read_text(encoding="utf-8").splitlines()) == 2
