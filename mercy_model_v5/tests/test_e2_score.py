import hashlib
import json

import pytest

from experiments.e2.build import LABELS
from experiments.e2.score import score_e2, verify_freeze


def _fixtures():
    population = []
    gold = {}
    predictions = {}
    for i in range(200):
        rid = f"e2.real.{i:03d}"
        label = LABELS[i % len(LABELS)]
        population.append(
            {
                "record_id": rid,
                "is_control": False,
                "source_group": "historical" if i < 100 else "fl_ask",
                "run_id": f"run{i % 7}",
            }
        )
        gold[rid] = {"labels": [label], "cant_tell": False, "first_to_serve": label, "invalid_turn": False}
        predictions[rid] = {"labels": [label], "abstain": False, "first_to_serve": label}
    controls = []
    for i in range(20):
        rid = f"e2.control.{i:02d}"
        controls.append({"record_id": rid, "is_control": True})
        gold[rid] = {"labels": [], "cant_tell": False, "first_to_serve": None, "invalid_turn": True}
    return population, [*population, *controls], gold, predictions


def test_perfect_union_passes_with_external_gold_and_roy_40():
    population, packet, gold, predictions = _fixtures()
    roy_ids = [row["record_id"] for row in population[:20] + population[100:120]]
    result = score_e2(
        population,
        packet,
        gold,
        {"fixed_precedence_union": predictions, "question_mark_v1": predictions},
        roy_labels={rid: gold[rid] for rid in roy_ids},
    )
    assert result["status"] == "COMPLETE"
    assert result["verdict"] == "ACT_VIEW_ADMISSIBLE"
    assert result["scores"]["fixed_precedence_union"]["fl_ask"]["macro_f1_abstain_is_miss"] == 1.0
    assert result["roy_sonnet_agreement"]["macro_kappa"] == 1.0


def test_controls_can_void_an_otherwise_perfect_result():
    population, packet, gold, predictions = _fixtures()
    for row in packet:
        if row["is_control"]:
            gold[row["record_id"]]["invalid_turn"] = False
    result = score_e2(population, packet, gold, {"fixed_precedence_union": predictions})
    assert result["verdict"] == "VOID_DECOY_CHECK"


def test_roy_waiver_completes_without_fabricating_agreement():
    population, packet, gold, predictions = _fixtures()
    result = score_e2(
        population,
        packet,
        gold,
        {"fixed_precedence_union": predictions},
        human_agreement_waived=True,
        second_model_labels=gold,
    )
    assert result["status"] == "COMPLETE_WITH_HUMAN_AGREEMENT_UNAVAILABLE"
    assert result["roy_sonnet_agreement"] is None
    assert result["limitations"] == ["LABELLER_ANCHORED_NO_HUMAN_ANCHOR"]
    assert result["model_model_stability"]["instrument_class"] == "MODEL_MODEL"
    assert result["agreed_subset_robustness"]["agreed_share"] == 1.0


def test_waiver_waits_for_second_blind_pass():
    population, packet, gold, predictions = _fixtures()
    result = score_e2(
        population,
        packet,
        gold,
        {"fixed_precedence_union": predictions},
        human_agreement_waived=True,
    )
    assert result["status"] == "PENDING_SECOND_BLIND_PASS"


def test_disagreement_sensitive_threshold_is_undecided():
    population, packet, gold, predictions = _fixtures()
    second = json.loads(json.dumps(gold))
    # Keep only fl-ask examples from one label in the agreement subset. The
    # primary full score passes, while the agreed subset macro-F1 cannot.
    for row in population[100:]:
        rid = row["record_id"]
        if gold[rid]["labels"] != [LABELS[0]]:
            second[rid]["labels"] = []
    result = score_e2(
        population,
        packet,
        gold,
        {"fixed_precedence_union": predictions},
        human_agreement_waived=True,
        second_model_labels=second,
    )
    assert result["primary_verdict"] == "ACT_VIEW_ADMISSIBLE"
    assert result["verdict"] == "UNDECIDED_GOLD_SENSITIVE"


def test_e2_freeze_rejects_changed_corpus(tmp_path):
    prereg, predictions, corpus = tmp_path / "prereg.md", tmp_path / "pred.json", tmp_path / "corpus.jsonl"
    prereg.write_text("frozen", encoding="utf-8")
    predictions.write_text("{}", encoding="utf-8")
    corpus.write_text("{}\n", encoding="utf-8")
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()  # noqa: E731
    freeze = tmp_path / "freeze.json"
    freeze.write_text(
        json.dumps(
            {
                "schema": "mercy.e2.freeze.v1",
                "status": "FROZEN",
                "prereg_sha256": digest(prereg),
                "predictions_sha256": digest(predictions),
                "corpus_hashes": {str(corpus): digest(corpus)},
            }
        ),
        encoding="utf-8",
    )
    verify_freeze(freeze, prereg, predictions, [corpus])
    corpus.write_text("changed\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="corpus hashes"):
        verify_freeze(freeze, prereg, predictions, [corpus])

