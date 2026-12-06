from __future__ import annotations

import json
from pathlib import Path

import pytest
import torch

from experiments.learned_selector.data import (
    Example,
    build_vocabulary,
    reconstruct_histories,
    tokenize,
)
from experiments.learned_selector.evaluation import development_verdict, rank
from experiments.learned_selector.models import K3GRU, K2Bilinear, hard_negative_loss
from experiments.learned_selector.tool import network_canary
from mercy_v5.retrieval import PoolRow


def row(turn: int, context: str, response: str) -> PoolRow:
    return PoolRow("personachat", "dialogue", turn, context, response, "a->b")


def test_tokenizer_handles_contractions_punctuation_and_comma_marker() -> None:
    assert tokenize("I can't_wait_comma_ really?!") == ["i", "can't", "wait", ",", "really", "?", "!"]


def test_history_reconstruction_uses_only_causal_four_turn_window() -> None:
    rows = [
        row(1, "zero", "one"),
        row(2, "one", "two"),
        row(3, "two", "three"),
        row(4, "three", "four"),
        row(5, "four", "five"),
    ]
    histories = reconstruct_histories(rows)
    history = histories[rows[-1].source_id]
    assert "zero" not in history
    assert "one" in history
    assert history.endswith("four <turn>")
    assert history.count("<turn>") == 4


def test_vocabulary_is_frequency_then_lexically_deterministic() -> None:
    examples = [Example(row(1, "x", "z a"), "b a"), Example(row(2, "x", "z b"), "a")]
    first = build_vocabulary(examples, maximum=10)
    second = build_vocabulary(reversed(examples), maximum=10)
    assert first == second
    assert first.tokens[:5] == ("<pad>", "<unk>", "<partner>", "<mercy>", "<turn>")


def test_k2_and_k3_shapes_and_hard_loss() -> None:
    tokens = torch.tensor([[2, 5, 0], [3, 6, 7]])
    lengths = torch.tensor([2, 3])
    for model in (K2Bilinear(12), K3GRU(12)):
        context = model.encode_context(tokens, lengths)
        reply = model.encode_reply(tokens, lengths)
        assert context.shape == (2, 128)
        assert torch.allclose(context.norm(dim=-1), torch.ones(2), atol=1e-5)
        negatives = reply[:, None, :].repeat(1, 4, 1)
        assert torch.isfinite(hard_negative_loss(context, reply, negatives))


def test_rank_is_worst_on_ties() -> None:
    assert rank(0.5, [0.1, 0.5, 0.7]) == 3


def test_verdict_never_lets_supply_rescue_bad_hard_foils() -> None:
    hard = {
        "mrr": 0.20,
        "mrr_ci95": [0.19, 0.22],
        "chance_mrr": 0.1736,
        "mrr_by_corpus": {"empatheticdialogues": 0.3, "personachat": 0.3},
    }
    metric = {"rate": 0.8, "gain_over_r2": 0.483, "gain_ci95": [0.4, 0.5]}
    supply = {"strata": {name: {"accept_both": metric} for name in ("ALL", "ASKED", "STATEMENT")}}
    assert development_verdict(hard, supply) == "KILLED"


def test_network_canary_blocks_without_contacting_network() -> None:
    network_canary()


def test_no_confirmation_fold_without_explicit_switch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from experiments.learned_selector import tool

    monkeypatch.setattr(tool, "verify", lambda: {})
    with pytest.raises(RuntimeError, match="sealed"):
        tool.prepare(tmp_path, 1, confirmation=False)


def test_frozen_json_files_parse() -> None:
    here = Path(__file__).parents[1] / "experiments" / "learned_selector"
    for name in (
        "DESIGN_FREEZE.json",
        "AMENDMENT_FREEZE.json",
        "SOURCE_MANIFEST.json",
        "SOURCE_ADDENDUM.json",
        "PREDICTIONS.json",
    ):
        assert json.loads((here / name).read_text(encoding="utf-8"))
