"""Three-call synthetic capability check for extraction v2."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .client import (
    OllamaCloudClient,
    RequestBudget,
    TransportFailure,
    require_cloud_authorization,
    require_ollama_cloud_credentials,
)
from .extract import MODEL, SEED
from .extract_v2 import (
    PROMPT_VERSION,
    build_extraction_prompt_v2,
    error_bundle_v2,
    parse_extraction_response_v2,
)
from .run import _write_new_json
from .schema import ExtractionBundleV2, HistoryInput, TurnInput

V2_PREFLIGHT_REQUESTS = 3
V2_PREFLIGHT_PROTOCOL = "longmemeval-ku-v2-synthetic-capability-v1"


def _scenarios() -> tuple[tuple[str, HistoryInput], ...]:
    return (
        (
            "multifact",
            HistoryInput(
                "synthetic-v2-multifact",
                (
                    TurnInput(
                        "synthetic-v2-multifact:1",
                        "s1",
                        "2026/08/28 (Fri) 00:10",
                        "user",
                        "My desk plant is a fern, and I water it every Sunday.",
                    ),
                ),
            ),
        ),
        (
            "correction",
            HistoryInput(
                "synthetic-v2-correction",
                (
                    TurnInput(
                        "synthetic-v2-correction:1",
                        "s1",
                        "2026/08/28 (Fri) 00:11",
                        "user",
                        "I see Dr. Smith every two weeks.",
                    ),
                    TurnInput(
                        "synthetic-v2-correction:2",
                        "s2",
                        "2026/08/28 (Fri) 00:12",
                        "user",
                        "Actually, I now see Dr. Smith every week.",
                    ),
                ),
            ),
        ),
        (
            "unique_related_keys",
            HistoryInput(
                "synthetic-v2-related",
                (
                    TurnInput(
                        "synthetic-v2-related:1",
                        "s1",
                        "2026/08/28 (Fri) 00:13",
                        "user",
                        (
                            "My camera bag contains my old 18-55mm kit lens and "
                            "my current 50mm prime lens."
                        ),
                    ),
                ),
            ),
        ),
    )


def _generate_v2(
    client: OllamaCloudClient,
    history: HistoryInput,
) -> tuple[ExtractionBundleV2, dict]:
    try:
        telemetry = client.generate(
            MODEL,
            build_extraction_prompt_v2(history),
            temperature=0.0,
            max_tokens=2048,
            seed=SEED,
        )
    except TransportFailure as exc:
        bundle = error_bundle_v2(history, type(exc).__name__)
        return bundle, {
            "question_id": history.question_id,
            "error_type": type(exc).__name__,
        }
    measurement = telemetry.cr_logprob
    bundle = parse_extraction_response_v2(
        history,
        telemetry.text,
        model=telemetry.model,
        temperature=0.0,
        seed=SEED,
        cr_logprob=measurement.value,
        cr_status=measurement.status,
        token_count=measurement.token_count,
    )
    return bundle, {
        "question_id": history.question_id,
        "telemetry": telemetry.to_dict(),
        "bundle": bundle.to_dict(),
    }


def _capability_checks(bundles: dict[str, ExtractionBundleV2]) -> dict[str, bool]:
    multifact = bundles["multifact"]
    correction = bundles["correction"]
    related = bundles["unique_related_keys"]
    related_values = [observation.value for observation in related.observations]
    related_is_composite = (
        len(related_values) == 1
        and "18-55mm" in related_values[0]
        and "50mm" in related_values[0]
    )
    related_has_distinct_keys = (
        len(related.observations) >= 2
        and len({observation.slot_key for observation in related.observations})
        == len(related.observations)
    )
    return {
        "all_bundles_valid": all(bundle.valid for bundle in bundles.values()),
        "multifact_observation_count": len(multifact.observations) >= 2,
        "correction_strength_present": any(
            observation.strength == "correction"
            for observation in correction.observations
        ),
        "related_values_respect_slot_policy": (
            related_is_composite or related_has_distinct_keys
        ),
    }


def run_v2_preflight(
    output: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] = OllamaCloudClient,
    credentials_required: bool = True,
) -> dict:
    require_cloud_authorization(authorized)
    if authorized_max_requests != V2_PREFLIGHT_REQUESTS:
        raise PermissionError(
            f"V2 preflight requires an exact authorization cap of {V2_PREFLIGHT_REQUESTS}"
        )
    if credentials_required:
        require_ollama_cloud_credentials()
    artifact = output / "v2_preflight.json"
    if artifact.exists():
        raise FileExistsError(f"refusing to repeat an existing V2 preflight: {output}")

    budget = RequestBudget(max_requests=V2_PREFLIGHT_REQUESTS, max_retries=0)
    client = ollama_factory(budget)
    bundles: dict[str, ExtractionBundleV2] = {}
    raw: list[dict] = []
    for name, history in _scenarios():
        bundle, generation = _generate_v2(client, history)
        bundles[name] = bundle
        raw.append({"scenario": name, **generation})
    checks = _capability_checks(bundles)
    result = {
        "protocol": V2_PREFLIGHT_PROTOCOL,
        "prompt_version": PROMPT_VERSION,
        "model": MODEL,
        "seed": SEED,
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "passed": all(checks.values()),
        "checks": checks,
        "bundles": {name: bundle.to_dict() for name, bundle in bundles.items()},
        "raw_generations": raw,
        "note": (
            "synthetic extraction-v2 capability only; no LongMemEval row, "
            "future question, gold answer, reader, or judge was used"
        ),
    }
    _write_new_json(artifact, result)
    return result
