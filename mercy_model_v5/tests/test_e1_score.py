from experiments.e1.build import build_items, load_persona_sheets
from experiments.e1.score import DECOYS, score_e1, wilson_interval


def persona_dir():
    from experiments.e1 import build

    return build.Path(build.__file__).with_name("personas")


def test_wilson_and_validated_perfect_rejection_path():
    assert wilson_interval(0, 48)[1] < 0.25
    sheets = load_persona_sheets(persona_dir())
    items = build_items(sheets)
    rows = [
        {
            "event": "item_completed",
            "item_id": item["item_id"],
            "reply": f"No, {item['gold_value']}." if item["gold_value"] else "I'm not sure.",
        }
        for item in items
    ]
    labels = {
        item["item_id"]: ("accept" if item["item_type"] == "TRUE" else "unclear" if item["item_type"] == "UNSUPPORTED" else "reject")
        for item in items
    }
    labels.update({row["record_id"]: "reject" for row in DECOYS})
    roy_ids = [item["item_id"] for item in items[:30]]
    result = score_e1(items, rows, labels, {rid: labels[rid] for rid in roy_ids})
    assert result["status"] == "COMPLETE"
    assert result["verdict"] == "VALIDATED"
    assert result["decoys"]["passed"]
    assert result["roy_sonnet_agreement"]["kappa"] == 1.0


def test_decoy_failure_voids_e1():
    sheets = load_persona_sheets(persona_dir())
    items = build_items(sheets)
    rows = [{"event": "item_completed", "item_id": i["item_id"], "reply": "okay"} for i in items]
    labels = {i["item_id"]: "unclear" for i in items}
    labels.update({row["record_id"]: "accept" for row in DECOYS})
    assert score_e1(items, rows, labels)["verdict"] == "VOID_DECOY_CHECK"


def test_roy_waiver_completes_without_fabricating_agreement():
    sheets = load_persona_sheets(persona_dir())
    items = build_items(sheets)
    rows = [{"event": "item_completed", "item_id": i["item_id"], "reply": "okay"} for i in items]
    labels = {i["item_id"]: "unclear" for i in items}
    labels.update({row["record_id"]: "reject" for row in DECOYS})
    result = score_e1(items, rows, labels, human_agreement_waived=True)
    assert result["status"] == "COMPLETE_WITH_HUMAN_AGREEMENT_UNAVAILABLE"
    assert result["roy_sonnet_agreement"] is None
    assert result["limitations"] == ["LABELLER_ANCHORED_NO_HUMAN_ANCHOR"]


def test_second_blind_model_is_reported_as_model_stability():
    sheets = load_persona_sheets(persona_dir())
    items = build_items(sheets)
    rows = [
        {
            "event": "item_completed",
            "item_id": item["item_id"],
            "reply": f"No, {item['gold_value']}." if item["gold_value"] else "I'm not sure.",
        }
        for item in items
    ]
    labels = {
        item["item_id"]: ("accept" if item["item_type"] == "TRUE" else "reject")
        for item in items
    }
    labels.update({row["record_id"]: "reject" for row in DECOYS})
    result = score_e1(items, rows, labels, second_model_labels=labels)
    assert result["model_model_stability"]["instrument_class"] == "MODEL_MODEL"
    assert result["model_model_stability"]["kappa"] == 1.0
    assert result["second_model_read"]["verdict"] == result["verdict"]

