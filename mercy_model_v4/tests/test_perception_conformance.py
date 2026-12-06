"""Network-free tests for independent perception conformance v1."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.boundary_judge.ollama_telemetry import CRMeasurement, GenerationTelemetry
from experiments.longmemeval_ku.client import RequestBudget
from experiments.longmemeval_ku.schema import TurnInput, bundle_v2_from_dict
from experiments.perception_conformance.corpus import build_corpora, load_cases
from experiments.perception_conformance.extract_v5 import (
    PROMPT_VERSION,
    build_extraction_prompt_v5,
    parse_extraction_response_v5,
)
from experiments.perception_conformance.gates import (
    GATE_MAX_REQUESTS,
    PREFLIGHT_REQUESTS,
    run_v5_heldout_gate,
    run_v5_preflight,
)
from experiments.perception_conformance.schema import KnownSlot, SessionCase

CORPUS = Path("experiments/perception_conformance/corpus")


def case() -> SessionCase:
    return SessionCase(
        "unit-session",
        "development",
        "single",
        (
            TurnInput("u:0", "u", "2026/09/01 (Tue) 10:00", "user", "My plant is a fern."),
            TurnInput("u:1", "u", "2026/09/01 (Tue) 10:01", "assistant", "Noted."),
            TurnInput(
                "u:2",
                "u",
                "2026/09/01 (Tue) 10:02",
                "user",
                "Actually, I water it weekly and keep it by the window.",
            ),
        ),
        (KnownSlot("user", "desk plant", "desk plant"),),
        (),
        (),
    )


def response(facts: list[object], turn_count: int = 3) -> str:
    return json.dumps({"turn_count": turn_count, "facts": facts})


def test_frozen_corpus_is_deterministic_isolated_and_balanced(tmp_path: Path) -> None:
    manifest = build_corpora(Path("."), tmp_path)
    frozen = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    assert manifest == frozen
    assert (tmp_path / "development.jsonl").read_bytes() == (
        CORPUS / "development.jsonl"
    ).read_bytes()
    assert (tmp_path / "heldout.jsonl").read_bytes() == (
        CORPUS / "heldout.jsonl"
    ).read_bytes()
    development = load_cases(tmp_path / "development.jsonl")
    heldout = load_cases(tmp_path / "heldout.jsonl")
    assert len(development) == 120
    assert len(heldout) == 60
    assert all(len(item.turns) == 12 for item in (*development, *heldout))
    assert not ({source for item in development for source in item.source_ids} & {
        source for item in heldout for source in item.source_ids
    })
    assert manifest["longmemeval_or_private_inputs_used"] is False
    assert manifest["heldout_character_bands"] == {
        "8000_12000": 30,
        "12001_18000": 20,
        "18001_23000": 10,
    }


def test_v5_named_facts_compile_into_existing_v2_schema() -> None:
    bundle, diagnostics = parse_extraction_response_v5(
        case(),
        response(
            [
                {"turn": 2, "key": "Window Location", "value": "by the window", "strength": "confirmed"},
                {"turn": 0, "key": "desk plant", "value": "a fern", "strength": "confirmed"},
            ]
        ),
        completion_reason="stop",
    )
    assert bundle.valid
    assert bundle.prompt_version == PROMPT_VERSION
    assert bundle.envelopes[1].observations == ()
    assert [item.slot_key for item in bundle.observations] == ["desk plant", "window location"]
    assert diagnostics.implicit_abstention_count == 1
    assert bundle_v2_from_dict(bundle.to_dict()) == bundle


def test_v5_identical_duplicates_dedupe_but_canonical_collisions_fail_turn() -> None:
    fact = {"turn": 0, "key": "Desk Plant", "value": "a fern", "strength": "confirmed"}
    deduped, diagnostics = parse_extraction_response_v5(case(), response([fact, fact]))
    assert deduped.valid
    assert len(deduped.observations) == 1
    assert diagnostics.identical_duplicates_removed == 1
    collision, _ = parse_extraction_response_v5(
        case(),
        response(
            [
                fact,
                {"turn": 0, "key": "desk_plant", "value": "fern", "strength": "weak"},
            ]
        ),
    )
    assert collision.envelopes[0].error_type == "duplicate_key_within_turn"
    assert collision.envelopes[1].valid


@pytest.mark.parametrize("index", [None, -1, 3, True, "0"])
def test_v5_unusable_fact_index_invalidates_session(index: object) -> None:
    fact = {"key": "desk plant", "value": "a fern", "strength": "confirmed"}
    if index is not None:
        fact["turn"] = index
    bundle, diagnostics = parse_extraction_response_v5(case(), response([fact]))
    assert not bundle.valid
    assert {item.error_type for item in bundle.envelopes} == {"unusable_fact_index"}
    assert diagnostics.global_session_failure


@pytest.mark.parametrize(
    ("fact", "reason"),
    [
        ({"turn": 0, "key": "desk plant", "value": "A fern", "strength": "confirmed"}, "source_span_not_literal"),
        ({"turn": 0, "key": "", "value": "a fern", "strength": "confirmed"}, "invalid_key"),
        ({"turn": 0, "key": "desk plant", "value": "a fern", "strength": "certain"}, "invalid_strength"),
        ({"turn": 0, "key": "desk plant", "value": "a fern"}, "unexpected_fact_fields"),
    ],
)
def test_v5_usable_fact_failures_are_turn_scoped(fact: dict, reason: str) -> None:
    bundle, _ = parse_extraction_response_v5(case(), response([fact]))
    assert bundle.envelopes[0].error_type == reason
    assert bundle.envelopes[1].valid and bundle.envelopes[2].valid


def test_v5_root_truncation_and_ordering_fail_closed_deterministically() -> None:
    wrong, _ = parse_extraction_response_v5(case(), response([], 2))
    truncated, _ = parse_extraction_response_v5(
        case(), response([]), completion_reason="length"
    )
    assert {item.error_type for item in wrong.envelopes} == {"turn_count_mismatch"}
    assert {item.error_type for item in truncated.envelopes} == {"generation_length"}
    facts = [
        {"turn": 2, "key": "watering", "value": "weekly", "strength": "confirmed"},
        {"turn": 0, "key": "plant", "value": "fern", "strength": "confirmed"},
    ]
    first, _ = parse_extraction_response_v5(case(), response(facts))
    second, _ = parse_extraction_response_v5(case(), response(list(reversed(facts))))
    assert first.to_dict() == second.to_dict()


def test_v5_prompt_contains_no_gold_or_private_benchmark_fields() -> None:
    prompt = build_extraction_prompt_v5(case())
    assert "gold" not in prompt.lower()
    assert "has_answer" not in prompt
    assert "answer_session_ids" not in prompt
    assert "KNOWN_SLOTS" in prompt
    payload = json.loads(prompt.split("SESSION_JSON:\n", 1)[1])
    assert set(payload) == {"known_slots", "session_id", "turns"}


class PerfectClient:
    cases: dict[str, SessionCase] = {}

    def __init__(self, budget: RequestBudget) -> None:
        self.budget = budget

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        payload = json.loads(prompt.split("SESSION_JSON:\n", 1)[1])
        case_id = payload["session_id"]
        facts: list[dict] = []
        if case_id == "v5-sparse":
            facts = [{"turn": 2, "key": "desk plant", "value": "a fern", "strength": "confirmed"}]
        elif case_id == "v5-multi":
            facts = [
                {"turn": 4, "key": "camera lens", "value": "50mm prime lens", "strength": "confirmed"},
                {"turn": 4, "key": "camera location", "value": "hall closet", "strength": "confirmed"},
            ]
        elif case_id == "v5-correction":
            facts = [{"turn": 6, "key": "garden visit cadence", "value": "every week", "strength": "correction"}]
        elif case_id in self.cases:
            source = self.cases[case_id]
            known = {slot.slot_key: slot.display_key for slot in source.known_slots}
            facts = [
                {
                    "turn": fact.turn,
                    "key": known.get(fact.slot_key, fact.slot_key),
                    "value": fact.value,
                    "strength": fact.strength,
                }
                for fact in source.gold
            ]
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
    result = run_v5_preflight(
        tmp_path,
        authorized=True,
        authorized_max_requests=PREFLIGHT_REQUESTS,
        client_factory=PerfectClient,
    )
    assert result["passed"]
    return tmp_path / "perception_v5_preflight.json"


def test_v5_preflight_and_heldout_gate_exact_accounting(tmp_path: Path) -> None:
    preflight = passing_preflight(tmp_path / "preflight")
    PerfectClient.cases = {
        item.case_id: item for item in load_cases(CORPUS / "heldout.jsonl")
    }
    result = run_v5_heldout_gate(
        CORPUS,
        tmp_path / "gate",
        preflight,
        authorized=True,
        authorized_max_requests=GATE_MAX_REQUESTS,
        client_factory=PerfectClient,
    )
    assert result["passed"]
    assert result["requests"] == 90
    assert result["retries"] == 0
    assert result["metrics"]["primary_valid"] == 60
    assert result["metrics"]["precision"] == 1.0
    assert result["metrics"]["recall"] == 1.0
    assert result["metrics"]["known_slot_reuse"] == 12


def test_v5_cloud_gates_require_exact_authorization(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="exactly five"):
        run_v5_preflight(
            tmp_path,
            authorized=True,
            authorized_max_requests=4,
            client_factory=PerfectClient,
        )
    with pytest.raises(PermissionError, match="exactly 100"):
        run_v5_heldout_gate(
            CORPUS,
            tmp_path,
            tmp_path / "missing.json",
            authorized=True,
            authorized_max_requests=99,
            client_factory=PerfectClient,
        )
