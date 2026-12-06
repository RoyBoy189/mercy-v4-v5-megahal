"""Network-free tests for experimental Ollama CR_log telemetry."""
from __future__ import annotations

import math

import pytest

from experiments.boundary_judge.ollama_telemetry import (
    build_generate_payload,
    compute_cr_logprob,
    parse_generation_response,
)


def record(token: str, logprob: float = -0.1, top: tuple[float, ...] = (-0.1, -2.0)) -> dict:
    return {
        "token": token,
        "logprob": logprob,
        "bytes": list(token.encode("utf-8")),
        "top_logprobs": [
            {"token": f"candidate-{index}", "logprob": value, "bytes": []}
            for index, value in enumerate(top)
        ],
    }


def test_payload_uses_top_level_logprob_fields() -> None:
    payload = build_generate_payload(
        "llama3.2:1b", "Reply OK", temperature=0.0,
        max_tokens=2, top_logprobs=3, seed=7,
    )
    assert payload["logprobs"] is True
    assert payload["top_logprobs"] == 3
    assert "logprobs" not in payload["options"]
    assert payload["options"]["seed"] == 7


def test_cr_formula_matches_claire_definition() -> None:
    values = [-0.1, -0.5, -1.0]
    expected = (
        0.5 * math.exp(sum(values) / len(values))
        + 0.3 * math.exp(min(values))
        + 0.2 * math.exp(values[0])
    )
    assert compute_cr_logprob(values) == pytest.approx(expected)


@pytest.mark.parametrize("values", [[], [0.1], [math.nan], [math.inf], [-math.inf], [False]])
def test_invalid_cr_input_is_rejected(values: list[float]) -> None:
    with pytest.raises(ValueError):
        compute_cr_logprob(values)


def test_aligned_token_bytes_produce_measured_cr() -> None:
    telemetry = parse_generation_response({
        "model": "test",
        "response": "café",
        "logprobs": [record("ca"), record("fé", -0.3)],
    }, "requested")
    assert telemetry.text == "café"
    assert telemetry.model == "test"
    assert telemetry.cr_logprob.status == "measured"
    assert telemetry.cr_logprob.token_count == 2
    assert telemetry.cr_logprob.value is not None
    assert len(telemetry.top_logprobs) == 2


def test_missing_logprobs_are_explicitly_unavailable() -> None:
    telemetry = parse_generation_response({
        "response": "OK",
        "done_reason": "stop",
        "prompt_eval_count": 12,
        "eval_count": 2,
    }, "test")
    assert telemetry.cr_logprob.status == "missing"
    assert telemetry.cr_logprob.value is None
    assert telemetry.completion_reason == "stop"
    assert telemetry.prompt_token_count == 12
    assert telemetry.generated_token_count == 2


def test_invalid_optional_generation_metadata_stays_unavailable() -> None:
    telemetry = parse_generation_response({
        "response": "OK",
        "done_reason": 3,
        "prompt_eval_count": -1,
        "eval_count": False,
    }, "test")
    assert telemetry.completion_reason is None
    assert telemetry.prompt_token_count is None
    assert telemetry.generated_token_count is None


def test_unaligned_bytes_do_not_produce_cr() -> None:
    telemetry = parse_generation_response({
        "response": "OK", "logprobs": [record("NO")],
    }, "test")
    assert telemetry.cr_logprob.status == "unaligned"
    assert telemetry.cr_logprob.value is None


@pytest.mark.parametrize("bad", [0.1, math.nan, math.inf, -math.inf])
def test_invalid_response_logprob_does_not_produce_cr(bad: float) -> None:
    telemetry = parse_generation_response({
        "response": "OK", "logprobs": [record("OK", bad)],
    }, "test")
    assert telemetry.cr_logprob.status == "invalid"
    assert telemetry.cr_logprob.value is None


def test_missing_or_bad_topk_does_not_produce_cr() -> None:
    no_top = record("OK")
    no_top["top_logprobs"] = []
    telemetry = parse_generation_response({"response": "OK", "logprobs": [no_top]}, "test")
    assert telemetry.cr_logprob.status == "invalid"

    bad_top = record("OK", top=(math.nan,))
    telemetry = parse_generation_response({"response": "OK", "logprobs": [bad_top]}, "test")
    assert telemetry.cr_logprob.status == "invalid"
