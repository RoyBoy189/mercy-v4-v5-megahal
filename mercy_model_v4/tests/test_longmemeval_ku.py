"""Network-free conformance tests for the three-arm LongMemEval-KU line."""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path

import pytest

from experiments.boundary_judge.ollama_telemetry import CRMeasurement, GenerationTelemetry
from experiments.longmemeval_ku.arms import (
    apply_lww,
    apply_mercy,
    memory_json,
    observations_to_bytes,
)
from experiments.longmemeval_ku.client import (
    DESKTOP_MODEL_ALIASES,
    ModelIdentityError,
    OllamaCloudClient,
    RequestBudget,
    TransportFailure,
    require_cloud_authorization,
    require_cloud_credentials,
    require_ollama_cloud_credentials,
)
from experiments.longmemeval_ku.evaluate import (
    classify_verdict,
    exact_mcnemar,
    paired_bootstrap_interval,
    score_exploratory_run,
    token_f1,
    write_frozen_jsonl,
)
from experiments.longmemeval_ku.exploratory import (
    GLOBAL_MAX_RETRIES,
    STAGE_A_SUCCESSFUL_REQUESTS,
    STAGE_B_SUCCESSFUL_REQUESTS,
    required_stage_b_authorization,
    run_ollama_stage_a,
    run_ollama_stage_b,
)
from experiments.longmemeval_ku.extract import (
    build_extraction_prompt,
    compute_bundle_cs,
    error_bundle,
    parse_extraction_response,
)
from experiments.longmemeval_ku.judge import (
    JUDGE_MODEL,
    JudgeLabel,
    OfficialJudgeClient,
    official_prompt,
)
from experiments.longmemeval_ku.prepare import (
    SUBSET_SHA256,
    canonical_jsonl,
    diagnostic_panel_ids,
    history_from_row,
    sha256_bytes,
)
from experiments.longmemeval_ku.run import (
    MODEL,
    _parse_exploratory_binary_judgment,
    load_subset,
    run_ollama_preflight,
    run_scored,
)
from experiments.longmemeval_ku.schema import (
    ExtractionBundle,
    HistoryInput,
    Observation,
    TurnInput,
    TurnOutcome,
    bundle_from_dict,
)


def history() -> HistoryInput:
    return HistoryInput(
        "q1",
        (
            TurnInput("q1:s1:0", "s1", "2026/08/24 (Mon) 10:00", "user", "My plant is a fern."),
            TurnInput("q1:s1:1", "s1", "2026/08/24 (Mon) 10:00", "assistant", "Noted."),
        ),
    )


def valid_response(value: str = "a fern", strength: str = "confirmed") -> str:
    return json.dumps({"outcomes": [
        {
            "turn_id": "q1:s1:0",
            "op": "observe",
            "key": "plant",
            "value": value,
            "source_span": value,
            "strength": strength,
        },
        {"turn_id": "q1:s1:1", "op": "abstain"},
    ]})


def observation(value: str, strength: str, *, key: str = "plant", index: int = 0) -> Observation:
    return Observation(
        f"q:s:{index}", "user", key, value, strength,
        f"2026/08/2{index + 1} (Mon) 10:00", value,
    )


def bundle(outcomes: tuple[TurnOutcome, ...]) -> ExtractionBundle:
    return ExtractionBundle("q1", outcomes, "test", "v1", 0.0, 1)


def test_real_frozen_subset_hash_and_count() -> None:
    path = Path("experiments/benchmark/data/knowledge_update.jsonl")
    rows = load_subset(path)
    assert len(rows) == 78
    assert sha256_bytes(canonical_jsonl(rows)) == SUBSET_SHA256


def test_history_is_chronological_and_excludes_gold_fields() -> None:
    row = {
        "question_id": "q",
        "question": "SECRET QUESTION",
        "answer": "SECRET GOLD",
        "answer_session_ids": ["new"],
        "haystack_session_ids": ["new", "old"],
        "haystack_dates": ["2026/08/25 (Tue) 10:00", "2026/08/24 (Mon) 10:00"],
        "haystack_sessions": [
            [{"role": "user", "content": "new", "has_answer": True}],
            [{"role": "user", "content": "old", "has_answer": False}],
        ],
    }
    projected = history_from_row(row)
    assert projected.input_order_changed is True
    assert [turn.content for turn in projected.turns] == ["old", "new"]
    encoded = json.dumps(projected.prompt_dict())
    assert "SECRET" not in encoded
    assert "has_answer" not in encoded
    assert "answer_session_ids" not in encoded


