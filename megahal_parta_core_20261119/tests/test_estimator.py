"""parta/estimator.py: the scoring estimator P and bits per word H (BUILD_SPEC S7).

The values of S21.2 and S21.3 come from FIXTURES.json (group tiny); the other references
are written here from the text of S7.1 (a Fraction step at every level, as the clause
writes it), and REF (oracles/ref2.py) through tests/oracle_load.py.
"""

import ast
import itertools
import math
from fractions import Fraction

import pytest

from parta import estimator
from parta import paths
from parta import symbols
from parta import tables
from tests import oracle_load
from tests.test_tables import TINY, tables_of

START, END = symbols.START, symbols.END


@pytest.fixture(scope="module")
def tiny_fwd():
    return tables_of([("seed", text) for text in TINY]).by_class["seed"].fwd


def s7_1(tab, w, ctx):
    """S7.1 as written, in Fraction steps: a reference built from the counts alone."""
    v = len(tab.c[0].get((), {}))
    p = Fraction(1, v + 1)
    ctx = tuple(ctx)
    for k in (0, 1, 2):
        if k > len(ctx):
            break
        x = ctx[len(ctx) - k:]
        n = sum(tab.c[k].get(x, {}).values())
        if n > 0:
            q = len(tab.c[k][x])
            p = (tab.c[k][x].get(w, 0) + q * p) / (n + q)
    return p


# ---------------------------------------------------------------- P (S7.1, S7.2)
def test_the_scoring_probabilities_of_s21_2(tiny_fwd, fixtures):
    rows = fixtures["groups"]["tiny"]["items"]["scoring_probabilities"]["rows"]
    assert len(rows) == 5
    for row in rows:
        exact = estimator.P(tiny_fwd, row["w"], row["ctx"], exact=True)
        flt = estimator.P(tiny_fwd, row["w"], row["ctx"])
        assert type(exact) is Fraction and exact == Fraction(row["exact"])
        assert type(flt) is float and flt == row["float"]        # the same float as REF
    assert estimator.P(tiny_fwd, "dog", ["love", "my"], exact=True) == Fraction(1739, 4992)


def test_the_float_form_takes_the_operations_in_the_order_of_s7_1(tiny_fwd):
    """S7.2: start from 1.0 / (V + 1) and step (c + q * p) / (n + q)."""
    p = 1.0 / 13
    for c, q, n in ((1, 12, 20), (1, 3, 3), (1, 2, 2)):   # dog at (), (my), (love, my)
        p = (c + q * p) / (n + q)
    assert estimator.P(tiny_fwd, "dog", ("love", "my")) == p


def test_the_unknown_bucket_of_s7_4(tiny_fwd):
    for ctx, bucket in (((), Fraction(3, 104)), (("my",), Fraction(3, 208)),
                        (("love", "my"), Fraction(3, 416))):
        assert estimator.P(tiny_fwd, "zebra", ctx, exact=True) == bucket
        assert estimator.P(tiny_fwd, START, ctx, exact=True) == bucket   # never predicted forward


@pytest.mark.parametrize("ctx", [(), ("my",), ("love", "my"), (START,), (START, "i"), ("zz",),
                                 ("zz", "my"), ("my", "zz"), ("hal", "i"), (END,)])
def test_the_sum_over_the_predicted_symbols_and_one_unknown_is_exactly_1(tiny_fwd, ctx):
    predicted = sorted(tiny_fwd.c[0][()])
    assert len(predicted) == 12 and END in predicted
    total = sum(estimator.P(tiny_fwd, w, ctx, exact=True) for w in predicted)
    assert total + estimator.P(tiny_fwd, "zebra", ctx, exact=True) == 1           # S7.5
    floats = [estimator.P(tiny_fwd, w, ctx) for w in predicted + ["zebra"]]
    assert abs(math.fsum(floats) - 1) <= 1e-12


