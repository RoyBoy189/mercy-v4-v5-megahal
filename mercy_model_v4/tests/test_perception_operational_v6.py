"""Network-free tests for the operational-identity perception-v6 line."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from experiments.boundary_judge.ollama_telemetry import CRMeasurement, GenerationTelemetry
from experiments.longmemeval_ku.arms_v2 import observations_v2_to_bytes
from experiments.longmemeval_ku.client import RequestBudget
from experiments.longmemeval_ku.schema import TurnInput
from experiments.perception_conformance.corpus_v6 import build_corpora_v6, load_pairs_v6
from experiments.perception_conformance.extract_v6 import (
    PROMPT_VERSION_V6,
    advance_known_slots_v6,
    build_extraction_prompt_v6,
    derive_strength_v6,
    parse_extraction_response_v6,
)
from experiments.perception_conformance.gates_v6 import (
    GATE_MAX_REQUESTS_V6,
    PREFLIGHT_REQUESTS_V6,
    run_v6_heldout_gate,
    run_v6_preflight,
)
from experiments.perception_conformance.schema_v6 import (
    KnownSlotV6,
    OperationalSessionV6,
)

CORPUS_V6 = Path("experiments/perception_conformance/corpus_v6")


def session(content: str = "My desk plant is fern.") -> OperationalSessionV6:
    return OperationalSessionV6(
        "v6-unit",
        (
            TurnInput("v6:0", "v6", "2026/09/02 (Wed) 10:00", "user", content),
            TurnInput("v6:1", "v6", "2026/09/02 (Wed) 10:01", "assistant", "Noted."),
        ),
        (),
    )


def response(facts: list[object], turn_count: int = 2) -> str:
    return json.dumps({"turn_count": turn_count, "facts": facts})


def new_fact(label: str = "desk plant", value: str = "fern") -> dict:
    return {"turn": 0, "slot": {"kind": "new", "label": label}, "value": value}


def test_v6_frozen_corpus_is_deterministic_balanced_and_isolated(tmp_path: Path) -> None:
    manifest = build_corpora_v6(Path("."), tmp_path)
    frozen = json.loads((CORPUS_V6 / "manifest.json").read_text(encoding="utf-8"))
    assert manifest == frozen
    assert (tmp_path / "development.jsonl").read_bytes() == (
        CORPUS_V6 / "development.jsonl"
    ).read_bytes()
    assert (tmp_path / "heldout.jsonl").read_bytes() == (
        CORPUS_V6 / "heldout.jsonl"
    ).read_bytes()
    development = load_pairs_v6(tmp_path / "development.jsonl")
    heldout = load_pairs_v6(tmp_path / "heldout.jsonl")
    assert len(development) == len(heldout) == 40
    assert not ({source for pair in development for source in pair.source_ids} & {
        source for pair in heldout for source in pair.source_ids
    })
    assert manifest["heldout_pair_character_bands"] == {
        "2000_6000": 20,
        "6001_12000": 12,
        "12001_23000": 8,
    }
    assert manifest["longmemeval_private_or_user_inputs_used"] is False


def test_v6_compiles_safe_new_and_exact_known_slots() -> None:
    known = (KnownSlotV6(0, "user", "home city", "home city", "Austin"),)
    source = session("My desk plant is fern and my home city is Dallas.")
    result = parse_extraction_response_v6(
        source,
        known,
        response(
            [
                new_fact(),
                {"turn": 0, "slot": {"kind": "known", "index": 0}, "value": "Dallas"},
            ]
        ),
        completion_reason="stop",
    )
    assert result.bundle.valid
    assert result.bundle.prompt_version == PROMPT_VERSION_V6
    assert [item.proposal.slot_kind for item in result.compiled] == ["new", "known"]
    assert {item.observation.strength for item in result.compiled} == {"confirmed", "correction"}
    advanced = advance_known_slots_v6(known, result.compiled)
    assert advanced[0].active_value == "Dallas"
    assert advanced[1].display_key == "desk plant"


@pytest.mark.parametrize("index", [None, -1, 2, True, "0"])
def test_v6_unusable_turn_indexes_fail_the_complete_session(index: object) -> None:
    fact = {"slot": {"kind": "new", "label": "desk plant"}, "value": "fern"}
    if index is not None:
        fact["turn"] = index
    result = parse_extraction_response_v6(session(), (), response([fact]))
    assert not result.bundle.valid
    assert result.diagnostics.global_session_failure
    assert {item.error_type for item in result.bundle.envelopes} == {"unusable_fact_index"}


@pytest.mark.parametrize(
    ("fact", "reason"),
    [
        ({"turn": 0, "slot": {"kind": "known", "index": 0}, "value": "fern"}, "invalid_slot_reference"),
        (new_fact("fact"), "invalid_slot_reference"),
        (new_fact("fern"), "invalid_slot_reference"),
        (new_fact(value="Fern"), "source_span_not_literal"),
        ({"turn": 0, "slot": {"kind": "new", "label": "plant"}}, "unexpected_fact_fields"),
    ],
)
def test_v6_candidate_failures_are_turn_scoped(fact: dict, reason: str) -> None:
    result = parse_extraction_response_v6(session(), (), response([fact]))
    assert result.bundle.envelopes[0].error_type == reason
    assert result.bundle.envelopes[1].valid


def test_v6_duplicates_dedupe_and_slot_collisions_fail_closed() -> None:
    fact = new_fact()
    deduped = parse_extraction_response_v6(session(), (), response([fact, fact]))
    assert deduped.bundle.valid
    assert deduped.diagnostics.identical_duplicates_removed == 1
    collision = parse_extraction_response_v6(
        session("My plants are fern and moss."),
        (),
        response([new_fact("Desk Plant"), new_fact("desk_plant", "moss")]),
    )
    assert collision.bundle.envelopes[0].error_type == "duplicate_slot_within_turn"
    assert not collision.bundle.envelopes[0].observations


def test_v6_strength_compiler_handles_weak_correction_and_ambiguity() -> None:
    known = KnownSlotV6(0, "user", "desk plant", "desk plant", "fern")
    assert derive_strength_v6("Maybe my plant is orchid.", "orchid", known) == "weak"
    assert derive_strength_v6("Actually my plant is orchid.", "orchid", known) == "correction"
    assert derive_strength_v6("My plant remains fern.", "fern", known) == "confirmed"
    with pytest.raises(ValueError, match="ambiguous_value_context"):
        derive_strength_v6("Maybe fern. fern is certain.", "fern", known)


def test_v6_prompt_has_no_gold_and_observation_bytes_are_arm_identical() -> None:
    source = session()
    prompt = build_extraction_prompt_v6(source, ())
    assert "gold" not in prompt.casefold()
    assert "has_answer" not in prompt
    result = parse_extraction_response_v6(source, (), response([new_fact()]))
    lww_bytes = observations_v2_to_bytes(result.bundle.observations)
    mercy_bytes = observations_v2_to_bytes(result.bundle.observations)
    assert lww_bytes == mercy_bytes


class PerfectV6Client:
    sessions: dict[str, OperationalSessionV6] = {}

    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        payload = json.loads(prompt.split("SESSION_JSON:\n", 1)[1])
        session_id = payload["session_id"]
        facts: list[dict] = []
        if session_id == "v6-sparse":
            facts = [
                {
                    "turn": 2,
                    "slot": {"kind": "new", "label": "desk plant"},
                    "value": "fern",
                }
            ]
        elif session_id == "v6-known-repeat":
            facts = [{"turn": 2, "slot": {"kind": "known", "index": 0}, "value": "fern"}]
        elif session_id == "v6-correction-multi":
            facts = [
                {"turn": 4, "slot": {"kind": "known", "index": 0}, "value": "orchid"},
                {"turn": 4, "slot": {"kind": "new", "label": "camera lens"}, "value": "50mm"},
                {"turn": 4, "slot": {"kind": "new", "label": "coat color"}, "value": "blue"},
            ]
        elif session_id in self.sessions:
            source = self.sessions[session_id]
            known = {slot["slot_key"]: slot["index"] for slot in payload["known_slots"]}
            for gold in source.gold:
                slot = (
                    {"kind": "known", "index": known[gold.concept_key]}
                    if gold.expected_slot_kind == "known" and gold.concept_key in known
                    else {"kind": "new", "label": gold.concept_key}
                )
                facts.append({"turn": gold.turn, "slot": slot, "value": gold.value})
        text = json.dumps({"turn_count": len(payload["turns"]), "facts": facts})
        return GenerationTelemetry(
            text,
            model,
            None,
            (),
            (),
            (),
            CRMeasurement(None, "missing", 0),
            "stop",
            100,
            20,
        )


def passing_preflight(tmp_path: Path) -> Path:
    result = run_v6_preflight(
        tmp_path,
        authorized=True,
        authorized_max_requests=PREFLIGHT_REQUESTS_V6,
        client_factory=PerfectV6Client,
    )
    assert result["passed"]
    return tmp_path / "perception_v6_preflight.json"


def test_v6_preflight_and_gate_use_exact_request_accounting(tmp_path: Path) -> None:
    preflight = passing_preflight(tmp_path / "preflight")
    pairs = load_pairs_v6(CORPUS_V6 / "heldout.jsonl")
    PerfectV6Client.sessions = {
        item.session_id: item for pair in pairs for item in pair.sessions
    }
    result = run_v6_heldout_gate(
        CORPUS_V6,
        tmp_path / "gate",
        preflight,
        authorized=True,
        authorized_max_requests=GATE_MAX_REQUESTS_V6,
        client_factory=PerfectV6Client,
    )
    assert result["passed"]
    assert result["requests"] == 110
    assert result["retries"] == 0
    assert result["metrics"]["valid_sessions"] == 80
    assert result["metrics"]["operational_precision"] == 1.0
    assert result["metrics"]["operational_recall"] == 1.0
    assert result["metrics"]["known_attachment_accuracy"] == 1.0


def test_v6_gates_require_exact_separate_authorization(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="exactly five"):
        run_v6_preflight(
            tmp_path,
            authorized=True,
            authorized_max_requests=4,
            client_factory=PerfectV6Client,
        )


class InvalidTelemetryClient(PerfectV6Client):
    model = "gemma4:31b-cloud"
    completion_reason: str | None = "stop"
    malformed = False

    def generate(self, model: str, prompt: str, **kwargs: object) -> GenerationTelemetry:
        telemetry = super().generate(model, prompt, **kwargs)
        if self.malformed:
            telemetry = replace(telemetry, text="{}")
        return replace(
            telemetry,
            model=self.model,
            completion_reason=self.completion_reason,
        )


@pytest.mark.parametrize(
    ("observed_model", "completion_reason", "failed_check"),
    [
        ("substituted:model", "stop", "all_models_match"),
        ("gemma4:31b-cloud", None, "all_completions_stop"),
    ],
)
def test_v6_preflight_rejects_identity_or_completion_substitution(
    tmp_path: Path,
    observed_model: str,
    completion_reason: str | None,
    failed_check: str,
) -> None:
    InvalidTelemetryClient.model = observed_model
    InvalidTelemetryClient.completion_reason = completion_reason
    InvalidTelemetryClient.malformed = False
    result = run_v6_preflight(
        tmp_path,
        authorized=True,
        authorized_max_requests=5,
        client_factory=InvalidTelemetryClient,
    )
    assert not result["passed"]
    assert result["checks"][failed_check] is False
    assert result["requests"] == 5 and result["retries"] == 0


def test_v6_parser_failures_do_not_retry_and_tampered_preflight_cannot_unlock_gate(
    tmp_path: Path,
) -> None:
    InvalidTelemetryClient.model = "gemma4:31b-cloud"
    InvalidTelemetryClient.completion_reason = "stop"
    InvalidTelemetryClient.malformed = True
    failed = run_v6_preflight(
        tmp_path / "failed",
        authorized=True,
        authorized_max_requests=5,
        client_factory=InvalidTelemetryClient,
    )
    assert not failed["passed"]
    assert failed["requests"] == 5 and failed["retries"] == 0

    InvalidTelemetryClient.malformed = False
    preflight = passing_preflight(tmp_path / "passing")
    payload = json.loads(preflight.read_text(encoding="utf-8"))
    payload["passed"] = False
    preflight.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(PermissionError, match="did not pass"):
        run_v6_heldout_gate(
            CORPUS_V6,
            tmp_path / "gate",
            preflight,
            authorized=True,
            authorized_max_requests=120,
            client_factory=PerfectV6Client,
        )
    with pytest.raises(PermissionError, match="exactly 120"):
        run_v6_heldout_gate(
            CORPUS_V6,
            tmp_path,
            tmp_path / "missing.json",
            authorized=True,
            authorized_max_requests=119,
            client_factory=PerfectV6Client,
        )