def test_diagnostic_panel_is_hash_deterministic_and_frozen() -> None:
    rows = load_subset(Path("experiments/benchmark/data/knowledge_update.jsonl"))
    panel = diagnostic_panel_ids(rows)
    assert len(panel) == 20
    assert panel[:3] == ("07741c45", "b6019101", "6071bd76")
    assert panel == diagnostic_panel_ids(list(reversed(rows)))


def test_extraction_prompt_has_history_but_no_question() -> None:
    prompt = build_extraction_prompt(history())
    assert "My plant is a fern." in prompt
    assert "future question" in prompt
    assert '"question"' not in prompt
    assert '"answer"' not in prompt


def test_valid_extraction_round_trips() -> None:
    parsed = parse_extraction_response(history(), valid_response())
    assert parsed.valid
    assert len(parsed.observations) == 1
    assert parsed.observations[0].value == "a fern"
    assert bundle_from_dict(parsed.to_dict()) == parsed


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        ("not json", "invalid_json_root"),
        (json.dumps({"outcomes": [{"turn_id": "q1:s1:1", "op": "abstain"}]}), "missing_turn_outcome"),
        (valid_response("a cactus"), "source_span_not_literal"),
        (valid_response("a fern", "certain"), "invalid_strength"),
    ],
)
def test_invalid_or_missing_extraction_fails_closed(response: str, reason: str) -> None:
    parsed = parse_extraction_response(history(), response)
    assert not parsed.valid
    assert any(outcome.error_type == reason for outcome in parsed.outcomes)


def test_duplicate_and_unknown_turn_ids_invalidate_whole_bundle() -> None:
    raw = json.loads(valid_response())
    raw["outcomes"].append({"turn_id": "unknown", "op": "abstain"})
    parsed = parse_extraction_response(history(), json.dumps(raw))
    assert all(outcome.error_type == "unexpected_or_duplicate_turn_id" for outcome in parsed.outcomes)


def test_bundle_cs_counts_failures_in_denominator() -> None:
    valid = parse_extraction_response(history(), valid_response())
    failed = error_bundle(history(), "TimeoutError")
    result = compute_bundle_cs([valid, valid, valid, failed])
    assert result.cs == 0.75
    assert result.stable
    assert result.failure_count == 1
    assert compute_bundle_cs([failed, failed, failed, failed]).cs == 0.0


def test_repeated_abstention_is_stable_no_write() -> None:
    response = json.dumps({"outcomes": [
        {"turn_id": "q1:s1:0", "op": "abstain"},
        {"turn_id": "q1:s1:1", "op": "abstain"},
    ]})
    samples = [parse_extraction_response(history(), response) for _ in range(4)]
    assert compute_bundle_cs(samples).cs == 1.0
    assert samples[0].observations == ()


def test_clean_correction_updates_both_arms() -> None:
    data = observations_to_bytes((
        observation("a fern", "confirmed", index=0),
        observation("a cactus", "correction", index=1),
    ))
    assert apply_lww(data) == apply_mercy(data)
    assert apply_mercy(data)[0].value == "a cactus"


def test_weak_late_rival_flips_lww_but_mercy_holds() -> None:
    data = observations_to_bytes((
        observation("a fern", "confirmed", index=0),
        observation("a cactus", "weak", index=1),
    ))
    assert apply_lww(data)[0].value == "a cactus"
    assert apply_mercy(data)[0].value == "a fern"


def test_equal_update_flips_lww_but_mercy_keeps_incumbent() -> None:
    data = observations_to_bytes((
        observation("a fern", "confirmed", index=0),
        observation("a cactus", "confirmed", index=1),
    ))
    assert apply_lww(data)[0].value == "a cactus"
    assert apply_mercy(data)[0].value == "a fern"


def test_unrelated_keys_and_malformed_outcomes_do_not_create_rivals() -> None:
    valid = observation("a fern", "confirmed", key="plant", index=0)
    other = observation("blue", "confirmed", key="favorite color", index=1)
    payload = observations_to_bytes((valid, other))
    assert apply_lww(payload) == apply_mercy(payload)
    assert len(apply_mercy(payload)) == 2
    malformed = TurnOutcome.malformed("q:s:2", "bad_json")
    assert bundle((TurnOutcome.observe(valid), malformed)).observations == (valid,)


def test_memory_reader_schema_is_identical() -> None:
    payload = observations_to_bytes((observation("a fern", "confirmed"),))
    lww = json.loads(memory_json(apply_lww(payload)))
    mercy = json.loads(memory_json(apply_mercy(payload)))
    assert lww == mercy
    assert set(lww[0]) == {"subject", "key", "value"}


