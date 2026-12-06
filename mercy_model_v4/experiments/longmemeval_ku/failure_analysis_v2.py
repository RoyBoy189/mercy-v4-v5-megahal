"""Reproduce a sanitized accounting of the frozen invalid v2 Stage A."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from .run import _write_new_json

FROZEN_HASHES = {
    "stage_a_manifest.json": "0e0c39a8b652786f225b689527ab1f9e0112056f06d264c9ef4f6c216eec353b",
    "primary_extractions.jsonl": "81d5c029c650fe0ccf955696bacc97abdea160db5051ddf0d579c1e6a323c4f5",
    "stability_diagnostics.jsonl": "43a8c2c2270d5353ad05857668f083f6496719388a4acea22a8ae708a896cd11",
    "memory_audit.jsonl": "62036b065d23c3d116c578ce2e9a34097be04851bf55ab7ed931070483e34ca4",
    "raw_extractions.jsonl": "84c4e7f0ca5913e9b6356b60c310ad97f282405af423fb7fa8aea846961ff0b0",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def analyze_frozen_v2(run_dir: Path) -> dict:
    actual_hashes: dict[str, str] = {}
    for filename, expected in FROZEN_HASHES.items():
        path = run_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"missing frozen v2 artifact: {filename}")
        actual = _sha256(path)
        if actual != expected:
            raise ValueError(f"frozen v2 hash mismatch: {filename}")
        actual_hashes[filename] = actual

    manifest = json.loads((run_dir / "stage_a_manifest.json").read_text(encoding="utf-8"))
    if manifest.get("artifact_version") != "longmemeval-ku-ollama-exploratory-v2":
        raise ValueError("unexpected frozen v2 artifact version")
    primary = _jsonl(run_dir / "primary_extractions.jsonl")
    diagnostics = _jsonl(run_dir / "stability_diagnostics.jsonl")
    memory = _jsonl(run_dir / "memory_audit.jsonl")
    raw = _jsonl(run_dir / "raw_extractions.jsonl")

    failure_counts: Counter[str] = Counter()
    invalid_ids: set[str] = set()
    malformed_envelopes = 0
    for row in primary:
        for envelope in row.get("envelopes", []):
            if envelope.get("kind") in ("malformed", "error"):
                invalid_ids.add(str(row["question_id"]))
                malformed_envelopes += 1
                failure_counts[str(envelope.get("error_type") or "unknown")] += 1

    divergent_ids = {
        str(row["question_id"])
        for row in memory
        if row.get("internal_diverged") is True
    }
    stable_diagnostics = sum(row.get("stable") is True for row in diagnostics)
    cr_status_counts = Counter(
        str(row.get("telemetry", {}).get("cr_logprob", {}).get("status"))
        for row in raw
    )
    summary = {
        "protocol": "longmemeval-ku-v2-frozen-failure-analysis-v1",
        "artifact_version": manifest["artifact_version"],
        "capability_status": manifest["capability_status"],
        "continuation_allowed": manifest["continuation_allowed"],
        "requests": manifest["requests"],
        "retries": manifest["retries"],
        "transport_failures": manifest["transport_failures"],
        "model": manifest["extractor_model"],
        "primary_rows": len(primary),
        "invalid_primary_rows": len(invalid_ids),
        "malformed_turn_envelopes": malformed_envelopes,
        "failure_counts": dict(sorted(failure_counts.items())),
        "memory_divergences": len(divergent_ids),
        "divergences_on_valid_rows": len(divergent_ids - invalid_ids),
        "diagnostic_rows": len(diagnostics),
        "diagnostics_at_cs_floor": stable_diagnostics,
        "cr_status_counts": dict(sorted(cr_status_counts.items())),
        "hashes": actual_hashes,
        "historical_integrity": "frozen_invalid_no_repair_or_rescore",
    }
    expected = {
        "invalid_primary_rows": 24,
        "malformed_turn_envelopes": 300,
        "memory_divergences": 26,
        "divergences_on_valid_rows": 18,
        "diagnostics_at_cs_floor": 0,
    }
    for field, value in expected.items():
        if summary[field] != value:
            raise ValueError(f"frozen v2 accounting mismatch: {field}")
    return summary


def write_frozen_v2_analysis(run_dir: Path, output: Path) -> dict:
    summary = analyze_frozen_v2(run_dir)
    _write_new_json(output, summary)
    return summary
