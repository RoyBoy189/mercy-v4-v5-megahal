"""Two-stage Ollama-only LongMemEval-KU workflow.

This module is intentionally separate from the frozen official ``scored``
path. Its evaluator is self-judged, exploratory, and never official.
"""

from __future__ import annotations

import hashlib
import inspect
import json
from collections.abc import Callable
from pathlib import Path

from .arms import apply_lww, apply_mercy, memory_json, observations_to_bytes
from .client import (
    OllamaCloudClient,
    RequestBudget,
    TransportFailure,
    require_cloud_authorization,
    require_ollama_cloud_credentials,
)
from .evaluate import ARMS, score_exploratory_run, write_frozen_jsonl
from .extract import MODEL, PROMPT_VERSION, SEED, build_extraction_prompt, compute_bundle_cs
from .judge import official_prompt
from .prepare import SUBSET_SHA256, diagnostic_panel_ids, history_from_row
from .run import (
    ANSWER_PROMPT_VERSION,
    HISTORICAL_DISCLOSURE,
    _generate_answer,
    _generate_bundle,
    _parse_exploratory_binary_judgment,
    _write_local_jsonl,
    build_answer_prompt,
    load_subset,
    raw_evidence,
)
from .schema import ExtractionBundle, bundle_from_dict

ARTIFACT_VERSION = "longmemeval-ku-ollama-exploratory-v1"
EVALUATOR_PROTOCOL = "ollama_self_judge_v1"
STAGE_A_SUCCESSFUL_REQUESTS = 138
STAGE_B_SUCCESSFUL_REQUESTS = 468
GLOBAL_MAX_RETRIES = 12
DIVERGENCE_FLOOR = 10
JUDGE_MAX_TOKENS = 10
PRIOR_CAPABILITY_REQUESTS = 10


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _source_hash(value: object) -> str:
    return _sha256_bytes(inspect.getsource(value).encode())