def test_observation_serialization_is_deterministic() -> None:
    values = (observation("a fern", "confirmed"),)
    assert observations_to_bytes(values) == observations_to_bytes(values)


def test_statistics_and_verdict_rules() -> None:
    assert exact_mcnemar(0, 0) == 1.0
    assert exact_mcnemar(10, 0) < 0.05
    interval = paired_bootstrap_interval([True] * 78, [False] * 78, reps=100, seed=1)
    assert interval == (1.0, 1.0)
    assert classify_verdict(
        valid=True, memory_divergences=9, mercy_wins=9, lww_wins=0, delta=0.1, p_value=0.01,
    )["mechanism"] == "MECHANISM_NOT_EXERCISED"
    assert classify_verdict(
        valid=True, memory_divergences=10, mercy_wins=10, lww_wins=0, delta=0.1, p_value=0.01,
    )["mechanism"] == "BENEFIT_SUPPORTED"
    assert classify_verdict(
        valid=False, memory_divergences=78, mercy_wins=78, lww_wins=0, delta=1.0, p_value=0.0,
    )["capability"] == "INVALID"


def test_exploratory_scoring_never_uses_official_field_names() -> None:
    references = [
        {"question_id": f"q{index:02}", "answer": "fern"}
        for index in range(78)
    ]
    hypotheses = {
        arm: [
            {"question_id": row["question_id"], "hypothesis": "fern"}
            for row in references
        ]
        for arm in ("raw_oracle", "lww", "mercy")
    }
    labels = {
        arm: [
            {"question_id": row["question_id"], "label": True}
            for row in references
        ]
        for arm in ("raw_oracle", "lww", "mercy")
    }
    result = score_exploratory_run(
        references,
        hypotheses,
        labels,
        memory_divergences=10,
    )
    assert result["verdict"] == {
        "capability_status": "EXPLORATORY_MEASURED",
        "mechanism_verdict": "INCONCLUSIVE",
    }
    assert "exploratory_judge_accuracy" in result["metrics"]["mercy"]
    assert "official_accuracy" not in result["metrics"]["mercy"]


def test_deterministic_token_f1() -> None:
    assert token_f1("The fern.", "fern") == pytest.approx(2 / 3)
    assert token_f1("", "fern") == 0.0


def test_frozen_writer_refuses_changed_artifact(tmp_path: Path) -> None:
    path = tmp_path / "frozen.jsonl"
    digest = write_frozen_jsonl(path, [{"question_id": "q", "hypothesis": "a"}])
    assert path.with_suffix(".jsonl.sha256").read_text().strip() == digest
    write_frozen_jsonl(path, [{"question_id": "q", "hypothesis": "a"}])
    with pytest.raises(FileExistsError):
        write_frozen_jsonl(path, [{"question_id": "q", "hypothesis": "b"}])


def test_official_prompt_and_model_are_pinned() -> None:
    prompt = official_prompt("q1", "Current plant?", "fern", "fern")
    assert "updated answer" in prompt
    assert "Answer yes or no only" in prompt
    abstention = official_prompt("q1_abs", "Unknown plant?", "not stated", "I don't know")
    assert "unanswerable question" in abstention
    assert JUDGE_MODEL == "gpt-4o-2024-08-06"


def test_cloud_execution_requires_explicit_flag() -> None:
    with pytest.raises(PermissionError):
        require_cloud_authorization(False)
    require_cloud_authorization(True)


def test_cloud_credentials_fail_before_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    monkeypatch.delenv("OLLAMA_API_TOKEN", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="missing cloud credentials"):
        require_cloud_credentials()


def test_ollama_only_credentials_do_not_require_openai(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OLLAMA_API_KEY", "fake-ollama-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    require_ollama_cloud_credentials()


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()


def test_client_rejects_provider_model_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_args, **_kwargs: FakeResponse({"model": "alias", "response": "", "logprobs": []}),
    )
    client = OllamaCloudClient(RequestBudget(max_requests=1), host="http://test")
    with pytest.raises(ModelIdentityError):
        client.generate("frozen", "prompt", temperature=0.0, max_tokens=1, seed=1)


