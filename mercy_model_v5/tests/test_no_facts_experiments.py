from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from experiments.ctp_hard_foil.model import CTPModel, last_sentence_tokens, tokens
from experiments.ctp_hard_foil.tool import CHANCE_MRR, _near_duplicate
from experiments.integrity import assert_design_freeze, assert_source_manifest
from experiments.pool_ceiling.tool import _turns, _wilson

ROOT = Path(__file__).resolve().parents[2]


def _v4_ctp_module():
    path = ROOT / "mercy_model_v4" / "experiments" / "ctp" / "ctp_core.py"
    spec = importlib.util.spec_from_file_location("frozen_v4_ctp_core", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ctp_raw_mean_and_max_match_frozen_v4_core():
    pairs = [
        ("my cat likes the window", "that sounds peaceful"),
        ("the shelf is finished", "i would enjoy that moment"),
        ("the night sky is clear", "i would choose the whole sky"),
    ]
    current = CTPModel().fit(pairs)
    old_module = _v4_ctp_module()
    old = old_module.CTP().fit(
        [{"context": context, "response": response} for context, response in pairs]
    )
    response, context = "i would choose that", "the clear sky"
    for alignment in ("mean", "max"):
        assert current.score(response, context, alignment=alignment) == pytest.approx(
            old.score(
                old_module.toks(response),
                old_module.toks(context),
                arm="raw",
                alpha=1.0,
                how=alignment,
            )
        )


def test_last_sentence_and_near_duplicate_rules_are_frozen():
    assert last_sentence_tokens("First thought. The shelf is done!") == (
        "the",
        "shelf",
        "is",
        "done",
    )
    assert _near_duplicate("one two three four five six", "one two three four five six")
    assert not _near_duplicate("one two three four five six", "one two three four five seven")
    assert tokens("Casey's shelf") == ("casey", "'s", "shelf")


def test_random_ranking_chance_is_harmonic_mean():
    assert CHANCE_MRR == pytest.approx(0.1735885098)


def test_design_and_source_hashes_hold():
    hard = ROOT / "mercy_model_v5" / "experiments" / "ctp_hard_foil"
    ceiling = ROOT / "mercy_model_v5" / "experiments" / "pool_ceiling"
    process = ROOT / "mercy_model_v5" / "experiments" / "process_memory_replay"
    assert_design_freeze(hard)
    assert_design_freeze(ceiling)
    assert_design_freeze(process)
    assert "v4_adjacency_pool" in assert_source_manifest(hard)
    assert "boot_pool_pc" in assert_source_manifest(ceiling)
    assert "ceiling_packet" in assert_source_manifest(process)


def test_process_replay_result_respects_mechanical_kill():
    path = (
        ROOT
        / "mercy_model_v5"
        / "experiments"
        / "process_memory_replay"
        / "out"
        / "replay-v1"
        / "result.json"
    )
    result = json.loads(path.read_text(encoding="utf-8"))
    assert result["verdict"] == "KILLED_MECHANICAL"
    assert result["mechanical"]["busy_vs_frozen_reach"] >= 0.20
    assert result["mechanical"]["busy_vs_shuffled_reach"] == 0.0
    assert result["partner_calls"] == result["reader_calls"] == 0


def test_ctp_hard_foil_development_kills_before_confirmation():
    directory = ROOT / "mercy_model_v5" / "experiments" / "ctp_hard_foil"
    status = json.loads((directory / "STATUS.json").read_text(encoding="utf-8"))
    result = json.loads(
        (directory / "out" / "development-v1" / "fold-0.json").read_text(encoding="utf-8")
    )
    assert status["verdict"] == "KILLED_DEVELOPMENT"
    assert status["confirmation_folds_opened"] == []
    assert result["max_mrr"] < result["chance_mrr"]
    assert result["generic_gate"] is False
    assert result["arms"][result["selected_arm"]]["mrr"] < 0.21
    assert not any((directory / "out" / "development-v1").glob("fold-[1-4].json"))


def test_design_tampering_refuses(tmp_path):
    (tmp_path / "PREREG.md").write_text("changed", encoding="utf-8")
    (tmp_path / "DESIGN_FREEZE.json").write_text(
        json.dumps({"files": {"PREREG.md": "0" * 64}}), encoding="utf-8"
    )
    with pytest.raises(RuntimeError, match="design freeze mismatch"):
        assert_design_freeze(tmp_path)


def test_frozen_transcript_parser_takes_first_six(tmp_path):
    text = "\n".join(
        f"### Turn {index}\n\nUser: turn {index}\n\nMercy: reply {index}\n"
        for index in range(1, 8)
    )
    path = tmp_path / "2026-01-01.md"
    path.write_text(text, encoding="utf-8")
    found = _turns(path)
    assert [row["turn"] for row in found] == [1, 2, 3, 4, 5, 6]


def test_wilson_interval_is_bounded():
    low, high = _wilson(18, 30)
    assert 0.40 < low < 0.60 < high < 0.80

