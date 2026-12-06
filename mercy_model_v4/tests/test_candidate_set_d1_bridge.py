from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO / "experiments" / "room_reading" / "candidate_set_d1_bridge.py"
SPEC = importlib.util.spec_from_file_location("candidate_set_d1_bridge", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
bridge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)


def test_import_is_side_effect_free(capsys: pytest.CaptureFixture[str]) -> None:
    before = list(sys.path)
    spec = importlib.util.spec_from_file_location("candidate_set_d1_bridge_fresh", MODULE_PATH)
    assert spec is not None and spec.loader is not None
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)

    assert sys.path == before
    assert capsys.readouterr().out == ""


def test_frozen_d1_population_and_baseline() -> None:
    bridge.assert_frozen()
    mapping, labels = bridge.load_d1()
    contexts = bridge.d1_fault_contexts(mapping, labels)

    assert len(contexts) == 20
    assert [row["cid"] for row in contexts] == list(range(20))
    assert len({row["turn"] for row in contexts}) == 20


def test_anchor_selection_is_deterministic_and_balanced() -> None:
    mapping, labels = bridge.load_d1()
    first = bridge.select_anchors(mapping, labels)
    second = bridge.select_anchors(mapping, labels)

    assert first == second
    assert len(first) == 10
    assert sum(row["expected_acceptable"] for row in first) == 5
    assert len({row["source_n"] for row in first}) == 10


def test_bridge_gate_boundaries() -> None:
    per_reader = {"sonnet": 0.30, "opus": 0.30}
    assert not bridge.bridge_gate(5, 20, 0.80, per_reader)["PASS"]
    assert bridge.bridge_gate(6, 20, 0.80, per_reader)["PASS"]
    assert not bridge.bridge_gate(6, 20, 0.75, per_reader)["PASS"]
    assert not bridge.bridge_gate(6, 20, 0.80, {"sonnet": 0.30, "opus": 0.0})["PASS"]


def test_hash_refusal(tmp_path: Path) -> None:
    changed = tmp_path / "changed.txt"
    changed.write_text("changed", encoding="utf-8")
    with pytest.raises(RuntimeError, match="frozen input changed"):
        bridge.assert_hash(changed, "0" * 64)


def test_build_is_byte_deterministic_and_preserves_d1(tmp_path: Path) -> None:
    protected = [
        bridge.D1 / "MAP.sealed.json",
        bridge.D1 / "READER_INSTRUCTIONS.md",
        bridge.D1 / "d1_result.json",
    ]
    before = {path: bridge.sha256(path) for path in protected}
    first = tmp_path / "first"
    second = tmp_path / "second"

    receipt_1 = bridge.build(first)
    receipt_2 = bridge.build(second)

    assert receipt_1 == receipt_2
    for name in ("MAP.sealed.json", "view.json", "READER_INSTRUCTIONS.md", "build_receipt.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    assert sorted(path.read_bytes() for path in (first / "batches").glob("*.json")) == sorted(
        path.read_bytes() for path in (second / "batches").glob("*.json")
    )
    assert receipt_1["d1_fault_contexts"] == 20
    assert receipt_1["items"] <= 90
    assert receipt_1["item_judgments"] <= 180
    assert receipt_1["calls"] == {"partner": 0, "network": 0}
    assert json.loads((first / "MAP.sealed.json").read_text(encoding="utf-8"))
    assert {path: bridge.sha256(path) for path in protected} == before


def test_verify_refuses_changed_reader_wording(tmp_path: Path) -> None:
    out = tmp_path / "packet"
    bridge.build(out)
    (out / "READER_INSTRUCTIONS.md").write_text("changed", encoding="utf-8")
    with pytest.raises(RuntimeError, match="reader wording differs"):
        bridge.verify(out)
