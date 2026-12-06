"""Acceptance tests for layers 0-3 (PREREG_CORE_20261115.md).

These assert the prereg criteria directly, with the exact values stated, so a
failure names the number that moved.
"""
from __future__ import annotations

import random

import pytest

from megahal.generate import Generator
from megahal.layers import LAYER0_CASES, all_layers, layer0, layer1, layer2, layer3
from megahal.model import END_ID, Model
from megahal.segment import NONWORD, WORD, join, segment


def test_layer0_round_trip_and_alternation():
    for text in LAYER0_CASES:
        pieces = segment(text)
        assert join(pieces) == text
        kinds = [k for k, _ in pieces]
        assert all(a != b for a, b in zip(kinds, kinds[1:]))
        assert all(piece != "" for _, piece in pieces)
        assert all(k in (WORD, NONWORD) for k in kinds)


def test_layer0_personality_reconstructs():
    assert layer0()["pass"], layer0()


def test_layer1_exact_probabilities():
    model = Model(4)
    model.learn("a b. a b. a c.")
    a, space, b, c = (model.lookup(x) for x in ("a", " ", "b", "c"))
    assert model.prob(b, [a, space]) == pytest.approx(2 / 3, abs=1e-12)
    assert model.prob(c, [a, space]) == pytest.approx(1 / 3, abs=1e-12)
    assert model.prob(space, [a]) == pytest.approx(1.0, abs=1e-12)
    floor = 1.0 / (model.total + model.vocab_size + 1)
    assert floor == pytest.approx(1 / 22, abs=1e-12)
    z = model.intern("z")  # interning grows V, so read the floor again
    floor_after = 1.0 / (model.total + model.vocab_size + 1)
    assert model.prob(z, [a, space]) == pytest.approx(floor_after, abs=1e-12)
    # a context that never occurred falls back to the longest one that did
    assert model.prob(b, [c, a, space]) == pytest.approx(2 / 3, abs=1e-12)


def test_layer1_short_line_is_not_learned():
    model = Model(4)
    assert model.learn("a.") is False
    assert model.lines_learned == 0
    # symbols are interned before the length check, as in C; the trees stay empty
    assert all(not model.fwd[k] for k in range(1, 5))
    assert Model(4).learn("a b") is True


def test_layer2_every_pair_is_attested():
    result = layer2()
    assert result["pass"], result
    assert result["unattested_pairs"] == 0
    assert result["sentinel_leakage"] == 0
    assert result["out_of_vocabulary"] == 0
    assert result["statuses"].get("ok") == result["replies"]


def test_layer2_recombination_gap_is_real():
    """Pairs are guaranteed; recombination shows at the 4th and 5th gram.

    The prereg predicted trigram attestation below 1.0. It is 1.000, and the
    reason is structural: sampling from any context of length >= 2 necessarily
    reproduces an attested trigram. The gap the prereg is about lives at
    n = order + 1, so that is what this asserts.
    """
    result = layer2()
    assert result["fourgram_attestation_rate"] < 1.0
    assert result["fivegram_attestation_rate"] < 1.0


def test_layer3_coverage():
    result = layer3()
    assert result["pass"], result
    assert result["empty"] == 0
    assert result["identical_to_input"] == 0
    assert result["truncated_rate"] <= 0.01
    assert result["nondeterministic_pairs"] == 0


def test_layer3_empty_model_is_defined():
    model = Model(4)
    reply = Generator(model, random.Random(1)).reply("hello there")
    assert reply.status == "empty_model"
    assert reply.text == ""


def test_overall():
    result = all_layers()
    assert result["pass"], {k: v["pass"] for k, v in result["layers"].items()}
