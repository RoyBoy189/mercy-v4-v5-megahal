"""Typed Mercy/Claire stability and signal conformance tests."""
from __future__ import annotations

import json
from argparse import Namespace

import pytest

from experiments.boundary_judge.claire_bridge import (
    ParseOutcome,
    PerceptionStability,
    compute_parse_cs,
    contradiction_hit,
    pushback_score,
    same_slot_contradiction,
)
from experiments.boundary_judge.ollama_telemetry import (
    CRMeasurement,
    GenerationTelemetry,
)
from experiments.claire_bridge_probe import run


def observe(value: str = "teal", key: str = "favorite color") -> ParseOutcome:
    return ParseOutcome.observe(key, value)


def test_identical_and_canonical_observations_are_stable() -> None:
    assessment = compute_parse_cs([
        observe("The Teal"), observe("teal"), observe("TEAL"), observe("the teal"),
    ])
    assert assessment.cs == 1.0
    assert assessment.stable is True
    assert assessment.failure_count == 0


def test_failure_stays_in_denominator() -> None:
    assessment = compute_parse_cs([
        observe(), observe(), observe(), ParseOutcome.error("TimeoutError"),
    ])
    assert assessment.cs == 0.75
    assert assessment.stable is True
    assert assessment.valid_count == 3
    assert assessment.failure_count == 1


def test_split_vote_is_unstable_and_tie_is_deterministic() -> None:
    samples = [observe("teal"), observe("blue"), observe("teal"), observe("blue")]
    assessment = compute_parse_cs(samples)
    assert assessment.cs == 0.5
    assert assessment.stable is False
    assert assessment.majority_signature == "observe|favorite color|blue"


@pytest.mark.parametrize("kind", ["error", "malformed"])
def test_repeated_failures_never_look_stable(kind: str) -> None:
    factory = ParseOutcome.error if kind == "error" else ParseOutcome.malformed
    assessment = compute_parse_cs([factory("failure") for _ in range(4)])
    assert assessment.cs == 0.0
    assert assessment.stable is False
    assert assessment.majority_signature is None


def test_repeated_abstention_is_stable_no_write() -> None:
    assessment = compute_parse_cs([ParseOutcome.abstain() for _ in range(4)])
    assert assessment.cs == 1.0
    assert assessment.stable is True
    assert assessment.majority_signature == "abstain"


def test_wrapper_converts_exceptions_and_wrong_return_types() -> None:
    def raises(text: str, temperature: float) -> ParseOutcome:
        raise TimeoutError("secret detail must not be copied")

    errors = PerceptionStability().assess(raises, "hello")
    assert errors.failure_count == 4
    assert {sample.error_type for sample in errors.samples} == {"TimeoutError"}

    malformed = PerceptionStability().assess(lambda text, temp: "<malformed>", "hello")
    assert malformed.cs == 0.0
    assert {sample.error_type for sample in malformed.samples} == {"invalid_return_type"}


def test_configuration_and_outcome_validation() -> None:
    with pytest.raises(ValueError):
        PerceptionStability(k=1)
    with pytest.raises(ValueError):
        PerceptionStability(cs_floor=1.1)
    with pytest.raises(ValueError):
        ParseOutcome("observe")
    with pytest.raises(ValueError):
        ParseOutcome("unknown")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ParseOutcome("error")
    with pytest.raises(TypeError):
        compute_parse_cs(["abstain"])  # type: ignore[list-item]


def test_assessment_serializes_deterministically() -> None:
    assessment = compute_parse_cs([observe(), ParseOutcome.abstain()])
    encoded = json.dumps(assessment.to_dict(), sort_keys=True)
    assert '"failure_count": 0' in encoded
    assert '"kind": "observe"' in encoded


def test_error_type_is_sanitized() -> None:
    outcome = ParseOutcome.error("TimeoutError: secret detail")
    assert outcome.error_type == "TimeoutError_secret_detail"


def test_claire_pushback_fixture() -> None:
    assert pushback_score("But are you sure?") == pytest.approx(0.40)


def test_unrelated_claims_are_not_contradictions() -> None:
    assert contradiction_hit("I prefer tea", "My dog is Fido") is False


def test_same_slot_guards_contradiction_detection() -> None:
    assert same_slot_contradiction(
        "My age is 42", "My age is 41",
        new_subject="user:roy", new_key="age",
        old_subject="user:roy", old_key="age",
    ) is True
    assert same_slot_contradiction(
        "My age is 42", "My age is 41",
        new_subject="user:roy", new_key="age",
        old_subject="user:sam", old_key="age",
    ) is False
    assert same_slot_contradiction(
        "My age is 42", "My age is 41",
        new_subject="user:roy", new_key="age",
        old_subject="user:roy", old_key="shoe size",
    ) is False


def test_same_slot_negation_and_entity_replacement() -> None:
    assert same_slot_contradiction(
        "Paris is not the capital", "Paris is the capital",
        new_subject="world", new_key="capital", old_subject="world", old_key="capital",
    ) is True
    assert same_slot_contradiction(
        "The capital of France is Lyon", "The capital of France is Paris",
        new_subject="world", new_key="capital of France",
        old_subject="world", old_key="capital of France",
    ) is True


def test_probe_report_names_actual_model_without_network() -> None:
    class FakeClient:
        def generate(self, model: str, prompt: str, **kwargs) -> GenerationTelemetry:
            text = '{"key":"favorite color","value":"teal"}'
            return GenerationTelemetry(
                text=text,
                model=model,
                thinking=None,
                tokens=(text,),
                token_logprobs=(-0.2,),
                top_logprobs=((-0.2, -1.0),),
                cr_logprob=CRMeasurement(0.8, "measured", 1),
            )

    args = Namespace(
        model="fixture-model:20b", seed=20260823, k=2, limit=1,
        temperature=0.7, cs_floor=0.60, max_tokens=96, top_logprobs=5,
        output=None,
    )
    report = run(args, client=FakeClient())
    assert report["model"] == "fixture-model:20b"
    assert report["verdict"].startswith("fixture-model:20b:")
    assert report["telemetry_measured_count"] == 2
