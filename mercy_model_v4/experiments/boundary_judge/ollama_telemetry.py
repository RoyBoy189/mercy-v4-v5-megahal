"""Dependency-free Ollama generation telemetry for Mercy experiments."""
from __future__ import annotations

import json
import math
import urllib.request
from dataclasses import asdict, dataclass
from typing import Literal

CRStatus = Literal["measured", "missing", "invalid", "unaligned"]


@dataclass(frozen=True)
class CRMeasurement:
    value: float | None
    status: CRStatus
    token_count: int
    reason: str | None = None


@dataclass(frozen=True)
class GenerationTelemetry:
    text: str
    model: str
    thinking: str | None
    tokens: tuple[str, ...]
    token_logprobs: tuple[float, ...]
    top_logprobs: tuple[tuple[float, ...], ...]
    cr_logprob: CRMeasurement
    completion_reason: str | None = None
    prompt_token_count: int | None = None
    generated_token_count: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def compute_cr_logprob(logprobs: tuple[float, ...] | list[float]) -> float:
    """Claire v4.1 CR formula over generated-answer token logprobs."""
    if not logprobs:
        raise ValueError("CR_log requires at least one token logprob")
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in logprobs):
        raise ValueError("token logprobs must be numeric")
    values = tuple(float(value) for value in logprobs)
    if any(not math.isfinite(value) or value > 0.0 for value in values):
        raise ValueError("token logprobs must be finite and non-positive")
    geometric = math.exp(math.fsum(values) / len(values))
    minimum = math.exp(min(values))
    first = math.exp(values[0])
    return max(0.0, min(1.0, 0.5 * geometric + 0.3 * minimum + 0.2 * first))


def build_generate_payload(
    model: str,
    prompt: str,
    *,
    temperature: float,
    max_tokens: int,
    top_logprobs: int,
    seed: int | None = None,
) -> dict:
    if max_tokens < 1:
        raise ValueError("max_tokens must be positive")
    if top_logprobs < 1:
        raise ValueError("top_logprobs must be positive")
    options: dict = {"temperature": temperature, "num_predict": max_tokens}
    if seed is not None:
        options["seed"] = seed
    return {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "logprobs": True,
        "top_logprobs": top_logprobs,
        "options": options,
    }


def _failure(
    text: str,
    model: str,
    thinking: str | None,
    status: CRStatus,
    reason: str,
    token_count: int = 0,
    tokens: tuple[str, ...] = (),
    values: tuple[float, ...] = (),
    completion_reason: str | None = None,
    prompt_token_count: int | None = None,
    generated_token_count: int | None = None,
) -> GenerationTelemetry:
    return GenerationTelemetry(
        text, model, thinking, tokens, values, (),
        CRMeasurement(None, status, token_count, reason),
        completion_reason,
        prompt_token_count,
        generated_token_count,
    )


def parse_generation_response(data: dict, requested_model: str) -> GenerationTelemetry:
    text = data.get("response", "")
    if not isinstance(text, str):
        raise TypeError("Ollama response text must be a string")
    model = data.get("model", requested_model)
    if not isinstance(model, str):
        model = requested_model
    thinking = data.get("thinking")
    if not isinstance(thinking, str):
        thinking = None

    completion_reason = data.get("done_reason")
    if not isinstance(completion_reason, str) or not completion_reason:
        completion_reason = None

    def optional_count(field: str) -> int | None:
        value = data.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return None
        return value

    prompt_token_count = optional_count("prompt_eval_count")
    generated_token_count = optional_count("eval_count")

    def response_failure(
        status: CRStatus,
        reason: str,
        token_count: int = 0,
        tokens: tuple[str, ...] = (),
        values: tuple[float, ...] = (),
    ) -> GenerationTelemetry:
        return _failure(
            text,
            model,
            thinking,
            status,
            reason,
            token_count,
            tokens,
            values,
            completion_reason,
            prompt_token_count,
            generated_token_count,
        )

    records = data.get("logprobs")
    if not isinstance(records, list) or not records:
        return response_failure("missing", "no_token_logprobs")

    tokens: list[str] = []
    values: list[float] = []
    top_sequence: list[tuple[float, ...]] = []
    output_bytes = bytearray()
    for record in records:
        if not isinstance(record, dict):
            return response_failure("invalid", "record_not_object", len(values))
        token, raw_value, raw_bytes = record.get("token"), record.get("logprob"), record.get("bytes")
        if (
            not isinstance(token, str)
            or isinstance(raw_value, bool)
            or not isinstance(raw_value, (int, float))
        ):
            return response_failure("invalid", "invalid_token_record", len(values))
        value = float(raw_value)
        if not math.isfinite(value) or value > 0.0:
            return response_failure("invalid", "invalid_token_logprob", len(values))
        if not isinstance(raw_bytes, list) or any(
            isinstance(byte, bool) or not isinstance(byte, int) or not 0 <= byte <= 255
            for byte in raw_bytes
        ):
            return response_failure(
                "unaligned",
                "missing_token_bytes",
                len(values),
                tuple(tokens),
                tuple(values),
            )

        candidates = record.get("top_logprobs")
        if not isinstance(candidates, list) or not candidates:
            return response_failure("invalid", "missing_top_logprobs", len(values))
        top_values: list[float] = []
        for candidate in candidates:
            raw_top = candidate.get("logprob") if isinstance(candidate, dict) else None
            if isinstance(raw_top, bool) or not isinstance(raw_top, (int, float)):
                return response_failure("invalid", "invalid_top_logprob", len(values))
            top_value = float(raw_top)
            if not math.isfinite(top_value) or top_value > 0.0:
                return response_failure("invalid", "invalid_top_logprob", len(values))
            top_values.append(top_value)

        tokens.append(token)
        values.append(value)
        top_sequence.append(tuple(top_values))
        output_bytes.extend(raw_bytes)

    try:
        reconstructed = output_bytes.decode("utf-8")
    except UnicodeDecodeError:
        reconstructed = ""
    if reconstructed != text:
        measurement = CRMeasurement(None, "unaligned", len(values), "token_bytes_do_not_match_response")
    else:
        measurement = CRMeasurement(compute_cr_logprob(values), "measured", len(values))
    return GenerationTelemetry(
        text=text,
        model=model,
        thinking=thinking,
        tokens=tuple(tokens),
        token_logprobs=tuple(values),
        top_logprobs=tuple(top_sequence),
        cr_logprob=measurement,
        completion_reason=completion_reason,
        prompt_token_count=prompt_token_count,
        generated_token_count=generated_token_count,
    )


class OllamaTelemetryClient:
    def __init__(self, host: str = "http://localhost:11434", timeout: int = 120) -> None:
        self.host = host.rstrip("/")
        self.timeout = timeout

    def generate(
        self,
        model: str,
        prompt: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 256,
        top_logprobs: int = 5,
        seed: int | None = None,
    ) -> GenerationTelemetry:
        payload = build_generate_payload(
            model, prompt, temperature=temperature, max_tokens=max_tokens,
            top_logprobs=top_logprobs, seed=seed,
        )
        request = urllib.request.Request(
            self.host + "/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        if not isinstance(data, dict):
            raise TypeError("Ollama response must be a JSON object")
        return parse_generation_response(data, model)