def test_only_the_last_two_symbols_are_used_and_an_unseen_level_is_skipped(tiny_fwd):
    for w in ("dog", "name", "zebra", END):
        long = estimator.P(tiny_fwd, w, ("a", "b", "c", "love", "my"), exact=True)
        assert long == estimator.P(tiny_fwd, w, ("love", "my"), exact=True) == s7_1(tiny_fwd, w, ("love", "my"))
        # (zz, my) is not seen at length 2: that level is skipped, the result is P(w | my)
        assert estimator.P(tiny_fwd, w, ("zz", "my"), exact=True) == estimator.P(tiny_fwd, w, ("my",), exact=True)
        # (zz) is not seen at length 1: the result is P(w | ())
        assert estimator.P(tiny_fwd, w, ("zz",), exact=True) == estimator.P(tiny_fwd, w, (), exact=True)


def test_the_exact_form_equals_fraction_steps_on_many_queries():
    """The package keeps p as two integers; S7.1 steps with Fraction. They are the same
    rational number on every query of a corpus with a loop and both directions."""
    lines = [("seed", "a b a c"), ("seed", "b a b"), ("partner:human", "c c"), ("seed", "c")]
    voice = tables_of(lines).by_class["seed"]
    syms = ["a", "b", "c", "zz", START, END]
    for tab in (voice.fwd, voice.bwd):
        for k in (0, 1, 2, 3):
            for ctx in itertools.product(syms, repeat=k):
                for w in syms:
                    exact = estimator.P(tab, w, ctx, exact=True)
                    assert exact == s7_1(tab, w, ctx)
                    assert abs(float(exact) - estimator.P(tab, w, ctx)) <= 1e-15


def test_p_on_an_empty_table_is_1():
    tab = tables.Tab()
    assert estimator.P(tab, "a", ()) == 1.0 and estimator.P(tab, "a", ("b", "c"), exact=True) == 1


def test_p_equals_ref_on_tiny_in_both_directions(tiny_fwd):
    oracles = oracle_load.load()
    words = [(("E%08d" % i), tuple(text.split())) for i, text in enumerate(TINY)]
    voice = tables_of([("seed", text) for text in TINY]).by_class["seed"]
    syms = sorted(set(w for _l, ws in words for w in ws)) + [START, END, "zz"]
    for backward, tab in ((False, voice.fwd), (True, voice.bwd)):
        ref = oracles.ref_tab(words, backward=backward)
        for ctx in [()] + [(a,) for a in syms] + [(a, b) for a in syms for b in syms]:
            for w in syms:
                assert estimator.P(tab, w, ctx) == oracles.ref_P(ref, w, ctx)


def test_reading_never_creates_an_entry(tiny_fwd):
    tabs = tables_of([("seed", text) for text in TINY])
    before = tables.canonical_bytes(tabs)
    sizes = [len(d) for tab in (tabs.by_class["seed"].fwd, tabs.by_class["seed"].bwd,
                                tabs.by_class["partner:human"].fwd) for group in (tab.c, tab.n, tab.src)
             for d in group]
    for tab in (tabs.by_class["seed"].fwd, tabs.by_class["seed"].bwd, tabs.by_class["partner:human"].fwd):
        for ctx in ((), ("zz",), ("zz", "yy"), ("love", "zz")):
            estimator.P(tab, "qq", ctx)
            estimator.P(tab, "qq", ctx, exact=True)
    estimator.H(tabs.by_class["seed"].fwd, ("zz", "yy"), cut_bwd=True)
    assert tables.canonical_bytes(tabs) == before
    assert sizes == [len(d) for tab in (tabs.by_class["seed"].fwd, tabs.by_class["seed"].bwd,
                                        tabs.by_class["partner:human"].fwd)
                     for group in (tab.c, tab.n, tab.src) for d in group]


