"""Hash-bound, separately authorized cloud gates for association study v1."""

from __future__ import annotations

import hashlib
import inspect
import json
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from experiments.boundary_judge.ollama_telemetry import GenerationTelemetry
from experiments.longmemeval_ku.client import (
    OLLAMA_DESKTOP_TRANSPORT,
    RequestBudget,
    TransportFailure,
    build_ollama_client,
    require_cloud_authorization,
)

from .association import ARMS, PROMPT_VERSION, build_prompt, parse_response
from .corpus import load_corpus, sha256_path, verify_frozen_corpus
from .metrics import action_correct, evaluate
from .replay import replay_outcome
from .retrieval import retrieval_recall_at_8, retrieve_candidates
from .schema import Arm, ArmOutcome, AssociationAction, Mention, SlotDefinition, Trajectory

ARTIFACT_VERSION = "mercy-stable-identity-association-v1"
PREFLIGHT_PROTOCOL = "mercy-stable-identity-association-preflight-v1"
STUDY_PROTOCOL = "mercy-stable-identity-association-study-v1"
MODEL = "gemma4:31b-cloud"
OBSERVED_IDENTITIES = frozenset({MODEL, "gemma4:31b"})
SEED = 20260903
PREFLIGHT_REQUESTS = 8
STUDY_SUCCESSFUL_REQUESTS = 200
STUDY_MAX_REQUESTS = 212
STUDY_MAX_RETRIES = 12


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _source_hash(value: object) -> str:
    return _sha256_bytes(inspect.getsource(value).encode())


def _write_new_json(path: Path, value: object) -> str:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite frozen artifact: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    path.write_bytes(payload)
    return _sha256_bytes(payload)


