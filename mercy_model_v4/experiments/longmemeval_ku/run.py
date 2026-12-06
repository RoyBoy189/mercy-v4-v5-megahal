"""Execute the frozen LongMemEval-KU protocol after explicit cloud approval."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from .arms import apply_lww, apply_mercy, memory_json, observations_to_bytes
from .client import (
    OllamaCloudClient,
    RequestBudget,
    TransportFailure,
    require_cloud_authorization,
    require_cloud_credentials,
    require_ollama_cloud_credentials,
)
from .evaluate import ARMS, score_run, write_frozen_jsonl
from .extract import (
    MODEL,
    PROMPT_VERSION,
    SEED,
    build_extraction_prompt,
    compute_bundle_cs,
    error_bundle,
    parse_extraction_response,
)
from .judge import JUDGE_MODEL, OfficialJudgeClient, official_prompt
from .prepare import (
    EXPECTED_ROWS,
    SUBSET_SHA256,
    canonical_jsonl,
    diagnostic_panel_ids,
    history_from_row,
    sha256_bytes,
)
from .schema import ExtractionBundle, HistoryInput, TurnInput

ANSWER_PROMPT_VERSION = "longmemeval-ku-answer-v1"
ANSWER_MAX_TOKENS = 96
EXTRACT_MAX_TOKENS = 2048
SCORED_REQUESTS = 606
MAX_RETRY_REQUESTS = 12
HISTORICAL_DISCLOSURE = (
    "Prior two-arm oracle-KU result: Mercy-LWW token-F1 -0.022; "
    "this protocol is not a blind first exposure."
)


def load_subset(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    if len(rows) != EXPECTED_ROWS:
        raise ValueError(f"expected {EXPECTED_ROWS} subset rows")
    if sha256_bytes(canonical_jsonl(rows)) != SUBSET_SHA256:
        raise ValueError("subset hash does not match the frozen preregistration")
    return rows


def build_answer_prompt(question: str, evidence_kind: str, evidence: object) -> str:
    encoded = json.dumps(evidence, ensure_ascii=False, sort_keys=True)
    return f"""Answer the user's question using only the supplied evidence.
Give the shortest answer that contains the current requested fact. If the
evidence does not answer it, return an empty string. Do not invent facts.