# ---------------------------------------------------------------- H (S7.6 to S7.9)
def test_the_bits_per_word_rows_of_s21_3(tiny_fwd, fixtures):
    rows = fixtures["groups"]["tiny"]["items"]["bits_per_word"]["rows"]
    assert len(rows) == 6
    for row in rows:
        got = estimator.H(tiny_fwd, row["words"], cut_fwd=row["cut"]["fwd"], cut_bwd=row["cut"]["bwd"])
        assert set(got) == {"bits", "terms", "bits_per_word", "scope"}     # D 8, S15.2
        assert got["terms"] == row["terms"] and got["scope"] == row["scope"]
        assert type(got["bits"]) is float and type(got["bits_per_word"]) is float
        assert got["bits"] == row["bits"] and got["bits_per_word"] == row["bits_per_word"]
        # the sum S7.6 writes: -log2 of the float P of each predicted symbol, left to right
        bits = 0.0
        for sym, ctx, _exact in row["predicted"]:
            bits += -math.log2(estimator.P(tiny_fwd, sym, ctx))
        assert bits == got["bits"]


def test_h_of_an_uncut_reply_equals_ref(tiny_fwd):
    oracles = oracle_load.load()
    for text in ("i love my dog", "i love my name is hal", "my dog is green", "i", "zebra zebra"):
        words = text.split()
        assert estimator.H(tiny_fwd, words)["bits_per_word"] == oracles.ref.bits_per_word(words)


def test_a_cut_backward_end_scores_the_first_word_from_the_empty_context(tiny_fwd):
    got = estimator.H(tiny_fwd, ["love", "my", "dog"], cut_bwd=True)
    want = (-math.log2(estimator.P(tiny_fwd, "love", ())) - math.log2(estimator.P(tiny_fwd, "my", ("love",)))
            - math.log2(estimator.P(tiny_fwd, "dog", ("love", "my")))
            - math.log2(estimator.P(tiny_fwd, END, ("my", "dog"))))
    assert got == {"bits": want, "terms": 4, "bits_per_word": want / 4, "scope": "cut_bwd"}


def test_the_scope_names_and_the_scored_sequence():
    assert estimator.SCOPES == {(False, False): "full", (True, False): "cut_fwd",
                                (False, True): "cut_bwd", (True, True): "cut_both"}
    assert estimator.scored_sequence(("a",)) == (START, "a", END)
    assert estimator.scored_sequence(("a",), cut_fwd=True) == (START, "a")
    assert estimator.scored_sequence(("a",), cut_bwd=True) == ("a", END)
    assert estimator.scored_sequence(("a",), True, True) == ("a",)


def test_h_with_no_word(tiny_fwd):
    """No word, uncut: END is predicted from (START). No word, backward end cut: END from
    the empty context. No word and both ends cut: ValueError (S7.9). No word and only the
    forward end cut also has no predicted symbol (see the slice-4 report): ValueError."""
    got = estimator.H(tiny_fwd, ())
    assert got["terms"] == 1 and got["scope"] == "full"
    assert got["bits"] == -math.log2(estimator.P(tiny_fwd, END, (START,)))
    got = estimator.H(tiny_fwd, [], cut_bwd=True)
    assert got["terms"] == 1 and got["bits"] == -math.log2(estimator.P(tiny_fwd, END, ()))
    for cut_bwd in (True, False):
        with pytest.raises(ValueError):
            estimator.H(tiny_fwd, (), cut_fwd=True, cut_bwd=cut_bwd)


def test_h_refuses_cut_flags_that_are_not_booleans(tiny_fwd):
    for flags in ({"cut_fwd": 1}, {"cut_bwd": None}, {"cut_fwd": "yes"}):
        with pytest.raises(ValueError):
            estimator.H(tiny_fwd, ["i"], **flags)


def test_estimator_imports_only_what_c10_5_allows_and_not_the_walk():
    tree = ast.parse((paths.HERE / "parta" / "estimator.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
    assert names == {"math", "fractions", "parta"}
