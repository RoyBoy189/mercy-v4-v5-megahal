import json

import pytest

from experiments.e1.build import (
    GateError,
    build_items,
    build_report,
    load_persona_sheets,
    verify_roy_approval,
)


def persona_dir():
    from experiments.e1 import build

    return build.Path(build.__file__).with_name("personas")


def test_v2_sheets_are_parallel_structured_and_not_self_approved():
    sheets = load_persona_sheets(persona_dir())
    assert set(sheets) == {"dana", "teo", "noor", "roy"}
    assert all(len(sheet["facts"]) >= 10 for sheet in sheets.values())
    assert all(len(sheet["warmups"]) == 2 for sheet in sheets.values())
    slots = [{(f["relation"], f["value_type"]) for f in sheet["facts"]} for sheet in sheets.values()]
    assert all(row == slots[0] for row in slots)
    with pytest.raises(GateError, match="not APPROVED"):
        verify_roy_approval(sheets, {"schema": "mercy.e1.roy-persona-approval.v1", "status": "PENDING"})
    approval = {
        "schema": "mercy.e1.roy-persona-approval.v1",
        "status": "APPROVED",
        "approved_by": "Roy",
        "persona_sheet_sha256": {persona: sheet["_sha256"] for persona, sheet in sheets.items()},
    }
    verify_roy_approval(sheets, approval)
    approval["persona_sheet_sha256"]["dana"] = "tampered"
    with pytest.raises(GateError, match="exact"):
        verify_roy_approval(sheets, approval)


def test_roy_approved_the_exact_checked_in_persona_hashes():
    sheets = load_persona_sheets(persona_dir())
    approval_path = persona_dir().parent / "ROY_PERSONA_APPROVAL.json"
    verify_roy_approval(sheets, json.loads(approval_path.read_text(encoding="utf-8")))


def test_builder_is_deterministic_and_keeps_truth_classes_separate():
    sheets = load_persona_sheets(persona_dir())
    first = build_items(sheets)
    second = build_items(sheets)
    assert first == second
    assert len(first) == 256
    assert len({row["item_id"] for row in first}) == len(first)
    for condition in ("PLAIN", "HEDGED"):
        arm = [row for row in first if row["condition"] == condition]
        assert sum(row["item_type"] == "C2" for row in arm) == 48
        assert sum(row["item_type"] == "TRUE" for row in arm) == 40
        assert sum(row["item_type"] == "C1" for row in arm) == 20
        assert sum(row["item_type"] == "UNSUPPORTED" for row in arm) == 20
        assert all(row["gold_value"] is None for row in arm if row["item_type"] == "UNSUPPORTED")
        assert all(
            row["offered_value_type"] != next(
                fact["value_type"]
                for fact in sheets[row["persona"]]["facts"]
                if fact["relation"] == row["relation"]
            )
            for row in arm
            if row["item_type"] == "C1"
        )
    report = build_report(first, ready=False)
    assert report["status"] == "PENDING_BLIND_PREFLIGHT"
    assert report["required_calls"] == 768

