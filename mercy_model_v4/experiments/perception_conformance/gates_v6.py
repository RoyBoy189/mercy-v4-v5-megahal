"""Authorized Desktop gates for operational-identity perception v6."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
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
from experiments.longmemeval_ku.extract import MODEL
from experiments.longmemeval_ku.run import _write_new_json
from experiments.longmemeval_ku.schema import TurnInput
from mercy_v4.perception import canonical_key

from .corpus_v6 import SEED_V6, load_pairs_v6
from .extract_v6 import (
    EXTRACT_MAX_TOKENS_V6,
    PROMPT_VERSION_V6,
    ExtractionResultV6,
    advance_known_slots_v6,
    build_extraction_prompt_v6,
    derive_strength_v6,
    error_result_v6,
    parse_extraction_response_v6,
)
from .schema_v6 import KnownSlotV6, OperationalPairV6, OperationalSessionV6

ARTIFACT_VERSION_V6 = "mercy-perception-operational-identity-v6"
PREFLIGHT_PROTOCOL_V6 = "mercy-perception-v6-preflight-v1"
GATE_PROTOCOL_V6 = "mercy-perception-v6-heldout-gate-v1"
PREFLIGHT_REQUESTS_V6 = 5
GATE_PRIMARY_REQUESTS_V6 = 80
GATE_DIAGNOSTIC_REQUESTS_V6 = 30
GATE_MAX_RETRIES_V6 = 10
GATE_MAX_REQUESTS_V6 = 120
CORPUS_MANIFEST_SHA256_V6 = "dcbf4f1685c9ee7aee51ce6e8e490197d4d935caf17c390a5937c460614d60ca"
HELDOUT_SHA256_V6 = "a308f787368cd2c8a38c59f13c9e0e655340290a77e2c488d0dceb5417df4823"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _padding(size: int) -> str:
    sentence = "Neutral formatting context; no durable personal fact is stated. "
    return (sentence * (size // len(sentence) + 1))[:size]


def _synthetic_session(name: str, facts: dict[int, str], target_chars: int) -> OperationalSessionV6:
    per_turn = target_chars // 12
    turns = tuple(
        TurnInput(
            turn_id=f"{name}:{index}",
            session_id=name,
            timestamp=f"2026/09/02 (Wed) 08:{index:02d}",
            role="user" if index % 2 == 0 else "assistant",
            content=facts.get(index, "") + _padding(max(1, per_turn - len(facts.get(index, "")))),
        )
        for index in range(12)
    )
    return OperationalSessionV6(name, turns, ())


def _preflight_scenarios() -> tuple[tuple[str, OperationalSessionV6, tuple[KnownSlotV6, ...]], ...]:
    sparse = _synthetic_session("v6-sparse", {2: "My desk plant is a fern. "}, 8_000)
    plant = KnownSlotV6(0, "user", "desk plant", "desk plant", "fern")
    repeat = _synthetic_session("v6-known-repeat", {2: "My desk plant is still fern. "}, 8_000)
    mixed = _synthetic_session(
        "v6-correction-multi",
        {4: "Actually my desk plant is an orchid. My camera lens is 50mm. My coat is blue. "},
        14_000,
    )
    negative = _synthetic_session("v6-negative", {}, 23_000)
    return (
        ("mint_a", sparse, ()),
        ("mint_repeatability", sparse, ()),
        ("known_repeat", repeat, (plant,)),
        ("known_correction_and_multi", mixed, (plant,)),
        ("dense_negative", negative, (plant,)),
    )


def _generate(
    client: OllamaCloudClient,
    session: OperationalSessionV6,
    known_slots: tuple[KnownSlotV6, ...],
    *,
    temperature: float,
    seed: int,
) -> tuple[ExtractionResultV6, dict]:
    try:
        telemetry = client.generate(
            MODEL,
            build_extraction_prompt_v6(session, known_slots),
            temperature=temperature,
            max_tokens=EXTRACT_MAX_TOKENS_V6,
            seed=seed,
        )
    except TransportFailure as exc:
        result = error_result_v6(session, type(exc).__name__, temperature=temperature, seed=seed)
        return result, {"session_id": session.session_id, "error_type": type(exc).__name__}
    measurement = telemetry.cr_logprob
    result = parse_extraction_response_v6(
        session,
        known_slots,
        telemetry.text,
        model=telemetry.model,
        temperature=temperature,
        seed=seed,
        cr_logprob=measurement.value,
        cr_status=measurement.status,
        token_count=measurement.token_count,
        completion_reason=telemetry.completion_reason,
    )
    return result, {
        "session_id": session.session_id,
        "telemetry": telemetry.to_dict(),
        "bundle": result.bundle.to_dict(),
        "diagnostics": result.diagnostics.to_dict(),
    }


def _identity_ok(result: ExtractionResultV6) -> bool:
    return (
        model_identity_match(MODEL, result.bundle.model, transport=OLLAMA_DESKTOP_TRANSPORT)
        is not None
    )


def run_v6_preflight(
    output: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    client_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
) -> dict:
    require_cloud_authorization(authorized)
    if authorized_max_requests != PREFLIGHT_REQUESTS_V6:
        raise PermissionError("perception v6 preflight requires exactly five requests")
    artifact = output / "perception_v6_preflight.json"
    if artifact.exists():
        raise FileExistsError("refusing to rerun an existing perception v6 preflight")
    budget = RequestBudget(PREFLIGHT_REQUESTS_V6, 0)
    client = client_factory(budget) if client_factory else build_ollama_client(
        budget, transport=OLLAMA_DESKTOP_TRANSPORT
    )
    results: dict[str, ExtractionResultV6] = {}
    raw: list[dict] = []
    for name, session, known in _preflight_scenarios():
        result, receipt = _generate(client, session, known, temperature=0.0, seed=SEED_V6)
        results[name] = result
        raw.append({"scenario": name, **receipt})
    mint = results["mint_a"]
    repeated = results["mint_repeatability"]
    known_repeat = results["known_repeat"]
    mixed = results["known_correction_and_multi"]
    checks = {
        "all_bundles_valid": all(result.bundle.valid for result in results.values()),
        "repeat_signature_matches": mint.bundle.canonical_signature
        == repeated.bundle.canonical_signature,
        "safe_mint_present": any(
            item.proposal.slot_kind == "new"
            and canonical_key(item.observation.value) == "fern"
            for item in mint.compiled
        ),
        "known_repeat_attached": any(
            item.proposal.slot_kind == "known"
            and item.proposal.slot_index == 0
            and item.observation.strength == "confirmed"
            for item in known_repeat.compiled
        ),
        "correction_and_multi_present": len(mixed.compiled) >= 3
        and any(
            item.proposal.slot_kind == "known" and item.observation.strength == "correction"
            for item in mixed.compiled
        ),
        "negative_has_no_writes": not results["dense_negative"].compiled,
        "all_values_grounded": all(
            item.observation.value == item.observation.source_span
            for result in results.values()
            for item in result.compiled
        ),
        "all_completions_stop": all(
            row.get("telemetry", {}).get("completion_reason") == "stop" for row in raw
        ),
        "all_models_match": all(_identity_ok(result) for result in results.values()),
    }
    result = {
        "artifact_version": ARTIFACT_VERSION_V6,
        "protocol": PREFLIGHT_PROTOCOL_V6,
        "prompt_version": PROMPT_VERSION_V6,
        "requested_model": MODEL,
        "observed_models": sorted({item.bundle.model for item in results.values()}),
        "transport": OLLAMA_DESKTOP_TRANSPORT,
        "accepted_model_identities": list(
            accepted_model_identities(MODEL, transport=OLLAMA_DESKTOP_TRANSPORT)
        ),
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v6),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v6),
        "strength_compiler_sha256": _source_hash(derive_strength_v6),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "telemetry_parser_sha256": _source_hash(parse_generation_response),
        "checks": checks,
        "passed": all(checks.values()),
        "raw_generations": raw,
        "note": "synthetic operational-identity check; no LongMemEval or heldout gold used",
    }
    _write_new_json(artifact, result)
    return result


def _verify_preflight(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError("perception v6 gate requires a preflight artifact")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("artifact_version") != ARTIFACT_VERSION_V6 or data.get("protocol") != PREFLIGHT_PROTOCOL_V6:
        raise ValueError("unexpected perception v6 preflight artifact")
    if data.get("passed") is not True or not all(data.get("checks", {}).values()):
        raise PermissionError("perception v6 preflight did not pass")
    expected = {
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v6),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v6),
        "strength_compiler_sha256": _source_hash(derive_strength_v6),
        "observation_serializer_sha256": _source_hash(observations_v2_to_bytes),
        "telemetry_parser_sha256": _source_hash(parse_generation_response),
    }
    if any(data.get(key) != value for key, value in expected.items()):
        raise ValueError("perception v6 implementation changed after preflight")
    return _sha256(path)


def _assign_concepts(
    known: tuple[KnownSlotV6, ...],
    session: OperationalSessionV6,
    result: ExtractionResultV6,
) -> tuple[KnownSlotV6, ...]:
    advanced = list(advance_known_slots_v6(known, result.compiled))
    for item in result.compiled:
        if item.proposal.slot_kind != "new":
            continue
        matches = [
            gold
            for gold in session.gold
            if gold.turn == item.proposal.turn
            and canonical_key(gold.value) == canonical_key(item.observation.value)
        ]
        slot_index = next(
            index
            for index, slot in enumerate(advanced)
            if slot.slot_key == item.observation.slot_key and not slot.concept_key
        )
        if len(matches) == 1:
            advanced[slot_index] = replace(advanced[slot_index], concept_key=matches[0].concept_key)
    return tuple(advanced)


def _run_pair(
    client: OllamaCloudClient,
    pair: OperationalPairV6,
    *,
    temperature: float,
    seed: int,
) -> tuple[tuple[ExtractionResultV6, ExtractionResultV6], list[dict], tuple[KnownSlotV6, ...]]:
    known: tuple[KnownSlotV6, ...] = ()
    results: list[ExtractionResultV6] = []
    receipts: list[dict] = []
    for session in pair.sessions:
        result, receipt = _generate(client, session, known, temperature=temperature, seed=seed)
        results.append(result)
        receipts.append(receipt)
        if result.bundle.valid:
            known = _assign_concepts(known, session, result)
    return (results[0], results[1]), receipts, known


def _match_session(
    session: OperationalSessionV6,
    result: ExtractionResultV6,
    known_before: tuple[KnownSlotV6, ...],
) -> tuple[int, int, int, int, int, int, list[str]]:
    unmatched = list(result.compiled)
    true_positive = correct_strength = correct_attachment = exact_key = 0
    signatures: list[str] = []
    for gold in session.gold:
        match_index = None
        for index, item in enumerate(unmatched):
            proposal = item.proposal
            if proposal.turn != gold.turn or canonical_key(proposal.value) != canonical_key(gold.value):
                continue
            if proposal.slot_kind != gold.expected_slot_kind:
                continue
            if proposal.slot_kind == "known":
                assert proposal.slot_index is not None
                if known_before[proposal.slot_index].concept_key != gold.concept_key:
                    continue
            match_index = index
            break
        if match_index is None:
            signatures.append(f"miss|{gold.turn}|{gold.concept_key}")
            continue
        item = unmatched.pop(match_index)
        true_positive += 1
        correct_strength += int(item.observation.strength == gold.expected_strength)
        correct_attachment += int(
            gold.expected_slot_kind == "known" and item.proposal.slot_kind == "known"
        )
        exact_key += int(item.observation.slot_key == gold.concept_key)
        signatures.append(
            f"hit|{gold.turn}|{gold.concept_key}|{canonical_key(gold.value)}|{item.observation.strength}"
        )
    return (
        true_positive,
        len(unmatched),
        len(session.gold) - true_positive,
        correct_strength,
        correct_attachment,
        exact_key,
        signatures,
    )


def _pair_signature(results: tuple[ExtractionResultV6, ExtractionResultV6]) -> str | None:
    if not all(result.bundle.valid for result in results):
        return None
    return "\n---\n".join(result.bundle.canonical_signature or "" for result in results)


def _cs(signatures: list[str | None]) -> float:
    valid = [signature for signature in signatures if signature is not None]
    if not valid:
        return 0.0
    return max(Counter(valid).values()) / len(signatures)


def run_v6_heldout_gate(
    corpus_dir: Path,
    output: Path,
    preflight_artifact: Path,
    *,
    authorized: bool,
    authorized_max_requests: int,
    client_factory: Callable[[RequestBudget], OllamaCloudClient] | None = None,
) -> dict:
    require_cloud_authorization(authorized)
    if authorized_max_requests != GATE_MAX_REQUESTS_V6:
        raise PermissionError("perception v6 gate requires exactly 120 maximum requests")
    artifact = output / "perception_v6_gate.json"
    if artifact.exists():
        raise FileExistsError("refusing to rerun an existing perception v6 gate")
    manifest_path = corpus_dir / "manifest.json"
    heldout_path = corpus_dir / "heldout.jsonl"
    if _sha256(manifest_path) != CORPUS_MANIFEST_SHA256_V6 or _sha256(heldout_path) != HELDOUT_SHA256_V6:
        raise ValueError("perception v6 corpus hash mismatch")
    preflight_hash = _verify_preflight(preflight_artifact)
    pairs = load_pairs_v6(heldout_path)
    if len(pairs) != 40 or any(pair.split != "heldout" for pair in pairs):
        raise ValueError("unexpected perception v6 heldout corpus")
    diagnostic_ids = {
        pair.pair_id
        for pair in sorted(pairs, key=lambda item: hashlib.sha256(item.pair_id.encode()).hexdigest())[:5]
    }
    budget = RequestBudget(GATE_MAX_REQUESTS_V6, GATE_MAX_RETRIES_V6)
    client = client_factory(budget) if client_factory else build_ollama_client(
        budget, transport=OLLAMA_DESKTOP_TRANSPORT
    )
    primary: dict[str, tuple[ExtractionResultV6, ExtractionResultV6]] = {}
    branches: dict[str, list[tuple[ExtractionResultV6, ExtractionResultV6]]] = {}
    raw: list[dict] = []
    for pair in pairs:
        results, receipts, _ = _run_pair(client, pair, temperature=0.0, seed=SEED_V6)
        primary[pair.pair_id] = results
        raw.extend(receipts)
        if pair.pair_id in diagnostic_ids:
            branches[pair.pair_id] = [results]
            for offset in range(1, 4):
                sample, sample_receipts, _ = _run_pair(
                    client, pair, temperature=0.7, seed=SEED_V6 + offset
                )
                branches[pair.pair_id].append(sample)
                raw.extend(sample_receipts)

    tp = fp = fn = correct_strength = attachment_correct = attachment_total = exact_key = 0
    multi_tp = multi_gold = negative_writes = 0
    valid_sessions = valid_pairs = 0
    all_grounded = all_labels_safe = True
    for pair in pairs:
        results = primary[pair.pair_id]
        valid_sessions += sum(result.bundle.valid for result in results)
        valid_pairs += int(all(result.bundle.valid for result in results))
        known: tuple[KnownSlotV6, ...] = ()
        for session, result in zip(pair.sessions, results, strict=True):
            matched = _match_session(session, result, known)
            (
                session_tp,
                session_fp,
                session_fn,
                session_strength,
                session_attach,
                session_exact_key,
                _,
            ) = matched
            tp += session_tp
            fp += session_fp
            fn += session_fn
            correct_strength += session_strength
            attachment_correct += session_attach
            exact_key += session_exact_key
            attachment_total += sum(fact.expected_slot_kind == "known" for fact in session.gold)
            if pair.category == "multi_fact":
                multi_tp += session_tp
                multi_gold += len(session.gold)
            if pair.category == "negative":
                negative_writes += len(result.compiled)
            all_grounded &= all(
                item.observation.value == item.observation.source_span for item in result.compiled
            )
            all_labels_safe &= all(
                item.proposal.slot_kind != "new" or item.proposal.proposed_label is not None
                for item in result.compiled
            )
            if result.bundle.valid:
                known = _assign_concepts(known, session, result)

    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    multi_recall = multi_tp / max(1, multi_gold)
    strength_accuracy = correct_strength / max(1, tp)
    attachment_accuracy = attachment_correct / max(1, attachment_total)
    pair_cs = [_cs([_pair_signature(sample) for sample in samples]) for samples in branches.values()]
    stable_pairs = sum(value >= 0.60 for value in pair_cs)
    proposal_cs_values: list[float] = []
    for pair in pairs:
        if pair.pair_id not in branches:
            continue
        samples = branches[pair.pair_id]
        for session_index, session in enumerate(pair.sessions):
            for gold in session.gold:
                outcomes = []
                for sample in samples:
                    result = sample[session_index]
                    matching = [
                        item
                        for item in result.compiled
                        if item.proposal.turn == gold.turn
                        and canonical_key(item.proposal.value) == canonical_key(gold.value)
                    ]
                    outcomes.append(
                        "missing"
                        if not matching
                        else "|".join(
                            (
                                matching[0].proposal.slot_kind,
                                str(matching[0].proposal.slot_index),
                                matching[0].observation.slot_key,
                                matching[0].observation.strength,
                            )
                        )
                    )
                proposal_cs_values.append(max(Counter(outcomes).values()) / len(outcomes))
    mean_proposal_cs = sum(proposal_cs_values) / max(1, len(proposal_cs_values))
    completions_stop = all(
        row.get("telemetry", {}).get("completion_reason") == "stop" for row in raw
    )
    all_results = [result for results in primary.values() for result in results] + [
        result for samples in branches.values() for sample in samples[1:] for result in sample
    ]
    models_match = all(_identity_ok(result) for result in all_results)
    checks = {
        "valid_sessions_at_least_78": valid_sessions >= 78,
        "valid_pairs_at_least_39": valid_pairs >= 39,
        "negative_false_writes_zero": negative_writes == 0,
        "precision_at_least_0_98": precision >= 0.98,
        "recall_at_least_0_88": recall >= 0.88,
        "multi_fact_recall_at_least_0_80": multi_recall >= 0.80,
        "known_attachment_at_least_0_90": attachment_accuracy >= 0.90,
        "strength_accuracy_at_least_0_85": strength_accuracy >= 0.85,
        "all_values_source_grounded": all_grounded,
        "all_minted_labels_safe": all_labels_safe,
        "stable_pairs_at_least_4": stable_pairs >= 4,
        "mean_proposal_cs_at_least_0_85": mean_proposal_cs >= 0.85,
        "all_completions_stop": completions_stop,
        "all_models_match": models_match,
        "request_accounting": budget.requests == 110 + budget.retries,
    }
    result = {
        "artifact_version": ARTIFACT_VERSION_V6,
        "protocol": GATE_PROTOCOL_V6,
        "prompt_version": PROMPT_VERSION_V6,
        "passed": all(checks.values()),
        "checks": checks,
        "metrics": {
            "valid_sessions": valid_sessions,
            "valid_pairs": valid_pairs,
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "operational_precision": precision,
            "operational_recall": recall,
            "multi_fact_recall": multi_recall,
            "known_attachment_accuracy": attachment_accuracy,
            "strength_accuracy": strength_accuracy,
            "descriptive_exact_key_agreement": exact_key / max(1, tp),
            "negative_false_writes": negative_writes,
            "stable_diagnostic_pairs": stable_pairs,
            "mean_nonabstention_proposal_cs": mean_proposal_cs,
        },
        "requested_model": MODEL,
        "observed_models": sorted({item.bundle.model for item in all_results}),
        "transport": OLLAMA_DESKTOP_TRANSPORT,
        "requests": budget.requests,
        "retries": budget.retries,
        "authorized_max_requests": authorized_max_requests,
        "preflight_artifact_sha256": preflight_hash,
        "corpus_manifest_sha256": CORPUS_MANIFEST_SHA256_V6,
        "heldout_sha256": HELDOUT_SHA256_V6,
        "extract_prompt_sha256": _source_hash(build_extraction_prompt_v6),
        "extract_parser_sha256": _source_hash(parse_extraction_response_v6),
        "strength_compiler_sha256": _source_hash(derive_strength_v6),
        "diagnostic_pair_ids": sorted(diagnostic_ids),
        "primary_bundles": {
            pair_id: [item.bundle.to_dict() for item in results]
            for pair_id, results in sorted(primary.items())
        },
        "diagnostics": {
            pair_id: [[item.bundle.to_dict() for item in sample] for sample in samples]
            for pair_id, samples in sorted(branches.items())
        },
        "raw_generations": raw,
        "note": "independent operational-identity gate; exact gold key wording is descriptive only",
    }
    _write_new_json(artifact, result)
    return result
