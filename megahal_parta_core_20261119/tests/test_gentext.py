"""GENTEXT (PREREG P4.4.2, DP 1; tests/gentext.py) and the hashlib copy of the stream
(BUILD_SPEC S11.1 to S11.3; tests/hashstream.py). Both are test code.

GENTEXT has no anchor in FIXTURES.json. Its draw order is tested here against a script of
draws written out by hand from P4.4.2.
"""

import hashlib

import pytest

from tests import gentext
from tests import hashstream
from tests import textsplit

DEV_SEED = "dev-20261119"  # PREREG P4.3.1


class ScriptedStream:
    """Returns a prepared list of draws and records the total asked at each draw."""

    def __init__(self, draws):
        self.draws = list(draws)
        self.totals = []

    def below(self, total):
        value = self.draws[len(self.totals)]
        assert 0 <= value < total
        self.totals.append(total)
        return value


@pytest.fixture()
def hash_stream(monkeypatch):
    monkeypatch.setattr(gentext, "labelled", hashstream.HashStream)


@pytest.fixture(scope="module")
def dev_corpora():
    """The 300 corpora under the development seed, drawn with the hashlib copy."""
    patch = pytest.MonkeyPatch()
    patch.setattr(gentext, "labelled", hashstream.HashStream)
    try:
        return [gentext.gentext(DEV_SEED, j) for j in range(gentext.CORPORA)]
    finally:
        patch.undo()


