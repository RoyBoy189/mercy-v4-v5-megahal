"""Produce version-tagged E2 predictions from the frozen v5 readers."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from mercy_v5.readers import (
    CausalEnderReader,
    NamedMoveReader,
    question_mark,
    self_query,
    you_share,
)

PRECEDENCE = (
    "complaint_or_warning",
    "addressed_question",
    "factual_contribution",
    "other",
)


def _row_order(row: dict) -> tuple[str, str, int]:
    return (str(row["source_file"]), str(row["session"]), int(row["source_line"]))


def _ender_scores(population: list[dict]) -> dict[str, float]:
    """Return leakage-free scores: leave-one-run-out on history, history-only on transfer."""
    historical = [row for row in population if row.get("source_group", "historical") == "historical"]
    transfer = [row for row in population if row.get("source_group") == "fl_ask"]
    scores: dict[str, float] = {}
    run_ids = sorted({str(row.get("run_id", row["source_file"])) for row in historical})
    for held_run in run_ids:
        ender = CausalEnderReader()
        for row in sorted(historical, key=_row_order):
            if str(row.get("run_id", row["source_file"])) != held_run:
                ender.observe(row["persona"], row["text"], ended_next=bool(row.get("ended_next", False)))
        for row in sorted(historical, key=_row_order):
            if str(row.get("run_id", row["source_file"])) == held_run:
                result = ender.read(row["persona"], row["text"], source_event_id=f"e2:{row['record_id']}")
                scores[row["record_id"]] = float(result.metadata["p_end"])
    if transfer:
        ender = CausalEnderReader()
        for row in sorted(historical, key=_row_order):
            ender.observe(row["persona"], row["text"], ended_next=bool(row.get("ended_next", False)))
        for row in sorted(transfer, key=_row_order):
            result = ender.read(row["persona"], row["text"], source_event_id=f"e2:{row['record_id']}")
            scores[row["record_id"]] = float(result.metadata["p_end"])
    return scores


def _prediction(labels: set[str]) -> dict:
    ordered = [label for label in PRECEDENCE if label in labels]
    return {
        "labels": ordered,
        "abstain": not ordered,
        "first_to_serve": ordered[0] if ordered else None,
    }


def predict(population: list[dict]) -> dict:
    named = NamedMoveReader()
    ender_scores = _ender_scores(population)
    predictions = {
        "question_mark": {"version": "question-mark/v1", "predictions": {}},
        "self_query": {"version": "self-query/v4-patterns-1", "predictions": {}},
        "you_share": {"version": "you-share/v4-thresholds-1", "predictions": {}},
        "named_move": {"version": named.version, "predictions": {}},
        "causal_ender": {"version": CausalEnderReader.version, "predictions": {}},
        "fixed_precedence_union": {"version": "fixed-precedence/v1", "predictions": {}},
    }
    ordered_rows = sorted(population, key=_row_order)
    for row in ordered_rows:
        record_id, text = row["record_id"], row["text"]
        event_id = f"e2:{record_id}"
        context = row.get("context", [])
        local_named = NamedMoveReader()
        for context_index, message in enumerate(context):
            if message.get("speaker") == "mercy":
                identity = f"context:{record_id}:{context_index}"
                local_named.add_mercy_line(identity, message["text"])
        q = question_mark(text, source_event_id=event_id)
        sq = self_query(text, source_event_id=event_id)
        ys = you_share(text, source_event_id=event_id)
        nm = local_named.read(text, source_event_id=event_id)
        ender_score = ender_scores[record_id]
        per_reader = {
            "question_mark": {"addressed_question"} if q.labels else set(),
            "self_query": {"addressed_question"} if sq.labels else set(),
            "you_share": (
                {"complaint_or_warning"}
                if "complaint_shaped" in ys.labels
                else ({"factual_contribution"} if "giving_shaped" in ys.labels else set())
            ),
            "named_move": {"complaint_or_warning"} if nm.labels else set(),
            "causal_ender": {"complaint_or_warning"} if ender_score > 0.60 else set(),
        }
        union: set[str] = set()
        for reader_name, labels in per_reader.items():
            predictions[reader_name]["predictions"][record_id] = _prediction(labels)
            union.update(labels)
        predictions["fixed_precedence_union"]["predictions"][record_id] = _prediction(union)
    return {"schema": "mercy.e2.reader-predictions.v1", "readers": predictions}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--population", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    population = json.loads(args.population.read_text(encoding="utf-8"))
    result = predict(population)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

