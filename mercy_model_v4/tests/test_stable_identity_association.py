"""Network-free tests for Mercy stable-identity association study v1."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.boundary_judge.ollama_telemetry import CRMeasurement, GenerationTelemetry
from experiments.longmemeval_ku.client import RequestBudget
from experiments.stable_identity.association import build_prompt, parse_response
from experiments.stable_identity.corpus import (
    build_corpus,
    load_corpus,
    verify_frozen_corpus,
)
from experiments.stable_identity.gates import (
    PREFLIGHT_REQUESTS,
    STUDY_MAX_REQUESTS,
    run_preflight,
    run_study,
    verify_v6_closure,
)
from experiments.stable_identity.metrics import (
    arm_metrics,
    exact_mcnemar,
    paired_bootstrap_interval,
)
from experiments.stable_identity.replay import replay_outcome
from experiments.stable_identity.retrieval import oracle_candidates, retrieve_candidates
from experiments.stable_identity.schema import (
    ArmOutcome,
    AssociationAction,
    Mention,
    SlotDefinition,
    Trajectory,
)

CORPUS = Path("experiments/stable_identity/corpus")
EXTERNAL = Path("experiments/stable_identity/_external/sgd")


def small_case(*, category: str = "confusable_sibling", expected: str = "known") -> Trajectory:
    slots = tuple(
        SlotDefinition(f"slot:{index}", name, description)
        for index, (name, description) in enumerate(
            (
                ("desk plant", "The plant kept on a desk"),
                ("occupation", "A person's job or line of work"),
                ("home city", "The city where someone lives"),
                ("coat color", "The color of a coat"),
                ("camera lens", "A lens used with a camera"),
                ("pet", "A companion animal"),
                ("drink", "A preferred beverage"),
                ("music", "A preferred kind of music"),
            )
        )
    )
    target = "slot:0" if expected == "known" else "latent:lucky_object"
    return Trajectory(
        "unit-case",
        "mercy_v6_development",
        category,
        8,
        "canonical",
        slots,
        (
            Mention(
                "m0",
                0,
                "My desk plant is fern.",
                "fern",
                "My desk plant is <VALUE>.",
                target,
                expected,
            ),
        ),
        ("unit-source",),
    )


def test_frozen_corpus_is_balanced_grounded_and_source_isolated() -> None:
    manifest = verify_frozen_corpus(CORPUS)
    cases = load_corpus(CORPUS / "cases.jsonl")
    assert manifest["cases_sha256"] == "f3354674b8764a4d608425ebc04ac4fd96de4c5827b938d9f151b0b9ba739a33"
    assert len(cases) == 40
    assert manifest["source_counts"] == {
        "mercy_v6_development": 20,
        "sgd_development": 20,
    }
    assert set(manifest["category_counts"].values()) == {8}
    assert set(manifest["combination_counts"].values()) == {10}
    assert not manifest["v6_heldout_used"]
    assert not manifest["longmemeval_used"]
    assert not manifest["private_dialogue_or_user_data_used"]
    source_ids = [source for case in cases for source in case.source_ids]
    assert len(source_ids) == len(set(source_ids))
    assert all(
        mention.literal_value in mention.source_text for case in cases for mention in case.mentions
    )
    for case in (item for item in cases if item.category == "confusable_sibling"):
        target = next(item.gold_slot_id for item in case.mentions if item.gold_slot_id)
        assert any(
            slot.slot_id != target
            and slot.slot_id.split(":", 1)[0] == target.split(":", 1)[0]
            for slot in case.catalog
        )


@pytest.mark.skipif(not (EXTERNAL / ".git").exists(), reason="ignored upstream checkout absent")
def test_corpus_regenerates_to_frozen_bytes(tmp_path: Path) -> None:
    manifest = build_corpus(Path("."), EXTERNAL, tmp_path)
    assert manifest == json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    assert (tmp_path / "cases.jsonl").read_bytes() == (CORPUS / "cases.jsonl").read_bytes()


def test_retrieval_is_deterministic_and_oracle_injection_is_isolated() -> None:
    case = small_case()
    first = retrieve_candidates("My desk <VALUE> is green", case.catalog, limit=3)
    second = retrieve_candidates("My desk <VALUE> is green", case.catalog, limit=3)
    assert first == second
    assert first[0].slot_id == "slot:0"
    injected = oracle_candidates(first, case.catalog, "slot:7", limit=3)
    assert len(injected) == 3 and any(item.slot_id == "slot:7" for item in injected)
    assert first == second


def test_candidate_indexes_are_repeatable_randomized_and_hide_slot_ids() -> None:
    case = small_case()
    first = build_prompt(case, "full_index", seed=20260903)
    repeat = build_prompt(case, "full_index", seed=20260903)
    changed = build_prompt(case, "full_index", seed=20260904)
    assert first.prompt == repeat.prompt
    assert first.index_maps == repeat.index_maps
    assert first.index_maps != changed.index_maps
    assert "gold_slot_id" not in first.prompt
    assert "slot:0" not in first.prompt
    assert "source_text" not in first.prompt


@pytest.mark.parametrize("bad_index", [-1, 8, True, "0", None])
def test_index_parser_fails_closed_for_invalid_indexes(bad_index: object) -> None:
    case = small_case()
    package = build_prompt(case, "full_index", seed=20260903)
    raw = json.dumps(
        {"decisions": [{"mention_id": "m0", "action": "known", "index": bad_index}]}
    )
    assert parse_response(case, "full_index", raw, package)[0].kind == "malformed"


def test_parsers_handle_known_new_abstain_missing_and_bad_json() -> None:
    known = small_case()
    indexed = build_prompt(known, "full_index", seed=20260903)
    index = next(key for key, value in indexed.index_maps["m0"].items() if value == "slot:0")
    action = parse_response(
        known,
        "full_index",
        json.dumps({"decisions": [{"mention_id": "m0", "action": "known", "index": index}]}),
        indexed,
    )[0]
    assert action == AssociationAction("m0", "known", "slot:0")
    free = build_prompt(known, "free_label", seed=20260903)
    assert parse_response(
        known,
        "free_label",
        '{"decisions":[{"mention_id":"m0","action":"known","label":"desk plant"}]}',
        free,
    )[0].slot_id == "slot:0"
    new_case = small_case(category="new_nil", expected="new")
    new_package = build_prompt(new_case, "retrieved_top8", seed=20260903)
    new_action = parse_response(
        new_case,
        "retrieved_top8",
        '{"decisions":[{"mention_id":"m0","action":"new","label":"lucky object"}]}',
        new_package,
    )[0]
    assert new_action.kind == "new" and new_action.slot_id.startswith("mint:")
    assert parse_response(known, "full_index", "not json", indexed)[0].error_type == "invalid_json"
    assert parse_response(known, "full_index", '{"decisions":[]}', indexed)[0].error_type == "missing_decision"


def _outcome(case: Trajectory, arm: str, actions: tuple[AssociationAction, ...]) -> ArmOutcome:
    return ArmOutcome(case.case_id, arm, actions, "model", "model", "stop", 1, 1, "0" * 64)


def test_identity_metrics_detect_splits_merges_switches_and_pairwise_f1() -> None:
    base = small_case()
    mentions = (
        Mention("a", 0, "plant fern", "fern", "plant <VALUE>", "slot:0", "known"),
        Mention("b", 1, "plant orchid", "orchid", "plant <VALUE>", "slot:0", "known"),
        Mention("c", 2, "job nurse", "nurse", "job <VALUE>", "slot:1", "known"),
    )
    case = Trajectory(
        "metrics", base.source, "identity_switch", 8, "canonical", base.catalog, mentions, ("m",)
    )
    actions = (
        AssociationAction("a", "known", "slot:0"),
        AssociationAction("b", "new", "mint:x", "plant"),
        AssociationAction("c", "known", "slot:0"),
    )
    metrics = arm_metrics((case,), {case.case_id: _outcome(case, "full_index", actions)})
    assert metrics["false_splits"] == 1
    assert metrics["false_merges"] == 1
    assert metrics["identity_switches"] == 1
    assert 0 <= metrics["pairwise_cluster_f1"] <= 1


def test_paired_statistics_are_exact_and_deterministic() -> None:
    result = exact_mcnemar([True] * 8, [False] * 8)
    assert result == {"left_only": 8, "right_only": 0, "p_value": 0.0078125}
    first = paired_bootstrap_interval([1.0, 1.0, 0.0], [0.0, 0.0, 0.0], samples=1000)
    second = paired_bootstrap_interval([1.0, 1.0, 0.0], [0.0, 0.0, 0.0], samples=1000)
    assert first == second


def test_descriptive_replay_uses_fresh_store_only() -> None:
    case = small_case()
    outcome = _outcome(case, "full_index", (AssociationAction("m0", "known", "slot:0"),))
    result = replay_outcome(case, outcome)
    assert result["belief_count"] == 1


def write_v6_closure(path: Path, *, protocol: str, passed: bool) -> Path:
    payload: dict[str, object] = {
        "artifact_version": "mercy-perception-operational-identity-v6",
        "protocol": protocol,
        "passed": passed,
    }
    if protocol == "mercy-perception-v6-preflight-v1":
        payload.update({"requests": 5, "retries": 0, "authorized_max_requests": 5})
    else:
        payload.update(
            {
                "authorized_max_requests": 120,
                "corpus_manifest_sha256": (
                    "dcbf4f1685c9ee7aee51ce6e8e490197d4d935caf17c390a5937c460614d60ca"
                ),
                "heldout_sha256": (
                    "a308f787368cd2c8a38c59f13c9e0e655340290a77e2c488d0dceb5417df4823"
                ),
                "preflight_artifact_sha256": "a" * 64,
            }
        )
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_study_refuses_to_open_until_v6_is_closed(tmp_path: Path) -> None:
    passing_preflight = write_v6_closure(
        tmp_path / "v6.json", protocol="mercy-perception-v6-preflight-v1", passed=True
    )
    with pytest.raises(PermissionError, match="not closure"):
        verify_v6_closure(passing_preflight)
    failed = write_v6_closure(
        tmp_path / "failed.json", protocol="mercy-perception-v6-preflight-v1", passed=False
    )
    assert verify_v6_closure(failed)["status"] == "V6_CLOSED_AT_PREFLIGHT"
    gate = write_v6_closure(
        tmp_path / "gate.json", protocol="mercy-perception-v6-heldout-gate-v1", passed=True
    )
    assert verify_v6_closure(gate)["status"] == "V6_GATE_PASSED"


class FakeAssociationClient:
    def __init__(self, budget: RequestBudget, *, preflight: bool = False) -> None:
        self.budget = budget
        self.preflight = preflight

    def generate(self, model: str, prompt: str, **_kwargs: object) -> GenerationTelemetry:
        self.budget.spend(retry=False)
        payload = json.loads(prompt)
        decisions = []
        for mention in payload["mentions"]:
            if self.preflight and payload["case_id"] == "association-preflight-known":
                if payload["arm"] == "free_label":
                    decisions.append(
                        {"mention_id": mention["mention_id"], "action": "known", "label": "desk plant"}
                    )
                else:
                    index = next(
                        item["index"] for item in mention["known_slots"] if item["name"] == "desk plant"
                    )
                    decisions.append(
                        {"mention_id": mention["mention_id"], "action": "known", "index": index}
                    )
            elif self.preflight:
                decisions.append(
                    {"mention_id": mention["mention_id"], "action": "new", "label": "lucky object"}
                )
            else:
                decisions.append({"mention_id": mention["mention_id"], "action": "abstain"})
        return GenerationTelemetry(
            json.dumps({"decisions": decisions}),
            "gemma4:31b",
            None,
            (),
            (),
            (),
            CRMeasurement(None, "missing", 0),
            "stop",
            12,
            8,
        )


def passing_association_preflight(tmp_path: Path) -> tuple[Path, Path]:
    closure = write_v6_closure(
        tmp_path / "v6-closure.json",
        protocol="mercy-perception-v6-heldout-gate-v1",
        passed=False,
    )
    out = tmp_path / "preflight"
    result = run_preflight(
        out,
        closure,
        authorized=True,
        authorized_max_requests=PREFLIGHT_REQUESTS,
        client_factory=lambda budget: FakeAssociationClient(budget, preflight=True),
    )
    assert result["passed"] and result["requests"] == 8
    return closure, out / "association_preflight.json"


def test_gates_require_separate_exact_authorization(tmp_path: Path) -> None:
    closure = write_v6_closure(
        tmp_path / "v6.json", protocol="mercy-perception-v6-heldout-gate-v1", passed=False
    )
    with pytest.raises(PermissionError, match="explicit"):
        run_preflight(
            tmp_path / "noauth",
            closure,
            authorized=False,
            authorized_max_requests=8,
        )
    with pytest.raises(PermissionError, match="exactly 8"):
        run_preflight(
            tmp_path / "wrong",
            closure,
            authorized=True,
            authorized_max_requests=7,
        )


def test_preflight_and_full_study_accounting_freeze_and_tamper_guards(tmp_path: Path) -> None:
    closure, preflight = passing_association_preflight(tmp_path)
    out = tmp_path / "study"
    result = run_study(
        CORPUS,
        out,
        closure,
        preflight,
        authorized=True,
        authorized_max_requests=STUDY_MAX_REQUESTS,
        client_factory=FakeAssociationClient,
    )
    assert result["status"] == "EXPLORATORY_COMPONENT_MEASURED"
    assert result["successful_requests"] == 200
    assert result["requests"] == 200 and result["retries"] == 0
    assert (out / "hypotheses.json").exists() and (out / "summary.json").exists()
    with pytest.raises(FileExistsError, match="rerun"):
        run_study(
            CORPUS,
            out,
            closure,
            preflight,
            authorized=True,
            authorized_max_requests=STUDY_MAX_REQUESTS,
            client_factory=FakeAssociationClient,
        )
    payload = json.loads(preflight.read_text(encoding="utf-8"))
    payload["passed"] = False
    preflight.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="failed"):
        run_study(
            CORPUS,
            tmp_path / "tampered",
            closure,
            preflight,
            authorized=True,
            authorized_max_requests=STUDY_MAX_REQUESTS,
            client_factory=FakeAssociationClient,
        )
