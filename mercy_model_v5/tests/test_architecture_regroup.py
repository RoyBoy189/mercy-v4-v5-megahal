from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from experiments.architecture_regroup import audit


def test_frozen_design_and_sources_verify():
    assert audit.verify_design()["authorization"] == "NONE"
    assert len(audit.verify_sources()) == 14


def test_primary_decision_matches_frozen_prediction():
    result = audit.run_audit()
    assert result["verdict"] == "DEVELOPMENTAL_AGENT_FIRST"
    assert result["winner"] == "DEVELOPMENTAL_AGENT"
    assert result["prediction_matched"] is False
    assert result["preflight"] == {
        "needed": False,
        "status": "NOT_RUN_NO_TIE",
        "calls": 0,
    }


def test_broad_paths_are_repeat_risk_and_explicit_paths_are_credible():
    result = audit.run_audit()
    rows = {row["path"]: row for row in result["ranking"]}
    assert rows["COMPANION"]["repeat_risk"]
    assert rows["CONVERSATIONAL_LEARNER"]["repeat_risk"]
    assert rows["DEVELOPMENTAL_AGENT"]["credible"]
    assert rows["RELATIONSHIP_APPRENTICE"]["credible"]
    assert len(rows["RELATIONSHIP_APPRENTICE"]["killed"]) == 0


def test_lexicographic_order_is_not_weighted_rescue():
    result = audit.run_audit()
    ranking = result["ranking"]
    assert [row["path"] for row in ranking[:2]] == [
        "DEVELOPMENTAL_AGENT",
        "RELATIONSHIP_APPRENTICE",
    ]
    # Higher product value cannot rescue the companion from killed dependencies.
    assert ranking[-1]["path"] in {"COMPANION", "CONVERSATIONAL_LEARNER"}
    assert all(row["rank_tuple"][0] == 0 for row in ranking[:2])
    assert all(row["rank_tuple"][0] == 1 for row in ranking[2:])


def test_teaching_authority_only_allows_explicit_updates():
    result = audit.run_audit()
    permitted = {
        row["kind"] for row in result["teaching_authority"] if row["may_update"]
    }
    assert permitted == {"explicit_demonstration", "explicit_correction"}


def test_result_build_is_byte_deterministic(tmp_path: Path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    receipt_a = audit.write_audit(first)
    receipt_b = audit.write_audit(second)
    assert receipt_a == receipt_b
    assert sorted(path.name for path in first.iterdir()) == sorted(
        path.name for path in second.iterdir()
    )
    for left in first.iterdir():
        assert left.read_bytes() == (second / left.name).read_bytes()


def test_design_tampering_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    for name in ("PREREG.md", "PREDICTIONS.json", "DECISION_INPUTS.json", "SOURCE_MANIFEST.json", "DESIGN_FREEZE.json"):
        (tmp_path / name).write_bytes((audit.HERE / name).read_bytes())
    with (tmp_path / "PREDICTIONS.json").open("a", encoding="utf-8") as handle:
        handle.write("\n")
    monkeypatch.setattr(audit, "HERE", tmp_path)
    with pytest.raises(RuntimeError, match="design hash mismatch"):
        audit.verify_design()


def test_scoring_makes_no_network_call(monkeypatch: pytest.MonkeyPatch):
    def refused(*_args, **_kwargs):
        raise AssertionError("network attempted")

    monkeypatch.setattr(socket, "create_connection", refused)
    result = audit.run_audit()
    assert result["verdict"] == "DEVELOPMENTAL_AGENT_FIRST"


def test_every_capability_evidence_id_is_manifested():
    inputs = json.loads((audit.HERE / "DECISION_INPUTS.json").read_text(encoding="utf-8"))
    sources = json.loads((audit.HERE / "SOURCE_MANIFEST.json").read_text(encoding="utf-8"))["sources"]
    for record in inputs["capabilities"].values():
        assert set(record["evidence"]).issubset(sources)
