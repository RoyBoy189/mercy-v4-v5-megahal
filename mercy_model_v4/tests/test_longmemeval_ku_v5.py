"""Network-free tests for gated LongMemEval-KU extraction v5."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.boundary_judge.ollama_telemetry import CRMeasurement, GenerationTelemetry
from experiments.longmemeval_ku.client import RequestBudget
from experiments.longmemeval_ku.exploratory import (
    STAGE_B_SUCCESSFUL_REQUESTS,
    _source_hash,
    _write_frozen_json,
)
from experiments.longmemeval_ku.exploratory_v4 import load_verified_v4_stage_a
from experiments.longmemeval_ku.exploratory_v5 import (
    ARTIFACT_VERSION_V5,
    STAGE_A_MAX_REQUESTS_V5,
    STAGE_A_SUCCESSFUL_REQUESTS_V5,
    _generate_row,
    load_verified_v5_stage_a,
    run_ollama_v5_stage_a,
    run_ollama_v5_stage_b,
)
from experiments.longmemeval_ku.extract import MODEL
from experiments.longmemeval_ku.prepare import history_from_row
from experiments.longmemeval_ku.run import load_subset
from experiments.longmemeval_ku.schema import HistoryInput, TurnInput
from experiments.perception_conformance.extract_v5 import (
    build_extraction_prompt_v5,
    parse_extraction_response_v5,
)
from experiments.perception_conformance.gates import (
    ARTIFACT_VERSION as GATE_ARTIFACT_VERSION,
)
from experiments.perception_conformance.gates import (
    CORPUS_MANIFEST_SHA256,
    GATE_PROTOCOL,
    HELDOUT_SHA256,
)

SUBSET = Path("experiments/benchmark/data/knowledge_update.jsonl")


class V5Client:
    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        if "SESSION_JSON:" in prompt:
            payload = json.loads(prompt.split("SESSION_JSON:\n", 1)[1])
            facts: list[dict] = []
            contents = " ".join(turn["content"] for turn in payload["turns"])
            if "My original plant is a fern" in contents:
                facts.append(
                    {"turn": 0, "key": "desk plant", "value": "a fern", "strength": "confirmed"}
                )
            if "now a cactus" in contents:
                facts.append(
                    {"turn": 0, "key": "desk plant", "value": "a cactus", "strength": "correction"}
                )
            text = json.dumps({"turn_count": len(payload["turns"]), "facts": facts})
        elif "Answer yes or no only." in prompt:
            text = "yes"
        else:
            text = "unknown"
        return GenerationTelemetry(
            text,
            model,
            None,
            (),
            (),
            (),
            CRMeasurement(None, "missing", 0),
            "stop",
            100,
            20,
        )


def gate_receipt(tmp_path: Path) -> Path:
    path = tmp_path / "perception_v5_gate.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "artifact_version": GATE_ARTIFACT_VERSION,
                "protocol": GATE_PROTOCOL,
                "passed": True,
                "checks": {"frozen_acceptance": True},
                "requested_model": MODEL,
                "transport": "ollama_desktop_proxy_v1",
                "authorized_max_requests": 100,
                "requests": 90,
                "retries": 0,
                "observed_models": [MODEL],
                "metrics": {"primary_valid": 60},
                "preflight_artifact_sha256": "1" * 64,
                "corpus_manifest_sha256": CORPUS_MANIFEST_SHA256,
                "heldout_sha256": HELDOUT_SHA256,
                "extract_prompt_sha256": _source_hash(build_extraction_prompt_v5),
                "extract_parser_sha256": _source_hash(parse_extraction_response_v5),
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return path


def test_v5_processes_sessions_chronologically_and_reuses_known_slots() -> None:
    history = HistoryInput(
        "two-session",
        (
            TurnInput(
                "q:s1:0",
                "s1",
                "2026/09/01 (Tue) 09:00",
                "user",
                "My original plant is a fern.",
            ),
            TurnInput("q:s1:1", "s1", "2026/09/01 (Tue) 09:01", "assistant", "Noted."),
            TurnInput(
                "q:s2:0",
                "s2",
                "2026/09/02 (Wed) 09:00",
                "user",
                "It is now a cactus.",
            ),
        ),
    )
    budget = RequestBudget(2, 0)
    bundle, raw = _generate_row(V5Client(budget), history, temperature=0.0, seed=1)
    assert bundle.valid
    assert [item.value for item in bundle.observations] == ["a fern", "a cactus"]
    assert raw[1]["bundle"]["envelopes"][0]["observations"][0]["display_key"] == "desk plant"
    assert budget.requests == 2


def test_v5_stage_a_requires_passing_gate_and_exact_288_cap(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="exactly 288"):
        run_ollama_v5_stage_a(
            SUBSET,
            tmp_path / "run",
            tmp_path / "missing.json",
            authorized=True,
            authorized_max_requests=287,
            ollama_factory=V5Client,
        )
    receipt = gate_receipt(tmp_path)
    data = json.loads(receipt.read_text(encoding="utf-8"))
    data["extract_parser_sha256"] = "0" * 64
    receipt.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="frozen implementation"):
        run_ollama_v5_stage_a(
            SUBSET,
            tmp_path / "run",
            receipt,
            authorized=True,
            authorized_max_requests=STAGE_A_MAX_REQUESTS_V5,
            ollama_factory=V5Client,
        )


def test_v5_stage_a_exact_accounting_stream_identity_and_stage_b_resume(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    receipt = gate_receipt(tmp_path)
    run_dir = tmp_path / "run"
    monkeypatch.setattr(
        "experiments.longmemeval_ku.exploratory_v5.DIVERGENCE_FLOOR", 0
    )
    result = run_ollama_v5_stage_a(
        SUBSET,
        run_dir,
        receipt,
        authorized=True,
        authorized_max_requests=STAGE_A_MAX_REQUESTS_V5,
        ollama_factory=V5Client,
    )
    assert result["artifact_version"] == ARTIFACT_VERSION_V5
    assert result["requests"] == STAGE_A_SUCCESSFUL_REQUESTS_V5
    assert result["retries"] == 0
    assert result["session_count"] == 156
    assert len(result["diagnostic_question_ids"]) == 20
    audits = [
        json.loads(line)
        for line in (run_dir / "memory_audit.jsonl").read_text().splitlines()
    ]
    assert all(
        row["lww_observation_sha256"] == row["mercy_observation_sha256"]
        for row in audits
    )
    manifest, primary = load_verified_v5_stage_a(run_dir)
    assert manifest["continuation_allowed"]
    assert len(primary) == 78
    with pytest.raises(ValueError, match="unsupported V4"):
        load_verified_v4_stage_a(run_dir)

    stage_b = run_ollama_v5_stage_b(
        SUBSET,
        run_dir,
        authorized=True,
        authorized_max_requests=480,
        ollama_factory=V5Client,
    )
    assert stage_b["artifact_version"] == ARTIFACT_VERSION_V5
    assert stage_b["manifest"]["stage_b_requests"] == STAGE_B_SUCCESSFUL_REQUESTS
    assert stage_b["manifest"]["global_retries"] == 0
    assert stage_b["evaluator"]["official"] is False
    assert stage_b["evaluator"]["independent"] is False
    primary_path = run_dir / "primary_extractions.jsonl"
    primary_path.write_bytes(primary_path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_verified_v5_stage_a(run_dir)


def test_v5_stage_a_receives_no_question_or_gold_fields() -> None:
    row = load_subset(SUBSET)[0]
    history = history_from_row(row)
    assert str(row["question"]) not in json.dumps(history.prompt_dict())
    assert "answer" not in history.prompt_dict()
    assert "has_answer" not in history.prompt_dict()


def test_v5_loader_rejects_historical_artifact_version(tmp_path: Path) -> None:
    manifest_hash = _write_frozen_json(
        tmp_path / "stage_a_manifest.json",
        {"artifact_version": "longmemeval-ku-ollama-exploratory-v4"},
    )
    _write_frozen_json(
        tmp_path / "stage_a_continuation.json",
        {
            "artifact_version": "longmemeval-ku-ollama-exploratory-v4",
            "stage_a_manifest_sha256": manifest_hash,
        },
    )
    with pytest.raises(ValueError, match="unsupported v5 artifact version"):
        load_verified_v5_stage_a(tmp_path)
