"""Freeze and sanitize the LongMemEval oracle knowledge-update subset."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from .schema import HistoryInput, TurnInput

ORACLE_SHA256 = "821a2034d219ab45846873dd14c14f12cfe7776e73527a483f9dac095d38620c"
SUBSET_SHA256 = "eb230f2a4f62e0a2942e7c20cd2f8d11c991a88d14d108a44fdb27ab2e4953ea"
EXPECTED_ROWS = 78
DATE_FORMAT = "%Y/%m/%d (%a) %H:%M"
DIAGNOSTIC_COUNT = 20


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_jsonl(rows: list[dict]) -> bytes:
    return b"".join(
        (json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n").encode()
        for row in rows
    )


def load_oracle(path: Path) -> list[dict]:
    raw = path.read_bytes()
    actual = sha256_bytes(raw)
    if actual != ORACLE_SHA256:
        raise ValueError(f"oracle hash mismatch: {actual}")
    data = json.loads(raw)
    if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
        raise TypeError("oracle must be a JSON list of objects")
    return data


def select_knowledge_update(rows: list[dict]) -> list[dict]:
    subset = sorted(
        (row for row in rows if row.get("question_type") == "knowledge-update"),
        key=lambda row: str(row["question_id"]),
    )
    if len(subset) != EXPECTED_ROWS:
        raise ValueError(f"expected {EXPECTED_ROWS} knowledge-update rows, got {len(subset)}")
    actual = sha256_bytes(canonical_jsonl(subset))
    if actual != SUBSET_SHA256:
        raise ValueError(f"subset hash mismatch: {actual}")
    return subset


def _parse_date(value: str) -> datetime:
    return datetime.strptime(value, DATE_FORMAT)


def history_from_row(row: dict) -> HistoryInput:
    """Project a benchmark row onto the extractor's question-free interface."""
    sessions = row.get("haystack_sessions")
    session_ids = row.get("haystack_session_ids")
    dates = row.get("haystack_dates")
    if not isinstance(sessions, list) or not isinstance(session_ids, list) or not isinstance(dates, list):
        raise TypeError("row history fields must be lists")
    if not len(sessions) == len(session_ids) == len(dates):
        raise ValueError("session ids, dates, and contents must align")

    indexed = list(enumerate(zip(session_ids, dates, sessions, strict=True)))
    ordered = sorted(indexed, key=lambda item: (_parse_date(str(item[1][1])), item[0]))
    changed = [index for index, _ in ordered] != list(range(len(indexed)))
    turns: list[TurnInput] = []
    qid = str(row["question_id"])
    for _, (session_id, timestamp, session) in ordered:
        if not isinstance(session, list):
            raise TypeError("each session must be a list of turns")
        for turn_index, turn in enumerate(session):
            if not isinstance(turn, dict):
                raise TypeError("each turn must be an object")
            role = turn.get("role")
            if role not in ("user", "assistant"):
                continue
            content = turn.get("content")
            if not isinstance(content, str) or not content:
                raise ValueError("included turns require non-empty text")
            turns.append(TurnInput(
                turn_id=f"{qid}:{session_id}:{turn_index}",
                session_id=str(session_id),
                timestamp=str(timestamp),
                role=role,
                content=content,
            ))
    return HistoryInput(qid, tuple(turns), changed)


def diagnostic_panel_ids(rows: list[dict], count: int = DIAGNOSTIC_COUNT) -> tuple[str, ...]:
    if not 1 <= count <= len(rows):
        raise ValueError("diagnostic count must fit the dataset")
    ranked = sorted(
        (str(row["question_id"]) for row in rows),
        key=lambda qid: (hashlib.sha256(qid.encode()).hexdigest(), qid),
    )
    return tuple(ranked[:count])


def prepare(oracle: Path, output: Path) -> dict:
    subset = select_knowledge_update(load_oracle(oracle))
    payload = canonical_jsonl(subset)
    if output.exists():
        if output.read_bytes() != payload:
            raise FileExistsError(f"refusing to overwrite different frozen subset: {output}")
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(payload)
    histories = [history_from_row(row) for row in subset]
    return {
        "oracle_sha256": ORACLE_SHA256,
        "subset_sha256": sha256_bytes(payload),
        "row_count": len(subset),
        "input_order_changed_count": sum(history.input_order_changed for history in histories),
        "diagnostic_question_ids": list(diagnostic_panel_ids(subset)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oracle", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.oracle, args.out), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