def test_client_accepts_only_frozen_desktop_model_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_args, **_kwargs: FakeResponse(
            {"model": "gemma4:31b", "response": "", "logprobs": []}
        ),
    )
    client = OllamaCloudClient(
        RequestBudget(max_requests=1),
        host="http://test",
        use_environment_auth=False,
        model_aliases=DESKTOP_MODEL_ALIASES,
    )
    telemetry = client.generate(
        "gemma4:31b-cloud",
        "prompt",
        temperature=0.0,
        max_tokens=1,
        seed=1,
    )
    assert telemetry.model == "gemma4:31b"
    assert "Authorization" not in client.headers


def test_zero_retry_budget_reports_transport_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise OSError("offline")

    monkeypatch.setattr("urllib.request.urlopen", fail)
    budget = RequestBudget(max_requests=1, max_retries=0)
    client = OllamaCloudClient(budget, host="http://test")
    with pytest.raises(TransportFailure):
        client.generate("frozen", "prompt", temperature=0.0, max_tokens=1, seed=1)
    assert budget.requests == 1
    assert budget.retries == 0


def test_judge_http_failure_is_sanitized_and_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "fake-test-key")
    body = io.BytesIO(json.dumps({
        "error": {
            "message": "raw provider text must not be exposed",
            "type": "invalid_request_error",
            "code": "invalid_api_key",
        }
    }).encode())
    failure = urllib.error.HTTPError(
        "https://api.openai.com/v1/chat/completions",
        401,
        "Unauthorized",
        {"x-request-id": "req_safe_test"},
        body,
    )

    def fail(*_args: object, **_kwargs: object) -> None:
        raise failure

    monkeypatch.setattr("urllib.request.urlopen", fail)
    budget = RequestBudget(max_requests=3, max_retries=2)
    client = OfficialJudgeClient(budget)
    with pytest.raises(RuntimeError) as captured:
        client.judge("q", "mercy", "prompt")

    message = str(captured.value)
    assert "status=401" in message
    assert "provider_code=invalid_api_key" in message
    assert "request_id=req_safe_test" in message
    assert "raw provider text" not in message
    assert "fake-test-key" not in message
    assert budget.requests == 1
    assert budget.retries == 0


def test_canonical_jsonl_is_order_and_newline_stable() -> None:
    rows = [{"b": 2, "a": 1}]
    assert canonical_jsonl(rows) == b'{"a": 1, "b": 2}\n'


class FakeGenerationClient:
    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        if "HISTORY_JSON:" in prompt:
            history_data = json.loads(prompt.split("HISTORY_JSON:\n", 1)[1])
            text = json.dumps({
                "outcomes": [
                    {"turn_id": turn["turn_id"], "op": "abstain"}
                    for turn in history_data["turns"]
                ]
            })
        else:
            text = ""
        return GenerationTelemetry(
            text, model, None, (), (), (), CRMeasurement(None, "missing", 0)
        )


class FakeOllamaPreflightClient(FakeGenerationClient):
    def generate(self, model: str, prompt: str, **kwargs: object) -> GenerationTelemetry:
        if "Answer yes or no only." in prompt:
            self.budget.spend(retry=False)
            text = "yes"
            return GenerationTelemetry(
                text, model, None, (), (), (), CRMeasurement(None, "missing", 0)
            )
        if "HISTORY_JSON:" not in prompt:
            self.budget.spend(retry=False)
            text = "a fern"
            return GenerationTelemetry(
                text, model, None, (), (), (), CRMeasurement(None, "missing", 0)
            )
        return super().generate(model, prompt, **kwargs)


class FakeJudgeClient:
    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def judge(self, question_id: str, arm: str, _prompt: str) -> JudgeLabel:
        self.budget.spend(retry=False)
        return JudgeLabel(question_id, arm, JUDGE_MODEL, False, "no")


def test_full_three_arm_orchestration_with_fake_backends(tmp_path: Path) -> None:
    result = run_scored(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        ollama_factory=FakeGenerationClient,
        judge_factory=FakeJudgeClient,
        credentials_required=False,
    )
    assert result["manifest"]["requests"] == 606
    assert result["manifest"]["extractor_model"] == MODEL
    assert result["verdict"] == {
        "capability": "EXTERNALLY_MEASURED",
        "mechanism": "MECHANISM_NOT_EXERCISED",
    }
    assert result["primary_comparison"]["memory_divergences"] == 0
    for arm in ("raw_oracle", "lww", "mercy"):
        assert (tmp_path / f"hypotheses_{arm}.jsonl.sha256").exists()


