"""Tests of parta/surface.py: surface restoration (BUILD_SPEC S14) over the surface tables
of S4.7 to S4.10. Development only (PREREG P2.6).

Expected values are written here from the text of S14 and S21.10; check C7 compares the
registered cases (FIXTURES.json group `surface`) and the walk sets W and WC.
"""

import ast
import itertools

import pytest

from parta import intake
from parta import paths
from parta import surface
from parta import symbols
from parta import tables
from tests import gentext
from tests import rawindex
from tests import textsplit
from tests.test_tables import event, plain, tables_of

START, END = symbols.START, symbols.END
FIVE = [["sep", 0], ["case", 1], ["sep", 1], ["case", 2], ["sep", 2]]


# ------------------------------------------------------------------ S14.4, S21.10
def test_the_most_frequent_form_wins():
    tabs = tables_of([("seed", "HAL"), ("seed", "Hal"), ("seed", "HAL"), ("seed", "HAL")])
    assert tabs.by_class["seed"].case["hal"] == {"HAL": [3, "E00000000", 1], "Hal": [1, "E00000001", 1]}
    assert surface.restore(tabs, ("hal",)) == ("HAL", [], [])


def test_a_tie_goes_to_the_form_first_seen_in_log_order():
    assert surface.restore(tables_of([("seed", "Hal"), ("seed", "HAL")]), ("hal",))[0] == "Hal"
    assert surface.restore(tables_of([("seed", "HAL"), ("seed", "Hal")]), ("hal",))[0] == "HAL"
    # the same line: the smaller index first (first_lid equal)
    assert surface.restore(tables_of([("seed", "Hal HAL"), ("seed", "HAL Hal")]), ("hal",))[0] == "Hal"
    # count first, then first seen: HAL twice beats Hal once although Hal came first
    tabs = tables_of([("seed", "Hal"), ("seed", "HAL"), ("seed", "HAL")])
    assert surface.restore(tabs, ("hal",))[0] == "HAL"


def test_first_seen_is_log_order_not_learning_order():
    """S4.9, D 6: a line with learn on_answer is learned after a later line, but its
    (lid, index) is smaller, so its form is the one first seen."""
    evs = [event(0, "partner:human", "HAL x", learn="on_answer"), event(1, "partner:human", "Hal y"),
           event(2, "self", "ok", learn="never", answers="E00000000", status="ok")]
    tabs = tables.build_tables(evs)
    assert tabs.learned == ["E00000001", "E00000000"]
    assert tabs.by_class["partner:human"].case["hal"] == {"Hal": [1, "E00000001", 1],
                                                          "HAL": [1, "E00000000", 1]}
    # (START, hal) is heard's ""; (hal, END) is in no line: nothing, and a fallback
    assert surface.restore(tabs, ("hal",)) == ("HAL", [["sep", 1]], [["sep", 0], ["case", 1]])


def test_the_most_frequent_separator_and_a_separator_tie():
    tabs = tables_of([("seed", "hello, there")] + [("seed", "hello there")] * 5)
    assert surface.restore(tabs, ("hello", "there")) == ("hello there", [], [])
    tie = tables_of([("seed", "a-b"), ("seed", "a b")])
    assert surface.restore(tie, ("a", "b"))[0] == "a-b"
    tie = tables_of([("seed", "a b"), ("seed", "a-b")])
    assert surface.restore(tie, ("a", "b"))[0] == "a b"


# ------------------------------------------------------------------ S14.3
def test_a_voice_entry_wins_over_a_more_frequent_heard_entry():
    tabs = tables_of([("seed", "hello there")] + [("partner:human", "Hello, there")] * 3)
    assert surface.restore(tabs, ("hello", "there")) == ("hello there", [], [])


def test_counts_are_never_added_across_the_two_classes():
    """Voice: Hal twice, HAL once. Heard: HAL five times. Added up, HAL would win (6 to 2);
    the voice entry alone decides, so Hal."""
    tabs = tables_of([("seed", "HAL"), ("seed", "Hal"), ("seed", "Hal")]
                     + [("partner:human", "HAL")] * 5)
    assert surface.restore(tabs, ("hal",))[0] == "Hal"     # voice alone decides


