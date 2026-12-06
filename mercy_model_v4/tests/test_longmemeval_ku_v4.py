"""Network-free tests for compact LongMemEval-KU extraction v4."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.boundary_judge.ollama_telemetry import CRMeasurement, GenerationTelemetry
from experiments.longmemeval_ku.client import (
    OLLAMA_DESKTOP_TRANSPORT,
    OLLAMA_DIRECT_TRANSPORT,
    RequestBudget,
)
from experiments.longmemeval_ku.exploratory import (
    GLOBAL_MAX_RETRIES,
    STAGE_A_SUCCESSFUL_REQUESTS,
    STAGE_B_SUCCESSFUL_REQUESTS,
    _load_verified_stage_a,
    _write_frozen_json,
)
from experiments.longmemeval_ku.exploratory_v2 import load_verified_v2_stage_a
from experiments.longmemeval_ku.exploratory_v3 import load_verified_v3_stage_a
from experiments.longmemeval_ku.exploratory_v4 import (
    ARTIFACT_VERSION_V4,
    _generate_bundle_v4,
    load_verified_v4_stage_a,
    run_ollama_v4_stage_a,
    run_ollama_v4_stage_b,
)
from experiments.longmemeval_ku.extract import MODEL
from experiments.longmemeval_ku.extract_v3 import parse_extraction_response_v3
from experiments.longmemeval_ku.extract_v4 import (
    EXTRACT_MAX_TOKENS,
    PROMPT_VERSION,
    build_extraction_prompt_v4,
    extraction_diagnostics_v4,
    parse_extraction_response_v4,
)
from experiments.longmemeval_ku.preflight_v4 import (
    V4_PREFLIGHT_REQUESTS,
    run_v4_preflight,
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


def indexed_response(facts: list[object], turn_count: int = 3) -> str:
    return json.dumps({"turn_count": turn_count, "facts": facts})


def test_v4_compiles_indexed_facts_into_existing_v2_types() -> None:
    parsed = parse_extraction_response_v4(
        history(),
        indexed_response(
            [
                [0, "watering schedule", "every Sunday", "confirmed"],
                [0, "Desk_Plant", "a fern", "confirmed"],
                [2, "desk plant", "a cactus", "correction"],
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


def test_v4_all_absent_indexes_compile_to_implicit_abstentions() -> None:
    text = indexed_response([])
    parsed = parse_extraction_response_v4(history(), text)
    diagnostics = extraction_diagnostics_v4(history(), text, parsed)
    assert parsed.valid
    assert parsed.observations == ()
    assert diagnostics.implicit_abstention_count == 3
    assert diagnostics.referenced_turn_count == 0
    assert diagnostics.global_bundle_failure is False


def test_v4_rejects_empty_history_configuration() -> None:
    with pytest.raises(ValueError, match="at least one turn"):
        HistoryInput("empty", ())


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("{}", "invalid_json_root"),
        ('{"turn_count":3,"facts":[],"extra":true}', "invalid_json_root"),
        (indexed_response([], 2), "turn_count_mismatch"),
        ('{"turn_count":true,"facts":[]}', "turn_count_mismatch"),
        ('{"turn_count":3,"facts":{}}', "invalid_facts"),
    ],
)
def test_v4_global_shape_failures_invalidate_complete_bundle(
    text: str,
    reason: str,
) -> None:
    parsed = parse_extraction_response_v4(history(), text)
    assert not parsed.valid
    assert len(parsed.envelopes) == 3
    assert {envelope.error_type for envelope in parsed.envelopes} == {reason}


@pytest.mark.parametrize(
    ("fact", "reason"),
    [
        ([0, "key", "value"], "invalid_fact_shape"),
        ([0, "key", 3, "confirmed"], "invalid_fact_type"),
        ([0, "", "a fern", "confirmed"], "invalid_key"),
        ([0, "desk plant", "A fern", "confirmed"], "source_span_not_literal"),
        ([0, "desk plant", "a fern", "certain"], "invalid_strength"),
    ],
)
def test_v4_fact_failure_with_valid_index_is_scoped_to_that_turn(
    fact: list[object],
    reason: str,
) -> None:
    parsed = parse_extraction_response_v4(history(), indexed_response([fact]))
    assert not parsed.valid
    assert parsed.envelopes[0].error_type == reason
    assert parsed.envelopes[1].valid
    assert parsed.envelopes[2].valid


@pytest.mark.parametrize("index", [None, "0", -1, 3, True])
def test_v4_unusable_index_invalidates_complete_bundle(index: object) -> None:
    fact = [] if index is None else [index, "desk plant", "a fern", "confirmed"]
    parsed = parse_extraction_response_v4(history(), indexed_response([fact]))
    assert not parsed.valid
    assert {item.error_type for item in parsed.envelopes} == {
        "unusable_fact_index"
    }
    diagnostics = extraction_diagnostics_v4(
        history(), indexed_response([fact]), parsed
    )
    assert diagnostics.global_bundle_failure is True


def test_v4_duplicate_keys_use_canonical_slot_identity() -> None:
    parsed = parse_extraction_response_v4(
        history(),
        indexed_response(
            [
                [0, "Camera Lens", "a fern", "confirmed"],
                [0, "camera_lens", "every Sunday", "confirmed"],
            ]
        ),
    )
    assert parsed.envelopes[0].error_type == "duplicate_key_within_turn"


def test_v4_reported_truncation_fails_closed() -> None:
    parsed = parse_extraction_response_v4(
        history(),
        indexed_response([]),
        completion_reason="length",
    )
    assert not parsed.valid
    assert {item.error_type for item in parsed.envelopes} == {"generation_length"}


def test_v4_sorting_is_independent_of_fact_order() -> None:
    first = parse_extraction_response_v4(
        history(),
        indexed_response(
            [
                [2, "desk plant", "a cactus", "correction"],
                [0, "watering schedule", "every Sunday", "confirmed"],
                [0, "desk plant", "a fern", "confirmed"],
            ]
        ),
    )
    second = parse_extraction_response_v4(
        history(),
        indexed_response(
            [
                [0, "desk plant", "a fern", "confirmed"],
                [0, "watering schedule", "every Sunday", "confirmed"],
                [2, "desk plant", "a cactus", "correction"],
            ]
        ),
    )
    assert first.to_dict() == second.to_dict()


def test_v3_sparse_failure_has_valid_independent_v4_equivalent() -> None:
    v3_sparse = (
        '{"turns":[[],[],[["desk plant","fern","confirmed"]],[],[],[],[],[],[],[],[],[],[],[],[],[],[],[],[],[],[],[],[]]}'
    )
    from experiments.longmemeval_ku.preflight_v4 import _scenarios

    sparse = dict(_scenarios())["sparse_a"]
    assert not parse_extraction_response_v3(sparse, v3_sparse).valid
    indexed = parse_extraction_response_v4(
        sparse,
        indexed_response([[2, "desk plant", "fern", "confirmed"]], 24),
    )
    article = parse_extraction_response_v4(
        sparse,
        indexed_response([[2, "desk plant", "a fern", "confirmed"]], 24),
    )
    assert indexed.valid
    assert indexed.observations[0].value == "fern"
    assert indexed.observations[0].canonical_signature == (
        article.observations[0].canonical_signature
    )


def test_v4_prompt_exposes_only_host_generated_numeric_index() -> None:
    prompt = build_extraction_prompt_v4(history())
    instructions = prompt.split("HISTORY_JSON:", 1)[0]
    assert "[turn_index, key, value, strength]" in instructions
    assert "Do not output turn IDs" in instructions
    assert "source_span" in instructions
    payload = json.loads(prompt.split("HISTORY_JSON:\n", 1)[1])
    assert [turn["turn_index"] for turn in payload["turns"]] == [0, 1, 2]
    assert EXTRACT_MAX_TOKENS == 4096


class FakeV4Client:
    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        if "HISTORY_JSON:" in prompt:
            payload = json.loads(prompt.split("HISTORY_JSON:\n", 1)[1])
            facts: list[list[object]] = []
            for turn in payload["turns"]:
                index = turn["turn_index"]
                content = turn["content"]
                if "a fern" in content:
                    facts.append([index, "desk plant", "fern", "confirmed"])
                if "old 18-55mm" in content:
                    facts.extend(
                        [
                            [index, "old camera lens", "old 18-55mm kit lens", "confirmed"],
                            [index, "current camera lens", "current 50mm prime lens", "confirmed"],
                            [index, "camera bag location", "hall closet", "confirmed"],
                        ]
                    )
                if "every two weeks" in content:
                    facts.append(
                        [index, "garden visit schedule", "every two weeks", "confirmed"]
                    )
                if "might plant basil" in content:
                    facts.append([index, "planting plan", "basil", "weak"])
                if "every week" in content:
                    facts.append(
                        [index, "garden visit schedule", "every week", "correction"]
                    )
                if "labeled sample box" in content:
                    marker = content.split("labeled sample box ", 1)[1].split(" ", 1)[0]
                    facts.append(
                        [index, "sample box contents", "blue cards", "confirmed"]
                    )
                    facts.append(
                        [index, "sample box shelf", f"shelf {marker}", "confirmed"]
                    )
            text = indexed_response(facts, len(payload["turns"]))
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
    result = run_v4_preflight(
        directory,
        authorized=True,
        authorized_max_requests=V4_PREFLIGHT_REQUESTS,
        ollama_factory=FakeV4Client,
    )
    assert result["passed"] is True
    return directory / "v4_preflight.json"


def test_v4_preflight_uses_five_large_synthetic_calls(tmp_path: Path) -> None:
    artifact = passing_preflight(tmp_path)
    result = json.loads(artifact.read_text(encoding="utf-8"))
    assert result["requests"] == 5
    assert result["retries"] == 0
    assert result["absent_index_policy"] == "implicit_abstention_no_write"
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


def test_v4_preflight_requires_exact_authorization(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="exact authorization cap of 5"):
        run_v4_preflight(
            tmp_path,
            authorized=True,
            authorized_max_requests=4,
            ollama_factory=FakeV4Client,
        )


def test_v4_preflight_refuses_non_desktop_transport_before_requests(
    tmp_path: Path,
) -> None:
    with pytest.raises(PermissionError, match="frozen.*Desktop"):
        run_v4_preflight(
            tmp_path,
            authorized=True,
            authorized_max_requests=5,
            ollama_factory=FakeV4Client,
            transport=OLLAMA_DIRECT_TRANSPORT,
        )


def test_v4_preflight_records_frozen_desktop_alias(tmp_path: Path) -> None:
    class DesktopAliasClient(FakeV4Client):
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

    result = run_v4_preflight(
        tmp_path,
        authorized=True,
        authorized_max_requests=5,
        ollama_factory=DesktopAliasClient,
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


def test_v4_parser_failure_does_not_retry() -> None:
    class MalformedClient(FakeV4Client):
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
    bundle, _ = _generate_bundle_v4(
        MalformedClient(budget),
        history(),
        temperature=0.0,
        seed=1,
    )
    assert not bundle.valid
    assert budget.requests == 1
    assert budget.retries == 0


def test_v4_stage_a_requires_passing_preflight_and_exact_cap(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="preflight artifact"):
        run_ollama_v4_stage_a(
            SUBSET,
            tmp_path / "run",
            tmp_path / "missing.json",
            authorized=True,
            authorized_max_requests=150,
            ollama_factory=FakeV4Client,
        )
    preflight = passing_preflight(tmp_path)
    with pytest.raises(PermissionError, match="exact authorization cap of 150"):
        run_ollama_v4_stage_a(
            SUBSET,
            tmp_path / "run",
            preflight,
            authorized=True,
            authorized_max_requests=149,
            ollama_factory=FakeV4Client,
        )


def test_v4_stage_a_rejects_preflight_from_different_implementation(
    tmp_path: Path,
) -> None:
    preflight = passing_preflight(tmp_path)
    data = json.loads(preflight.read_text(encoding="utf-8"))
    data["extract_parser_sha256"] = "0" * 64
    preflight.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="preflight implementation mismatch"):
        run_ollama_v4_stage_a(
            SUBSET,
            tmp_path / "run",
            preflight,
            authorized=True,
            authorized_max_requests=150,
            ollama_factory=FakeV4Client,
        )


def test_v4_stage_a_uses_exact_budget_and_identical_observation_streams(
    tmp_path: Path,
) -> None:
    preflight = passing_preflight(tmp_path)
    run_dir = tmp_path / "run"
    result = run_ollama_v4_stage_a(
        SUBSET,
        run_dir,
        preflight,
        authorized=True,
        authorized_max_requests=STAGE_A_SUCCESSFUL_REQUESTS + GLOBAL_MAX_RETRIES,
        ollama_factory=FakeV4Client,
    )
    assert result["artifact_version"] == ARTIFACT_VERSION_V4
    assert result["requests"] == STAGE_A_SUCCESSFUL_REQUESTS
    assert result["retries"] == 0
    assert result["extract_max_tokens"] == 4096
    assert result["completion_reason_counts"] == {"stop": 138}
    assert result["absent_index_policy"] == "implicit_abstention_no_write"
    assert result["extraction_diagnostics"]["implicit_abstention_count"] > 0
    rows = [
        json.loads(line)
        for line in (run_dir / "memory_audit.jsonl").read_text().splitlines()
    ]
    assert all(
        row["lww_observation_sha256"] == row["mercy_observation_sha256"]
        for row in rows
    )


def test_v4_stage_b_resumes_only_verified_v4_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preflight = passing_preflight(tmp_path)
    run_dir = tmp_path / "run"
    monkeypatch.setattr(
        "experiments.longmemeval_ku.exploratory_v4.DIVERGENCE_FLOOR",
        0,
    )
    run_ollama_v4_stage_a(
        SUBSET,
        run_dir,
        preflight,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeV4Client,
    )
    with pytest.raises(ValueError, match="unsupported V2 Stage A artifact version"):
        load_verified_v2_stage_a(run_dir)
    with pytest.raises(ValueError, match="unsupported V3 Stage A artifact version"):
        load_verified_v3_stage_a(run_dir)
    with pytest.raises(ValueError, match="unsupported Stage A artifact version"):
        _load_verified_stage_a(run_dir)
    manifest, primary = load_verified_v4_stage_a(run_dir)
    assert manifest["artifact_version"] == ARTIFACT_VERSION_V4
    assert len(primary) == 78
    result = run_ollama_v4_stage_b(
        SUBSET,
        run_dir,
        authorized=True,
        authorized_max_requests=480,
        ollama_factory=FakeV4Client,
    )
    assert result["artifact_version"] == ARTIFACT_VERSION_V4
    assert result["manifest"]["stage_b_requests"] == STAGE_B_SUCCESSFUL_REQUESTS
    assert result["manifest"]["global_retries"] == 0
    assert result["evaluator"] == {
        "model": MODEL,
        "protocol": "ollama_self_judge_v1",
        "official": False,
        "independent": False,
    }


def test_v4_stage_b_refuses_tampered_stage_a(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preflight = passing_preflight(tmp_path)
    run_dir = tmp_path / "run"
    monkeypatch.setattr(
        "experiments.longmemeval_ku.exploratory_v4.DIVERGENCE_FLOOR",
        0,
    )
    run_ollama_v4_stage_a(
        SUBSET,
        run_dir,
        preflight,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeV4Client,
    )
    primary = run_dir / "primary_extractions.jsonl"
    primary.write_bytes(primary.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_verified_v4_stage_a(run_dir)


def test_v4_loader_rejects_v2_artifact_version(tmp_path: Path) -> None:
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
    with pytest.raises(ValueError, match="unsupported V4 Stage A artifact version"):
        load_verified_v4_stage_a(tmp_path)


def test_v4_loader_rejects_v3_artifact_version(tmp_path: Path) -> None:
    manifest_hash = _write_frozen_json(
        tmp_path / "stage_a_manifest.json",
        {"artifact_version": "longmemeval-ku-ollama-exploratory-v3"},
    )
    _write_frozen_json(
        tmp_path / "stage_a_continuation.json",
        {
            "artifact_version": "longmemeval-ku-ollama-exploratory-v3",
            "stage_a_manifest_sha256": manifest_hash,
        },
    )
    with pytest.raises(ValueError, match="unsupported V4 Stage A artifact version"):
        load_verified_v4_stage_a(tmp_path)
