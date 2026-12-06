"""Five-call synthetic stress gate for sparse-indexed extraction v4."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from experiments.boundary_judge.ollama_telemetry import parse_generation_response
from mercy_v4.perception import canonical_key

from .arms_v2 import observations_v2_to_bytes
from .client import (
    OLLAMA_DESKTOP_TRANSPORT,
    OllamaCloudClient,
    RequestBudget,
    TransportFailure,
    accepted_model_identities,
    build_ollama_client,
    model_identity_match,
    require_cloud_authorization,
    validate_ollama_transport,
)
from .exploratory import _source_hash
from .extract import MODEL, SEED
from .extract_v4 import (
    EXTRACT_MAX_TOKENS,
    PROMPT_VERSION,
    build_extraction_prompt_v4,
    error_bundle_v4,
    extraction_diagnostics_v4,
    parse_extraction_response_v4,
)
from .run import _write_new_json
from .schema import ExtractionBundleV2, HistoryInput, TurnInput

V4_PREFLIGHT_REQUESTS = 5
V4_PREFLIGHT_PROTOCOL = "longmemeval-ku-v4-synthetic-stress-v1"


def _padding(label: str, size: int) -> str:
    sentence = (
        f"Please continue discussing the neutral {label} example without "
        "recording a new personal fact. "
    )
    return (sentence * ((size // len(sentence)) + 1))[:size]


def _history(
    name: str,
    target_chars: int,
    facts: dict[int, str],
) -> HistoryInput:
    base_size = target_chars // 24
    turns: list[TurnInput] = []
    for index in range(24):
        prefix = facts.get(index, "")
        content = prefix + _padding(name, max(1, base_size - len(prefix)))
        session = "s1" if index < 12 else "s2"
        turns.append(
            TurnInput(
                turn_id=f"{name}:{session}:{index}",
                session_id=session,
                timestamp=(
                    "2026/08/30 (Sun) 10:00"
                    if index < 12
                    else "2026/08/30 (Sun) 11:00"
                ),
                role="user" if index % 2 == 0 else "assistant",
                content=content,
            )
        )
    return HistoryInput(name, tuple(turns))


def _scenarios() -> tuple[tuple[str, HistoryInput], ...]:
    sparse = _history(
        "synthetic-v4-sparse",
        18_000,
        {2: "My desk plant is a fern. "},
    )
    multifact = _history(
        "synthetic-v4-multifact",
        26_000,
        {
            4: (
                "My camera bag contains my old 18-55mm kit lens and my "
                "current 50mm prime lens. I store the bag in the hall closet. "
            )
        },
    )
    correction = _history(
        "synthetic-v4-correction",
        32_000,
        {
            2: "I visit the community garden every two weeks. ",
            10: "I might plant basil next spring. ",
            14: "Actually, I now visit the community garden every week. ",
        },
    )
    dense_facts = {
        index: (
            f"My labeled sample box {index} contains blue cards and stays on "
            f"shelf {index}. "
        )
        for index in range(0, 24, 2)
    }
    dense = _history("synthetic-v4-dense", 42_000, dense_facts)
    return (
        ("sparse_a", sparse),
        ("sparse_repeat", sparse),
        ("multifact", multifact),
        ("correction_weak", correction),
        ("dense", dense),
    )


def _generate_v4(
    client: OllamaCloudClient,
    history: HistoryInput,
) -> tuple[ExtractionBundleV2, dict]:
    try:
        telemetry = client.generate(
            MODEL,
            build_extraction_prompt_v4(history),
            temperature=0.0,
            max_tokens=EXTRACT_MAX_TOKENS,
            seed=SEED,
        )
    except TransportFailure as exc:
        bundle = error_bundle_v4(history, type(exc).__name__)
        return bundle, {
            "question_id": history.question_id,
            "error_type": type(exc).__name__,
        }
    measurement = telemetry.cr_logprob
    bundle = parse_extraction_response_v4(
        history,
        telemetry.text,
        model=telemetry.model,
        temperature=0.0,
        seed=SEED,
        cr_logprob=measurement.value,
        cr_status=measurement.status,
        token_count=measurement.token_count,
        completion_reason=telemetry.completion_reason,
    )
    diagnostics = extraction_diagnostics_v4(history, telemetry.text, bundle)
    return bundle, {
        "question_id": history.question_id,
        "telemetry": telemetry.to_dict(),
        "bundle": bundle.to_dict(),
        "extraction_diagnostics": diagnostics.to_dict(),
    }


def _capability_checks(
    bundles: dict[str, ExtractionBundleV2],
    *,
    transport: str,
) -> dict[str, bool]:
    sparse = bundles["sparse_a"]
    multifact = bundles["multifact"]
    correction = bundles["correction_weak"]
    dense = bundles["dense"]
    return {
        "all_bundles_valid": all(bundle.valid for bundle in bundles.values()),
        "repeat_signature_matches": (
            sparse.canonical_signature
            == bundles["sparse_repeat"].canonical_signature
        ),
        "sparse_expected_fact": any(
            observation.turn_id.endswith(":2")
            and observation.slot_key == canonical_key("desk plant")
            and canonical_key(observation.value) == canonical_key("a fern")
            and observation.strength == "confirmed"
            for observation in sparse.observations
        ),
        "multifact_observation_count": len(multifact.observations) >= 2,
        "correction_strength_present": any(
            observation.strength == "correction"
            for observation in correction.observations
        ),
        "weak_strength_present": any(
            observation.strength == "weak"
            for observation in correction.observations
        ),
        "dense_observation_count": len(dense.observations) >= 12,
        "all_values_source_grounded": all(
            observation.value == observation.source_span
            for bundle in bundles.values()
            for observation in bundle.observations
        ),
        "all_models_match": all(
            model_identity_match(MODEL, bundle.model, transport=transport) is not None
            for bundle in bundles.values()
        ),
    }


def run_v4_preflight(
    output: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
    transport: str = OLLAMA_DESKTOP_TRANSPORT,
) -> dict:
    require_cloud_authorization(authorized)
    validate_ollama_transport(transport)
    if transport != OLLAMA_DESKTOP_TRANSPORT:
        raise PermissionError("V4 is frozen to the signed-in Ollama Desktop transport")
    if authorized_max_requests != V4_PREFLIGHT_REQUESTS:
        raise PermissionError(
            f"V4 preflight requires an exact authorization cap of {V4_PREFLIGHT_REQUESTS}"
        )
    artifact = output / "v4_preflight.json"
    if artifact.exists():
        raise FileExistsError(f"refusing to repeat an existing V4 preflight: {output}")

    budget = RequestBudget(max_requests=V4_PREFLIGHT_REQUESTS, max_retries=0)
    client = (
        ollama_factory(budget)
        if ollama_factory is not None
        else build_ollama_client(budget, transport=transport)
    )
    bundles: dict[str, ExtractionBundleV2] = {}
    raw: list[dict] = []
    input_char_counts: dict[str, int] = {}
    for name, history in _scenarios():
        bundle, generation = _generate_v4(client, history)
        bundles[name] = bundle
        raw.append({"scenario": name, **generation})
        input_char_counts[name] = sum(len(turn.content) for turn in history.turns)
    checks = _capability_checks(bundles, transport=transport)
    checks["all_completions_stop"] = all(
        generation.get("telemetry", {}).get("completion_reason") == "stop"
        for generation in raw
    )
    observed_models = sorted({bundle.model for bundle in bundles.values()})
    identity_match_modes = sorted(
        {
            match
            for observed in observed_models
            if (match := model_identity_match(MODEL, observed, transport=transport))
            is not None
        }
    )
    result = {
        "protocol": V4_PREFLIGHT_PROTOCOL,
        "prompt_version": PROMPT_VERSION,
        "model": MODEL,
        "requested_model": MODEL,
        "observed_models": observed_models,
        "model_identity_match_modes": identity_match_modes,
        "accepted_model_identities": list(
            accepted_model_identities(MODEL, transport=transport)
        ),
        "transport": transport,
        "absent_index_policy": "implicit_abstention_no_write",
        "seed": SEED,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v4),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v4),
        "extraction_diagnostics_sha256": _source_hash(extraction_diagnostics_v4),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "telemetry_parser_sha256": _source_hash(parse_generation_response),
        "identity_policy_sha256": _source_hash(model_identity_match),
        "accepted_identities_sha256": _source_hash(accepted_model_identities),
        "transport_builder_sha256": _source_hash(build_ollama_client),
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "input_char_counts": input_char_counts,
        "passed": all(checks.values()),
        "checks": checks,
        "bundles": {name: bundle.to_dict() for name, bundle in bundles.items()},
        "raw_generations": raw,
        "note": (
            "synthetic extraction-v4 stress gate only; no LongMemEval row, "
            "future question, gold answer, reader, or judge was used"
        ),
    }
    _write_new_json(artifact, result)
    return result
