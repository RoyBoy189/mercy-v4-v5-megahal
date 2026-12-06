"""Tests of tests/gen.py: the corpus generator parta-gen-v1 (PREREG P4.4.1; FIXTURES.json
group `generators`, clauses G1 to G6). Development only; the development seed only.

GEN draws with the package's Stream (P4.3.6). Here it is run with the hashlib copy of the
stream (tests/hashstream.py), and its draw order is tied to the clauses by scripts of
draws written out by hand.
"""


import pytest

from tests import gen
from tests import gentext
from tests import hashstream

DEV = "dev-20261119"


class Script:
    """A stream that gives back the scripted values and records what was asked of it."""

    def __init__(self, values, log):
        self.values, self.asked = list(values), log

    def below(self, total):
        self.asked.append(total)
        value = self.values.pop(0)
        assert 0 <= value < total
        return value


@pytest.fixture()
def hashed(monkeypatch):
    monkeypatch.setattr(gentext, "labelled", hashstream.HashStream)


@pytest.fixture()
def rule(fixtures):
    return fixtures["groups"]["generators"]["items"]["generator_rule"]


def test_the_rule_and_its_parameters_are_those_of_p4_4_1(rule):
    assert rule["name"] == "parta-gen-v1" and len(rule["clauses"]) == 6
    table = {  # PREREG P4.4.1: alphabet, lines, words per line, heard share, corpora
        "c1": (2, 8, 1, 8, 1, 6, (1, 4), 300), "c1b": (2, 8, 1, 8, 1, 6, (1, 4), 300),
        "c2": (2, 8, 1, 8, 1, 6, (1, 4), 300), "c3b": (2, 4, 1, 4, 1, 4, (0, 1), 100),
        "c5": (2, 8, 1, 8, 1, 6, (1, 4), 300)}
    got = {name: (p["alphabet_min"], p["alphabet_max"], p["lines_min"], p["lines_max"],
                  p["words_min"], p["words_max"], (p["heard_num"], p["heard_den"]), p["corpora"])
           for name, p in rule["parameters"].items()}
    assert got == table


def test_the_fifteen_anchors_are_reproduced(hashed, fixtures):
    anchors = fixtures["groups"]["generators"]["items"]["anchors_dev_seed"]
    assert anchors["run_seed"] == DEV == gen.ANCHOR_SEED
    assert sum(len(rows) for rows in anchors["corpora"].values()) == 15
    assert gen.anchors_differ(fixtures) == []
    assert gen.ANCHORS_DIFFER == "generator differs from its anchors"


def test_a_generator_that_breaks_a_clause_differs_from_its_anchors(hashed, fixtures, monkeypatch):
    monkeypatch.setattr(gen, "LETTERS", "hgfedcba")                     # G2
    assert len(gen.anchors_differ(fixtures)) == 15
    monkeypatch.undo()
    monkeypatch.setattr(gentext, "labelled", lambda base, label: hashstream.HashStream(
        base, label.replace("gen|", "gen:")))                           # G1
    assert len(gen.anchors_differ(fixtures)) >= 12
    monkeypatch.setattr(gentext, "labelled", lambda base, label: hashstream.HashStream(
        "dev-20261120", label))                                         # another seed
    assert len(gen.anchors_differ(fixtures)) >= 12
    other = {"groups": {"generators": {"items": dict(
        fixtures["groups"]["generators"]["items"],
        anchors_dev_seed=dict(fixtures["groups"]["generators"]["items"]["anchors_dev_seed"],
                              run_seed="x"))}}}
    assert gen.anchors_differ(other) == [["run_seed", "x"]]


def test_the_draws_are_made_in_the_order_of_g2_to_g4(rule, monkeypatch):
    asked, labels = [], []

    def scripted(values):
        def labelled(base, label):
            labels.append((base, label))
            return Script(values, asked)
        return labelled

    # c1b: A = 2 + 1 = 3 (alphabet abc); L = 1 + 2 = 3 lines.
    # line 0: m = 1 + 1 = 2 words (a, c); no class draw: line 0 is always seed.
    # line 1: m = 1 word (b); c = 0 < 1: partner:human.
    # line 2: m = 3 words (c, c, a); c = 3: seed.
    monkeypatch.setattr(gentext, "labelled", scripted([1, 2, 1, 0, 2, 0, 1, 0, 2, 2, 2, 0, 3]))
    assert gen.gen("base-x", "c1b", 7, rule) == [
        ("seed", "a c"), ("partner:human", "b"), ("seed", "c c a")]
    assert asked == [7, 8, 6, 3, 3, 6, 3, 4, 6, 3, 3, 3, 4]
    assert labels == [("base-x", "gen|c1b|7")]

    # c3b: the heard share is 0, so no class draw is made at all (G4).
    del asked[:], labels[:]
    monkeypatch.setattr(gentext, "labelled", scripted([2, 1, 3, 3, 0, 1, 2, 0, 0]))
    assert gen.gen("base-x", "c3b", 0, rule) == [("seed", "d a b c"), ("seed", "a")]
    assert asked == [3, 4, 4, 4, 4, 4, 4, 4, 4]
    assert labels == [("base-x", "gen|c3b|0")]


def test_the_shape_of_the_300_corpora_of_c1b(hashed, rule):
    corpora = [gen.gen(DEV, "c1b", j, rule) for j in range(300)]
    assert {len(lines) for lines in corpora} == set(range(1, 9))
    words = [text.split(" ") for lines in corpora for _cls, text in lines]
    assert {len(ws) for ws in words} == set(range(1, 7))
    assert {w for ws in words for w in ws} == set("abcdefgh")
    assert all(lines[0][0] == "seed" for lines in corpora)
    later = [cls for lines in corpora for cls, _text in lines[1:]]
    assert set(later) == {"seed", "partner:human"}
    assert 0.15 < later.count("partner:human") / len(later) < 0.35      # the heard share is 1/4
    assert corpora != [gen.gen(DEV, "c1", j, rule) for j in range(300)]  # the name is in the label


def test_the_package_stream_gives_the_same_corpora_as_the_hashlib_copy(rule, monkeypatch):
    with_package = [gen.gen(DEV, "c1b", j, rule) for j in range(300)]
    monkeypatch.setattr(gentext, "labelled", hashstream.HashStream)
    assert with_package == [gen.gen(DEV, "c1b", j, rule) for j in range(300)]