def test_heard_serves_what_the_voice_lacks():
    tabs = tables_of([("seed", "hello there"), ("partner:human", "Good day!")])
    assert surface.restore(tabs, ("good", "day")) == ("Good day!", [], FIVE)
    # a mix: the word and (START, day) from the voice, (day, END) from heard
    tabs = tables_of([("seed", "Day off"), ("partner:human", "  day!")])
    assert surface.restore(tabs, ("day",)) == ("Day!", [], [["sep", 1]])


# ------------------------------------------------------------------ S14.2, S14.5
def test_fallbacks_when_no_table_has_an_entry():
    assert surface.restore(tables.Tables(), ("zebra", "dog")) == ("zebra dog", FIVE, [])
    tabs = tables_of([("seed", "A b."), ("seed", "c d")])
    # (b, c) is in no line: one space; every other item has a voice entry
    assert surface.restore(tabs, ("a", "b", "c", "d")) == ("A b c d", [["sep", 2]], [])
    # (START, b) is a boundary with no entry: nothing; (b, END) has the voice's "."
    assert surface.restore(tabs, ("b",)) == ("b.", [["sep", 0]], [])


def test_the_layout_of_s14_2_with_boundary_separators():
    tabs = tables_of([("seed", "  Hello, World!  ")])
    assert tabs.by_class["seed"].sep[(START, "hello")] == {"  ": [1, "E00000000", 0]}
    assert tabs.by_class["seed"].sep[("world", END)] == {"!  ": [1, "E00000000", 2]}
    assert surface.restore(tabs, ("hello", "world")) == ("  Hello, World!  ", [], [])
    one = tables_of([("seed", "Yes.")])
    assert surface.restore(one, ("yes",)) == ("Yes.", [], [])          # S21.9
    assert surface.restore(one, ("yes", "yes")) == ("Yes Yes.", [["sep", 1]], [])


def test_the_empty_boundary_separator_is_an_entry_like_any_other():
    """S4.8: "" at a boundary is stored and chosen by count like any separator."""
    tabs = tables_of([("seed", "a"), ("seed", "a"), ("seed", "-a")])
    assert tabs.by_class["seed"].sep[(START, "a")] == {"": [2, "E00000000", 0], "-": [1, "E00000002", 0]}
    assert surface.restore(tabs, ("a",)) == ("a", [], [])


# ------------------------------------------------------------------ S14.6
def test_a_cut_boundary_is_not_looked_up():
    tabs = tables_of([("seed", "  Hello, World!  ")])
    assert surface.restore(tabs, ("hello", "world"), cut_fwd=True, cut_bwd=True) == (
        "Hello, World", [["sep", 0], ["sep", 2]], [])
    assert surface.restore(tabs, ("hello", "world"), cut_fwd=True) == ("  Hello, World", [["sep", 2]], [])
    assert surface.restore(tabs, ("hello", "world"), cut_bwd=True) == ("Hello, World!  ", [["sep", 0]], [])
    # not looked up in heard either: from_heard stays empty
    heard = tables_of([("partner:human", "(hello world)")])
    assert surface.restore(heard, ("hello", "world"), True, True) == (
        "hello world", [["sep", 0], ["sep", 2]], [["case", 1], ["sep", 1], ["case", 2]])
    line = tables_of([("seed", "a b c d e f g")])
    assert surface.restore(line, ("a", "b", "c", "d"), cut_fwd=True) == ("a b c d", [["sep", 4]], [])
    assert surface.restore(line, ("b", "c", "d", "e", "f"), True, True) == (
        "b c d e f", [["sep", 0], ["sep", 5]], [])


def test_an_inner_pair_equal_to_a_boundary_slot_is_still_looked_up():
    """With one word, slot 0 and slot n = 1 are both boundaries; with cut_fwd only slot 1
    is skipped."""
    tabs = tables_of([("seed", "¿si?")])
    assert surface.restore(tabs, ("si",), cut_fwd=True) == ("¿si", [["sep", 1]], [])


# ------------------------------------------------------------------ S14.8, S14.9, S14.10
def test_restore_then_reread_gives_the_words_without_a_case_fallback():
    """S14.8 on every learned line of 40 GENTEXT corpora, through both splits."""
    count = 0
    for j in range(40):
        lines = gentext.gentext("dev-20261119", j)
        tabs = tables_of(lines)
        for cls, text in lines:
            words = intake.intake(text).words
            text_back, fallbacks, _heard = surface.restore(tabs, words)
            assert not [f for f in fallbacks if f[0] == "case"]
            assert intake.intake(text_back).words == words
            assert textsplit.split_intake(text_back)[0] == words
            count += 1
    assert count > 100


