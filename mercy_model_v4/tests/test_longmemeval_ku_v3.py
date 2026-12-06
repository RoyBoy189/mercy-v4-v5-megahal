"""Network-free tests for compact LongMemEval-KU extraction v3."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.boundary_judge.ollama_telemetry import CRMeasurement, GenerationTelemetry
from experiments.longmemeval_ku.client import (
    OLLAMA_DESKTOP_TRANSPORT,
    RequestBudget,
)
from experiments.longmemeval_ku.exploratory import (
    GLOBAL_MAX_RETRIES,
    STAGE_A_SUCCESSFUL_REQUESTS,
    STAGE_B_SUCCESSFUL_REQUESTS,
    _write_frozen_json,
)
from experiments.longmemeval_ku.exploratory_v2 import load_verified_v2_stage_a
from experiments.longmemeval_ku.exploratory_v3 import (
    ARTIFACT_VERSION_V3,
    _generate_bundle_v3,
    load_verified_v3_stage_a,
    run_ollama_v3_stage_a,
    run_ollama_v3_stage_b,
)
from experiments.longmemeval_ku.extract import MODEL
from experiments.longmemeval_ku.extract_v3 import (
    EXTRACT_MAX_TOKENS,
    PROMPT_VERSION,
    build_extraction_prompt_v3,
    parse_extraction_response_v3,
)
from experiments.longmemeval_ku.preflight_v3 import (
    V3_PREFLIGHT_REQUESTS,
    run_v3_preflight,
)
from experiments.longmemeval_ku.schema import (
    HistoryInput,
    TurnInput,
    bundle_v2_from_dict,
)

SUBSET = Path("experiments/benchmark/data/knowledge_update.jsonl")


def history() -> HistoryInput:
    return HistoryInput(
        "compact",
        (
            TurnInput(
                "compact:s1:0",
                "s1",
                "2026/08/30 (Sun) 10:00",
                "user",
                "My desk plant is a fern, and I water it every Sunday.",
            ),
            TurnInput(
                "compact:s1:1",
                "s1",
                "2026/08/30 (Sun) 10:00",
                "assistant",
                "That sounds like a useful routine.",
            ),
            TurnInput(
                "compact:s2:0",
                "s2",
                "2026/08/30 (Sun) 11:00",
                "user",
                "Actually, my desk plant is now a cactus.",
            ),
        ),
    )


def compact_response(turns: list[object]) -> str:
    return json.dumps({"turns": turns})


def test_v3_compiles_compact_candidates_into_existing_v2_types() -> None:
    parsed = parse_extraction_response_v3(
        history(),
        compact_response(
            [
                [
                    ["watering schedule", "every Sunday", "confirmed"],
                    ["Desk_Plant", "a fern", "confirmed"],
                ],
                [],
                [["desk plant", "a cactus", "correction"]],
            ]
        ),
        completion_reason="stop",
    )
    assert parsed.valid
    assert parsed.prompt_version == PROMPT_VERSION
    assert [item.display_key for item in parsed.envelopes[0].observations] == [
        "Desk_Plant",
        "watering schedule",
    ]
    assert parsed.observations[0].slot_key == "desk plant"
    assert parsed.observations[0].turn_id == "compact:s1:0"
    assert parsed.observations[0].subject == "user"
    assert parsed.observations[0].source_span == parsed.observations[0].value
    assert bundle_v2_from_dict(parsed.to_dict()) == parsed


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("{}", "invalid_json_root"),
        (compact_response([[]]), "turn_count_mismatch"),
        (compact_response([[], [], [], []]), "turn_count_mismatch"),
    ],
)
def test_v3_global_shape_failures_invalidate_complete_bundle(
    text: str,
    reason: str,
) -> None:
    parsed = parse_extraction_response_v3(history(), text)
    assert not parsed.valid
    assert len(parsed.envelopes) == 3
    assert {envelope.error_type for envelope in parsed.envelopes} == {reason}


@pytest.mark.parametrize(
    ("candidate", "reason"),
    [
        (["key", "value"], "invalid_candidate_shape"),
        (["key", 3, "confirmed"], "invalid_candidate_type"),
        (["", "a fern", "confirmed"], "invalid_key"),
        (["desk plant", "A fern", "confirmed"], "source_span_not_literal"),
        (["desk plant", "a fern", "certain"], "invalid_strength"),
    ],
)
def test_v3_candidate_failure_is_scoped_to_aligned_turn(
    candidate: list[object],
    reason: str,
) -> None:
    parsed = parse_extraction_response_v3(
        history(),
        compact_response([[candidate], [], []]),
    )
    assert not parsed.valid
    assert parsed.envelopes[0].error_type == reason
    assert parsed.envelopes[1].valid
    assert parsed.envelopes[2].valid


def test_v3_duplicate_keys_use_canonical_slot_identity() -> None:
    parsed = parse_extraction_response_v3(
        history(),
        compact_response(
            [
                [
                    ["Camera Lens", "a fern", "confirmed"],
                    ["camera_lens", "every Sunday", "confirmed"],
                ],
                [],
                [],
            ]
        ),
    )
    assert parsed.envelopes[0].error_type == "duplicate_key_within_turn"


def test_v3_reported_truncation_fails_closed() -> None:
    parsed = parse_extraction_response_v3(
        history(),
        compact_response([[], [], []]),
        completion_reason="length",
    )
    assert not parsed.valid
    assert {item.error_type for item in parsed.envelopes} == {"generation_length"}


def test_v3_rejects_merged_v2_envelope_fixture() -> None:
    merged = (
        '{"turns":[{"turn_id":"compact:s1:0","observations":[],'
        '"turn_id":"compact:s1:1","observations":[]}]}'
    )
    parsed = parse_extraction_response_v3(history(), merged)
    assert not parsed.valid
    assert {item.error_type for item in parsed.envelopes} == {"turn_count_mismatch"}


def test_v3_prompt_is_compact_and_does_not_request_host_fields() -> None:
    prompt = build_extraction_prompt_v3(history())
    instructions = prompt.split("HISTORY_JSON:", 1)[0]
    assert "[key, value, strength]" in instructions
    assert "Do not output turn IDs" in instructions
    assert "source_span" in instructions
    assert EXTRACT_MAX_TOKENS == 4096


class FakeV3Client:
    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        if "HISTORY_JSON:" in prompt:
            payload = json.loads(prompt.split("HISTORY_JSON:\n", 1)[1])
            turns: list[list[list[str]]] = []
            for turn in payload["turns"]:
                content = turn["content"]
                candidates: list[list[str]] = []
                if "a fern" in content:
                    candidates.append(["desk plant", "a fern", "confirmed"])
                if "old 18-55mm" in content:
                    candidates.extend(
                        [
                            ["old camera lens", "old 18-55mm kit lens", "confirmed"],
                            ["current camera lens", "current 50mm prime lens", "confirmed"],
                            ["camera bag location", "hall closet", "confirmed"],
                        ]
                    )
                if "every two weeks" in content:
                    candidates.append(
                        ["garden visit schedule", "every two weeks", "confirmed"]
                    )
                if "might plant basil" in content:
                    candidates.append(["planting plan", "basil", "weak"])
                if "every week" in content:
                    candidates.append(
                        ["garden visit schedule", "every week", "correction"]
                    )
                if "labeled sample box" in content:
                    marker = content.split("labeled sample box ", 1)[1].split(" ", 1)[0]
                    candidates.append(
                        ["sample box contents", "blue cards", "confirmed"]
                    )
                    candidates.append(
                        ["sample box shelf", f"shelf {marker}", "confirmed"]
                    )
                turns.append(candidates)
            text = compact_response(turns)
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


def passing_preflight(tmp_path: Path) -> Path:
    directory = tmp_path / "preflight"
    result = run_v3_preflight(
        directory,
        authorized=True,
        authorized_max_requests=V3_PREFLIGHT_REQUESTS,
        ollama_factory=FakeV3Client,
        credentials_required=False,
    )
    assert result["passed"] is True
    return directory / "v3_preflight.json"


def test_v3_preflight_uses_five_large_synthetic_calls(tmp_path: Path) -> None:
    artifact = passing_preflight(tmp_path)
    result = json.loads(artifact.read_text(encoding="utf-8"))
    assert result["requests"] == 5
    assert result["retries"] == 0
    assert all(result["checks"].values())
    assert min(result["input_char_counts"].values()) >= 18_000
    assert max(result["input_char_counts"].values()) >= 42_000
    assert "no LongMemEval row" in result["note"]
    assert len(result["extract_prompt_sha256"]) == 64
    assert len(result["extract_parser_sha256"]) == 64
    assert len(result["observation_serializer_sha256"]) == 64
    assert len(result["telemetry_parser_sha256"]) == 64
    assert len(result["identity_policy_sha256"]) == 64
    assert len(result["accepted_identities_sha256"]) == 64
    assert len(result["transport_builder_sha256"]) == 64


def test_v3_preflight_requires_exact_authorization(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="exact authorization cap of 5"):
        run_v3_preflight(
            tmp_path,
            authorized=True,
            authorized_max_requests=4,
            ollama_factory=FakeV3Client,
            credentials_required=False,
        )


def test_v3_preflight_records_frozen_desktop_alias(tmp_path: Path) -> None:
    class DesktopAliasClient(FakeV3Client):
        def generate(
            self,
            model: str,
            prompt: str,
            **kwargs: object,
        ) -> GenerationTelemetry:
            telemetry = super().generate(model, prompt, **kwargs)
            return GenerationTelemetry(
                telemetry.text,
                "gemma4:31b",
                telemetry.thinking,
                telemetry.tokens,
                telemetry.token_logprobs,
                telemetry.top_logprobs,
                telemetry.cr_logprob,
                telemetry.completion_reason,
                telemetry.prompt_token_count,
                telemetry.generated_token_count,
            )

    result = run_v3_preflight(
        tmp_path,
        authorized=True,
        authorized_max_requests=5,
        ollama_factory=DesktopAliasClient,
        credentials_required=False,
        transport=OLLAMA_DESKTOP_TRANSPORT,
    )
    assert result["passed"] is True
    assert result["requested_model"] == MODEL
    assert result["observed_models"] == ["gemma4:31b"]
    assert result["model_identity_match_modes"] == ["desktop_alias"]
    assert result["accepted_model_identities"] == [
        "gemma4:31b",
        "gemma4:31b-cloud",
    ]
    assert result["transport"] == OLLAMA_DESKTOP_TRANSPORT


def test_v3_parser_failure_does_not_retry() -> None:
    class MalformedClient(FakeV3Client):
        def generate(
            self,
            model: str,
            prompt: str,
            **_kwargs: object,
        ) -> GenerationTelemetry:
            self.budget.spend(retry=False)
            return GenerationTelemetry(
                "not json",
                model,
                None,
                (),
                (),
                (),
                CRMeasurement(None, "missing", 0),
                "stop",
            )

    budget = RequestBudget(max_requests=3, max_retries=2)
    bundle, _ = _generate_bundle_v3(
        MalformedClient(budget),
        history(),
        temperature=0.0,
        seed=1,
    )
    assert not bundle.valid
    assert budget.requests == 1
    assert budget.retries == 0


def test_v3_stage_a_requires_passing_preflight_and_exact_cap(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="preflight artifact"):
        run_ollama_v3_stage_a(
            SUBSET,
            tmp_path / "run",
            tmp_path / "missing.json",
            authorized=True,
            authorized_max_requests=150,
            ollama_factory=FakeV3Client,
            credentials_required=False,
        )
    preflight = passing_preflight(tmp_path)
    with pytest.raises(PermissionError, match="exact authorization cap of 150"):
        run_ollama_v3_stage_a(
            SUBSET,
            tmp_path / "run",
            preflight,
            authorized=True,
            authorized_max_requests=149,
            ollama_factory=FakeV3Client,
            credentials_required=False,
        )


def test_v3_stage_a_rejects_preflight_from_different_implementation(
    tmp_path: Path,
) -> None:
    preflight = passing_preflight(tmp_path)
    data = json.loads(preflight.read_text(encoding="utf-8"))
    data["extract_parser_sha256"] = "0" * 64
    preflight.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="preflight implementation mismatch"):
        run_ollama_v3_stage_a(
            SUBSET,
            tmp_path / "run",
            preflight,
            authorized=True,
            authorized_max_requests=150,
            ollama_factory=FakeV3Client,
            credentials_required=False,
        )


def test_v3_stage_a_uses_exact_budget_and_identical_observation_streams(
    tmp_path: Path,
) -> None:
    preflight = passing_preflight(tmp_path)
    run_dir = tmp_path / "run"
    result = run_ollama_v3_stage_a(
        SUBSET,
        run_dir,
        preflight,
        authorized=True,
        authorized_max_requests=STAGE_A_SUCCESSFUL_REQUESTS + GLOBAL_MAX_RETRIES,
        ollama_factory=FakeV3Client,
        credentials_required=False,
    )
    assert result["artifact_version"] == ARTIFACT_VERSION_V3
    assert result["requests"] == STAGE_A_SUCCESSFUL_REQUESTS
    assert result["retries"] == 0
    assert result["extract_max_tokens"] == 4096
    assert result["completion_reason_counts"] == {"stop": 138}
    rows = [
        json.loads(line)
        for line in (run_dir / "memory_audit.jsonl").read_text().splitlines()
    ]
    assert all(
        row["lww_observation_sha256"] == row["mercy_observation_sha256"]
        for row in rows
    )


def test_v3_stage_b_resumes_only_verified_v3_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preflight = passing_preflight(tmp_path)
    run_dir = tmp_path / "run"
    monkeypatch.setattr(
        "experiments.longmemeval_ku.exploratory_v3.DIVERGENCE_FLOOR",
        0,
    )
    run_ollama_v3_stage_a(
        SUBSET,
        run_dir,
        preflight,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeV3Client,
        credentials_required=False,
    )
    with pytest.raises(ValueError, match="unsupported V2 Stage A artifact version"):
        load_verified_v2_stage_a(run_dir)
    manifest, primary = load_verified_v3_stage_a(run_dir)
    assert manifest["artifact_version"] == ARTIFACT_VERSION_V3
    assert len(primary) == 78
    result = run_ollama_v3_stage_b(
        SUBSET,
        run_dir,
        authorized=True,
        authorized_max_requests=480,
        ollama_factory=FakeV3Client,
        credentials_required=False,
    )
    assert result["artifact_version"] == ARTIFACT_VERSION_V3
    assert result["manifest"]["stage_b_requests"] == STAGE_B_SUCCESSFUL_REQUESTS
    assert result["manifest"]["global_retries"] == 0
    assert result["evaluator"] == {
        "model": MODEL,
        "protocol": "ollama_self_judge_v1",
        "official": False,
        "independent": False,
    }


def test_v3_stage_b_refuses_tampered_stage_a(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preflight = passing_preflight(tmp_path)
    run_dir = tmp_path / "run"
    monkeypatch.setattr(
        "experiments.longmemeval_ku.exploratory_v3.DIVERGENCE_FLOOR",
        0,
    )
    run_ollama_v3_stage_a(
        SUBSET,
        run_dir,
        preflight,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeV3Client,
        credentials_required=False,
    )
    primary = run_dir / "primary_extractions.jsonl"
    primary.write_bytes(primary.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_verified_v3_stage_a(run_dir)


def test_v3_loader_rejects_v2_artifact_version(tmp_path: Path) -> None:
    manifest_hash = _write_frozen_json(
        tmp_path / "stage_a_manifest.json",
        {"artifact_version": "longmemeval-ku-ollama-exploratory-v2"},
    )
    _write_frozen_json(
        tmp_path / "stage_a_continuation.json",
        {
            "artifact_version": "longmemeval-ku-ollama-exploratory-v2",
            "stage_a_manifest_sha256": manifest_hash,
        },
    )
    with pytest.raises(ValueError, match="unsupported V3 Stage A artifact version"):
        load_verified_v3_stage_a(tmp_path)
