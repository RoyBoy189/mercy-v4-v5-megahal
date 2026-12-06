"""Tests of tests/rawindex.py: RAW, the test-side index of PREREG P4.5 (L T4).
Development only (PREREG P2.6).
"""

import ast

import pytest

from parta import paths
from tests import rawindex
from tests import textsplit

S, E = "<START>", "<END>"
A, B, C = "E00000000", "E00000001", "E00000002"


def test_rawindex_imports_only_what_c10_6_allows():
    tree = ast.parse((paths.HERE / "tests" / "rawindex.py").read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported += [node.module + "." + alias.name for alias in node.names]
    assert sorted(imported) == ["parta.symbols", "parta.vendor.load"]
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not names & {"intake", "learn_line", "tables", "build_tables", "Replayer"}


def test_the_index_of_three_lines():
    raw = rawindex.Raw([(A, "seed", "Hal x"), (B, "partner:human", "b HAL, b!"), (C, "seed", "...")])
    assert (raw.N, raw.learned, raw.wordless) == (2, [A, B], [C])
    assert raw.df == {"hal": 2, "x": 1, "b": 1}
    seed, heard = raw.classes["seed"], raw.classes["partner:human"]
    assert seed.lines == {A: ("hal", "x")} and heard.lines == {B: ("b", "hal", "b")}
    assert seed.positions == {S: [(A, 0)], "hal": [(A, 1)], "x": [(A, 2)], E: [(A, 3)]}
    assert heard.positions["b"] == [(B, 1), (B, 3)]
    assert seed.pairs == {
        "fwd": {(S, "hal"): [(A, 1)], ("hal", "x"): [(A, 2)], ("x", E): [(A, 3)]},
        "bwd": {(E, "x"): [(A, 2)], ("x", "hal"): [(A, 1)], ("hal", S): [(A, 0)]}}
    assert seed.windows == {
        "fwd": {(S, "hal", "x"): [(A, 2)], ("hal", "x", E): [(A, 3)]},
        "bwd": {(E, "x", "hal"): [(A, 1)], ("x", "hal", S): [(A, 0)]}}
    assert heard.pairs["bwd"][("hal", "b")] == [(B, 1)] and heard.pairs["bwd"][("b", "hal")] == [(B, 2)]
    assert heard.windows["fwd"][("b", "hal", "b")] == [(B, 3)]
    assert seed.forms == {"hal": {"Hal": [1, A, 1]}, "x": {"x": [1, A, 2]}}
    assert heard.forms == {"b": {"b": [2, B, 1]}, "hal": {"HAL": [1, B, 2]}}
    assert seed.seps == {(S, "hal"): {"": [1, A, 0]}, ("hal", "x"): {" ": [1, A, 1]},
                         ("x", E): {"": [1, A, 2]}}
    assert heard.seps == {(S, "b"): {"": [1, B, 0]}, ("b", "hal"): {" ": [1, B, 1]},
                          ("hal", "b"): {", ": [1, B, 2]}, ("b", E): {"!": [1, B, 3]}}


def test_the_smallest_lid_and_index_whatever_the_order_given():
    lines = [(C, "seed", "HAL c"), (B, "seed", "b HAL"), (A, "seed", "x")]
    raw = rawindex.Raw(lines)
    assert raw.learned == [C, B, A]                               # the order given
    assert raw.classes["seed"].forms["hal"] == {"HAL": [2, B, 2]}  # not (C, 1): B is the smaller id
    assert raw.classes["seed"].positions["hal"] == [(C, 1), (B, 2)]
    assert raw.classes["seed"].seps[(S, "hal")] == {"": [1, C, 0]}


def test_raw_refuses_a_class_without_tables():
    for cls in ("self", "partner:llm", "user"):
        with pytest.raises(ValueError):
            rawindex.Raw([(A, cls, "a b")])


def test_the_split_agrees_with_the_test_side_split_of_c0_3(fixtures):
    """Two splits written separately: segment() here, itertools.groupby in textsplit."""
    items = fixtures["groups"]["c0_intake"]["items"]
    texts = [item["text"] for item in items.values()] + ["ȧb", "don't", " ¿Qué? "]
    for text in texts:
        assert rawindex.split(text) == textsplit.split_intake(text)
    assert rawindex.split("İstanbul")[0] == ("i̇stanbul",)