def test_ollama_only_preflight_is_explicitly_non_official(tmp_path: Path) -> None:
    result = run_ollama_preflight(
        tmp_path,
        authorized=True,
        ollama_factory=FakeOllamaPreflightClient,
        credentials_required=False,
    )
    assert result["requests"] == 5
    assert result["judge"] == {
        "model": MODEL,
        "label": True,
        "raw_response": "yes",
        "official": False,
        "protocol": "exploratory_ollama_judge_v1",
    }
    assert (tmp_path / "ollama_preflight.json").exists()


def test_exploratory_judge_parser_is_strict() -> None:
    assert _parse_exploratory_binary_judgment("yes") is True
    assert _parse_exploratory_binary_judgment(" NO ") is False
    with pytest.raises(ValueError):
        _parse_exploratory_binary_judgment("yes.")


def test_ollama_stage_a_stops_before_answers_when_mechanism_is_inert(
    tmp_path: Path,
) -> None:
    result = run_ollama_stage_a(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=STAGE_A_SUCCESSFUL_REQUESTS + GLOBAL_MAX_RETRIES,
        ollama_factory=FakeOllamaPreflightClient,
        credentials_required=False,
    )
    assert result["requests"] == STAGE_A_SUCCESSFUL_REQUESTS
    assert result["memory_divergences"] == 0
    assert result["capability_status"] == "MECHANISM_NOT_EXERCISED"
    assert result["continuation_allowed"] is False
    assert not (tmp_path / "stage_a_continuation.json").exists()
    assert not any(tmp_path.glob("hypotheses_*.jsonl"))
    assert all(
        row["lww_observation_sha256"] == row["mercy_observation_sha256"]
        for row in [
            json.loads(line)
            for line in (tmp_path / "memory_audit.jsonl").read_text().splitlines()
        ]
    )
    with pytest.raises(PermissionError, match="continuation manifest"):
        run_ollama_stage_b(
            Path("experiments/benchmark/data/knowledge_update.jsonl"),
            tmp_path,
            authorized=True,
            authorized_max_requests=480,
            ollama_factory=FakeOllamaPreflightClient,
            credentials_required=False,
        )


def test_stage_authorization_caps_are_exact(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="exact authorization cap"):
        run_ollama_stage_a(
            Path("experiments/benchmark/data/knowledge_update.jsonl"),
            tmp_path,
            authorized=True,
            authorized_max_requests=149,
            ollama_factory=FakeOllamaPreflightClient,
            credentials_required=False,
        )
    assert required_stage_b_authorization({"retries": 0}) == (
        STAGE_B_SUCCESSFUL_REQUESTS + GLOBAL_MAX_RETRIES
    )
    assert required_stage_b_authorization({"retries": 5}) == 475


def test_ollama_stage_b_resumes_frozen_stage_a_and_stays_non_official(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("experiments.longmemeval_ku.exploratory.DIVERGENCE_FLOOR", 0)
    run_ollama_stage_a(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeOllamaPreflightClient,
        credentials_required=False,
    )
    result = run_ollama_stage_b(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=480,
        ollama_factory=FakeOllamaPreflightClient,
        credentials_required=False,
    )
    assert result["manifest"]["stage_b_requests"] == STAGE_B_SUCCESSFUL_REQUESTS
    assert result["manifest"]["global_retries"] == 0
    assert result["evaluator"] == {
        "model": MODEL,
        "protocol": "ollama_self_judge_v1",
        "official": False,
        "independent": False,
    }
    assert result["verdict"]["capability_status"] == "EXPLORATORY_MEASURED"
    assert "official_accuracy" not in result["metrics"]["mercy"]
    for arm in ("raw_oracle", "lww", "mercy"):
        assert (tmp_path / f"hypotheses_{arm}.jsonl.sha256").exists()
        labels = [
            json.loads(line)
            for line in (tmp_path / f"exploratory_labels_{arm}.jsonl").read_text().splitlines()
        ]
        assert all(not row["official"] and not row["independent"] for row in labels)


def test_stage_b_refuses_tampered_stage_a_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("experiments.longmemeval_ku.exploratory.DIVERGENCE_FLOOR", 0)
    run_ollama_stage_a(
        Path("experiments/benchmark/data/knowledge_update.jsonl"),
        tmp_path,
        authorized=True,
        authorized_max_requests=150,
        ollama_factory=FakeOllamaPreflightClient,
        credentials_required=False,
    )
    primary = tmp_path / "primary_extractions.jsonl"
    primary.write_bytes(primary.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        run_ollama_stage_b(
            Path("experiments/benchmark/data/knowledge_update.jsonl"),
            tmp_path,
            authorized=True,
            authorized_max_requests=480,
            ollama_factory=FakeOllamaPreflightClient,
            credentials_required=False,
        )
