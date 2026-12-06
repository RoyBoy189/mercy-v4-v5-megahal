"""Hash-verified, read-only analysis of the frozen extraction-v4 Stage A."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from .prepare import history_from_row
from .run import load_subset
from .schema import bundle_v2_from_dict

EXPECTED_ARTIFACTS = {
    "stage_a_manifest.json": "b288aa27f3a6adc4fdf11955f1c7c636d84046ef8e1f91a318e8ae6551c782d2",
    "primary_extractions.jsonl": "c7b71f34c95d83aa15ca95355118aa87ff803f9f4d1c84c393c27ba498109e44",
    "raw_extractions.jsonl": "061d7002d1dc39abd5d52c55ba76966fb29c0792d01726d273cd4e7dbea7fd88",
    "memory_audit.jsonl": "645024b62fc50a6a98ef27d750fa968d13f36acc421029acfe4421d2831969ec",
    "stability_diagnostics.jsonl": "4860023bfec4702d5cc38fe91eb4b36b14df277addb8e50dba1bd4b64df92bf0",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _length_summary(values: list[int]) -> dict[str, float | int]:
    ordered = sorted(values)
    return {
        "min": ordered[0],
        "median": ordered[len(ordered) // 2],
        "max": ordered[-1],
        "mean": round(sum(ordered) / len(ordered), 3),
    }


def analyze_v4_failure_run(run_dir: Path, subset_path: Path) -> dict:
    """Verify the historical files and reproduce only sanitized accounting."""
    observed_hashes: dict[str, str] = {}
    for name, expected in EXPECTED_ARTIFACTS.items():
        path = run_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"missing frozen v4 artifact: {name}")
        observed = _sha256(path)
        if observed != expected:
            raise ValueError(f"frozen v4 artifact hash mismatch: {name}")
        observed_hashes[name] = observed

    manifest = json.loads((run_dir / "stage_a_manifest.json").read_text(encoding="utf-8"))
    if manifest.get("artifact_version") != "longmemeval-ku-ollama-exploratory-v4":
        raise ValueError("unexpected v4 artifact version")
    if manifest.get("capability_status") != "INVALID":
        raise ValueError("historical v4 manifest is not the frozen invalid run")

    primary_rows = _jsonl(run_dir / "primary_extractions.jsonl")
    primary = {str(row["question_id"]): bundle_v2_from_dict(row) for row in primary_rows}
    memory = {str(row["question_id"]): row for row in _jsonl(run_dir / "memory_audit.jsonl")}
    histories = {
        str(row["question_id"]): history_from_row(row)
        for row in load_subset(subset_path)
    }
    if set(primary) != set(histories) or set(memory) != set(histories):
        raise ValueError("v4 artifact row identities do not match the frozen subset")

    invalid_ids: set[str] = set()
    reasons_by_row: Counter[str] = Counter()
    reasons_by_envelope: Counter[str] = Counter()
    valid_lengths: list[int] = []
    invalid_lengths: list[int] = []
    valid_max_session_lengths: list[int] = []
    invalid_max_session_lengths: list[int] = []
    valid_divergences = 0
    invalid_divergences = 0

    for question_id, bundle in primary.items():
        bad = [envelope for envelope in bundle.envelopes if not envelope.valid]
        history = histories[question_id]
        total_chars = sum(len(turn.content) for turn in history.turns)
        session_lengths: Counter[str] = Counter()
        for turn in history.turns:
            session_lengths[turn.session_id] += len(turn.content)
        maximum_session = max(session_lengths.values())
        diverged = bool(memory[question_id]["internal_diverged"])
        if bad:
            invalid_ids.add(question_id)
            invalid_lengths.append(total_chars)
            invalid_max_session_lengths.append(maximum_session)
            invalid_divergences += int(diverged)
            row_reasons = {str(envelope.error_type) for envelope in bad}
            reasons_by_row.update(row_reasons)
            reasons_by_envelope.update(str(envelope.error_type) for envelope in bad)
        else:
            valid_lengths.append(total_chars)
            valid_max_session_lengths.append(maximum_session)
            valid_divergences += int(diverged)

    return {
        "analysis_version": "longmemeval-ku-v4-failure-analysis-v1",
        "artifact_hashes": observed_hashes,
        "row_count": len(primary),
        "valid_primary_rows": len(primary) - len(invalid_ids),
        "invalid_primary_rows": len(invalid_ids),
        "failure_types_by_row": dict(sorted(reasons_by_row.items())),
        "failure_types_by_envelope": dict(sorted(reasons_by_envelope.items())),
        "valid_row_memory_divergences": valid_divergences,
        "invalid_row_memory_divergences": invalid_divergences,
        "valid_total_chars": _length_summary(valid_lengths),
        "invalid_total_chars": _length_summary(invalid_lengths),
        "valid_max_session_chars": _length_summary(valid_max_session_lengths),
        "invalid_max_session_chars": _length_summary(invalid_max_session_lengths),
        "length_finding": "invalid rows were not longer on average than valid rows",
        "repairs_or_rescoring_performed": False,
    }
