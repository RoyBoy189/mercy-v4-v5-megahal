"""Tests of tests/brute.py, the exact test-side searches of PREREG C5 (BUILD_SPEC S20.6).
Development only (PREREG P2.6).

The searches are the yardstick of C5, so they are tested here without the package's pass:
against hand values (S21.7, FX7 to FX9), against each other on every short string, against
the oracles' exhaustive searches, and for their independence (C10.6).
"""

import ast
import itertools

import pytest

from parta import paths
from parta import symbols
from tests import brute
from tests import oracle_load

START, END = symbols.START, symbols.END
TINY = ["i love my dog", "i love my cat", "my name is hal", "i like green tea"]


def src_of(lines, longest=None):
    rows = [line if isinstance(line, tuple) else ("seed", line) for line in lines]
    return brute.Sources([("E%08d" % i, cls, tuple(text.split()))
                          for i, (cls, text) in enumerate(rows)], longest)


def all3(words, src, open_start=False, open_end=False):
    words = tuple(words.split())
    return (brute.cuts(words, src, open_start, open_end), brute.path(words, src, open_start, open_end),
            brute.assign(words, src, open_start, open_end))


# ------------------------------------------------------------------ independence (C10.6)
def test_brute_imports_only_parta_symbols_and_the_standard_library():
    tree = ast.parse((paths.HERE / "tests" / "brute.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names |= {node.module + "." + a.name for a in node.names}
    assert names == {"itertools", "parta.symbols"}


# ------------------------------------------------------------------ hand values
def test_the_values_of_s21_7_and_fx7_to_fx9():
    tiny = src_of(TINY)
    assert all3("i love my name is hal", tiny) == (1, 1, 1)
    assert all3("i love my dog", tiny) == (0, 0, 0)
    assert all3("my name is hal", tiny) == (0, 0, 0)
    assert all3("i love my", tiny) == (1, 1, 1)
    assert all3("i love my", tiny, open_end=True) == (0, 0, 0)
    assert all3("i love zebra", tiny) == (None, None, None)
    assert all3("", tiny) == (1, 1, 1)
    assert all3("", tiny, True, True) == (None, None, None)
    assert all3("", tiny, open_start=True) == (0, 0, 0)
    assert all3("i love my dog", src_of([])) == (None, None, None)
    assert all3("a b c d y", src_of(["a b c d e", "x b c d y"])) == (1, 1, 1)
    assert all3("a b c", src_of(["a b z"])) == (None, None, None)
    assert all3("a b c", src_of([("seed", "a b z"), ("partner:human", "d b c")])) == (1, 1, 1)
    assert all3("a b c d", src_of(["a b c d e f g"]), open_end=True) == (0, 0, 0)
    assert all3("b c d e f", src_of(["a b c d e f g"]), True, True) == (0, 0, 0)
    assert all3("b c d e f", src_of(["a b c d e f g"])) == (2, 2, 2)
    assert all3("a b a b", src_of(["a b a"]), open_end=True) == (1, 1, 1)
    assert all3("a b a b", src_of(["a b a"])) == (2, 2, 2)
    assert all3("b c", src_of(["b x", "y c", "a b c d"])) == (1, 1, 1)
    assert all3("a c", src_of(["a b a c"])) == (1, 1, 1)
    edge = src_of([("seed", "a b c"), ("seed", "x c e"), ("partner:human", "a b c e")])
    assert all3("a b c e", src_of(["a b c", "x c e"])) == (1, 1, 1)
    assert all3("a b c e", edge) == (0, 0, 0)


# Worked by hand from S13.3 and S13.4 (slice 7), before any search was run. Each row: source
# lines, words, open_start, open_end, X (None: undefined), the reason, the missing words.
# The working, row by row:
#  1  START a b | c END: "START a b" is line 1 from 0, "c END" is line 2 from 2; one run would
#     need a line "a b c". X 1.
#  2  z = c a END over "a b c": c is at 3, a at 1, END at 4; no two neighbours of z are
#     neighbours in the line, so three runs. X 2.
#  3  guard cut at both ends, z = b a b over "a b a" (START a b a END): "b a" (2-3) and "a b"
#     (1-2) are stretches, "b a b" is not. X 1.
#  4  the same words closed: START is followed by a, never by b, so START is a run alone;
#     "b a b END" splits into no two stretches ("b END", "a b END" and "b a b" are not), so
#     three runs after START. X 3.
#  5  open start only, z = b a b END: as in 4 without START. X 2.
#  6  open end only, z = START b a b: START alone, then "b a" + "b" or "b" + "a b". X 2.
#  7  q is in no line: undefined, missing [q], whatever the ends.
#  8  q and zz missing, listed distinct and sorted.
#  9  an empty source set comes first, even before an empty sequence (S13.4 order).
# 10  START a b END over "a a b" (START a a b END): "START a b" is no stretch (START a is
#     followed by a), so two runs: "START a" + "b END", or "START" + "a b END". X 1.
# 11  open at both ends, "c d e" is a stretch of "a b c d e f g". X 0.
# 12  open start, closed end: "c d e" then END, which follows g only. X 1.
# 13  START x y (seed line) | z END (heard line). X 1.
# 14  the same over the seed line alone: z is missing.
# 15  guard cut forward on a whole line "a b c d": START a b c d is one stretch. X 0.
HAND_CASES = [
    (["a b", "b c"], "a b c", False, False, 1, None, []),
    (["a b c"], "c a", True, False, 2, None, []),
    (["a b a"], "b a b", True, True, 1, None, []),
    (["a b a"], "b a b", False, False, 3, None, []),
    (["a b a"], "b a b", True, False, 2, None, []),
    (["a b a"], "b a b", False, True, 2, None, []),
    (["a b"], "a q", True, True, None, "missing_symbols", ["q"]),
    (["a b"], "zz q a q", False, False, None, "missing_symbols", ["q", "zz"]),
    ([], "", True, True, None, "empty_source_set", []),
    (["a a b"], "a b", False, False, 1, None, []),
    (["a b c d e f g"], "c d e", True, True, 0, None, []),
    (["a b c d e f g"], "c d e", True, False, 1, None, []),
    ([("seed", "x y"), ("partner:human", "y z")], "x y z", False, False, 1, None, []),
    (["x y"], "x y z", False, False, None, "missing_symbols", ["z"]),
    (["a b c d"], "a b c d", False, True, 0, None, []),
]


@pytest.mark.parametrize("lines, words, open_start, open_end, want, reason, missing", HAND_CASES)
def test_the_searches_give_the_values_worked_by_hand(lines, words, open_start, open_end, want,
                                                      reason, missing):
    src = src_of(lines)
    assert all3(words, src, open_start, open_end) == (want, want, want)
    assert brute.domain(tuple(words.split()), src, open_start, open_end) == (reason, missing)


def test_domain_gives_the_first_reason_that_applies():
    tiny = src_of(TINY)
    assert brute.domain(("a",), src_of([]), True, True) == ("empty_source_set", [])
    assert brute.domain((), tiny, True, True) == ("empty_sequence", [])
    assert brute.domain(("zz", "i", "aa", "zz"), tiny) == ("missing_symbols", ["aa", "zz"])
    assert brute.domain(("i",), tiny) == (None, [])


# ------------------------------------------------------------------ the three searches agree
@pytest.mark.parametrize("lines", [["a b"], ["a b a"], ["a b a c", "b x", "y c"], ["a a a"],
                                   ["b a", "a b", "a"], [("seed", "a b c"), ("partner:human", "c a b")]])
def test_cuts_path_and_assign_agree_on_every_short_string(lines):
    src = src_of(lines)
    alphabet = sorted(src.words) + ["zz"]
    for n in range(6):
        for words in itertools.product(alphabet, repeat=n):
            for ends in itertools.product((False, True), repeat=2):
                c = brute.cuts(words, src, *ends)
                assert c == brute.path(words, src, *ends) == brute.assign(words, src, *ends)
                assert (c is None) is (brute.domain(words, src, *ends)[0] is not None)


def test_the_searches_equal_the_oracles_exhaustive_searches():
    """Closed ends, every word held: CUTS, PATH and ASSIGN equal CHK X_brute_cuts and
    X_brute_assign and REF min_switches_dp (all three always add START and END)."""
    o = oracle_load.load()
    for lines in (TINY, ["a b a c", "b x", "y c", "a b c d"], ["a b c d e", "x b c d y"]):
        src = src_of(lines)
        chk = o.core.SrcIndex([(lid, cls, list(seq)) for lid, cls, seq in src.seqs])
        occ = o.ref.occ_index({lid: list(words) for lid, _c, words in src.lines})
        vocab = sorted(src.words)
        for n in range(4):
            for words in itertools.product(vocab, repeat=n):
                want = brute.path(words, src)
                assert want == brute.cuts(words, src) == o.core.X_brute_cuts(list(words), chk)
                assert want == o.ref.min_switches_dp(list(words), occ)
                got = brute.assign(words, src)
                assert got == brute.SKIPPED or got == o.core.X_brute_assign(list(words), chk)


def test_assign_runs_up_to_the_cap_and_says_when_it_did_not_run():
    src = src_of(["a a a a a"])                  # a has 5 places
    assert brute.assign(("a",) * 4, src, True, True, cap=625) == 0      # 5 ** 4 = 625
    assert brute.assign(("a",) * 4, src, True, True, cap=624) == brute.SKIPPED
    assert brute.assign(("a",) * 4, src, True, True) == 0
    assert brute.ASSIGN_CAP == 20000


# ------------------------------------------------------------------ CUTS: the stretch set
def test_the_stretch_set_and_its_length_cap():
    src = src_of(["a b c"])
    assert src.stretches() == {seq for seq in (
        (START,), ("a",), ("b",), ("c",), (END,), (START, "a"), ("a", "b"), ("b", "c"), ("c", END),
        (START, "a", "b"), ("a", "b", "c"), ("b", "c", END), (START, "a", "b", "c"),
        ("a", "b", "c", END), (START, "a", "b", "c", END))}
    capped = src_of(["a b c"], longest=2)
    assert max(len(s) for s in capped.stretches()) == 2
    assert brute.cuts(("a",), capped, True, True) == 0
    assert brute.cuts(("a", "b"), capped, True, True) == 0
    with pytest.raises(ValueError):
        brute.cuts(("a", "b"), capped)            # z has 4 symbols; the set stops at 2


def test_cuts_tries_every_smaller_subset_first():
    """START a | b | c END over the lines a, b, c: two cut points and no fewer. With the
    ends open, a | b | c also needs two; a cutting into single symbols is found when no
    stretch of two symbols is held."""
    src = src_of(["a", "b", "c"])
    assert brute.cuts(("a", "b", "c"), src) == 2 == brute.path(("a", "b", "c"), src)
    assert brute.cuts(("a", "b", "c"), src, True, True) == 2
    assert brute.cuts(("a", "a", "a"), src, True, True) == 2 == brute.path(("a", "a", "a"), src, True, True)


# ------------------------------------------------------------------ holders, windows, lines
def test_holders_by_direct_search_equal_a_scan_of_every_start():
    src = src_of([("seed", "a b a b"), ("partner:human", "b a b"), ("seed", "a")])
    for n in range(1, 4):
        for run in itertools.product(["a", "b", START, END], repeat=n):
            scan = sorted([lid, i, cls] for lid, cls, seq in src.seqs
                          for i in range(len(seq)) if seq[i:i + n] == run)
            assert brute.holders(run, src) == scan
    assert brute.holders(("a", "b"), src) == [
        ["E00000000", 1, "seed"], ["E00000000", 3, "seed"], ["E00000001", 2, "partner:human"]]
    with pytest.raises(ValueError):
        brute.holders((), src)


def test_unattested_windows_and_whole_lines():
    src = src_of(["a b c", "c d"])
    assert brute.unattested_windows((START, "a", "b", "c", END), src) == 0
    assert brute.unattested_windows((START, "a", "b", "c", "d", END), src) == 1      # b c d
    assert brute.unattested_windows(("d", "d", "d", "d"), src) == 2       # each window counted
    assert brute.whole_line(("a", "b", "c"), src) and not brute.whole_line(("a", "b"), src)
    assert not brute.whole_line((), src)


def test_a_source_line_with_no_word_is_refused():
    with pytest.raises(ValueError):
        brute.Sources([("E00000000", "seed", ())])