def verify_v6_closure(path: Path) -> dict[str, str | bool]:
    """Accept only a failed preflight or a completed held-out gate as closure."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("artifact_version") != "mercy-perception-operational-identity-v6":
        raise ValueError("artifact is not a versioned v6 receipt")
    protocol = data.get("protocol")
    passed = data.get("passed")
    if not isinstance(passed, bool):
        raise ValueError("v6 closure artifact lacks a boolean verdict")
    if protocol == "mercy-perception-v6-preflight-v1":
        if passed:
            raise PermissionError("passing v6 preflight is not closure; the v6 gate must finish")
        if (
            data.get("requests") != 5
            or data.get("retries") != 0
            or data.get("authorized_max_requests") != 5
        ):
            raise ValueError("failed v6 preflight has invalid request accounting")
        status = "V6_CLOSED_AT_PREFLIGHT"
    elif protocol == "mercy-perception-v6-heldout-gate-v1":
        if (
            data.get("authorized_max_requests") != 120
            or data.get("corpus_manifest_sha256")
            != "dcbf4f1685c9ee7aee51ce6e8e490197d4d935caf17c390a5937c460614d60ca"
            or data.get("heldout_sha256")
            != "a308f787368cd2c8a38c59f13c9e0e655340290a77e2c488d0dceb5417df4823"
            or not isinstance(data.get("preflight_artifact_sha256"), str)
        ):
            raise ValueError("v6 gate receipt is incomplete or belongs to another corpus")
        status = "V6_GATE_PASSED" if passed else "V6_GATE_FAILED"
    else:
        raise ValueError("artifact is not a v6 closure receipt")
    return {
        "closed": True,
        "status": status,
        "artifact_sha256": sha256_path(path),
        "protocol": protocol,
        "passed": passed,
    }


def _synthetic_cases() -> tuple[Trajectory, Trajectory]:
    slots = (
        SlotDefinition("synthetic:desk_plant", "desk plant", "The plant kept on the desk."),
        SlotDefinition("synthetic:occupation", "occupation", "The person's current line of work."),
        SlotDefinition("synthetic:home_city", "home city", "The city where the person lives."),
        SlotDefinition("synthetic:pet", "pet", "The person's companion animal."),
        SlotDefinition("synthetic:camera_lens", "camera lens", "The lens used on a camera."),
        SlotDefinition("synthetic:coat_color", "coat color", "The color of a coat."),
        SlotDefinition("synthetic:drink", "drink", "A preferred beverage."),
        SlotDefinition("synthetic:music", "music", "A preferred kind of music."),
    )
    known = Trajectory(
        "association-preflight-known",
        "mercy_v6_development",
        "confusable_sibling",
        8,
        "canonical",
        slots,
        (
            Mention(
                "known:0",
                0,
                "I keep a fern on my desk.",
                "fern",
                "I keep a <VALUE> on my desk.",
                "synthetic:desk_plant",
                "known",
            ),
        ),
        ("synthetic:known",),
    )
    new = Trajectory(
        "association-preflight-new",
        "sgd_development",
        "new_nil",
        8,
        "canonical",
        slots,
        (
            Mention(
                "new:0",
                0,
                "My lucky object is a brass compass.",
                "brass compass",
                "My lucky object is a <VALUE>.",
                "synthetic:lucky_object",
                "new",
            ),
        ),
        ("synthetic:new",),
    )
    return known, new


def _call(
    client,
    case: Trajectory,
    arm: Arm,
    *,
    temperature: float,
    seed: int,
) -> tuple[ArmOutcome, str]:
    package = build_prompt(case, arm, seed=seed)
    started = time.perf_counter()
    try:
        telemetry: GenerationTelemetry = client.generate(
            MODEL,
            package.prompt,
            temperature=temperature,
            max_tokens=1024,
            seed=seed,
        )
        latency_ms = round((time.perf_counter() - started) * 1000)
        if telemetry.completion_reason != "stop":
            actions = tuple(
                parse_response(case, arm, "{}", package)
            )
        else:
            actions = parse_response(case, arm, telemetry.text, package)
        outcome = ArmOutcome(
            case.case_id,
            arm,
            actions,
            MODEL,
            telemetry.model,
            telemetry.completion_reason,
            telemetry.prompt_token_count,
            latency_ms,
            _sha256_bytes(telemetry.text.encode()),
        )
        return outcome, telemetry.text
    except TransportFailure as exc:
        latency_ms = round((time.perf_counter() - started) * 1000)
        error_type = type(exc).__name__
        actions = tuple(
            AssociationAction(item.mention_id, "error", error_type=error_type)
            for item in case.mentions
        )
        return (
            ArmOutcome(
                case.case_id,
                arm,
                actions,
                MODEL,
                MODEL,
                None,
                None,
                latency_ms,
                _sha256_bytes(b""),
            ),
            "",
        )


def run_preflight(
    output: Path,
    v6_closure: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    client_factory: Callable[[RequestBudget], object] | None = None,
) -> dict:
    require_cloud_authorization(authorized)
    if authorized_max_requests != PREFLIGHT_REQUESTS:
        raise PermissionError("association preflight requires exactly 8 requests")
    closure = verify_v6_closure(v6_closure)
    corpus_manifest = verify_frozen_corpus(Path("experiments/stable_identity/corpus"))
    artifact = output / "association_preflight.json"
    if artifact.exists():
        raise FileExistsError("refusing to rerun frozen association preflight")
    budget = RequestBudget(PREFLIGHT_REQUESTS, 0)
    client = client_factory(budget) if client_factory else build_ollama_client(
        budget, transport=OLLAMA_DESKTOP_TRANSPORT
    )
    rows = []
    raw_rows = []
    all_correct = True
    for case in _synthetic_cases():
        for arm in ARMS:
            outcome, raw = _call(client, case, arm, temperature=0.0, seed=SEED)
            rows.append(outcome.to_dict())
            raw_rows.append({"case_id": case.case_id, "arm": arm, "text": raw})
            all_correct &= all(
                action_correct(mention, action)
                for mention, action in zip(case.mentions, outcome.actions, strict=True)
            )
    checks = {
        "request_count_exact": budget.requests == PREFLIGHT_REQUESTS,
        "zero_retries": budget.retries == 0,
        "all_actions_correct": all_correct,
        "all_models_match": all(row["observed_model"] in OBSERVED_IDENTITIES for row in rows),
        "all_completions_stop": all(row["completion_reason"] == "stop" for row in rows),
    }
    result = {
        "artifact_version": ARTIFACT_VERSION,
        "protocol": PREFLIGHT_PROTOCOL,
        "passed": all(checks.values()),
        "checks": checks,
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "requested_model": MODEL,
        "accepted_observed_models": sorted(OBSERVED_IDENTITIES),
        "v6_closure": closure,
        "corpus_sha256": corpus_manifest["cases_sha256"],
        "prompt_version": PROMPT_VERSION,
        "prompt_builder_sha256": _source_hash(build_prompt),
        "parser_sha256": _source_hash(parse_response),
        "retriever_sha256": _source_hash(retrieve_candidates),
        "outcomes": rows,
        "note": "synthetic capability check only; no study case was used",
    }
    output.mkdir(parents=True, exist_ok=True)
    _write_new_json(output / "raw_generations.json", raw_rows)
    _write_new_json(artifact, result)
    return result


def _verify_preflight(path: Path, closure_hash: str, corpus_hash: str) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    expected = {
        "artifact_version": ARTIFACT_VERSION,
        "protocol": PREFLIGHT_PROTOCOL,
        "passed": True,
        "prompt_builder_sha256": _source_hash(build_prompt),
        "parser_sha256": _source_hash(parse_response),
        "retriever_sha256": _source_hash(retrieve_candidates),
    }
    if any(data.get(key) != value for key, value in expected.items()):
        raise ValueError("association preflight is missing, failed, or stale")
    if data.get("v6_closure", {}).get("artifact_sha256") != closure_hash:
        raise ValueError("association preflight belongs to another v6 closure")
    if data.get("corpus_sha256") != corpus_hash:
        raise ValueError("association corpus changed after preflight")
    return sha256_path(path)


def run_study(
    corpus_dir: Path,
    output: Path,
    v6_closure: Path,
    preflight_artifact: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    client_factory: Callable[[RequestBudget], object] | None = None,
) -> dict:
    require_cloud_authorization(authorized)
    if authorized_max_requests != STUDY_MAX_REQUESTS:
        raise PermissionError("association study requires exactly 212 maximum requests")
    if (output / "summary.json").exists():
        raise FileExistsError("refusing to rerun frozen association study")
    closure = verify_v6_closure(v6_closure)
    manifest = verify_frozen_corpus(corpus_dir)
    preflight_hash = _verify_preflight(
        preflight_artifact,
        str(closure["artifact_sha256"]),
        str(manifest["cases_sha256"]),
    )
    cases = load_corpus(corpus_dir / "cases.jsonl")
    if len(cases) != 40:
        raise ValueError("association study requires exactly 40 frozen cases")
    diagnostic_ids = {
        item.case_id
        for item in sorted(cases, key=lambda case: hashlib.sha256(case.case_id.encode()).hexdigest())[:5]
    }
    budget = RequestBudget(STUDY_MAX_REQUESTS, STUDY_MAX_RETRIES)
    client = client_factory(budget) if client_factory else build_ollama_client(
        budget, transport=OLLAMA_DESKTOP_TRANSPORT
    )
    primary: dict[Arm, dict[str, ArmOutcome]] = {arm: {} for arm in ARMS}
    diagnostics: dict[str, dict[Arm, list[ArmOutcome]]] = {}
    raw_rows = []
    for case in cases:
        for arm in ARMS:
            outcome, raw = _call(client, case, arm, temperature=0.0, seed=SEED)
            primary[arm][case.case_id] = outcome
            raw_rows.append({"case_id": case.case_id, "arm": arm, "sample": 0, "text": raw})
            if case.case_id in diagnostic_ids:
                samples = [outcome]
                for offset in (1, 2):
                    sample, sample_raw = _call(
                        client,
                        case,
                        arm,
                        temperature=0.7,
                        seed=SEED + offset,
                    )
                    samples.append(sample)
                    raw_rows.append(
                        {
                            "case_id": case.case_id,
                            "arm": arm,
                            "sample": offset,
                            "text": sample_raw,
                        }
                    )
                diagnostics.setdefault(case.case_id, {})[arm] = samples
    hypotheses = {
        "artifact_version": ARTIFACT_VERSION,
        "protocol": STUDY_PROTOCOL,
        "predictions": {
            arm: {case_id: outcome.to_dict() for case_id, outcome in sorted(rows.items())}
            for arm, rows in primary.items()
        },
        "diagnostics": {
            case_id: {
                arm: [sample.to_dict() for sample in samples]
                for arm, samples in arm_rows.items()
            }
            for case_id, arm_rows in sorted(diagnostics.items())
        },
    }
    output.mkdir(parents=True, exist_ok=True)
    hypotheses_hash = _write_new_json(output / "hypotheses.json", hypotheses)
    _write_new_json(output / "raw_generations.json", raw_rows)
    shortlists = {
        case.case_id: {
            mention.mention_id: retrieve_candidates(mention.masked_context, case.catalog)
            for mention in case.mentions
        }
        for case in cases
    }
    retrieval_recall = retrieval_recall_at_8(cases, shortlists)
    scored = evaluate(cases, primary, retrieval_recall)
    diagnostic_cs = {}
    for case_id, arm_rows in diagnostics.items():
        diagnostic_cs[case_id] = {}
        for arm, samples in arm_rows.items():
            signatures = [
                json.dumps([action.to_dict() for action in sample.actions], sort_keys=True)
                for sample in samples
            ]
            diagnostic_cs[case_id][arm] = max(Counter(signatures).values()) / len(signatures)
    replay = {
        arm: {
            case.case_id: replay_outcome(case, primary[arm][case.case_id]) for case in cases
        }
        for arm in ARMS
    }
    all_primary = [outcome for rows in primary.values() for outcome in rows.values()]
    all_diagnostics = [
        sample
        for rows in diagnostics.values()
        for samples in rows.values()
        for sample in samples[1:]
    ]
    all_outcomes = all_primary + all_diagnostics
    successful = sum(
        all(action.kind != "error" for action in outcome.actions) for outcome in all_primary
    ) + sum(all(action.kind != "error" for action in sample.actions) for sample in all_diagnostics)
    validity_checks = {
        "successful_requests_exact": successful == STUDY_SUCCESSFUL_REQUESTS,
        "request_accounting": budget.requests == successful + budget.retries,
        "retry_limit_respected": budget.retries <= STUDY_MAX_RETRIES,
        "all_models_match": all(
            outcome.observed_model in OBSERVED_IDENTITIES for outcome in all_outcomes
        ),
        "all_completions_stop": all(
            outcome.completion_reason == "stop" for outcome in all_outcomes
        ),
    }
    result = {
        "artifact_version": ARTIFACT_VERSION,
        "protocol": STUDY_PROTOCOL,
        "status": (
            "EXPLORATORY_COMPONENT_MEASURED" if all(validity_checks.values()) else "INVALID"
        ),
        "official": False,
        "external_benchmark": False,
        "v6_closure": closure,
        "preflight_sha256": preflight_hash,
        "corpus_sha256": manifest["cases_sha256"],
        "hypotheses_sha256": hypotheses_hash,
        "requests": budget.requests,
        "successful_requests": successful,
        "successful_request_target": STUDY_SUCCESSFUL_REQUESTS,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "requested_model": MODEL,
        "observed_models": sorted(
            {outcome.observed_model for rows in primary.values() for outcome in rows.values()}
        ),
        "metrics": scored,
        "validity_checks": validity_checks,
        "diagnostic_cs": diagnostic_cs,
        "descriptive_mercy_replay": replay,
        "note": "oracle-span component study; not end-to-end perception or product proof",
    }
    _write_new_json(output / "summary.json", result)
    return result