def _write_frozen_json(path: Path, value: dict) -> str:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    digest = _sha256_bytes(data)
    if path.exists() and path.read_bytes() != data:
        raise FileExistsError(f"refusing to overwrite frozen artifact: {path}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    marker = path.with_suffix(path.suffix + ".sha256")
    marker_data = (digest + "\n").encode()
    if marker.exists() and marker.read_bytes() != marker_data:
        raise FileExistsError(f"refusing to overwrite frozen hash: {marker}")
    if not marker.exists():
        marker.write_bytes(marker_data)
    return digest


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _write_frozen_text(path: Path, value: str) -> str:
    data = value.rstrip().encode() + b"\n"
    digest = _sha256_bytes(data)
    if path.exists() and path.read_bytes() != data:
        raise FileExistsError(f"refusing to overwrite frozen artifact: {path}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    marker = path.with_suffix(path.suffix + ".sha256")
    marker_data = (digest + "\n").encode()
    if marker.exists() and marker.read_bytes() != marker_data:
        raise FileExistsError(f"refusing to overwrite frozen hash: {marker}")
    if not marker.exists():
        marker.write_bytes(marker_data)
    return digest


def _verify_file(path: Path, expected: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"missing frozen artifact: {path}")
    actual = _sha256_file(path)
    if actual != expected:
        raise ValueError(f"frozen artifact hash mismatch: {path.name}")


def _verify_marker(path: Path) -> str:
    marker = path.with_suffix(path.suffix + ".sha256")
    if not marker.is_file():
        raise FileNotFoundError(f"missing frozen hash: {marker}")
    expected = marker.read_text(encoding="utf-8").strip().lower()
    if len(expected) != 64 or any(character not in "0123456789abcdef" for character in expected):
        raise ValueError(f"invalid frozen hash marker: {marker.name}")
    _verify_file(path, expected)
    return expected


def _cs_bin(value: float) -> str:
    if value < 0.25:
        return "0.00-0.24"
    if value < 0.60:
        return "0.25-0.59"
    if value < 1.0:
        return "0.60-0.99"
    return "1.00"


def _memory_audit(primary: dict[str, ExtractionBundle]) -> tuple[list[dict], int]:
    rows: list[dict] = []
    divergences = 0
    for question_id in sorted(primary):
        observation_bytes = observations_to_bytes(primary[question_id].observations)
        observation_hash = _sha256_bytes(observation_bytes)
        # The exact same immutable bytes are passed to both arms.
        lww_memory = apply_lww(observation_bytes)
        mercy_memory = apply_mercy(observation_bytes)
        diverged = lww_memory != mercy_memory
        divergences += int(diverged)
        rows.append(
            {
                "question_id": question_id,
                "observation_sha256": observation_hash,
                "lww_observation_sha256": observation_hash,
                "mercy_observation_sha256": observation_hash,
                "lww": [record.to_dict() for record in lww_memory],
                "mercy": [record.to_dict() for record in mercy_memory],
                "diverged": diverged,
            }
        )
    return rows, divergences


def _stage_a_status(valid: bool, divergences: int) -> tuple[str, str, bool]:
    if not valid:
        return "INVALID", "INVALID", False
    if divergences < DIVERGENCE_FLOOR:
        return "MECHANISM_NOT_EXERCISED", "MECHANISM_NOT_EXERCISED", False
    return "STAGE_A_READY", "PENDING", True


def run_ollama_stage_a(
    subset_path: Path,
    output: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] = OllamaCloudClient,
    credentials_required: bool = True,
) -> dict:
    """Freeze extraction and stop unless Mercy/LWW diverge on ten rows."""
    require_cloud_authorization(authorized)
    required_cap = STAGE_A_SUCCESSFUL_REQUESTS + GLOBAL_MAX_RETRIES
    if authorized_max_requests != required_cap:
        raise PermissionError(f"Stage A requires an exact authorization cap of {required_cap}")
    if credentials_required:
        require_ollama_cloud_credentials()
    if (output / "stage_a_manifest.json").exists():
        raise FileExistsError(f"refusing to rerun an existing Stage A directory: {output}")

    source_rows = load_subset(subset_path)
    histories = {
        str(row["question_id"]): history_from_row(row)
        for row in source_rows
    }
    question_ids = tuple(str(row["question_id"]) for row in source_rows)
    panel = diagnostic_panel_ids(source_rows)
    del source_rows

    budget = RequestBudget(max_requests=authorized_max_requests, max_retries=GLOBAL_MAX_RETRIES)
    client = ollama_factory(budget)
    primary: dict[str, ExtractionBundle] = {}
    diagnostics: dict[str, list[ExtractionBundle]] = {}
    raw_extractions: list[dict] = []
    panel_set = set(panel)
    for question_id in question_ids:
        bundle, raw = _generate_bundle(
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
                sample, sample_raw = _generate_bundle(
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
    stability_rows = [
        {
            "question_id": question_id,
            **compute_bundle_cs(bundles).to_dict(),
            "primary_cr_logprob": bundles[0].cr_logprob,
            "primary_cr_status": bundles[0].cr_status,
        }
        for question_id, bundles in sorted(diagnostics.items())
    ]
    stability_hash = write_frozen_jsonl(
        output / "stability_diagnostics.jsonl", stability_rows
    )
    memory_rows, memory_divergences = _memory_audit(primary)
    memory_hash = write_frozen_jsonl(output / "memory_audit.jsonl", memory_rows)

    primary_failures = sum(not bundle.valid for bundle in primary.values())
    transport_failures = sum("error_type" in row for row in raw_extractions)
    validity_failures: list[str] = []
    if primary_failures > 2:
        validity_failures.append(f"primary_extraction_failures={primary_failures}>2")
    if budget.requests != STAGE_A_SUCCESSFUL_REQUESTS + budget.retries:
        validity_failures.append(
            "request_count="
            f"{budget.requests},expected={STAGE_A_SUCCESSFUL_REQUESTS}+retries"
        )
    capability, mechanism, continuation_allowed = _stage_a_status(
        not validity_failures, memory_divergences
    )
    cr_status_counts: dict[str, int] = {}
    for bundle in primary.values():
        cr_status_counts[bundle.cr_status] = cr_status_counts.get(bundle.cr_status, 0) + 1
    cs_bins = dict.fromkeys(("0.00-0.24", "0.25-0.59", "0.60-0.99", "1.00"), 0)
    for row in stability_rows:
        cs_bins[_cs_bin(float(row["cs"]))] += 1

    manifest = {
        "artifact_version": ARTIFACT_VERSION,
        "stage": "A",
        "capability_status": capability,
        "mechanism_verdict": mechanism,
        "continuation_allowed": continuation_allowed,
        "dataset_sha256": SUBSET_SHA256,
        "extractor_model": MODEL,
        "extract_prompt_version": PROMPT_VERSION,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt),
        "seed": SEED,
        "diagnostic_question_ids": list(panel),
        "k": 4,
        "cs_floor": 0.60,
        "row_count": len(question_ids),
        "memory_divergence_floor": DIVERGENCE_FLOOR,
        "memory_divergences": memory_divergences,
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "global_retry_limit": GLOBAL_MAX_RETRIES,
        "prior_capability_requests": PRIOR_CAPABILITY_REQUESTS,
        "primary_extraction_failures": primary_failures,
        "transport_failures": transport_failures,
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
                "artifact_version": ARTIFACT_VERSION,
                "stage_a_manifest_sha256": manifest_hash,
                "dataset_sha256": SUBSET_SHA256,
                "model": MODEL,
                "memory_divergences": memory_divergences,
                "minimum_divergences": DIVERGENCE_FLOOR,
                "remaining_retries": GLOBAL_MAX_RETRIES - budget.retries,
            },
        )
    return manifest


def _load_verified_stage_a(output: Path) -> tuple[dict, dict[str, ExtractionBundle]]:
    manifest_path = output / "stage_a_manifest.json"
    continuation_path = output / "stage_a_continuation.json"
    if not manifest_path.is_file() or not continuation_path.is_file():
        raise PermissionError("Stage B requires a completed Stage A continuation manifest")
    manifest_marker_hash = _verify_marker(manifest_path)
    _verify_marker(continuation_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    continuation = json.loads(continuation_path.read_text(encoding="utf-8"))
    manifest_hash = _sha256_file(manifest_path)
    if manifest_marker_hash != manifest_hash:
        raise ValueError("Stage A manifest hash marker mismatch")
    if continuation.get("stage_a_manifest_sha256") != manifest_hash:
        raise ValueError("Stage A manifest does not match its continuation record")
    if manifest.get("artifact_version") != ARTIFACT_VERSION:
        raise ValueError("unsupported Stage A artifact version")
    if not manifest.get("continuation_allowed") or manifest.get("validity_failures"):
        raise PermissionError("Stage A did not authorize continuation")
    if manifest.get("dataset_sha256") != SUBSET_SHA256 or manifest.get("extractor_model") != MODEL:
        raise ValueError("Stage A protocol identity mismatch")
    artifact_fields = {
        "primary_extractions.jsonl": "primary_extractions_sha256",
        "stability_diagnostics.jsonl": "stability_diagnostics_sha256",
        "memory_audit.jsonl": "memory_audit_sha256",
    }
    for filename, field in artifact_fields.items():
        artifact_path = output / filename
        marker_hash = _verify_marker(artifact_path)
        if marker_hash != str(manifest[field]):
            raise ValueError(f"Stage A manifest hash mismatch: {filename}")
    primary_rows = _read_jsonl(output / "primary_extractions.jsonl")
    primary = {
        str(row["question_id"]): bundle_from_dict(row)
        for row in primary_rows
    }
    if len(primary) != 78:
        raise ValueError("Stage A must contain exactly 78 primary bundles")
    recomputed_memory, divergences = _memory_audit(primary)
    stored_memory = _read_jsonl(output / "memory_audit.jsonl")
    if recomputed_memory != stored_memory or divergences != manifest["memory_divergences"]:
        raise ValueError("Stage A memory audit does not reproduce")
    return manifest, primary


def required_stage_b_authorization(stage_a_manifest: dict) -> int:
    retries_used = int(stage_a_manifest["retries"])
    if not 0 <= retries_used <= GLOBAL_MAX_RETRIES:
        raise ValueError("invalid Stage A retry count")
    return STAGE_B_SUCCESSFUL_REQUESTS + GLOBAL_MAX_RETRIES - retries_used


def _generate_exploratory_label(
    client: OllamaCloudClient,
    *,
    question_id: str,
    arm: str,
    prompt: str,
) -> tuple[dict, dict]:
    try:
        telemetry = client.generate(
            MODEL,
            prompt,
            temperature=0.0,
            max_tokens=JUDGE_MAX_TOKENS,
            seed=SEED,
        )
        label = _parse_exploratory_binary_judgment(telemetry.text)
    except (TransportFailure, ValueError) as exc:
        row = {
            "question_id": question_id,
            "arm": arm,
            "model": MODEL,
            "label": None,
            "official": False,
            "independent": False,
            "protocol": EVALUATOR_PROTOCOL,
            "error_type": type(exc).__name__,
        }
        return row, row
    row = {
        "question_id": question_id,
        "arm": arm,
        "model": telemetry.model,
        "label": label,
        "official": False,
        "independent": False,
        "protocol": EVALUATOR_PROTOCOL,
    }
    return row, {**row, "raw_response": telemetry.text.strip()}


def _render_exploratory_report(result: dict) -> str:
    comparison = result["primary_comparison"]
    verdict = result["verdict"]
    lines = [
        "# LongMemEval-KU Ollama exploratory result",
        "",
        "> This is self-judged exploratory evidence, not an official or independent LongMemEval score.",
        "",
        f"> {HISTORICAL_DISCLOSURE}",
        "",
        "| arm | exploratory judge accuracy | exact match | token-F1 | abstention |",
        "|---|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        item = result["metrics"][arm]
        judged = item["exploratory_judge_accuracy"]
        judged_text = "unavailable" if judged is None else f"{judged:.4f}"
        lines.append(
            f"| {arm} | {judged_text} | {item['exact_match']:.4f} | "
            f"{item['token_f1']:.4f} | {item['abstention_rate']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## Paired Mercy-LWW comparison",
            "",
            f"- Exploratory accuracy delta: {comparison['delta_mercy_minus_lww']:.4f}",
            f"- Active-memory divergences: {comparison['memory_divergences']}/78",
            f"- Discordant wins: Mercy {comparison['mercy_discordant_wins']}, "
            f"LWW {comparison['lww_discordant_wins']}",
            f"- Exact McNemar p: {comparison['mcnemar_exact_p']:.6f}",
            f"- Paired bootstrap 95% interval: {comparison['bootstrap_95_interval']}",
            "",
            "## Verdict",
            "",
            f"- Capability: **{verdict['capability_status']}**",
            f"- Mechanism: **{verdict['mechanism_verdict']}**",
            "",
            "CR_log is response-likelihood telemetry, not factual confidence, and was not used to control writes.",
        ]
    )
    if result["validity_failures"]:
        lines.extend(["", "## Validity failures", ""])
        lines.extend(f"- {failure}" for failure in result["validity_failures"])
    return "\n".join(lines)


def run_ollama_stage_b(
    subset_path: Path,
    output: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] = OllamaCloudClient,
    credentials_required: bool = True,
) -> dict:
    """Resume a verified Stage A run and produce exploratory self-judged scores."""
    require_cloud_authorization(authorized)
    stage_a, primary = _load_verified_stage_a(output)
    required_cap = required_stage_b_authorization(stage_a)
    if authorized_max_requests != required_cap:
        raise PermissionError(f"Stage B requires an exact authorization cap of {required_cap}")
    if credentials_required:
        require_ollama_cloud_credentials()
    if (output / "stage_b_summary.json").exists():
        raise FileExistsError(f"refusing to rerun an existing Stage B directory: {output}")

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
        raise ValueError("Stage A question ids do not match the frozen subset")
    # Gold-bearing source rows leave the generation scope before any answer call.
    del generation_rows

    remaining_retries = GLOBAL_MAX_RETRIES - int(stage_a["retries"])
    budget = RequestBudget(
        max_requests=authorized_max_requests,
        max_retries=remaining_retries,
    )
    client = ollama_factory(budget)
    hypotheses: dict[str, list[dict]] = {arm: [] for arm in ARMS}
    answer_failures = dict.fromkeys(ARMS, 0)
    raw_answers: list[dict] = []
    for question_id in question_ids:
        observation_bytes = observations_to_bytes(primary[question_id].observations)
        lww_memory = apply_lww(observation_bytes)
        mercy_memory = apply_mercy(observation_bytes)
        evidence_by_arm = {
            "raw_oracle": ("timestamped_sessions", raw_evidence(histories[question_id])),
            "lww": ("active_atomic_memory", json.loads(memory_json(lww_memory))),
            "mercy": ("active_atomic_memory", json.loads(memory_json(mercy_memory))),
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

    # Gold enters only after all three hypothesis artifacts are frozen.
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
        arm: write_frozen_jsonl(output / f"exploratory_labels_{arm}.jsonl", labels[arm])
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
    result["artifact_version"] = ARTIFACT_VERSION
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
        "extractor_model": MODEL,
        "reader_model": MODEL,
        "judge_model": MODEL,
        "extract_prompt_version": PROMPT_VERSION,
        "answer_prompt_version": ANSWER_PROMPT_VERSION,
        "extract_prompt_sha256": stage_a["extract_prompt_sha256"],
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
        output / "stage_b_report.md", _render_exploratory_report(result)
    )
    result["manifest"]["report_sha256"] = report_hash
    _write_frozen_json(output / "stage_b_summary.json", result)
    return result
