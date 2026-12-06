"""Session-level perception-v5 stages for the exploratory KU workflow."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from experiments.perception_conformance.extract_v5 import (
    EXTRACT_MAX_TOKENS,
    PROMPT_VERSION,
    build_extraction_prompt_v5,
    error_bundle_v5,
    parse_extraction_response_v5,
)
from experiments.perception_conformance.gates import (
    ARTIFACT_VERSION as GATE_ARTIFACT_VERSION,
)
from experiments.perception_conformance.gates import (
    CORPUS_MANIFEST_SHA256,
    GATE_PROTOCOL,
    HELDOUT_SHA256,
)
from experiments.perception_conformance.schema import KnownSlot, SessionCase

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
    require_cloud_authorization,
    validate_ollama_transport,
)
from .exploratory import (
    DIVERGENCE_FLOOR,
    EVALUATOR_PROTOCOL,
    GLOBAL_MAX_RETRIES,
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
from .judge import official_prompt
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

ARTIFACT_VERSION_V5 = "longmemeval-ku-ollama-exploratory-v5"
STAGE_A_PRIMARY_SESSION_REQUESTS = 156
STAGE_A_DIAGNOSTIC_REQUESTS = 120
STAGE_A_SUCCESSFUL_REQUESTS_V5 = 276
STAGE_A_MAX_REQUESTS_V5 = 288


def _verify_perception_gate(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError("LongMemEval v5 requires a perception gate receipt")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("artifact_version") != GATE_ARTIFACT_VERSION:
        raise ValueError("unsupported perception gate artifact version")
    if data.get("protocol") != GATE_PROTOCOL or data.get("passed") is not True:
        raise PermissionError("LongMemEval v5 requires a passing perception gate")
    if not isinstance(data.get("checks"), dict) or not all(data["checks"].values()):
        raise PermissionError("perception gate checks are incomplete")
    expected = {
        "corpus_manifest_sha256": CORPUS_MANIFEST_SHA256,
        "heldout_sha256": HELDOUT_SHA256,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v5),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v5),
    }
    if any(data.get(key) != value for key, value in expected.items()):
        raise ValueError("perception gate is not bound to the current frozen implementation")
    if data.get("requested_model") != MODEL or data.get("transport") != OLLAMA_DESKTOP_TRANSPORT:
        raise ValueError("perception gate model or transport mismatch")
    if int(data.get("authorized_max_requests", -1)) != 100:
        raise ValueError("perception gate request authorization mismatch")
    requests = int(data.get("requests", -1))
    retries = int(data.get("retries", -1))
    if requests != 90 + retries or not 0 <= retries <= 10:
        raise ValueError("perception gate request accounting mismatch")
    observed = data.get("observed_models")
    accepted = set(accepted_model_identities(MODEL, transport=OLLAMA_DESKTOP_TRANSPORT))
    if not isinstance(observed, list) or not observed or any(
        not isinstance(model, str) or model not in accepted for model in observed
    ):
        raise ValueError("perception gate observed model identity mismatch")
    if not isinstance(data.get("metrics"), dict):
        raise ValueError("perception gate metrics are missing")
    preflight_hash = data.get("preflight_artifact_sha256")
    if not isinstance(preflight_hash, str) or len(preflight_hash) != 64:
        raise ValueError("perception gate preflight receipt is missing")
    return _sha256_file(path)


def _session_cases(history: HistoryInput) -> tuple[SessionCase, ...]:
    groups: list[list] = []
    for turn in history.turns:
        if not groups or groups[-1][0].session_id != turn.session_id:
            groups.append([turn])
        else:
            groups[-1].append(turn)
    if len(groups) != 2:
        raise ValueError("LongMemEval v5 requires exactly two chronological sessions per row")
    return tuple(
        SessionCase(
            case_id=f"{history.question_id}:session:{index}",
            split="development",
            category="longmemeval_ku",
            turns=tuple(turns),
            known_slots=(),
            gold=(),
            source_ids=(),
        )
        for index, turns in enumerate(groups)
    )


def _with_known_slots(case: SessionCase, known: tuple[KnownSlot, ...]) -> SessionCase:
    return SessionCase(
        case.case_id,
        case.split,
        case.category,
        case.turns,
        known,
        case.gold,
        case.source_ids,
    )


def _updated_known_slots(
    prior: tuple[KnownSlot, ...], bundle: ExtractionBundleV2
) -> tuple[KnownSlot, ...]:
    active = {(slot.subject, slot.slot_key): slot for slot in prior}
    if bundle.valid:
        for observation in bundle.observations:
            active[(observation.subject, observation.slot_key)] = KnownSlot(
                observation.subject,
                observation.slot_key,
                observation.display_key,
            )
    return tuple(sorted(active.values()))


def _generate_session(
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


def _combine_sessions(
    question_id: str,
    sessions: list[ExtractionBundleV2],
    *,
    temperature: float,
    seed: int,
) -> ExtractionBundleV2:
    if not sessions:
        raise ValueError("at least one session bundle is required")
    models = {bundle.model for bundle in sessions}
    model = next(iter(models)) if len(models) == 1 else "mixed_model_identity"
    envelopes = tuple(
        envelope for bundle in sessions for envelope in bundle.envelopes
    )
    return ExtractionBundleV2(
        question_id,
        envelopes,
        model,
        PROMPT_VERSION,
        temperature,
        seed,
        None,
        "missing",
        sum(bundle.token_count for bundle in sessions),
    )


def _generate_row(
    client: OllamaCloudClient,
    history: HistoryInput,
    *,
    temperature: float,
    seed: int,
) -> tuple[ExtractionBundleV2, list[dict]]:
    known: tuple[KnownSlot, ...] = ()
    bundles: list[ExtractionBundleV2] = []
    raw: list[dict] = []
    for base_case in _session_cases(history):
        case = _with_known_slots(base_case, known)
        bundle, receipt = _generate_session(
            client, case, temperature=temperature, seed=seed
        )
        bundles.append(bundle)
        raw.append(receipt)
        known = _updated_known_slots(known, bundle)
    return _combine_sessions(
        history.question_id,
        bundles,
        temperature=temperature,
        seed=seed,
    ), raw


def _stage_status(valid: bool, divergences: int) -> tuple[str, str, bool]:
    if not valid:
        return "INVALID", "INVALID", False
    if divergences < DIVERGENCE_FLOOR:
        return "MECHANISM_NOT_EXERCISED", "MECHANISM_NOT_EXERCISED", False
    return "STAGE_A_READY", "PENDING", True


def run_ollama_v5_stage_a(
    subset_path: Path,
    output: Path,
    gate_artifact: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
    transport: str = OLLAMA_DESKTOP_TRANSPORT,
) -> dict:
    """Run session-level extraction only after the independent gate passes."""
    require_cloud_authorization(authorized)
    validate_ollama_transport(transport)
    if transport != OLLAMA_DESKTOP_TRANSPORT:
        raise PermissionError("LongMemEval v5 is frozen to Ollama Desktop")
    if authorized_max_requests != STAGE_A_MAX_REQUESTS_V5:
        raise PermissionError("LongMemEval v5 Stage A requires exactly 288 maximum requests")
    gate_hash = _verify_perception_gate(gate_artifact)
    if (output / "stage_a_manifest.json").exists():
        raise FileExistsError("refusing to rerun a frozen LongMemEval v5 Stage A")

    source_rows = load_subset(subset_path)
    histories = {str(row["question_id"]): history_from_row(row) for row in source_rows}
    question_ids = tuple(str(row["question_id"]) for row in source_rows)
    panel = diagnostic_panel_ids(source_rows)
    del source_rows
    for history in histories.values():
        _session_cases(history)

    budget = RequestBudget(authorized_max_requests, GLOBAL_MAX_RETRIES)
    client = ollama_factory(budget) if ollama_factory else build_ollama_client(
        budget, transport=transport
    )
    primary: dict[str, ExtractionBundleV2] = {}
    diagnostics: dict[str, list[ExtractionBundleV2]] = {}
    raw_extractions: list[dict] = []
    panel_set = set(panel)
    for question_id in question_ids:
        bundle, raw = _generate_row(
            client, histories[question_id], temperature=0.0, seed=SEED
        )
        primary[question_id] = bundle
        raw_extractions.extend(raw)
        if question_id in panel_set:
            diagnostics[question_id] = [bundle]
            for offset in range(1, 4):
                sample, sample_raw = _generate_row(
                    client,
                    histories[question_id],
                    temperature=0.7,
                    seed=SEED + offset,
                )
                diagnostics[question_id].append(sample)
                raw_extractions.extend(sample_raw)

    _write_local_jsonl(output / "raw_extractions.jsonl", raw_extractions)
    primary_hash = _write_primary(output, primary)
    stability_rows = [
        {
            "question_id": question_id,
            **compute_bundle_cs_v2(bundles).to_dict(),
            "turn_stability": compute_turn_stability_v2(bundles).to_dict(),
            "primary_cr_logprob": None,
            "primary_cr_status": "missing",
        }
        for question_id, bundles in sorted(diagnostics.items())
    ]
    from .evaluate import write_frozen_jsonl

    stability_hash = write_frozen_jsonl(
        output / "stability_diagnostics.jsonl", stability_rows
    )
    memory_rows, divergences = memory_audit_v2(primary)
    memory_hash = write_frozen_jsonl(output / "memory_audit.jsonl", memory_rows)
    primary_failures = sum(not bundle.valid for bundle in primary.values())
    validity_failures: list[str] = []
    if primary_failures > 2:
        validity_failures.append(f"primary_extraction_failures={primary_failures}>2")
    if budget.requests != STAGE_A_SUCCESSFUL_REQUESTS_V5 + budget.retries:
        validity_failures.append(
            f"request_count={budget.requests},expected={STAGE_A_SUCCESSFUL_REQUESTS_V5}+retries"
        )
    capability, mechanism, continuation_allowed = _stage_status(
        not validity_failures, divergences
    )
    cs_bins = dict.fromkeys(("0.00-0.24", "0.25-0.59", "0.60-0.99", "1.00"), 0)
    for row in stability_rows:
        cs_bins[_cs_bin(float(row["cs"]))] += 1
    manifest = {
        "artifact_version": ARTIFACT_VERSION_V5,
        "stage": "A",
        "capability_status": capability,
        "mechanism_verdict": mechanism,
        "continuation_allowed": continuation_allowed,
        "dataset_sha256": SUBSET_SHA256,
        "extractor_model": MODEL,
        "requested_model": MODEL,
        "observed_extractor_models": sorted(
            {bundle.model for bundle in primary.values()}
            | {bundle.model for values in diagnostics.values() for bundle in values}
        ),
        "transport": transport,
        "accepted_model_identities": list(accepted_model_identities(MODEL, transport=transport)),
        "extract_prompt_version": PROMPT_VERSION,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v5),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v5),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "perception_gate_sha256": gate_hash,
        "seed": SEED,
        "extract_max_tokens": EXTRACT_MAX_TOKENS,
        "row_count": len(question_ids),
        "session_count": STAGE_A_PRIMARY_SESSION_REQUESTS,
        "diagnostic_question_ids": list(panel),
        "k": 4,
        "cs_floor": 0.60,
        "memory_divergence_basis": "internal_subject_slot_key_value",
        "memory_divergence_floor": DIVERGENCE_FLOOR,
        "memory_divergences": divergences,
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "global_retry_limit": GLOBAL_MAX_RETRIES,
        "primary_extraction_failures": primary_failures,
        "transport_failures": sum("error_type" in row for row in raw_extractions),
        "cr_status_counts": {"missing": len(primary)},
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
                "artifact_version": ARTIFACT_VERSION_V5,
                "stage_a_manifest_sha256": manifest_hash,
                "dataset_sha256": SUBSET_SHA256,
                "model": MODEL,
                "transport": transport,
                "perception_gate_sha256": gate_hash,
                "memory_divergences": divergences,
                "minimum_divergences": DIVERGENCE_FLOOR,
                "remaining_retries": GLOBAL_MAX_RETRIES - budget.retries,
            },
        )
    return manifest


def _write_primary(output: Path, primary: dict[str, ExtractionBundleV2]) -> str:
    from .evaluate import write_frozen_jsonl

    return write_frozen_jsonl(
        output / "primary_extractions.jsonl",
        [primary[question_id].to_dict() for question_id in sorted(primary)],
    )


def load_verified_v5_stage_a(
    output: Path,
) -> tuple[dict, dict[str, ExtractionBundleV2]]:
    manifest_path = output / "stage_a_manifest.json"
    continuation_path = output / "stage_a_continuation.json"
    if not manifest_path.is_file() or not continuation_path.is_file():
        raise PermissionError("v5 Stage B requires a completed continuation")
    marker_hash = _verify_marker(manifest_path)
    _verify_marker(continuation_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    continuation = json.loads(continuation_path.read_text(encoding="utf-8"))
    manifest_hash = _sha256_file(manifest_path)
    if marker_hash != manifest_hash or continuation.get("stage_a_manifest_sha256") != manifest_hash:
        raise ValueError("v5 Stage A manifest hash mismatch")
    if manifest.get("artifact_version") != ARTIFACT_VERSION_V5 or continuation.get("artifact_version") != ARTIFACT_VERSION_V5:
        raise ValueError("unsupported v5 artifact version")
    if not manifest.get("continuation_allowed") or manifest.get("validity_failures"):
        raise PermissionError("v5 Stage A did not authorize continuation")
    expected = {
        "dataset_sha256": SUBSET_SHA256,
        "extractor_model": MODEL,
        "transport": OLLAMA_DESKTOP_TRANSPORT,
        "extract_prompt_version": PROMPT_VERSION,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v5),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v5),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
    }
    if any(manifest.get(key) != value for key, value in expected.items()):
        raise ValueError("v5 Stage A frozen identity mismatch")
    if continuation.get("dataset_sha256") != SUBSET_SHA256 or continuation.get("model") != MODEL:
        raise ValueError("v5 continuation identity mismatch")
    if manifest.get("perception_gate_sha256") != continuation.get("perception_gate_sha256"):
        raise ValueError("v5 continuation gate receipt mismatch")
    if int(manifest.get("row_count", -1)) != 78 or int(manifest.get("session_count", -1)) != 156:
        raise ValueError("v5 Stage A row or session count mismatch")
    if int(manifest.get("memory_divergence_floor", -1)) != DIVERGENCE_FLOOR:
        raise ValueError("v5 Stage A divergence gate mismatch")
    if continuation.get("remaining_retries") != GLOBAL_MAX_RETRIES - int(manifest["retries"]):
        raise ValueError("v5 continuation retry mismatch")
    for filename, field in {
        "primary_extractions.jsonl": "primary_extractions_sha256",
        "stability_diagnostics.jsonl": "stability_diagnostics_sha256",
        "memory_audit.jsonl": "memory_audit_sha256",
    }.items():
        if _verify_marker(output / filename) != manifest[field]:
            raise ValueError(f"v5 artifact hash mismatch: {filename}")
    _verify_file(output / "raw_extractions.jsonl", manifest["raw_extractions_sha256"])
    primary = {
        str(row["question_id"]): bundle_v2_from_dict(row)
        for row in _read_jsonl(output / "primary_extractions.jsonl")
    }
    if len(primary) != 78:
        raise ValueError("v5 Stage A requires 78 primary bundles")
    recomputed, divergences = memory_audit_v2(primary)
    if recomputed != _read_jsonl(output / "memory_audit.jsonl") or divergences != manifest["memory_divergences"]:
        raise ValueError("v5 memory audit does not reproduce")
    return manifest, primary


def run_ollama_v5_stage_b(
    subset_path: Path,
    output: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
    transport: str = OLLAMA_DESKTOP_TRANSPORT,
) -> dict:
    """Resume a verified v5 continuation for non-independent exploratory scoring."""
    require_cloud_authorization(authorized)
    validate_ollama_transport(transport)
    if transport != OLLAMA_DESKTOP_TRANSPORT:
        raise PermissionError("LongMemEval v5 is frozen to Ollama Desktop")
    stage_a, primary = load_verified_v5_stage_a(output)
    required_cap = required_stage_b_authorization(stage_a)
    if authorized_max_requests != required_cap:
        raise PermissionError(
            f"LongMemEval v5 Stage B requires exactly {required_cap} maximum requests"
        )
    if (output / "stage_b_summary.json").exists():
        raise FileExistsError("refusing to rerun a frozen LongMemEval v5 Stage B")

    generation_rows = load_subset(subset_path)
    histories = {
        str(row["question_id"]): history_from_row(row) for row in generation_rows
    }
    questions = {
        str(row["question_id"]): str(row["question"]) for row in generation_rows
    }
    question_ids = tuple(str(row["question_id"]) for row in generation_rows)
    if set(question_ids) != set(primary):
        raise ValueError("v5 Stage A ids do not match the frozen subset")
    del generation_rows

    remaining_retries = GLOBAL_MAX_RETRIES - int(stage_a["retries"])
    budget = RequestBudget(authorized_max_requests, remaining_retries)
    client = ollama_factory(budget) if ollama_factory else build_ollama_client(
        budget, transport=transport
    )
    from .evaluate import ARMS, score_exploratory_run, write_frozen_jsonl

    hypotheses: dict[str, list[dict]] = {arm: [] for arm in ARMS}
    answer_failures = dict.fromkeys(ARMS, 0)
    raw_answers: list[dict] = []
    for question_id in question_ids:
        observation_bytes = observations_v2_to_bytes(primary[question_id].observations)
        lww = apply_lww_v2(observation_bytes)
        mercy = apply_mercy_v2(observation_bytes)
        evidence_by_arm = {
            "raw_oracle": ("timestamped_sessions", raw_evidence(histories[question_id])),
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
                client, question_id=question_id, arm=arm, prompt=prompt
            )
            labels[arm].append(label)
            raw_judgments.append(raw)
            missing_labels += int(label["label"] is None)
    _write_local_jsonl(output / "raw_judgments.jsonl", raw_judgments)
    label_hashes = {
        arm: write_frozen_jsonl(
            output / f"exploratory_labels_{arm}.jsonl", labels[arm]
        )
        for arm in ARMS
    }

    validity_failures = [
        f"{arm}_answer_failures={count}>2"
        for arm, count in answer_failures.items()
        if count > 2
    ]
    if missing_labels:
        validity_failures.append(f"missing_exploratory_labels={missing_labels}")
    if budget.requests != STAGE_B_SUCCESSFUL_REQUESTS + budget.retries:
        validity_failures.append(
            f"request_count={budget.requests},expected={STAGE_B_SUCCESSFUL_REQUESTS}+retries"
        )
    result = score_exploratory_run(
        references,
        hypotheses,
        labels,
        memory_divergences=int(stage_a["memory_divergences"]),
        validity_failures=validity_failures,
    )
    result["artifact_version"] = ARTIFACT_VERSION_V5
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
        "perception_gate_sha256": stage_a["perception_gate_sha256"],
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
        output / "stage_b_report.md", _render_exploratory_report(result)
    )
    result["manifest"]["report_sha256"] = report_hash
    _write_frozen_json(output / "stage_b_summary.json", result)
    return result
