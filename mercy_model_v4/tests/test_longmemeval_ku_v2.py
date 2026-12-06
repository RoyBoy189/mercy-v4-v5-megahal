"""Network-free tests for the multi-observation extraction-v2 boundary."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from experiments.boundary_judge.ollama_telemetry import CRMeasurement, GenerationTelemetry
from experiments.longmemeval_ku.arms_v2 import (
    apply_lww_v2,
    apply_mercy_v2,
    observations_v2_to_bytes,
    reader_memory_json_v2,
)
from experiments.longmemeval_ku.client import RequestBudget
from experiments.longmemeval_ku.exploratory import (
    GLOBAL_MAX_RETRIES,
    STAGE_A_SUCCESSFUL_REQUESTS,
    STAGE_B_SUCCESSFUL_REQUESTS,
    run_ollama_stage_a,
)
from experiments.longmemeval_ku.exploratory import (
    _load_verified_stage_a as load_verified_v1_stage_a,
)
from experiments.longmemeval_ku.exploratory_v2 import (
    ARTIFACT_VERSION_V2,
    load_verified_v2_stage_a,
    memory_audit_v2,
    run_ollama_v2_stage_a,
    run_ollama_v2_stage_b,
)
from experiments.longmemeval_ku.extract import MODEL
from experiments.longmemeval_ku.extract_v2 import (
    PROMPT_VERSION,
    build_extraction_prompt_v2,
    compute_bundle_cs_v2,
    compute_turn_stability_v2,
    parse_extraction_response_v2,
)
from experiments.longmemeval_ku.preflight_v2 import (
    V2_PREFLIGHT_REQUESTS,
    run_v2_preflight,
)
from experiments.longmemeval_ku.replay_v2 import replay_v2_capability
from experiments.longmemeval_ku.schema import (
    ExtractionBundleV2,
    HistoryInput,
    ObservationV2,
    TurnEnvelopeV2,
    TurnInput,
    bundle_v2_from_dict,
)
from mercy_v4.perception import canonical_key


def one_turn_history() -> HistoryInput:
    return HistoryInput(
        "synthetic",
        (
            TurnInput(
                "synthetic:1",
                "s1",
                "2026/08/28 (Fri) 00:10",
                "user",
                "My desk plant is a fern, and I water it every Sunday.",
            ),
        ),
    )


def observation(key: str, value: str, strength: str = "confirmed") -> dict:
    return {
        "key": key,
        "value": value,
        "source_span": value,
        "strength": strength,
    }


def response(turns: list[dict]) -> str:
    return json.dumps({"turns": turns})


def typed_observation(
    display_key: str,
    value: str,
    *,
    strength: str = "confirmed",
    index: int = 0,
) -> ObservationV2:
    return ObservationV2(
        turn_id=f"q:s:{index}",
        subject="user",
        slot_key=canonical_key(display_key),
        display_key=display_key,
        value=value,
        strength=strength,
        timestamp=f"2026/08/28 (Fri) 00:{index:02}",
        source_span=value,
    )


def test_v2_parses_multiple_source_grounded_observations_per_turn() -> None:
    parsed = parse_extraction_response_v2(
        one_turn_history(),
        response(
            [
                {
                    "turn_id": "synthetic:1",
                    "observations": [
                        observation("watering schedule", "every Sunday"),
                        observation("desk plant", "a fern"),
                    ],
                }
            ]
        ),
    )
    assert parsed.valid
    assert [item.display_key for item in parsed.observations] == [
        "desk plant",
        "watering schedule",
    ]
    assert bundle_v2_from_dict(parsed.to_dict()) == parsed


def test_v2_preserves_display_key_while_using_canonical_slot_identity() -> None:
    parsed = parse_extraction_response_v2(
        one_turn_history(),
        response(
            [
                {
                    "turn_id": "synthetic:1",
                    "observations": [observation("Camera_Lens", "a fern")],
                }
            ]
        ),
    )
    item = parsed.observations[0]
    assert item.display_key == "Camera_Lens"
    assert item.slot_key == "camera len"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Camera Lens", "camera_lens"),
        ("Favorite Status", "favorite-status"),
        ("BUS Pass", "bus pass"),
    ],
)
def test_v2_duplicate_key_validation_uses_canonical_slot(
    first: str,
    second: str,
) -> None:
    parsed = parse_extraction_response_v2(
        one_turn_history(),
        response(
            [
                {
                    "turn_id": "synthetic:1",
                    "observations": [
                        observation(first, "a fern"),
                        observation(second, "every Sunday"),
                    ],
                }
            ]
        ),
    )
    assert not parsed.valid
    assert parsed.envelopes[0].error_type == "duplicate_key_within_turn"


def test_v2_reader_display_updates_for_repeated_identical_value() -> None:
    payload = observations_v2_to_bytes(
        (
            typed_observation("Desk Plant", "a fern", index=0),
            typed_observation("desk_plant", "a fern", index=1),
        )
    )
    lww = apply_lww_v2(payload)
    mercy = apply_mercy_v2(payload)
    assert lww.internal == mercy.internal
    assert lww.reader == mercy.reader
    assert lww.reader[0].key == "desk_plant"


@pytest.mark.parametrize(
    ("strength", "expected_lww", "expected_mercy"),
    [
        ("weak", "a cactus", "a fern"),
        ("confirmed", "a cactus", "a fern"),
        ("correction", "a cactus", "a cactus"),
    ],
)
def test_v2_display_key_follows_each_arms_active_exact_value(
    strength: str,
    expected_lww: str,
    expected_mercy: str,
) -> None:
    payload = observations_v2_to_bytes(
        (
            typed_observation("Desk Plant", "a fern", index=0),
            typed_observation(
                "desk_plant",
                "a cactus",
                strength=strength,
                index=1,
            ),
        )
    )
    lww = apply_lww_v2(payload)
    mercy = apply_mercy_v2(payload)
    assert lww.reader[0].value == expected_lww
    assert mercy.reader[0].value == expected_mercy
    assert set(json.loads(reader_memory_json_v2(lww.reader))[0]) == {
        "subject",
        "key",
        "value",
    }


def test_v2_literal_values_are_not_merged_by_canonical_similarity() -> None:
    payload = observations_v2_to_bytes(
        (
            typed_observation("pet", "a cat", index=0),
            typed_observation("pet", "cats", strength="weak", index=1),
        )
    )
    assert apply_lww_v2(payload).reader[0].value == "cats"
    assert apply_mercy_v2(payload).reader[0].value == "a cat"


def test_v2_display_only_change_does_not_count_as_memory_divergence() -> None:
    observations = (
        typed_observation("Desk Plant", "a fern", index=0),
        typed_observation("desk_plant", "a fern", index=1),
    )
    bundle = ExtractionBundleV2(
        "q",
        (
            TurnEnvelopeV2.observed("q:s:0", (observations[0],)),
            TurnEnvelopeV2.observed("q:s:1", (observations[1],)),
        ),
        MODEL,
        PROMPT_VERSION,
        0.0,
        20260825,
    )
    _rows, divergences = memory_audit_v2({"q": bundle})
    assert divergences == 0


def test_v2_empty_observations_is_abstention() -> None:
    parsed = parse_extraction_response_v2(
        one_turn_history(),
        response([{"turn_id": "synthetic:1", "observations": []}]),
    )
    assert parsed.valid
    assert parsed.observations == ()
    assert parsed.envelopes[0].canonical_signature == "synthetic:1|abstain"


def test_v2_observation_order_is_non_semantic() -> None:
    items = [
        observation("desk plant", "a fern"),
        observation("watering schedule", "every Sunday"),
    ]
    first = parse_extraction_response_v2(
        one_turn_history(),
        response([{"turn_id": "synthetic:1", "observations": items}]),
    )
    second = parse_extraction_response_v2(
        one_turn_history(),
        response([{"turn_id": "synthetic:1", "observations": list(reversed(items))}]),
    )
    assert first == second
    assert first.canonical_signature == second.canonical_signature


def test_v2_duplicate_key_fails_that_turn_without_a_partial_write() -> None:
    parsed = parse_extraction_response_v2(
        one_turn_history(),
        response(
            [
                {
                    "turn_id": "synthetic:1",
                    "observations": [
                        observation("camera equipment", "a fern"),
                        observation("camera_equipment", "every Sunday"),
                    ],
                }
            ]
        ),
    )
    assert not parsed.valid
    assert parsed.envelopes[0].error_type == "duplicate_key_within_turn"
    assert parsed.observations == ()


def test_v2_one_bad_observation_fails_the_whole_turn() -> None:
    parsed = parse_extraction_response_v2(
        one_turn_history(),
        response(
            [
                {
                    "turn_id": "synthetic:1",
                    "observations": [
                        observation("desk plant", "a fern"),
                        observation("watering schedule", "every Monday"),
                    ],
                }
            ]
        ),
    )
    assert not parsed.valid
    assert parsed.envelopes[0].error_type == "source_span_not_literal"
    assert parsed.observations == ()


def test_v2_missing_turn_preserves_other_valid_turn_envelopes() -> None:
    history = HistoryInput(
        "two-turns",
        (
            one_turn_history().turns[0],
            TurnInput(
                "synthetic:2",
                "s2",
                "2026/08/28 (Fri) 00:11",
                "assistant",
                "Noted.",
            ),
        ),
    )
    parsed = parse_extraction_response_v2(
        history,
        response(
            [
                {
                    "turn_id": "synthetic:1",
                    "observations": [observation("desk plant", "a fern")],
                }
            ]
        ),
    )
    assert not parsed.valid
    assert parsed.envelopes[1].error_type == "missing_turn_envelope"
    assert [item.value for item in parsed.observations] == ["a fern"]


def test_v2_duplicate_turn_envelopes_fail_globally() -> None:
    item = {"turn_id": "synthetic:1", "observations": []}
    parsed = parse_extraction_response_v2(one_turn_history(), response([item, item]))
    assert not parsed.valid
    assert parsed.envelopes[0].error_type == "unexpected_or_duplicate_turn_id"


def test_v2_turn_envelopes_must_follow_source_order() -> None:
    history = HistoryInput(
        "ordered",
        (
            one_turn_history().turns[0],
            TurnInput(
                "synthetic:2",
                "s2",
                "2026/08/28 (Fri) 00:11",
                "assistant",
                "Noted.",
            ),
        ),
    )
    parsed = parse_extraction_response_v2(
        history,
        response(
            [
                {"turn_id": "synthetic:2", "observations": []},
                {"turn_id": "synthetic:1", "observations": []},
            ]
        ),
    )
    assert not parsed.valid
    assert all(
        envelope.error_type == "turn_envelope_order_mismatch"
        for envelope in parsed.envelopes
    )


def test_v2_rejects_v1_wire_shape_instead_of_reinterpreting_it() -> None:
    v1 = json.dumps({"outcomes": [{"turn_id": "synthetic:1", "op": "abstain"}]})
    parsed = parse_extraction_response_v2(one_turn_history(), v1)
    assert not parsed.valid
    assert parsed.envelopes[0].error_type == "invalid_json_root"


def test_v2_correction_is_a_strength_not_an_operation() -> None:
    history = HistoryInput(
        "correction",
        (
            TurnInput(
                "correction:1",
                "s1",
                "2026/08/28 (Fri) 00:11",
                "user",
                "I see Dr. Smith every two weeks.",
            ),
            TurnInput(
                "correction:2",
                "s2",
                "2026/08/28 (Fri) 00:12",
                "user",
                "Actually, I now see Dr. Smith every week.",
            ),
        ),
    )
    parsed = parse_extraction_response_v2(
        history,
        response(
            [
                {
                    "turn_id": "correction:1",
                    "observations": [
                        observation("therapy frequency", "every two weeks")
                    ],
                },
                {
                    "turn_id": "correction:2",
                    "observations": [
                        observation("therapy frequency", "every week", "correction")
                    ],
                },
            ]
        ),
    )
    assert parsed.valid
    assert parsed.observations[-1].strength == "correction"


def test_v2_prompt_preserves_the_question_free_leakage_boundary() -> None:
    prompt = build_extraction_prompt_v2(one_turn_history())
    assert PROMPT_VERSION in prompt
    assert "observations array" in prompt
    assert "future question" in prompt
    assert '"question"' not in prompt
    assert '"answer"' not in prompt


def test_v2_bundle_and_turn_stability_are_both_reported() -> None:
    base = parse_extraction_response_v2(
        one_turn_history(),
        response(
            [
                {
                    "turn_id": "synthetic:1",
                    "observations": [observation("desk plant", "a fern")],
                }
            ]
        ),
    )
    abstain = parse_extraction_response_v2(
        one_turn_history(),
        response([{"turn_id": "synthetic:1", "observations": []}]),
    )
    bundles: list[ExtractionBundleV2] = [base, base, base, abstain]
    assert compute_bundle_cs_v2(bundles).cs == 0.75
    turn_stability = compute_turn_stability_v2(bundles)
    assert turn_stability.mean_cs == 0.75
    assert turn_stability.minimum_cs == 0.75
    assert turn_stability.below_floor_count == 0


class FakeV2Client:
    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        if "synthetic-v2-multifact" in prompt:
            text = response(
                [
                    {
                        "turn_id": "synthetic-v2-multifact:1",
                        "observations": [
                            observation("desk plant", "a fern"),
                            observation("watering schedule", "every Sunday"),
                        ],
                    }
                ]
            )
        elif "synthetic-v2-correction" in prompt:
            text = response(
                [
                    {
                        "turn_id": "synthetic-v2-correction:1",
                        "observations": [
                            observation("therapy frequency", "every two weeks")
                        ],
                    },
                    {
                        "turn_id": "synthetic-v2-correction:2",
                        "observations": [
                            observation("therapy frequency", "every week", "correction")
                        ],
                    },
                ]
            )
        else:
            text = response(
                [
                    {
                        "turn_id": "synthetic-v2-related:1",
                        "observations": [
                            observation("old camera lens", "old 18-55mm kit lens"),
                            observation("current camera lens", "current 50mm prime lens"),
                        ],
                    }
                ]
            )
        return GenerationTelemetry(
            text,
            model,
            None,
            (),
            (),
            (),
            CRMeasurement(None, "missing", 0),
        )


def test_v2_preflight_uses_exactly_three_synthetic_calls(tmp_path: Path) -> None:
    result = run_v2_preflight(
        tmp_path,
        authorized=True,
        authorized_max_requests=V2_PREFLIGHT_REQUESTS,
        ollama_factory=FakeV2Client,
        credentials_required=False,
    )
    assert result["passed"] is True
    assert result["requests"] == 3
    assert result["retries"] == 0
    assert result["model"] == MODEL
    assert all(result["checks"].values())
    assert "no LongMemEval row" in result["note"]
    assert (tmp_path / "v2_preflight.json").exists()


def test_v2_preflight_requires_an_exact_separate_authorization(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="exact authorization cap of 3"):
        run_v2_preflight(
            tmp_path,
            authorized=True,
            authorized_max_requests=4,
            ollama_factory=FakeV2Client,
            credentials_required=False,
        )


def frozen_replay_fixture(path: Path) -> str:
    raw_generations = [
        {
            "scenario": "multifact",
            "telemetry": {
                "model": MODEL,
                "text": response(
                    [
                        {
                            "turn_id": "synthetic-v2-multifact:1",
                            "observations": [
                                observation("desk plant", "fern"),
                                observation("watering schedule", "every Sunday"),
                            ],
                        }
                    ]
                ),
            },
        },
        {
            "scenario": "correction",
            "telemetry": {
                "model": MODEL,
                "text": response(
                    [
                        {
                            "turn_id": "synthetic-v2-correction:1",
                            "observations": [
                                observation("therapy frequency", "every two weeks")
                            ],
                        },
                        {
                            "turn_id": "synthetic-v2-correction:2",
                            "observations": [
                                observation(
                                    "therapy frequency",
                                    "every week",
                                    "correction",
                                )
                            ],
                        },
                    ]
                ),
            },
        },
        {
            "scenario": "unique_related_keys",
            "telemetry": {
                "model": MODEL,
                "text": response(
                    [
                        {
                            "turn_id": "synthetic-v2-related:1",
                            "observations": [
                                observation("old camera lens", "18-55mm kit lens"),
                                observation("current camera lens", "50mm prime lens"),
                            ],
                        }
                    ]
                ),
            },
        },
    ]
    path.write_text(
        json.dumps(
            {
                "protocol": "longmemeval-ku-v2-synthetic-capability-v1",
                "raw_generations": raw_generations,
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_v2_capability_replay_is_hash_gated_and_network_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact = tmp_path / "preflight.json"
    digest = frozen_replay_fixture(artifact)
    monkeypatch.setattr(
        "experiments.longmemeval_ku.replay_v2.FROZEN_V2_PREFLIGHT_SHA256",
        digest,
    )
    output = tmp_path / "replay.json"
    result = replay_v2_capability(artifact, output)
    assert result["passed"] is True
    assert result["requests"] == 0
    assert all(result["checks"].values())
    assert output.with_suffix(".json.sha256").exists()
    artifact.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        replay_v2_capability(artifact, tmp_path / "second.json")


class FakeV2StageClient:
    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        if "HISTORY_JSON:" in prompt:
            history_data = json.loads(prompt.split("HISTORY_JSON:\n", 1)[1])
            text = response(
                [
                    {"turn_id": turn["turn_id"], "observations": []}
                    for turn in history_data["turns"]
                ]
            )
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
        )


def test_v2_stage_a_uses_exact_budget_and_stops_when_mechanism_is_inert(
    tmp_path: Path,
) -> None:
    result = run_ollama_v2_stage_a(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=STAGE_A_SUCCESSFUL_REQUESTS + GLOBAL_MAX_RETRIES,
        ollama_factory=FakeV2StageClient,
        credentials_required=False,
    )
    assert result["artifact_version"] == ARTIFACT_VERSION_V2
    assert result["requests"] == STAGE_A_SUCCESSFUL_REQUESTS
    assert result["capability_status"] == "MECHANISM_NOT_EXERCISED"
    assert result["memory_divergences"] == 0
    assert result["prior_capability_requests"] == 13
    assert not (tmp_path / "stage_a_continuation.json").exists()
    rows = [
        json.loads(line)
        for line in (tmp_path / "memory_audit.jsonl").read_text().splitlines()
    ]
    assert all(
        row["lww_observation_sha256"] == row["mercy_observation_sha256"]
        for row in rows
    )


def test_v2_stage_authorization_is_exact(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="exact authorization cap of 150"):
        run_ollama_v2_stage_a(
            Path("experiments/benchmark/data/knowledge_update.jsonl"),
            tmp_path,
            authorized=True,
            authorized_max_requests=149,
            ollama_factory=FakeV2StageClient,
            credentials_required=False,
        )


def test_v2_stage_b_resumes_only_verified_v2_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "experiments.longmemeval_ku.exploratory_v2.DIVERGENCE_FLOOR",
        0,
    )
    run_ollama_v2_stage_a(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeV2StageClient,
        credentials_required=False,
    )
    with pytest.raises(ValueError, match="unsupported Stage A artifact version"):
        load_verified_v1_stage_a(tmp_path)
    manifest, primary = load_verified_v2_stage_a(tmp_path)
    assert manifest["artifact_version"] == ARTIFACT_VERSION_V2
    assert len(primary) == 78
    result = run_ollama_v2_stage_b(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=480,
        ollama_factory=FakeV2StageClient,
        credentials_required=False,
    )
    assert result["artifact_version"] == ARTIFACT_VERSION_V2
    assert result["manifest"]["stage_b_requests"] == STAGE_B_SUCCESSFUL_REQUESTS
    assert result["manifest"]["global_retries"] == 0
    assert result["evaluator"] == {
        "model": MODEL,
        "protocol": "ollama_self_judge_v1",
        "official": False,
        "independent": False,
    }
    for arm in ("raw_oracle", "lww", "mercy"):
        assert (tmp_path / f"hypotheses_{arm}.jsonl.sha256").exists()


def test_v2_stage_b_refuses_tampered_stage_a(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "experiments.longmemeval_ku.exploratory_v2.DIVERGENCE_FLOOR",
        0,
    )
    run_ollama_v2_stage_a(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeV2StageClient,
        credentials_required=False,
    )
    primary = tmp_path / "primary_extractions.jsonl"
    primary.write_bytes(primary.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_verified_v2_stage_a(tmp_path)


class FakeV1StageClient(FakeV2StageClient):
    def generate(self, model: str, prompt: str, **kwargs: object) -> GenerationTelemetry:
        if '"outcomes":[' not in prompt:
            return super().generate(model, prompt, **kwargs)
        self.budget.spend(retry=False)
        history_data = json.loads(prompt.split("HISTORY_JSON:\n", 1)[1])
        text = json.dumps(
            {
                "outcomes": [
                    {"turn_id": turn["turn_id"], "op": "abstain"}
                    for turn in history_data["turns"]
                ]
            }
        )
        return GenerationTelemetry(
            text,
            model,
            None,
            (),
            (),
            (),
            CRMeasurement(None, "missing", 0),
        )


def test_v2_loader_refuses_v1_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "experiments.longmemeval_ku.exploratory.DIVERGENCE_FLOOR",
        0,
    )
    run_ollama_stage_a(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeV1StageClient,
        credentials_required=False,
    )
    with pytest.raises(ValueError, match="unsupported V2 Stage A artifact version"):
        load_verified_v2_stage_a(tmp_path)
