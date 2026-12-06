"""Versioned compact-extraction stages for the Ollama exploratory KU workflow."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from experiments.boundary_judge.ollama_telemetry import parse_generation_response

from .arms_v2 import (
    apply_lww_v2,
    apply_mercy_v2,
    observations_v2_to_bytes,
    reader_memory_json_v2,
)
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
from .evaluate import ARMS, score_exploratory_run, write_frozen_jsonl
from .exploratory import (
    DIVERGENCE_FLOOR,
    EVALUATOR_PROTOCOL,
    GLOBAL_MAX_RETRIES,
    STAGE_A_SUCCESSFUL_REQUESTS,
    STAGE_B_SUCCESSFUL_REQUESTS,
    _cs_bin,
    _generate_exploratory_label,
    _read_jsonl,
    _render_exploratory_report,
    _sha256_file,
    _source_hash,
    _verify_file,
    _verify_marker,
    _write_frozen_json,
    _write_frozen_text,
    required_stage_b_authorization,
)
from .exploratory_v2 import memory_audit_v2
from .extract import MODEL, SEED
from .extract_v2 import compute_bundle_cs_v2, compute_turn_stability_v2
from .extract_v4 import (
    EXTRACT_MAX_TOKENS,
    PROMPT_VERSION,
    build_extraction_prompt_v4,
    error_bundle_v4,
    extraction_diagnostics_v4,
    parse_extraction_response_v4,
)
from .judge import official_prompt
from .preflight_v4 import V4_PREFLIGHT_PROTOCOL, V4_PREFLIGHT_REQUESTS
from .prepare import SUBSET_SHA256, diagnostic_panel_ids, history_from_row
from .run import (
    ANSWER_PROMPT_VERSION,
    HISTORICAL_DISCLOSURE,
    _generate_answer,
    _write_local_jsonl,
    build_answer_prompt,
    load_subset,
    raw_evidence,
)
from .schema import ExtractionBundleV2, HistoryInput, bundle_v2_from_dict

ARTIFACT_VERSION_V4 = "longmemeval-ku-ollama-exploratory-v4"
PRIOR_CAPABILITY_REQUESTS_V4 = 24
PRIOR_INVALID_V2_STAGE_A_REQUESTS = 138


def _stage_a_status_v4(valid: bool, divergences: int) -> tuple[str, str, bool]:
    if not valid:
        return "INVALID", "INVALID", False
    if divergences < DIVERGENCE_FLOOR:
        return "MECHANISM_NOT_EXERCISED", "MECHANISM_NOT_EXERCISED", False
    return "STAGE_A_READY", "PENDING", True


def _verify_v4_preflight(path: Path, *, transport: str) -> str:
    validate_ollama_transport(transport)
    if transport != OLLAMA_DESKTOP_TRANSPORT:
        raise PermissionError("V4 is frozen to the signed-in Ollama Desktop transport")
    if not path.is_file():
        raise FileNotFoundError("V4 Stage A requires a preflight artifact")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("protocol") != V4_PREFLIGHT_PROTOCOL:
        raise ValueError("unexpected V4 preflight protocol")
    if data.get("prompt_version") != PROMPT_VERSION:
        raise ValueError("V4 preflight prompt identity mismatch")
    if data.get("model") != MODEL:
        raise ValueError("V4 preflight model identity mismatch")
    if data.get("requested_model") != MODEL:
        raise ValueError("V4 preflight requested model identity mismatch")
    if data.get("transport") != transport:
        raise ValueError("V4 preflight transport mismatch")
    if data.get("absent_index_policy") != "implicit_abstention_no_write":
        raise ValueError("V4 preflight absent-index policy mismatch")
    expected_identities = list(
        accepted_model_identities(MODEL, transport=transport)
    )
    if data.get("accepted_model_identities") != expected_identities:
        raise ValueError("V4 preflight accepted identity policy mismatch")
    observed_models = data.get("observed_models")
    if not isinstance(observed_models, list) or not observed_models:
        raise ValueError("V4 preflight observed model identities are missing")
    expected_match_modes = sorted(
        {
            match
            for observed in observed_models
            if isinstance(observed, str)
            and (match := model_identity_match(MODEL, observed, transport=transport))
            is not None
        }
    )
    if len(expected_match_modes) == 0 or len(observed_models) != sum(
        isinstance(observed, str)
        and model_identity_match(MODEL, observed, transport=transport) is not None
        for observed in observed_models
    ):
        raise ValueError("V4 preflight returned a disallowed model identity")
    if data.get("model_identity_match_modes") != expected_match_modes:
        raise ValueError("V4 preflight model identity policy mismatch")
    if data.get("requests") != V4_PREFLIGHT_REQUESTS or data.get("retries") != 0:
        raise ValueError("V4 preflight request accounting mismatch")
    checks = data.get("checks")
    if data.get("passed") is not True or not isinstance(checks, dict):
        raise PermissionError("V4 Stage A requires a passing preflight")
    if not checks or not all(value is True for value in checks.values()):
        raise PermissionError("V4 preflight checks are incomplete")
    source_fields = {
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v4),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v4),
        "extraction_diagnostics_sha256": _source_hash(extraction_diagnostics_v4),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "telemetry_parser_sha256": _source_hash(parse_generation_response),
        "identity_policy_sha256": _source_hash(model_identity_match),
        "accepted_identities_sha256": _source_hash(accepted_model_identities),
        "transport_builder_sha256": _source_hash(build_ollama_client),
    }
    for field, expected in source_fields.items():
        if data.get(field) != expected:
            raise ValueError(f"V4 preflight implementation mismatch: {field}")
    return _sha256_file(path)


def _generate_bundle_v4(
    client: OllamaCloudClient,
    history: HistoryInput,
    *,
    temperature: float,
    seed: int,
) -> tuple[ExtractionBundleV2, dict]:
    try:
        telemetry = client.generate(
            MODEL,
            build_extraction_prompt_v4(history),
            temperature=temperature,
            max_tokens=EXTRACT_MAX_TOKENS,
            seed=seed,
        )
    except TransportFailure as exc:
        bundle = error_bundle_v4(
            history,
            type(exc).__name__,
            temperature=temperature,
            seed=seed,
        )
        diagnostics = extraction_diagnostics_v4(history, "", bundle)
        return bundle, {
            "question_id": history.question_id,
            "error_type": type(exc).__name__,
            "extraction_diagnostics": diagnostics.to_dict(),
        }
    measurement = telemetry.cr_logprob
    bundle = parse_extraction_response_v4(
        history,
        telemetry.text,
        model=telemetry.model,
        temperature=temperature,
        seed=seed,
        cr_logprob=measurement.value,
        cr_status=measurement.status,
        token_count=measurement.token_count,
        completion_reason=telemetry.completion_reason,
    )
    diagnostics = extraction_diagnostics_v4(history, telemetry.text, bundle)
    return bundle, {
        "question_id": history.question_id,
        "seed": seed,
        "temperature": temperature,
        "telemetry": telemetry.to_dict(),
        "bundle": bundle.to_dict(),
        "extraction_diagnostics": diagnostics.to_dict(),
    }


def run_ollama_v4_stage_a(
    subset_path: Path,
    output: Path,
    preflight_artifact: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
    transport: str = OLLAMA_DESKTOP_TRANSPORT,
) -> dict:
    """Freeze compact extraction and gate continuation on internal memory state."""
    require_cloud_authorization(authorized)
    validate_ollama_transport(transport)
    if transport != OLLAMA_DESKTOP_TRANSPORT:
        raise PermissionError("V4 is frozen to the signed-in Ollama Desktop transport")
    required_cap = STAGE_A_SUCCESSFUL_REQUESTS + GLOBAL_MAX_RETRIES
    if authorized_max_requests != required_cap:
        raise PermissionError(
            f"V4 Stage A requires an exact authorization cap of {required_cap}"
        )
    preflight_hash = _verify_v4_preflight(preflight_artifact, transport=transport)
    if (output / "stage_a_manifest.json").exists():
        raise FileExistsError(f"refusing to rerun an existing V4 Stage A: {output}")

    source_rows = load_subset(subset_path)
    histories = {
        str(row["question_id"]): history_from_row(row)
        for row in source_rows
    }
    question_ids = tuple(str(row["question_id"]) for row in source_rows)
    panel = diagnostic_panel_ids(source_rows)
    del source_rows

    budget = RequestBudget(
        max_requests=authorized_max_requests,
        max_retries=GLOBAL_MAX_RETRIES,
    )
    client = (
        ollama_factory(budget)
        if ollama_factory is not None
        else build_ollama_client(budget, transport=transport)
    )
    primary: dict[str, ExtractionBundleV2] = {}
    diagnostics: dict[str, list[ExtractionBundleV2]] = {}
    raw_extractions: list[dict] = []
    panel_set = set(panel)
    for question_id in question_ids:
        bundle, raw = _generate_bundle_v4(
            client,
            histories[question_id],
            temperature=0.0,
            seed=SEED,
        )
        primary[question_id] = bundle
        raw_extractions.append(raw)
        if question_id in panel_set:
            diagnostics[question_id] = [bundle]
            for offset in range(1, 4):
                sample, sample_raw = _generate_bundle_v4(
                    client,
                    histories[question_id],
                    temperature=0.7,
                    seed=SEED + offset,
                )
                diagnostics[question_id].append(sample)
                raw_extractions.append(sample_raw)

    _write_local_jsonl(output / "raw_extractions.jsonl", raw_extractions)
    primary_rows = [primary[question_id].to_dict() for question_id in sorted(primary)]
    primary_hash = write_frozen_jsonl(output / "primary_extractions.jsonl", primary_rows)
    stability_rows = []
    for question_id, bundles in sorted(diagnostics.items()):
        stability_rows.append(
            {
                "question_id": question_id,
                **compute_bundle_cs_v2(bundles).to_dict(),
                "turn_stability": compute_turn_stability_v2(bundles).to_dict(),
                "primary_cr_logprob": bundles[0].cr_logprob,
                "primary_cr_status": bundles[0].cr_status,
            }
        )
    stability_hash = write_frozen_jsonl(
        output / "stability_diagnostics.jsonl",
        stability_rows,
    )
    memory_rows, memory_divergences = memory_audit_v2(primary)
    memory_hash = write_frozen_jsonl(output / "memory_audit.jsonl", memory_rows)

    primary_failures = sum(not bundle.valid for bundle in primary.values())
    transport_failures = sum("error_type" in row for row in raw_extractions)
    extraction_totals = {
        key: sum(
            int(row.get("extraction_diagnostics", {}).get(key, 0))
            for row in raw_extractions
        )
        for key in (
            "fact_candidate_count",
            "compiled_fact_count",
            "referenced_turn_count",
            "implicit_abstention_count",
            "malformed_turn_count",
            "global_bundle_failure",
        )
    }
    validity_failures: list[str] = []
    if primary_failures > 2:
        validity_failures.append(f"primary_extraction_failures={primary_failures}>2")
    if budget.requests != STAGE_A_SUCCESSFUL_REQUESTS + budget.retries:
        validity_failures.append(
            "request_count="
            f"{budget.requests},expected={STAGE_A_SUCCESSFUL_REQUESTS}+retries"
        )
    capability, mechanism, continuation_allowed = _stage_a_status_v4(
        not validity_failures,
        memory_divergences,
    )
    cr_status_counts: dict[str, int] = {}
    for bundle in primary.values():
        cr_status_counts[bundle.cr_status] = cr_status_counts.get(bundle.cr_status, 0) + 1
    cs_bins = dict.fromkeys(("0.00-0.24", "0.25-0.59", "0.60-0.99", "1.00"), 0)
    for row in stability_rows:
        cs_bins[_cs_bin(float(row["cs"]))] += 1

    completion_reason_counts: dict[str, int] = {}
    prompt_token_count_available = 0
    generated_token_count_available = 0
    for row in raw_extractions:
        telemetry = row.get("telemetry")
        if not isinstance(telemetry, dict):
            continue
        reason = telemetry.get("completion_reason")
        label = reason if isinstance(reason, str) else "unavailable"
        completion_reason_counts[label] = completion_reason_counts.get(label, 0) + 1
        prompt_token_count_available += int(telemetry.get("prompt_token_count") is not None)
        generated_token_count_available += int(
            telemetry.get("generated_token_count") is not None
        )

    manifest = {
        "artifact_version": ARTIFACT_VERSION_V4,
        "stage": "A",
        "capability_status": capability,
        "mechanism_verdict": mechanism,
        "continuation_allowed": continuation_allowed,
        "dataset_sha256": SUBSET_SHA256,
        "extractor_model": MODEL,
        "requested_model": MODEL,
        "observed_extractor_models": sorted(
            {bundle.model for bundle in primary.values()}
            | {
                bundle.model
                for bundles in diagnostics.values()
                for bundle in bundles
            }
        ),
        "transport": transport,
        "accepted_model_identities": list(
            accepted_model_identities(MODEL, transport=transport)
        ),
        "extract_prompt_version": PROMPT_VERSION,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v4),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v4),
        "extraction_diagnostics_sha256": _source_hash(extraction_diagnostics_v4),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "identity_policy_sha256": _source_hash(model_identity_match),
        "accepted_identities_sha256": _source_hash(accepted_model_identities),
        "transport_builder_sha256": _source_hash(build_ollama_client),
        "preflight_artifact_sha256": preflight_hash,
        "seed": SEED,
        "extract_max_tokens": EXTRACT_MAX_TOKENS,
        "diagnostic_question_ids": list(panel),
        "k": 4,
        "cs_floor": 0.60,
        "row_count": len(question_ids),
        "memory_divergence_basis": "internal_subject_slot_key_value",
        "memory_divergence_floor": DIVERGENCE_FLOOR,
        "memory_divergences": memory_divergences,
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "global_retry_limit": GLOBAL_MAX_RETRIES,
        "prior_capability_requests": PRIOR_CAPABILITY_REQUESTS_V4,
        "prior_invalid_v2_stage_a_requests": PRIOR_INVALID_V2_STAGE_A_REQUESTS,
        "primary_extraction_failures": primary_failures,
        "transport_failures": transport_failures,
        "extraction_diagnostics": extraction_totals,
        "absent_index_policy": "implicit_abstention_no_write",
        "completion_reason_counts": completion_reason_counts,
        "prompt_token_count_available": prompt_token_count_available,
        "generated_token_count_available": generated_token_count_available,
        "cr_status_counts": cr_status_counts,
        "cs_bins": cs_bins,
        "validity_failures": validity_failures,
        "primary_extractions_sha256": primary_hash,
        "stability_diagnostics_sha256": stability_hash,
        "memory_audit_sha256": memory_hash,
        "raw_extractions_sha256": _sha256_file(output / "raw_extractions.jsonl"),
        "historical_disclosure": HISTORICAL_DISCLOSURE,
    }
    manifest_hash = _write_frozen_json(output / "stage_a_manifest.json", manifest)
    if continuation_allowed:
        _write_frozen_json(
            output / "stage_a_continuation.json",
            {
                "artifact_version": ARTIFACT_VERSION_V4,
                "stage_a_manifest_sha256": manifest_hash,
                "dataset_sha256": SUBSET_SHA256,
                "model": MODEL,
                "transport": transport,
                "memory_divergences": memory_divergences,
                "minimum_divergences": DIVERGENCE_FLOOR,
                "remaining_retries": GLOBAL_MAX_RETRIES - budget.retries,
            },
        )
    return manifest


def load_verified_v4_stage_a(
    output: Path,
) -> tuple[dict, dict[str, ExtractionBundleV2]]:
    manifest_path = output / "stage_a_manifest.json"
    continuation_path = output / "stage_a_continuation.json"
    if not manifest_path.is_file() or not continuation_path.is_file():
        raise PermissionError("V4 Stage B requires a completed continuation manifest")
    manifest_marker_hash = _verify_marker(manifest_path)
    _verify_marker(continuation_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    continuation = json.loads(continuation_path.read_text(encoding="utf-8"))
    manifest_hash = _sha256_file(manifest_path)
    if manifest_marker_hash != manifest_hash:
        raise ValueError("V4 Stage A manifest hash marker mismatch")
    if continuation.get("stage_a_manifest_sha256") != manifest_hash:
        raise ValueError("V4 Stage A manifest does not match its continuation")
    if manifest.get("artifact_version") != ARTIFACT_VERSION_V4:
        raise ValueError("unsupported V4 Stage A artifact version")
    if continuation.get("artifact_version") != ARTIFACT_VERSION_V4:
        raise ValueError("unsupported V4 continuation artifact version")
    if not manifest.get("continuation_allowed") or manifest.get("validity_failures"):
        raise PermissionError("V4 Stage A did not authorize continuation")
    if manifest.get("dataset_sha256") != SUBSET_SHA256:
        raise ValueError("V4 Stage A dataset identity mismatch")
    if manifest.get("extractor_model") != MODEL:
        raise ValueError("V4 Stage A model identity mismatch")
    if continuation.get("dataset_sha256") != SUBSET_SHA256:
        raise ValueError("V4 continuation dataset identity mismatch")
    if continuation.get("model") != MODEL:
        raise ValueError("V4 continuation model identity mismatch")
    transport = manifest.get("transport")
    if not isinstance(transport, str):
        raise ValueError("V4 Stage A transport is missing")
    validate_ollama_transport(transport)
    if transport != OLLAMA_DESKTOP_TRANSPORT:
        raise ValueError("V4 Stage A used a non-Desktop transport")
    if continuation.get("transport") != transport:
        raise ValueError("V4 continuation transport mismatch")
    if manifest.get("accepted_model_identities") != list(
        accepted_model_identities(MODEL, transport=transport)
    ):
        raise ValueError("V4 Stage A accepted identity policy mismatch")
    observed_models = manifest.get("observed_extractor_models")
    if not isinstance(observed_models, list) or not observed_models:
        raise ValueError("V4 Stage A observed model identities are missing")
    if any(
        not isinstance(observed, str)
        or model_identity_match(MODEL, observed, transport=transport) is None
        for observed in observed_models
    ):
        raise ValueError("V4 Stage A contains a disallowed model identity")
    if manifest.get("extract_prompt_version") != PROMPT_VERSION:
        raise ValueError("V4 Stage A prompt identity mismatch")
    if manifest.get("absent_index_policy") != "implicit_abstention_no_write":
        raise ValueError("V4 Stage A absent-index policy mismatch")
    if not isinstance(manifest.get("extraction_diagnostics"), dict):
        raise ValueError("V4 Stage A extraction diagnostics are missing")
    if manifest.get("memory_divergence_basis") != "internal_subject_slot_key_value":
        raise ValueError("V4 Stage A divergence basis mismatch")
    if int(manifest.get("memory_divergence_floor", -1)) != DIVERGENCE_FLOOR:
        raise ValueError("V4 Stage A divergence floor mismatch")
    if int(manifest.get("row_count", -1)) != 78:
        raise ValueError("V4 Stage A row count mismatch")
    expected_remaining = GLOBAL_MAX_RETRIES - int(manifest.get("retries", -1))
    if continuation.get("remaining_retries") != expected_remaining:
        raise ValueError("V4 continuation retry allowance mismatch")
    source_fields = {
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v4),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v4),
        "extraction_diagnostics_sha256": _source_hash(extraction_diagnostics_v4),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "identity_policy_sha256": _source_hash(model_identity_match),
        "accepted_identities_sha256": _source_hash(accepted_model_identities),
        "transport_builder_sha256": _source_hash(build_ollama_client),
    }
    for field, expected in source_fields.items():
        if manifest.get(field) != expected:
            raise ValueError(f"V4 Stage A implementation identity mismatch: {field}")
    artifact_fields = {
        "primary_extractions.jsonl": "primary_extractions_sha256",
        "stability_diagnostics.jsonl": "stability_diagnostics_sha256",
        "memory_audit.jsonl": "memory_audit_sha256",
    }
    for filename, field in artifact_fields.items():
        marker_hash = _verify_marker(output / filename)
        if marker_hash != str(manifest[field]):
            raise ValueError(f"V4 Stage A manifest hash mismatch: {filename}")
    _verify_file(output / "raw_extractions.jsonl", str(manifest["raw_extractions_sha256"]))
    primary_rows = _read_jsonl(output / "primary_extractions.jsonl")
    primary = {
        str(row["question_id"]): bundle_v2_from_dict(row)
        for row in primary_rows
    }
    if len(primary) != 78:
        raise ValueError("V4 Stage A must contain exactly 78 primary bundles")
    recomputed_memory, divergences = memory_audit_v2(primary)
    stored_memory = _read_jsonl(output / "memory_audit.jsonl")
    if recomputed_memory != stored_memory or divergences != manifest["memory_divergences"]:
        raise ValueError("V4 Stage A memory audit does not reproduce")
    return manifest, primary


def run_ollama_v4_stage_b(
    subset_path: Path,
    output: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
    transport: str = OLLAMA_DESKTOP_TRANSPORT,
) -> dict:
    """Resume only a verified v4 Stage A and self-judge exploratory answers."""
    require_cloud_authorization(authorized)
    validate_ollama_transport(transport)
    if transport != OLLAMA_DESKTOP_TRANSPORT:
        raise PermissionError("V4 is frozen to the signed-in Ollama Desktop transport")
    stage_a, primary = load_verified_v4_stage_a(output)
    if stage_a.get("transport") != transport:
        raise ValueError("V4 Stage B transport does not match Stage A")
    required_cap = required_stage_b_authorization(stage_a)
    if authorized_max_requests != required_cap:
        raise PermissionError(
            f"V4 Stage B requires an exact authorization cap of {required_cap}"
        )
    if (output / "stage_b_summary.json").exists():
        raise FileExistsError(f"refusing to rerun an existing V4 Stage B: {output}")

    generation_rows = load_subset(subset_path)
    histories = {
        str(row["question_id"]): history_from_row(row)
        for row in generation_rows
    }
    questions = {
        str(row["question_id"]): str(row["question"])
        for row in generation_rows
    }
    question_ids = tuple(str(row["question_id"]) for row in generation_rows)
    if set(question_ids) != set(primary):
        raise ValueError("V4 Stage A question ids do not match the frozen subset")
    del generation_rows

    remaining_retries = GLOBAL_MAX_RETRIES - int(stage_a["retries"])
    budget = RequestBudget(
        max_requests=authorized_max_requests,
        max_retries=remaining_retries,
    )
    client = (
        ollama_factory(budget)
        if ollama_factory is not None
        else build_ollama_client(budget, transport=transport)
    )
    hypotheses: dict[str, list[dict]] = {arm: [] for arm in ARMS}
    answer_failures = dict.fromkeys(ARMS, 0)
    raw_answers: list[dict] = []
    for question_id in question_ids:
        observation_bytes = observations_v2_to_bytes(primary[question_id].observations)
        lww = apply_lww_v2(observation_bytes)
        mercy = apply_mercy_v2(observation_bytes)
        evidence_by_arm = {
            "raw_oracle": (
                "timestamped_sessions",
                raw_evidence(histories[question_id]),
            ),
            "lww": (
                "active_atomic_memory",
                json.loads(reader_memory_json_v2(lww.reader)),
            ),
            "mercy": (
                "active_atomic_memory",
                json.loads(reader_memory_json_v2(mercy.reader)),
            ),
        }
        for arm in ARMS:
            evidence_kind, evidence = evidence_by_arm[arm]
            hypothesis, raw, failed = _generate_answer(
                client,
                question_id=question_id,
                arm=arm,
                question=questions[question_id],
                evidence_kind=evidence_kind,
                evidence=evidence,
            )
            hypotheses[arm].append(hypothesis)
            raw_answers.append(raw)
            answer_failures[arm] += int(failed)
    _write_local_jsonl(output / "raw_answers.jsonl", raw_answers)
    hypothesis_hashes = {
        arm: write_frozen_jsonl(output / f"hypotheses_{arm}.jsonl", hypotheses[arm])
        for arm in ARMS
    }

    references = load_subset(subset_path)
    reference_by_id = {str(row["question_id"]): row for row in references}
    labels: dict[str, list[dict]] = {arm: [] for arm in ARMS}
    raw_judgments: list[dict] = []
    missing_labels = 0
    for arm in ARMS:
        for hypothesis in hypotheses[arm]:
            question_id = str(hypothesis["question_id"])
            reference = reference_by_id[question_id]
            prompt = official_prompt(
                question_id,
                str(reference["question"]),
                str(reference["answer"]),
                str(hypothesis["hypothesis"]),
            )
            label, raw = _generate_exploratory_label(
                client,
                question_id=question_id,
                arm=arm,
                prompt=prompt,
            )
            labels[arm].append(label)
            raw_judgments.append(raw)
            missing_labels += int(label["label"] is None)
    _write_local_jsonl(output / "raw_judgments.jsonl", raw_judgments)
    label_hashes = {
        arm: write_frozen_jsonl(
            output / f"exploratory_labels_{arm}.jsonl",
            labels[arm],
        )
        for arm in ARMS
    }

    validity_failures: list[str] = []
    for arm, count in answer_failures.items():
        if count > 2:
            validity_failures.append(f"{arm}_answer_failures={count}>2")
    if missing_labels:
        validity_failures.append(f"missing_exploratory_labels={missing_labels}")
    if budget.requests != STAGE_B_SUCCESSFUL_REQUESTS + budget.retries:
        validity_failures.append(
            "request_count="
            f"{budget.requests},expected={STAGE_B_SUCCESSFUL_REQUESTS}+retries"
        )
    result = score_exploratory_run(
        references,
        hypotheses,
        labels,
        memory_divergences=int(stage_a["memory_divergences"]),
        validity_failures=validity_failures,
    )
    result["artifact_version"] = ARTIFACT_VERSION_V4
    result["evaluator"] = {
        "model": MODEL,
        "protocol": EVALUATOR_PROTOCOL,
        "official": False,
        "independent": False,
    }
    result["diagnostics"] = {
        "answer_failures": answer_failures,
        "missing_exploratory_labels": missing_labels,
        "cr_status_counts": stage_a["cr_status_counts"],
        "cs_bins": stage_a["cs_bins"],
        "extraction": stage_a["extraction_diagnostics"],
        "absent_index_policy": stage_a["absent_index_policy"],
    }
    result["manifest"] = {
        "dataset_sha256": SUBSET_SHA256,
        "transport": transport,
        "extractor_model": MODEL,
        "reader_model": MODEL,
        "judge_model": MODEL,
        "extract_prompt_version": PROMPT_VERSION,
        "answer_prompt_version": ANSWER_PROMPT_VERSION,
        "extract_prompt_sha256": stage_a["extract_prompt_sha256"],
        "extract_parser_sha256": stage_a["extract_parser_sha256"],
        "answer_prompt_sha256": _source_hash(build_answer_prompt),
        "judge_prompt_sha256": _source_hash(official_prompt),
        "seed": SEED,
        "stage_a_manifest_sha256": _sha256_file(output / "stage_a_manifest.json"),
        "stage_a_requests": stage_a["requests"],
        "stage_a_retries": stage_a["retries"],
        "stage_b_requests": budget.requests,
        "stage_b_retries": budget.retries,
        "global_retries": int(stage_a["retries"]) + budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "hypothesis_hashes": hypothesis_hashes,
        "exploratory_label_hashes": label_hashes,
        "raw_answers_sha256": _sha256_file(output / "raw_answers.jsonl"),
        "raw_judgments_sha256": _sha256_file(output / "raw_judgments.jsonl"),
        "historical_disclosure": HISTORICAL_DISCLOSURE,
    }
    report_hash = _write_frozen_text(
        output / "stage_b_report.md",
        _render_exploratory_report(result),
    )
    result["manifest"]["report_sha256"] = report_hash
    _write_frozen_json(output / "stage_b_summary.json", result)
    return result