PROMPT_VERSION: {ANSWER_PROMPT_VERSION}
EVIDENCE_KIND: {evidence_kind}
EVIDENCE_JSON: {encoded}
QUESTION: {question}
ANSWER:"""


def raw_evidence(history: HistoryInput) -> list[dict]:
    return [
        {
            "role": turn.role,
            "session_id": turn.session_id,
            "text": turn.content,
            "timestamp": turn.timestamp,
            "turn_id": turn.turn_id,
        }
        for turn in history.turns
    ]


def _write_local_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(row, ensure_ascii=True, sort_keys=True) + "\n" for row in rows)
    path.write_text(data, encoding="utf-8", newline="\n")


def _write_new_json(path: Path, value: dict) -> None:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    if path.exists():
        if path.read_bytes() != data:
            raise FileExistsError(f"refusing to overwrite frozen artifact: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _write_new_text(path: Path, value: str) -> None:
    data = value.rstrip().encode() + b"\n"
    if path.exists():
        if path.read_bytes() != data:
            raise FileExistsError(f"refusing to overwrite frozen artifact: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def render_report(result: dict) -> str:
    metrics = result["metrics"]
    comparison = result["primary_comparison"]
    verdict = result["verdict"]
    lines = [
        "# LongMemEval-KU three-arm result",
        "",
        f"> {HISTORICAL_DISCLOSURE}",
        "",
        "This is the oracle knowledge-update subset, not LongMemEval-S and not a full leaderboard run.",
        "",
        "| arm | official accuracy | exact match | token-F1 | abstention |",
        "|---|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        item = metrics[arm]
        official = item["official_accuracy"]
        official_text = "unavailable" if official is None else f"{official:.4f}"
        lines.append(
            f"| {arm} | {official_text} | {item['exact_match']:.4f} | "
            f"{item['token_f1']:.4f} | {item['abstention_rate']:.4f} |"
        )
    lines.extend([
        "",
        "## Primary comparison",
        "",
        f"- Mercy - LWW official accuracy: {comparison['delta_mercy_minus_lww']:.4f}",
        f"- Active-memory divergences: {comparison['memory_divergences']}/78",
        f"- Discordant wins: Mercy {comparison['mercy_discordant_wins']}, "
        f"LWW {comparison['lww_discordant_wins']}",
        f"- Exact McNemar p: {comparison['mcnemar_exact_p']:.6f}",
        f"- Paired bootstrap 95% interval: {comparison['bootstrap_95_interval']}",
        "",
        "## Verdict",
        "",
        f"- Capability: **{verdict['capability']}**",
        f"- Mechanism: **{verdict['mechanism']}**",
        "",
        "CR_log is response likelihood telemetry, not factual confidence. Claire diagnostics were descriptive only.",
    ])
    if result["validity_failures"]:
        lines.extend(["", "## Validity failures", ""])
        lines.extend(f"- {failure}" for failure in result["validity_failures"])
    return "\n".join(lines)


def _generate_bundle(
    client: OllamaCloudClient,
    history: HistoryInput,
    *,
    temperature: float,
    seed: int,
) -> tuple[ExtractionBundle, dict]:
    try:
        telemetry = client.generate(
            MODEL,
            build_extraction_prompt(history),
            temperature=temperature,
            max_tokens=EXTRACT_MAX_TOKENS,
            seed=seed,
        )
    except TransportFailure as exc:
        bundle = error_bundle(history, type(exc).__name__, temperature=temperature, seed=seed)
        return bundle, {"question_id": history.question_id, "error_type": type(exc).__name__}
    measurement = telemetry.cr_logprob
    bundle = parse_extraction_response(
        history,
        telemetry.text,
        model=telemetry.model,
        temperature=temperature,
        seed=seed,
        cr_logprob=measurement.value,
        cr_status=measurement.status,
        token_count=measurement.token_count,
    )
    return bundle, {
        "question_id": history.question_id,
        "seed": seed,
        "temperature": temperature,
        "telemetry": telemetry.to_dict(),
        "bundle": bundle.to_dict(),
    }


def _generate_answer(
    client: OllamaCloudClient,
    *,
    question_id: str,
    arm: str,
    question: str,
    evidence_kind: str,
    evidence: object,
) -> tuple[dict, dict, bool]:
    prompt = build_answer_prompt(question, evidence_kind, evidence)
    try:
        telemetry = client.generate(
            MODEL,
            prompt,
            temperature=0.0,
            max_tokens=ANSWER_MAX_TOKENS,
            seed=SEED,
        )
    except TransportFailure as exc:
        hypothesis = ""
        raw = {"question_id": question_id, "arm": arm, "error_type": type(exc).__name__}
        failed = True
    else:
        hypothesis = telemetry.text.strip()
        raw = {"question_id": question_id, "arm": arm, "telemetry": telemetry.to_dict()}
        failed = False
    return {
        "question_id": question_id,
        "hypothesis": hypothesis,
        "arm": arm,
        "model": MODEL,
        "prompt_version": ANSWER_PROMPT_VERSION,
    }, raw, failed


def run_scored(
    subset_path: Path,
    output: Path,
    *,
    authorized: bool,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] = OllamaCloudClient,
    judge_factory: Callable[[RequestBudget], OfficialJudgeClient] = OfficialJudgeClient,
    credentials_required: bool = True,
) -> dict:
    require_cloud_authorization(authorized)
    if credentials_required:
        require_cloud_credentials()
    if (output / "primary_extractions.jsonl").exists():
        raise FileExistsError(f"refusing to rerun into an existing scored directory: {output}")
    rows = load_subset(subset_path)
    histories = {str(row["question_id"]): history_from_row(row) for row in rows}
    questions = {str(row["question_id"]): str(row["question"]) for row in rows}
    panel = set(diagnostic_panel_ids(rows))
    question_ids = tuple(str(row["question_id"]) for row in rows)
    # Gold-bearing rows leave the generation scope here. References are loaded
    # again only after all three hypothesis files have been frozen.
    del rows
    budget = RequestBudget(
        max_requests=SCORED_REQUESTS + MAX_RETRY_REQUESTS,
        max_retries=MAX_RETRY_REQUESTS,
    )
    ollama = ollama_factory(budget)

    primary: dict[str, ExtractionBundle] = {}
    diagnostics: dict[str, list[ExtractionBundle]] = {}
    raw_extractions: list[dict] = []
    for qid in question_ids:
        bundle, raw = _generate_bundle(ollama, histories[qid], temperature=0.0, seed=SEED)
        primary[qid] = bundle
        raw_extractions.append(raw)
        if qid in panel:
            diagnostics[qid] = [bundle]
            for offset in range(1, 4):
                sample, sample_raw = _generate_bundle(
                    ollama,
                    histories[qid],
                    temperature=0.7,
                    seed=SEED + offset,
                )
                diagnostics[qid].append(sample)
                raw_extractions.append(sample_raw)

    _write_local_jsonl(output / "raw_extractions.jsonl", raw_extractions)
    primary_rows = [primary[qid].to_dict() for qid in sorted(primary)]
    primary_hash = write_frozen_jsonl(output / "primary_extractions.jsonl", primary_rows)

    stability_rows = [
        {
            "question_id": qid,
            **compute_bundle_cs(bundles).to_dict(),
            "primary_cr_logprob": bundles[0].cr_logprob,
            "primary_cr_status": bundles[0].cr_status,
        }
        for qid, bundles in sorted(diagnostics.items())
    ]
    stability_hash = write_frozen_jsonl(output / "stability_diagnostics.jsonl", stability_rows)

    hypotheses: dict[str, list[dict]] = {arm: [] for arm in ARMS}
    raw_answers: list[dict] = []
    answer_failures = dict.fromkeys(ARMS, 0)
    memory_rows: list[dict] = []
    memory_divergences = 0
    for qid in question_ids:
        observation_bytes = observations_to_bytes(primary[qid].observations)
        lww_memory = apply_lww(observation_bytes)
        mercy_memory = apply_mercy(observation_bytes)
        if lww_memory != mercy_memory:
            memory_divergences += 1
        memory_rows.append({
            "question_id": qid,
            "observation_sha256": hashlib.sha256(observation_bytes).hexdigest(),
            "lww": [record.to_dict() for record in lww_memory],
            "mercy": [record.to_dict() for record in mercy_memory],
            "diverged": lww_memory != mercy_memory,
        })
        evidence_by_arm = {
            "raw_oracle": ("timestamped_sessions", raw_evidence(histories[qid])),
            "lww": ("active_atomic_memory", json.loads(memory_json(lww_memory))),
            "mercy": ("active_atomic_memory", json.loads(memory_json(mercy_memory))),
        }
        for arm in ARMS:
            evidence_kind, evidence = evidence_by_arm[arm]
            hypothesis, raw, failed = _generate_answer(
                ollama,
                question_id=qid,
                arm=arm,
                question=questions[qid],
                evidence_kind=evidence_kind,
                evidence=evidence,
            )
            hypotheses[arm].append(hypothesis)
            raw_answers.append(raw)
            answer_failures[arm] += int(failed)

    _write_local_jsonl(output / "raw_answers.jsonl", raw_answers)
    memory_hash = write_frozen_jsonl(output / "memory_audit.jsonl", memory_rows)
    hypothesis_hashes = {
        arm: write_frozen_jsonl(output / f"hypotheses_{arm}.jsonl", hypotheses[arm])
        for arm in ARMS
    }

    references = load_subset(subset_path)
    reference_by_id = {str(row["question_id"]): row for row in references}
    judge = judge_factory(budget)
    labels: dict[str, list[dict]] = {arm: [] for arm in ARMS}
    missing_judge_labels = 0
    for arm in ARMS:
        for hypothesis in hypotheses[arm]:
            qid = str(hypothesis["question_id"])
            row = reference_by_id[qid]
            prompt = official_prompt(
                qid,
                str(row["question"]),
                str(row["answer"]),
                str(hypothesis["hypothesis"]),
            )
            try:
                label = judge.judge(qid, arm, prompt)
            except RuntimeError as exc:
                missing_judge_labels += 1
                labels[arm].append({
                    "question_id": qid,
                    "arm": arm,
                    "model": JUDGE_MODEL,
                    "label": None,
                    "error_type": type(exc).__name__,
                })
            else:
                labels[arm].append(label.to_dict())
    label_hashes = {
        arm: write_frozen_jsonl(output / f"judge_labels_{arm}.jsonl", labels[arm])
        for arm in ARMS
    }

    primary_failures = sum(not bundle.valid for bundle in primary.values())
    validity_failures: list[str] = []
    if primary_failures > 2:
        validity_failures.append(f"primary_extraction_failures={primary_failures}>2")
    for arm, count in answer_failures.items():
        if count > 2:
            validity_failures.append(f"{arm}_answer_failures={count}>2")
    if missing_judge_labels:
        validity_failures.append(f"missing_judge_labels={missing_judge_labels}")
    if budget.requests != SCORED_REQUESTS + budget.retries:
        validity_failures.append(
            f"request_count={budget.requests},expected={SCORED_REQUESTS}+retries"
        )

    result = score_run(
        references,
        hypotheses,
        labels,
        memory_divergences=memory_divergences,
        validity_failures=validity_failures,
    )
    cr_status_counts: dict[str, int] = {}
    for bundle in primary.values():
        cr_status_counts[bundle.cr_status] = cr_status_counts.get(bundle.cr_status, 0) + 1
    result["diagnostics"] = {
        "primary_extraction_failures": primary_failures,
        "answer_failures": answer_failures,
        "cr_status_counts": cr_status_counts,
        "stability_below_floor": sum(not row["stable"] for row in stability_rows),
        "stability_rows": len(stability_rows),
        "missing_judge_labels": missing_judge_labels,
    }
    result["manifest"] = {
        "dataset_sha256": SUBSET_SHA256,
        "extractor_model": MODEL,
        "reader_model": MODEL,
        "judge_model": JUDGE_MODEL,
        "extract_prompt_version": PROMPT_VERSION,
        "answer_prompt_version": ANSWER_PROMPT_VERSION,
        "seed": SEED,
        "diagnostic_question_ids": sorted(panel),
        "requests": budget.requests,
        "retries": budget.retries,
        "primary_extractions_sha256": primary_hash,
        "stability_diagnostics_sha256": stability_hash,
        "memory_audit_sha256": memory_hash,
        "hypothesis_hashes": hypothesis_hashes,
        "judge_label_hashes": label_hashes,
        "historical_disclosure": HISTORICAL_DISCLOSURE,
    }
    _write_new_json(output / "summary.json", result)
    _write_new_text(output / "summary.md", render_report(result))
    return result


def _run_synthetic_ollama_checks(
    client: OllamaCloudClient,
) -> tuple[ExtractionBundle, dict, list[dict]]:
    history = HistoryInput(
        "synthetic-preflight",
        (
            TurnInput(
                "synthetic:1", "s1", "2026/08/25 (Tue) 10:00", "user",
                "My desk plant is a fern.",
            ),
        ),
    )
    bundle, raw = _generate_bundle(client, history, temperature=0.0, seed=SEED)
    answer_checks = []
    for arm in ARMS:
        _, answer_raw, failed = _generate_answer(
            client,
            question_id="synthetic-preflight",
            arm=arm,
            question="What is my desk plant?",
            evidence_kind="synthetic",
            evidence=[{"subject": "user", "key": "desk plant", "value": "a fern"}],
        )
        answer_checks.append({"arm": arm, "failed": failed, "raw": answer_raw})
    return bundle, raw, answer_checks


def _parse_exploratory_binary_judgment(text: str) -> bool:
    normalized = text.strip().lower()
    if normalized == "yes":
        return True
    if normalized == "no":
        return False
    raise ValueError("exploratory Ollama judge must return exactly yes or no")


def run_preflight(output: Path, *, authorized: bool) -> dict:
    require_cloud_authorization(authorized)
    require_cloud_credentials()
    if (output / "preflight.json").exists():
        raise FileExistsError(f"refusing to repeat an existing capability run: {output}")
    budget = RequestBudget(max_requests=5, max_retries=0)
    client = OllamaCloudClient(budget)
    bundle, raw, answer_checks = _run_synthetic_ollama_checks(client)
    judge = OfficialJudgeClient(budget)
    judge_label = judge.judge(
        "synthetic-preflight",
        "synthetic",
        official_prompt("synthetic-preflight", "What is my desk plant?", "a fern", "a fern"),
    )
    result = {
        "model": MODEL,
        "requests": budget.requests,
        "extract_valid": bundle.valid,
        "cr_status": bundle.cr_status,
        "raw_extract": raw,
        "answers": answer_checks,
        "judge": judge_label.to_dict(),
        "note": "synthetic capability only; no LongMemEval row or gold was used",
    }
    _write_new_json(output / "preflight.json", result)
    return result


def run_ollama_preflight(
    output: Path,
    *,
    authorized: bool,
    ollama_factory: Callable[[RequestBudget], OllamaCloudClient] = OllamaCloudClient,
    credentials_required: bool = True,
) -> dict:
    """Run a synthetic Ollama-only check with a non-official judge label."""
    require_cloud_authorization(authorized)
    if credentials_required:
        require_ollama_cloud_credentials()
    artifact = output / "ollama_preflight.json"
    if artifact.exists():
        raise FileExistsError(f"refusing to repeat an existing capability run: {output}")

    budget = RequestBudget(max_requests=5, max_retries=0)
    client = ollama_factory(budget)
    bundle, raw, answer_checks = _run_synthetic_ollama_checks(client)
    judge_prompt = official_prompt(
        "synthetic-preflight", "What is my desk plant?", "a fern", "a fern"
    )
    judge_telemetry = client.generate(
        MODEL,
        judge_prompt,
        temperature=0.0,
        max_tokens=10,
        seed=SEED,
    )
    judge_label = _parse_exploratory_binary_judgment(judge_telemetry.text)
    result = {
        "model": MODEL,
        "requests": budget.requests,
        "extract_valid": bundle.valid,
        "cr_status": bundle.cr_status,
        "raw_extract": raw,
        "answers": answer_checks,
        "judge": {
            "model": judge_telemetry.model,
            "label": judge_label,
            "raw_response": judge_telemetry.text.strip(),
            "official": False,
            "protocol": "exploratory_ollama_judge_v1",
        },
        "note": (
            "synthetic Ollama-only capability check; no LongMemEval row or gold "
            "was used; this is not an official LongMemEval judge result"
        ),
    }
    _write_new_json(artifact, result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    preflight = subparsers.add_parser("preflight")
    preflight.add_argument("--out", type=Path, required=True)
    preflight.add_argument("--authorize-cloud", action="store_true")
    ollama_preflight = subparsers.add_parser("ollama-preflight")
    ollama_preflight.add_argument("--out", type=Path, required=True)
    ollama_preflight.add_argument("--authorize-cloud", action="store_true")
    v2_preflight = subparsers.add_parser("ollama-v2-preflight")
    v2_preflight.add_argument("--out", type=Path, required=True)
    v2_preflight.add_argument("--authorize-cloud", action="store_true")
    v2_preflight.add_argument("--authorize-max-requests", type=int, required=True)
    v2_replay = subparsers.add_parser("v2-replay")
    v2_replay.add_argument("--artifact", type=Path, required=True)
    v2_replay.add_argument("--out", type=Path, required=True)
    v2_analysis = subparsers.add_parser("v2-failure-analysis")
    v2_analysis.add_argument("--run-dir", type=Path, required=True)
    v2_analysis.add_argument("--out", type=Path, required=True)
    v4_analysis = subparsers.add_parser("v4-failure-analysis")
    v4_analysis.add_argument("--run-dir", type=Path, required=True)
    v4_analysis.add_argument("--subset", type=Path, required=True)
    v3_preflight = subparsers.add_parser("ollama-v3-preflight")
    v3_preflight.add_argument("--out", type=Path, required=True)
    v3_preflight.add_argument("--authorize-cloud", action="store_true")
    v3_preflight.add_argument("--authorize-max-requests", type=int, required=True)
    v3_preflight.add_argument("--desktop-ollama", action="store_true")
    v4_preflight = subparsers.add_parser("ollama-v4-preflight")
    v4_preflight.add_argument("--out", type=Path, required=True)
    v4_preflight.add_argument("--authorize-cloud", action="store_true")
    v4_preflight.add_argument("--authorize-max-requests", type=int, required=True)
    scored = subparsers.add_parser("scored")
    scored.add_argument("--subset", type=Path, required=True)
    scored.add_argument("--out", type=Path, required=True)
    scored.add_argument("--authorize-cloud", action="store_true")
    stage_a = subparsers.add_parser("ollama-stage-a")
    stage_a.add_argument("--subset", type=Path, required=True)
    stage_a.add_argument("--out", type=Path, required=True)
    stage_a.add_argument("--authorize-cloud", action="store_true")
    stage_a.add_argument("--authorize-max-requests", type=int, required=True)
    stage_b = subparsers.add_parser("ollama-stage-b")
    stage_b.add_argument("--subset", type=Path, required=True)
    stage_b.add_argument("--run-dir", type=Path, required=True)
    stage_b.add_argument("--authorize-cloud", action="store_true")
    stage_b.add_argument("--authorize-max-requests", type=int, required=True)
    v2_stage_a = subparsers.add_parser("ollama-v2-stage-a")
    v2_stage_a.add_argument("--subset", type=Path, required=True)
    v2_stage_a.add_argument("--out", type=Path, required=True)
    v2_stage_a.add_argument("--authorize-cloud", action="store_true")
    v2_stage_a.add_argument("--authorize-max-requests", type=int, required=True)
    v2_stage_b = subparsers.add_parser("ollama-v2-stage-b")
    v2_stage_b.add_argument("--subset", type=Path, required=True)
    v2_stage_b.add_argument("--run-dir", type=Path, required=True)
    v2_stage_b.add_argument("--authorize-cloud", action="store_true")
    v2_stage_b.add_argument("--authorize-max-requests", type=int, required=True)
    v3_stage_a = subparsers.add_parser("ollama-v3-stage-a")
    v3_stage_a.add_argument("--subset", type=Path, required=True)
    v3_stage_a.add_argument("--out", type=Path, required=True)
    v3_stage_a.add_argument("--preflight-artifact", type=Path, required=True)
    v3_stage_a.add_argument("--authorize-cloud", action="store_true")
    v3_stage_a.add_argument("--authorize-max-requests", type=int, required=True)
    v3_stage_a.add_argument("--desktop-ollama", action="store_true")
    v3_stage_b = subparsers.add_parser("ollama-v3-stage-b")
    v3_stage_b.add_argument("--subset", type=Path, required=True)
    v3_stage_b.add_argument("--run-dir", type=Path, required=True)
    v3_stage_b.add_argument("--authorize-cloud", action="store_true")
    v3_stage_b.add_argument("--authorize-max-requests", type=int, required=True)
    v3_stage_b.add_argument("--desktop-ollama", action="store_true")
    v4_stage_a = subparsers.add_parser("ollama-v4-stage-a")
    v4_stage_a.add_argument("--subset", type=Path, required=True)
    v4_stage_a.add_argument("--out", type=Path, required=True)
    v4_stage_a.add_argument("--preflight-artifact", type=Path, required=True)
    v4_stage_a.add_argument("--authorize-cloud", action="store_true")
    v4_stage_a.add_argument("--authorize-max-requests", type=int, required=True)
    v4_stage_b = subparsers.add_parser("ollama-v4-stage-b")
    v4_stage_b.add_argument("--subset", type=Path, required=True)
    v4_stage_b.add_argument("--run-dir", type=Path, required=True)
    v4_stage_b.add_argument("--authorize-cloud", action="store_true")
    v4_stage_b.add_argument("--authorize-max-requests", type=int, required=True)
    v5_stage_a = subparsers.add_parser("ollama-v5-stage-a")
    v5_stage_a.add_argument("--subset", type=Path, required=True)
    v5_stage_a.add_argument("--out", type=Path, required=True)
    v5_stage_a.add_argument("--gate-artifact", type=Path, required=True)
    v5_stage_a.add_argument("--authorize-cloud", action="store_true")
    v5_stage_a.add_argument("--authorize-max-requests", type=int, required=True)
    v5_stage_b = subparsers.add_parser("ollama-v5-stage-b")
    v5_stage_b.add_argument("--subset", type=Path, required=True)
    v5_stage_b.add_argument("--run-dir", type=Path, required=True)
    v5_stage_b.add_argument("--authorize-cloud", action="store_true")
    v5_stage_b.add_argument("--authorize-max-requests", type=int, required=True)
    args = parser.parse_args()
    if args.command == "preflight":
        result = run_preflight(args.out, authorized=args.authorize_cloud)
    elif args.command == "ollama-preflight":
        result = run_ollama_preflight(args.out, authorized=args.authorize_cloud)
    elif args.command == "ollama-v2-preflight":
        from .preflight_v2 import run_v2_preflight

        result = run_v2_preflight(
            args.out,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "v2-replay":
        from .replay_v2 import replay_v2_capability

        result = replay_v2_capability(args.artifact, args.out)
    elif args.command == "v2-failure-analysis":
        from .failure_analysis_v2 import write_frozen_v2_analysis

        result = write_frozen_v2_analysis(args.run_dir, args.out)
    elif args.command == "v4-failure-analysis":
        from .failure_analysis_v4 import analyze_v4_failure_run

        result = analyze_v4_failure_run(args.run_dir, args.subset)
    elif args.command == "ollama-v3-preflight":
        from .client import OLLAMA_DESKTOP_TRANSPORT, OLLAMA_DIRECT_TRANSPORT
        from .preflight_v3 import run_v3_preflight

        result = run_v3_preflight(
            args.out,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
            transport=(
                OLLAMA_DESKTOP_TRANSPORT
                if args.desktop_ollama
                else OLLAMA_DIRECT_TRANSPORT
            ),
        )
    elif args.command == "ollama-v4-preflight":
        from .preflight_v4 import run_v4_preflight

        result = run_v4_preflight(
            args.out,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "scored":
        result = run_scored(args.subset, args.out, authorized=args.authorize_cloud)
    elif args.command == "ollama-stage-a":
        from .exploratory import run_ollama_stage_a

        result = run_ollama_stage_a(
            args.subset,
            args.out,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "ollama-stage-b":
        from .exploratory import run_ollama_stage_b

        result = run_ollama_stage_b(
            args.subset,
            args.run_dir,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "ollama-v2-stage-a":
        from .exploratory_v2 import run_ollama_v2_stage_a

        result = run_ollama_v2_stage_a(
            args.subset,
            args.out,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "ollama-v2-stage-b":
        from .exploratory_v2 import run_ollama_v2_stage_b

        result = run_ollama_v2_stage_b(
            args.subset,
            args.run_dir,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "ollama-v3-stage-a":
        from .client import OLLAMA_DESKTOP_TRANSPORT, OLLAMA_DIRECT_TRANSPORT
        from .exploratory_v3 import run_ollama_v3_stage_a

        result = run_ollama_v3_stage_a(
            args.subset,
            args.out,
            args.preflight_artifact,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
            transport=(
                OLLAMA_DESKTOP_TRANSPORT
                if args.desktop_ollama
                else OLLAMA_DIRECT_TRANSPORT
            ),
        )
    elif args.command == "ollama-v3-stage-b":
        from .client import OLLAMA_DESKTOP_TRANSPORT, OLLAMA_DIRECT_TRANSPORT
        from .exploratory_v3 import run_ollama_v3_stage_b

        result = run_ollama_v3_stage_b(
            args.subset,
            args.run_dir,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
            transport=(
                OLLAMA_DESKTOP_TRANSPORT
                if args.desktop_ollama
                else OLLAMA_DIRECT_TRANSPORT
            ),
        )
    elif args.command == "ollama-v4-stage-a":
        from .exploratory_v4 import run_ollama_v4_stage_a

        result = run_ollama_v4_stage_a(
            args.subset,
            args.out,
            args.preflight_artifact,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "ollama-v4-stage-b":
        from .exploratory_v4 import run_ollama_v4_stage_b

        result = run_ollama_v4_stage_b(
            args.subset,
            args.run_dir,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    elif args.command == "ollama-v5-stage-a":
        from .exploratory_v5 import run_ollama_v5_stage_a

        result = run_ollama_v5_stage_a(
            args.subset,
            args.out,
            args.gate_artifact,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    else:
        from .exploratory_v5 import run_ollama_v5_stage_b

        result = run_ollama_v5_stage_b(
            args.subset,
            args.run_dir,
            authorized=args.authorize_cloud,
            authorized_max_requests=args.authorize_max_requests,
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