def test_the_capital_i_with_dot():
    word = "i̇stanbul"
    tabs = tables_of([("seed", "İstanbul")])
    assert intake.intake("İstanbul").words == (word,)
    assert surface.restore(tabs, (word,)) == ("İstanbul", [], [])
    text, fallbacks, heard = surface.restore(tables.Tables(), (word,))
    assert (text, fallbacks, heard) == (word, [["sep", 0], ["case", 1], ["sep", 1]], [])
    assert intake.intake(text).words == ("i", "stanbul")        # S14.9: S14.8's condition matters


def test_an_empty_word_sequence_restores_to_nothing():
    tabs = tables_of([("seed", "a b")])
    assert surface.restore(tabs, ()) == ("", [], [])
    assert surface.restore(tables.Tables(), []) == ("", [], [])
    # S14.10 has no condition: also with cut flags (no walk gives an empty cut reply)
    assert surface.restore(tabs, (), cut_fwd=True, cut_bwd=True) == ("", [], [])


# ------------------------------------------------------------------ against RAW (test side)
def test_restore_equals_the_test_side_restore_of_raw_on_random_sequences():
    """Every word sequence of up to three symbols over each corpus's words plus an unknown
    word, at each of the four cut settings, on 30 GENTEXT corpora (both classes): the
    package's restore equals tests/rawindex.restore, written separately from S14."""
    count = heard_used = 0
    for j in range(30):
        lines = gentext.gentext("dev-20261119", j)
        tabs = tables_of(lines)
        raw = rawindex.Raw([("E%08d" % i, cls, text) for i, (cls, text) in enumerate(lines)])
        vocab = sorted({w for c in raw.classes.values() for ws in c.lines.values() for w in ws})
        for n in range(4):
            for words in itertools.product(vocab[:5] + ["zz"], repeat=n):
                for cut_fwd, cut_bwd in itertools.product((False, True), repeat=2):
                    got = surface.restore(tabs, words, cut_fwd, cut_bwd)
                    assert got == rawindex.restore(raw, words, cut_fwd, cut_bwd)[:3], (j, words)
                    count += 1
                    heard_used += bool(got[2])
    assert count > 10000 and heard_used > 100


# ------------------------------------------------------------------ refusals; S5.12
@pytest.mark.parametrize("words, cuts", [
    ((START, "a"), (False, False)), (("a", END), (False, False)), (("a", 3), (False, False)),
    (("a",), (0, False)), (("a",), (False, None)), (("a",), ("yes", False)),
])
def test_refuses_what_no_walk_gives(words, cuts):
    with pytest.raises(ValueError):
        surface.restore(tables_of([("seed", "a")]), words, *cuts)


def test_reading_never_creates_an_entry():
    """S5.12 on every read path of restore: an unknown word, unknown pairs at a boundary and
    inside, heard entries, cut ends, empty tables. A deep comparison (test-only guard)."""
    tabs = tables_of([("seed", "a b"), ("partner:human", "C d")])
    before = plain(tabs)
    for words in (("zz",), ("a", "zz", "b"), ("c", "d"), ("d", "c"), ("b", "a"), ()):
        for cuts in itertools.product((False, True), repeat=2):
            surface.restore(tabs, words, *cuts)
    assert plain(tabs) == before
    empty = tables.Tables()
    empty_before = plain(empty)
    surface.restore(empty, ("a", "b"))
    assert plain(empty) == empty_before
    assert empty.by_class["seed"].case == {} and empty.by_class["partner:human"].sep == {}


def test_the_result_lists_are_new_and_hold_no_float():
    tabs = tables_of([("seed", "a b")])
    text, fallbacks, heard = surface.restore(tabs, ("a", "zz"))
    fallbacks.append(["sep", 9])
    assert surface.restore(tabs, ("a", "zz"))[1] == [["sep", 1], ["case", 2], ["sep", 2]]
    assert isinstance(text, str) and not any(isinstance(x, float) for f in fallbacks for x in f)


def test_surface_py_holds_no_float_and_imports_only_symbols():
    tree = ast.parse((paths.HERE / "parta" / "surface.py").read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, float)]
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.update(node.module + "." + alias.name for alias in node.names)
    assert imported == {"parta.symbols"}
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert "setdefault" not in names and "pop" not in names