# ---------------------------------------------------------------- the hashlib stream copy
def test_hash_stream_gives_the_literal_of_fx4(fixtures):
    """tiny.sampler_literal: key, block 0, u, limit and below(12), by hand derivation."""
    lit = fixtures["groups"]["tiny"]["items"]["sampler_literal"]
    st = hashstream.HashStream(lit["run_seed"], lit["label"])
    assert st.key.hex() == lit["key_hex"]
    assert st.block(0).hex() == lit["block0_hex"]
    u = int.from_bytes(st.block(0)[:16], "big")
    assert str(u) == lit["u"]
    assert str((2 ** 128 // lit["total"]) * lit["total"]) == lit["limit"]
    assert (u < int(lit["limit"])) is lit["u_below_limit"]
    assert st.below(lit["total"]) == lit["below"] == 7
    assert (st.draws, st.blocks) == (1, 1)


def test_hash_stream_consumes_a_rejected_block():
    """S11.3 with T = 2**127 + 1: limit == T, so about half of the blocks are rejected."""
    total = 2 ** 127 + 1
    st = hashstream.HashStream("x", "reject")
    key = hashlib.sha256(b"parta-core-v1|x|reject").digest()
    us = [int.from_bytes(hashlib.sha256(key + i.to_bytes(8, "big")).digest()[:16], "big")
          for i in range(200)]
    expected = [u for u in us if u < total]   # u % total == u below the limit
    assert 20 < len(expected) < 180            # both outcomes happen
    got = [st.below(total) for _ in range(20)]
    assert got == expected[:20]
    assert st.draws == 20 and st.blocks == us.index(expected[19]) + 1 > 20
    for bad in (0, -1, 2 ** 128):
        with pytest.raises(ValueError):
            st.below(bad)


# ---------------------------------------------------------------- the draw order of P4.4.2
def test_gentext_draw_order_written_out_by_hand(monkeypatch):
    script = [
        1,            # A = 2 + 1 = 3: the alphabet is "abc"
        0,            # L = 2 + 0 = 2 lines
        # line 0
        0,            # c == 0: partner:human
        2,            # m = 2 words
        2,            # lead = "\u00bf"
        1, 1, 2,      # letter "b"; word "bb"; form = capitalize -> "Bb"
        5,            # it is not the last word: sep = " \u2014 "
        0, 0, 1,      # letter "a"; word "a"; form = upper -> "A"; the last word, no sep
        3,            # trail = " ?"
        # line 1
        3,            # c != 0: seed
        0,            # m = 0: a wordless line, no word draws
        1,            # lead = " "
        1,            # trail = "."
    ]
    totals = [7, 7,
              4, 7, 3, 3, 2, 3, 6, 3, 2, 3, 4,
              4, 7, 3, 4]
    made = []

    def labelled(base, label):
        made.append((base, label))
        made.append(ScriptedStream(script))
        return made[-1]

    monkeypatch.setattr(gentext, "labelled", labelled)
    lines = gentext.gentext("some-base", 17)
    assert made[0] == ("some-base", "gentext|17")
    assert lines == [("partner:human", "\u00bfBb \u2014 A ?"), ("seed", " .")]
    assert made[1].totals == totals          # every draw, in order, and no other draw
    assert len(script) == len(totals)


def test_gentext_one_word_line_draws_no_separator(monkeypatch):
    script = [6, 0,            # A = 8, L = 2
              1, 1, 0, 7, 0, 0, 0,   # seed; one word: letter "h", "h", form "h"; trail ""
              1, 1, 1, 0, 1, 1, 2]   # seed; lead " "; letter "a", "aa", upper; trail "!"
    st = ScriptedStream(script)
    monkeypatch.setattr(gentext, "labelled", lambda base, label: st)
    assert gentext.gentext("b", 0) == [("seed", "h"), ("seed", " AA!")]
    assert st.totals == [7, 7, 4, 7, 3, 8, 2, 3, 4, 4, 7, 3, 8, 2, 3, 4]


def test_the_literal_lists_of_p4_4_2():
    assert gentext.LETTERS == "abcdefgh"
    assert gentext.LEADS == ["", " ", "\u00bf"]
    assert gentext.SEPS == [" ", ", ", "  ", "-", "'", " \u2014 "]
    assert gentext.TRAILS == ["", ".", "!", " ?"]
    assert gentext.CORPORA == 300
    # no lead, separator or trail holds an alphanumeric character, so a text has m words
    for piece in gentext.LEADS + gentext.SEPS + gentext.TRAILS:
        assert not any(ch.isalnum() for ch in piece)


# ---------------------------------------------------------------- the 300 development corpora
def test_gentext_is_a_function_of_base_and_j(hash_stream, dev_corpora):
    assert gentext.gentext(DEV_SEED, 5) == dev_corpora[5] == gentext.gentext(DEV_SEED, 5)
    assert gentext.gentext(DEV_SEED, 5) != gentext.gentext(DEV_SEED, 6)
    assert gentext.gentext(DEV_SEED, 5) != gentext.gentext(DEV_SEED + "x", 5)


def test_gentext_shapes_over_the_300_corpora(dev_corpora):
    assert len(dev_corpora) == 300
    classes, word_counts, leads, trails, seps, forms_seen = set(), set(), set(), set(), set(), set()
    for lines in dev_corpora:
        assert 2 <= len(lines) <= 8
        letters = set()
        for cls, text in lines:
            assert cls in ("seed", "partner:human")
            classes.add(cls)
            words, forms, line_seps = textsplit.split_intake(text)
            assert 0 <= len(words) <= 6
            word_counts.add(len(words))
            for word, form in zip(words, forms):
                assert word in {ch * n for ch in "abcdefgh" for n in (1, 2)}
                assert form in (word, word.upper(), word.capitalize())
                letters.add(word[0])
                forms_seen.add("lower" if form == word else "upper" if form == word.upper()
                               else "capitalised")
            seps.update(line_seps[1:-1])
            if words:
                assert line_seps[0] in gentext.LEADS and line_seps[-1] in gentext.TRAILS
                leads.add(line_seps[0])
                trails.add(line_seps[-1])
            else:  # a wordless line is lead + trail
                assert text in {a + b for a in gentext.LEADS for b in gentext.TRAILS}
        assert len(letters) <= 8
    assert classes == {"seed", "partner:human"}
    assert word_counts == set(range(7))            # wordless lines are there
    assert leads == set(gentext.LEADS) and trails == set(gentext.TRAILS)
    assert seps == set(gentext.SEPS)
    assert forms_seen == {"lower", "upper", "capitalised"}


def test_the_package_stream_gives_the_same_corpora_as_the_hashlib_copy(dev_corpora):
    assert [gentext.gentext(DEV_SEED, j) for j in range(gentext.CORPORA)] == dev_corpora


def test_the_coverage_tally_makes_no_draw_and_counts_what_was_drawn(monkeypatch):
    """Lead's ruling B5: gentext(..., coverage) gives the same lines and counts the draws."""
    script = [1, 0, 0, 2, 2, 1, 1, 2, 5, 0, 0, 1, 3, 3, 0, 1, 1]   # the hand script above
    monkeypatch.setattr(gentext, "labelled", lambda base, label: ScriptedStream(script))
    cov = gentext.new_coverage()
    lines = gentext.gentext("b", 0, cov)
    assert lines == [("partner:human", "¿Bb — A ?"), ("seed", " .")]
    assert cov["corpora"] == 1 and cov["lines"] == 2 and cov["wordless_lines"] == 1
    assert cov["classes"] == {"seed": 1, "partner:human": 1}
    assert cov["case_forms"] == {"lower": 0, "upper": 1, "capitalize": 1}
    assert cov["mixed_case_forms"] == 1                     # "Bb"; "A" is all upper
    assert cov["leads"] == {"": 0, " ": 1, "¿": 1}
    assert cov["trails"] == {"": 0, ".": 1, "!": 0, " ?": 1}
    assert cov["separators"][" — "] == 1 and sum(cov["separators"].values()) == 1
    assert cov["words_per_line"]["2"] == 1 and cov["words_per_line"]["0"] == 1
    monkeypatch.setattr(gentext, "labelled", lambda base, label: ScriptedStream(script))
    assert gentext.gentext("b", 0) == lines
