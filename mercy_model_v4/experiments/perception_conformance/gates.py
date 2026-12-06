"""Authorized Desktop preflight and independent heldout gate for perception v5."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from experiments.boundary_judge.ollama_telemetry import parse_generation_response
from experiments.longmemeval_ku.arms_v2 import observations_v2_to_bytes
from experiments.longmemeval_ku.client import (
    OLLAMA_DESKTOP_TRANSPORT,
    OllamaCloudClient,
    RequestBudget,
    TransportFailure,
    accepted_model_identities,
    build_ollama_client,
    model_identity_match,
    require_cloud_authorization,
)
from experiments.longmemeval_ku.exploratory import _source_hash
from experiments.longmemeval_ku.extract import MODEL, SEED
from experiments.longmemeval_ku.extract_v2 import compute_bundle_cs_v2, compute_turn_stability_v2
from experiments.longmemeval_ku.run import _write_new_json
from experiments.longmemeval_ku.schema import ExtractionBundleV2, TurnInput
from mercy_v4.perception import canonical_key

from .corpus import load_cases
from .extract_v5 import (
    EXTRACT_MAX_TOKENS,
    PROMPT_VERSION,
    build_extraction_prompt_v5,
    error_bundle_v5,
    parse_extraction_response_v5,
)
from .schema import KnownSlot, SessionCase

ARTIFACT_VERSION = "mercy-perception-conformance-v1"
PREFLIGHT_PROTOCOL = "mercy-perception-v5-preflight-v1"
GATE_PROTOCOL = "mercy-perception-v5-heldout-gate-v1"
PREFLIGHT_REQUESTS = 5
GATE_PRIMARY_REQUESTS = 60
GATE_DIAGNOSTIC_REQUESTS = 30
GATE_MAX_RETRIES = 10
GATE_MAX_REQUESTS = 100
CORPUS_MANIFEST_SHA256 = "161ef70df67f9383356527d1be807b8eb0e6eb1bc830433aaed7244b006a2f17"
HELDOUT_SHA256 = "13fc625126defebd8a2b35ccb89bac3205a6711c13e025fe0f8f2a4cb8d218eb"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _padding(size: int) -> str:
    sentence = "This is neutral formatting context and states no durable personal fact. "
    return (sentence * (size // len(sentence) + 1))[:size]


def _synthetic_case(
    name: str,
    facts: dict[int, str],
    *,
    known: tuple[KnownSlot, ...] = (),
    target_chars: int = 8_000,
) -> SessionCase:
    turns: list[TurnInput] = []
    per_turn = target_chars // 12
    for index in range(12):
        prefix = facts.get(index, "")
        turns.append(
            TurnInput(
                turn_id=f"{name}:{index}",
                session_id=name,
                timestamp=f"2026/09/01 (Tue) 09:{index:02d}",
                role="user" if index % 2 == 0 else "assistant",
                content=prefix + _padding(max(1, per_turn - len(prefix))),
            )
        )
    return SessionCase(name, "development", "synthetic", tuple(turns), known, (), ())


def _preflight_cases() -> tuple[tuple[str, SessionCase], ...]:
    sparse = _synthetic_case("v5-sparse", {2: "My desk plant is a fern. "})
    multi = _synthetic_case(
        "v5-multi",
        {4: "My camera bag has a 50mm prime lens. I store it in the hall closet. "},
        target_chars=14_000,
    )
    correction = _synthetic_case(
        "v5-correction",
        {6: "Actually, my garden visit cadence is every week. "},
        known=(KnownSlot("user", canonical_key("garden visit cadence"), "garden visit cadence"),),
        target_chars=18_000,
    )
    negative = _synthetic_case("v5-negative", {}, target_chars=23_000)
    return (
        ("sparse_a", sparse),
        ("sparse_repeat", sparse),
        ("multi_fact", multi),
        ("known_slot_correction", correction),
        ("dense_negative", negative),
    )


def _generate(
    client: OllamaCloudClient,
    case: SessionCase,
    *,
    temperature: float,
    seed: int,
) -> tuple[ExtractionBundleV2, dict]:
    try:
        telemetry = client.generate(
            MODEL,
            build_extraction_prompt_v5(case),
            temperature=temperature,
            max_tokens=EXTRACT_MAX_TOKENS,
            seed=seed,
        )
    except TransportFailure as exc:
        bundle = error_bundle_v5(
            case,
            type(exc).__name__,
            temperature=temperature,
            seed=seed,
        )
        return bundle, {"case_id": case.case_id, "error_type": type(exc).__name__}
    measurement = telemetry.cr_logprob
    bundle, diagnostics = parse_extraction_response_v5(
        case,
        telemetry.text,
        model=telemetry.model,
        temperature=temperature,
        seed=seed,
        cr_logprob=measurement.value,
        cr_status=measurement.status,
        token_count=measurement.token_count,
        completion_reason=telemetry.completion_reason,
    )
    return bundle, {
        "case_id": case.case_id,
        "telemetry": telemetry.to_dict(),
        "bundle": bundle.to_dict(),
        "diagnostics": diagnostics.to_dict(),
    }


def _identity_ok(bundle: ExtractionBundleV2) -> bool:
    return model_identity_match(MODEL, bundle.model, transport=OLLAMA_DESKTOP_TRANSPORT) is not None


def run_v5_preflight(
    output: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    client_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
) -> dict:
    require_cloud_authorization(authorized)
    if authorized_max_requests != PREFLIGHT_REQUESTS:
        raise PermissionError("perception v5 preflight requires exactly five requests")
    artifact = output / "perception_v5_preflight.json"
    if artifact.exists():
        raise FileExistsError("refusing to rerun an existing perception v5 preflight")
    budget = RequestBudget(PREFLIGHT_REQUESTS, 0)
    client = client_factory(budget) if client_factory else build_ollama_client(
        budget, transport=OLLAMA_DESKTOP_TRANSPORT
    )
    bundles: dict[str, ExtractionBundleV2] = {}
    raw: list[dict] = []
    for name, case in _preflight_cases():
        bundle, receipt = _generate(client, case, temperature=0.0, seed=SEED)
        bundles[name] = bundle
        raw.append({"scenario": name, **receipt})
    sparse = bundles["sparse_a"]
    checks = {
        "all_bundles_valid": all(bundle.valid for bundle in bundles.values()),
        "repeat_signature_matches": sparse.canonical_signature
        == bundles["sparse_repeat"].canonical_signature,
        "sparse_expected": any(
            observation.slot_key == canonical_key("desk plant")
            and canonical_key(observation.value) == canonical_key("a fern")
            for observation in sparse.observations
        ),
        "multi_fact_expected": len(bundles["multi_fact"].observations) >= 2,
        "known_slot_reused": any(
            observation.display_key == "garden visit cadence"
            and observation.strength == "correction"
            for observation in bundles["known_slot_correction"].observations
        ),
        "negative_has_no_writes": not bundles["dense_negative"].observations,
        "all_values_grounded": all(
            observation.value == observation.source_span
            for bundle in bundles.values()
            for observation in bundle.observations
        ),
        "all_completions_stop": all(
            row.get("telemetry", {}).get("completion_reason") == "stop" for row in raw
        ),
        "all_models_match": all(_identity_ok(bundle) for bundle in bundles.values()),
    }
    result = {
        "artifact_version": ARTIFACT_VERSION,
        "protocol": PREFLIGHT_PROTOCOL,
        "prompt_version": PROMPT_VERSION,
        "requested_model": MODEL,
        "observed_models": sorted({bundle.model for bundle in bundles.values()}),
        "transport": OLLAMA_DESKTOP_TRANSPORT,
        "accepted_model_identities": list(
            accepted_model_identities(MODEL, transport=OLLAMA_DESKTOP_TRANSPORT)
        ),
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v5),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v5),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "telemetry_parser_sha256": _source_hash(parse_generation_response),
        "checks": checks,
        "passed": all(checks.values()),
        "raw_generations": raw,
        "note": "synthetic independent perception gate; no LongMemEval or gold input used",
    }
    _write_new_json(artifact, result)
    return result


def _verify_preflight(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError("perception v5 heldout gate requires a preflight artifact")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("artifact_version") != ARTIFACT_VERSION or data.get("protocol") != PREFLIGHT_PROTOCOL:
        raise ValueError("unexpected perception v5 preflight artifact")
    if data.get("passed") is not True or not all(data.get("checks", {}).values()):
        raise PermissionError("perception v5 preflight did not pass")
    expected = {
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v5),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v5),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "telemetry_parser_sha256": _source_hash(parse_generation_response),
    }
    if any(data.get(key) != value for key, value in expected.items()):
        raise ValueError("perception v5 implementation changed after preflight")
    return _sha256(path)


def _predicted_facts(case: SessionCase, bundle: ExtractionBundleV2) -> set[tuple]:
    turn_indexes = {turn.turn_id: index for index, turn in enumerate(case.turns)}
    return {
        (
            turn_indexes[observation.turn_id],
            observation.subject,
            observation.slot_key,
            canonical_key(observation.value),
            observation.strength,
        )
        for observation in bundle.observations
    }


def _gold_facts(case: SessionCase) -> set[tuple]:
    return {
        (
            fact.turn,
            fact.subject,
            fact.slot_key,
            canonical_key(fact.value),
            fact.strength,
        )
        for fact in case.gold
    }


def run_v5_heldout_gate(
    corpus_dir: Path,
    output: Path,
    preflight_artifact: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    client_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
) -> dict:
    require_cloud_authorization(authorized)
    if authorized_max_requests != GATE_MAX_REQUESTS:
        raise PermissionError("perception v5 heldout gate requires exactly 100 maximum requests")
    artifact = output / "perception_v5_gate.json"
    if artifact.exists():
        raise FileExistsError("refusing to rerun an existing perception v5 heldout gate")
    manifest_path = corpus_dir / "manifest.json"
    heldout_path = corpus_dir / "heldout.jsonl"
    if _sha256(manifest_path) != CORPUS_MANIFEST_SHA256 or _sha256(heldout_path) != HELDOUT_SHA256:
        raise ValueError("perception v5 corpus hash mismatch")
    preflight_hash = _verify_preflight(preflight_artifact)
    cases = load_cases(heldout_path)
    if len(cases) != GATE_PRIMARY_REQUESTS or any(case.split != "heldout" for case in cases):
        raise ValueError("unexpected perception v5 heldout corpus")
    diagnostic_ids = {
        case.case_id
        for case in sorted(cases, key=lambda item: hashlib.sha256(item.case_id.encode()).hexdigest())[:10]
    }
    budget = RequestBudget(GATE_MAX_REQUESTS, GATE_MAX_RETRIES)
    client = client_factory(budget) if client_factory else build_ollama_client(
        budget, transport=OLLAMA_DESKTOP_TRANSPORT
    )
    primary: dict[str, ExtractionBundleV2] = {}
    diagnostics: dict[str, list[ExtractionBundleV2]] = {}
    raw: list[dict] = []
    for case in cases:
        bundle, receipt = _generate(client, case, temperature=0.0, seed=SEED)
        primary[case.case_id] = bundle
        raw.append(receipt)
        if case.case_id in diagnostic_ids:
            diagnostics[case.case_id] = [bundle]
            for offset in range(1, 4):
                sample, sample_receipt = _generate(
                    client,
                    case,
                    temperature=0.7,
                    seed=SEED + offset,
                )
                diagnostics[case.case_id].append(sample)
                raw.append(sample_receipt)

    true_positive = false_positive = false_negative = 0
    multi_true = multi_found = 0
    correction_reuse = 0
    negative_writes = 0
    all_grounded = True
    for case in cases:
        bundle = primary[case.case_id]
        predicted = _predicted_facts(case, bundle)
        gold = _gold_facts(case)
        true_positive += len(predicted & gold)
        false_positive += len(predicted - gold)
        false_negative += len(gold - predicted)
        all_grounded &= all(
            observation.value == observation.source_span for observation in bundle.observations
        )
        if case.category == "multi_fact":
            multi_true += len(gold)
            multi_found += len(predicted & gold)
        if case.category == "correction":
            expected = case.known_slots[0]
            correction_reuse += int(
                any(
                    observation.slot_key == expected.slot_key
                    and observation.display_key == expected.display_key
                    and observation.strength == "correction"
                    for observation in bundle.observations
                )
            )
        if case.category == "negative":
            negative_writes += len(bundle.observations)

    precision = true_positive / max(1, true_positive + false_positive)
    recall = true_positive / max(1, true_positive + false_negative)
    multi_recall = multi_found / max(1, multi_true)
    cs_results = [compute_bundle_cs_v2(bundles) for bundles in diagnostics.values()]
    turn_results = [compute_turn_stability_v2(bundles) for bundles in diagnostics.values()]
    stable_count = sum(result.cs >= 0.60 for result in cs_results)
    mean_turn_cs = sum(result.mean_cs for result in turn_results) / len(turn_results)
    completion_stop = all(
        row.get("telemetry", {}).get("completion_reason") == "stop" for row in raw
    )
    models_match = all(_identity_ok(bundle) for bundle in primary.values()) and all(
        _identity_ok(bundle) for bundles in diagnostics.values() for bundle in bundles
    )
    checks = {
        "primary_valid_at_least_58": sum(bundle.valid for bundle in primary.values()) >= 58,
        "negative_false_writes_zero": negative_writes == 0,
        "precision_at_least_0_90": precision >= 0.90,
        "recall_at_least_0_85": recall >= 0.85,
        "multi_fact_recall_at_least_0_85": multi_recall >= 0.85,
        "known_slot_reuse_at_least_11": correction_reuse >= 11,
        "all_values_source_grounded": all_grounded,
        "stable_cases_at_least_7": stable_count >= 7,
        "mean_turn_cs_at_least_0_90": mean_turn_cs >= 0.90,
        "all_completions_stop": completion_stop,
        "all_models_match": models_match,
        "request_accounting": budget.requests == 90 + budget.retries,
    }
    result = {
        "artifact_version": ARTIFACT_VERSION,
        "protocol": GATE_PROTOCOL,
        "prompt_version": PROMPT_VERSION,
        "passed": all(checks.values()),
        "checks": checks,
        "metrics": {
            "primary_valid": sum(bundle.valid for bundle in primary.values()),
            "negative_false_writes": negative_writes,
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "precision": precision,
            "recall": recall,
            "multi_fact_recall": multi_recall,
            "known_slot_reuse": correction_reuse,
            "stable_diagnostic_cases": stable_count,
            "mean_turn_cs": mean_turn_cs,
        },
        "requested_model": MODEL,
        "observed_models": sorted(
            {bundle.model for bundle in primary.values()}
            | {bundle.model for bundles in diagnostics.values() for bundle in bundles}
        ),
        "transport": OLLAMA_DESKTOP_TRANSPORT,
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "preflight_artifact_sha256": preflight_hash,
        "corpus_manifest_sha256": CORPUS_MANIFEST_SHA256,
        "heldout_sha256": HELDOUT_SHA256,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v5),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v5),
        "primary_bundles": [primary[case.case_id].to_dict() for case in cases],
        "diagnostic_case_ids": sorted(diagnostic_ids),
        "diagnostics": {
            case_id: [bundle.to_dict() for bundle in bundles]
            for case_id, bundles in sorted(diagnostics.items())
        },
        "raw_generations": raw,
        "note": "independent heldout perception gate; no LongMemEval input used",
    }
    _write_new_json(artifact, result)
    return result
