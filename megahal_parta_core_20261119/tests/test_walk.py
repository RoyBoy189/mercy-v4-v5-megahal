"""Tests of parta/walk.py: the generation estimator G (BUILD_SPEC S8), the seed words (S9),
the walk (S10) and exact_prob (S10.15). Development only (PREREG P2.6).

The expected values are those S21 prints (and FIXTURES.json records); the checks C2 and
C3 of parta/checks.py test the same code at the registered sizes.
"""

import ast
import copy
import math
from fractions import Fraction

import pytest

from parta import errors
from parta import paths
from parta import rng
from parta import symbols
from parta import tables
from parta import walk
from tests import tape
from tests.test_tables import TINY, TINY8, plain, tables_of

START, END = symbols.START, symbols.END
GRID = ((0, 1), (1, 2), (1, 1))


@pytest.fixture(scope="module")
def tiny():
    return tables_of([("seed", line) for line in TINY])


@pytest.fixture(scope="module")
def tiny8():
    return tables_of(TINY8)


def run(tabs, partner=(), tau=(1, 1), mode="input_word", maxlen=40, chooser=None):
    chooser = chooser or rng.StreamChooser(rng.Stream.for_walk("dev-20261119", 0))
    return walk.walk(tabs, partner, tau=tau, seed_mode=mode, maxlen=maxlen, chooser=chooser)


def branches(tabs, partner=(), tau=(1, 1), mode="input_word", maxlen=40):
    return tape.enumerate_branches(
        lambda ch: walk.walk(tabs, partner, tau=tau, seed_mode=mode, maxlen=maxlen, chooser=ch))


def by_reply(leaves):
    out = {}
    for res, mass, _choices in leaves:
        key = (" ".join(res.words), res.cut_fwd, res.cut_bwd)
        out[key] = out.get(key, Fraction(0)) + mass
    return out


# ------------------------------------------------------------------ S8.2: the dial
@pytest.mark.parametrize("tau", [(0, 1), (1, 2), (1, 1), [1, 2], (2, 3), (5, 7)])
def test_the_dial_accepts_a_fraction_in_lowest_terms(tau):
    assert walk.dial(tau) == tuple(tau)


@pytest.mark.parametrize("tau", [(3, 2), (-1, 2), (1, 0), (2, 4), (0, 2), 0.5, (0.5, 1),
                                 (True, 1), (1, True), (1, 2, 3), (1,), "1/2", Fraction(1, 2),
                                 None, (0, 0), (2, 2)])
def test_the_dial_refuses_everything_else_and_never_reduces(tau, tiny):
    with pytest.raises(ValueError):
        walk.dial(tau)
    with pytest.raises(ValueError):
        walk.G(tiny.by_class["seed"].fwd, ("my",), tau)
    with pytest.raises(ValueError):
        run(tiny, ("my",), tau=tau)
    with pytest.raises(ValueError):
        walk.exact_prob(tiny, ("i", "love", "my", "dog"), None, tau, 40)


@pytest.mark.parametrize("maxlen", [0, -1, True, 1.0, "40", None])
def test_maxlen_is_an_integer_of_at_least_1(maxlen, tiny):
    with pytest.raises(ValueError):
        run(tiny, ("my",), maxlen=maxlen)
    with pytest.raises(ValueError):
        walk.exact_prob(tiny, ("my",), "my", (1, 1), maxlen)


@pytest.mark.parametrize("mode", ["keyword", "", None, "NONE"])
def test_an_unknown_seed_mode_is_refused_before_any_draw(mode, tiny):
    stream = rng.Stream.for_walk("dev-20261119", 0)
    with pytest.raises(ValueError):
        run(tiny, ("my",), mode=mode, chooser=rng.StreamChooser(stream))
    assert stream.draws == 0


# ------------------------------------------------------------------ S8.3, S8.4: G
def test_g_at_love_my_is_the_table_of_s21_4(tiny):
    fwd = tiny.by_class["seed"].fwd
    assert walk.G(fwd, ("love", "my"), (0, 1)) == ([("cat", 3), ("dog", 3)], 6)
    assert walk.G(fwd, ("love", "my"), (1, 2)) == ([("cat", 8), ("dog", 8), ("name", 2)], 18)
    assert walk.G(fwd, ("love", "my"), (1, 1)) == ([("cat", 5), ("dog", 5), ("name", 2)], 12)


def test_g_on_the_backward_table_reads_the_context_backward(tiny):
    bwd = tiny.by_class["seed"].bwd
    assert walk.G(bwd, ("name", "my"), (1, 2)) == ([(START, 7), ("love", 2)], 9)
    assert walk.G(bwd, ("name", "my"), (0, 1)) == ([(START, 3)], 3)      # W, T as written
    assert walk.G(bwd, (END, "dog"), (0, 1)) == ([("my", 1)], 1)


def test_g_one_symbol_and_unseen_pairs_and_undefined(tiny):
    fwd = tiny.by_class["seed"].fwd
    assert walk.G(fwd, (START,), (1, 2)) == ([("i", 3), ("my", 1)], 4)
    # an unseen pair falls back to G_1 of its last symbol, whatever the dial
    for tau in GRID:
        assert walk.G(fwd, ("cat", "my"), tau) == walk.G(fwd, ("my",), tau) == (
            [("cat", 1), ("dog", 1), ("name", 1)], 3)
    assert walk.G(fwd, ("zebra",), (1, 1)) is None
    assert walk.G(fwd, ("my", "zebra"), (1, 1)) is None
    assert walk.G(fwd, (END,), (1, 1)) is None          # END is never a context forward


def test_g_weights_and_total_are_not_divided_by_a_common_factor(tiny):
    got = walk.G(tiny.by_class["seed"].fwd, ("love", "my"), (1, 2))
    assert math.gcd(*[w for _s, w in got[0]], got[1]) == 2       # 8, 8, 2 and 18 kept as written


@pytest.mark.parametrize("ctx", [(), ("a", "b", "c"), (1,), ("my", None)])
def test_g_takes_a_context_of_one_or_two_symbols(ctx, tiny):
    with pytest.raises(ValueError):
        walk.G(tiny.by_class["seed"].fwd, ctx, (1, 1))


def test_g_sums_to_t_and_puts_mass_only_on_attested_successors(tiny):
    for direction in ("fwd", "bwd"):
        tab = getattr(tiny.by_class["seed"], direction)
        for ctx in list(tab.c[2]) + list(tab.c[1]):
            for tau in GRID:
                cands, total = walk.G(tab, ctx, tau)
                assert sum(w for _s, w in cands) == total and all(w > 0 for _s, w in cands)
                assert [s for s, _w in cands] == sorted(s for s, _w in cands)
                assert {s for s, _w in cands} <= set(tab.c[1][ctx[-1:]])
                if len(ctx) == 2 and tau == (0, 1):
                    assert {s for s, _w in cands} == set(tab.c[2][ctx])
                assert all(type(w) is int for _s, w in cands) and type(total) is int


def test_reading_never_creates_an_entry(tiny):
    tabs = copy.deepcopy(tiny)
    before = plain(tabs)
    fwd, bwd = tabs.by_class["seed"].fwd, tabs.by_class["seed"].bwd
    for tab in (fwd, bwd):
        for ctx in (("zebra",), ("x", "zebra"), ("zebra", "my"), (START, "zebra"), ("my",)):
            for tau in GRID:
                walk.G(tab, ctx, tau)
    walk.seed_candidates(("zebra", "my", "dog"), tabs)
    walk.exact_prob(tabs, ("i", "love", "zebra"), None, (1, 1), 40)
    walk.exact_prob(tabs, ("zebra", "x"), "zebra", (1, 1), 40)
    run(tabs, ("my", "zebra"))
    run(tables.Tables(), ("my",))
    assert plain(tabs) == before


# ------------------------------------------------------------------ S9: seed words
def test_seed_candidates_of_s21_8(tiny8):
    assert tiny8.N == 8
    assert walk.seed_candidates(("do", "you", "like", "birds"), tiny8) == [("like", 2524524503, 4)]
    assert walk.seed_candidates(("dogs",), tiny8) == []
    assert walk.seed_candidates(("my", "dog"), tiny8) == [("dog", 6459963230, 1),
                                                          ("my", 3482918758, 3)]
    assert walk.seed_candidates(("my", "my", "dog"), tiny8) == walk.seed_candidates(("my", "dog"), tiny8)
    four = walk.seed_candidates(("i", "love", "my", "dog"), tiny8)
    assert [c[0] for c in four] == ["dog", "i", "love", "my"]
    assert sum(c[1] for c in four) == 18144304597


def test_w_int_is_the_rounding_of_s9_3_and_zero_only_when_df_is_n():
    tabs = tables_of([("seed", "a b"), ("seed", "a c"), ("partner:human", "a d")])
    got = dict((w, wi) for w, wi, _df in walk.seed_candidates(("a", "b", "c", "d"), tabs))
    assert got["a"] == 0                                  # in every learned line
    assert got["b"] == math.floor(math.log(4 / 2) * 4294967296.0 + 0.5)
    assert "d" not in got                                 # heard only: not a voice word
    one = tables_of([("seed", "a b")])
    assert walk.seed_candidates(("a", "b"), one) == [("a", 0, 1), ("b", 0, 1)]


def test_the_seed_reasons_and_their_draws(tiny8):
    def first_call(partner, mode="input_word"):
        t = tape.Tape([0] * 100)
        res = walk.walk(tiny8, partner, tau=(0, 1), seed_mode=mode, maxlen=40, chooser=t)
        return res, t.calls
    res, calls = first_call(("do", "you", "like", "birds"))
    assert (res.seed_word, res.seed_reason, calls[0]) == ("like", "drawn", ([2524524503], 2524524503))
    res, calls = first_call(("dogs",))
    assert (res.seed_word, res.seed_reason, res.seed_candidates) == (None, "no_voice_word", [])
    assert calls[0] == ([3, 1], 4)                        # the first draw is the forward step
    res, calls = first_call(())
    assert (res.seed_word, res.seed_reason) == (None, "wordless_partner")
    res, calls = first_call(("my", "dog"), mode="none")
    assert (res.seed_word, res.seed_reason, res.seed_candidates) == (None, "mode_none", [])
    one = tables_of([("seed", "a b")])
    res = walk.walk(one, ("a", "b"), tau=(1, 1), seed_mode="input_word", maxlen=40,
                    chooser=tape.Tape([1, 0, 0, 0]))
    assert (res.seed_word, res.seed_reason, res.words) == ("b", "uniform_all_zero", ("a", "b"))


def test_one_draw_is_consumed_for_a_single_candidate(tiny8):
    stream = rng.Stream.for_walk("dev-20261119", 0)
    res = run(tiny8, ("like",), tau=(0, 1), chooser=rng.StreamChooser(stream))
    assert res.seed_word == "like" and res.draws == stream.draws == len(res.rows)
    assert [r["draw"] for r in res.rows if r["dir"] == "seed"] == [0]


def test_a_chooser_that_returns_a_weight_0_entry_is_refused(tiny8):
    class Bad:
        def choose(self, weights, total):
            return weights.index(0) if 0 in weights else len(weights)
    with pytest.raises(ValueError):
        run(tiny8, ("dogs",), chooser=Bad())


# ------------------------------------------------------------------ S10: the walk
@pytest.mark.parametrize("partner", ["my dog", "a b", ("my", 3), ("my", None), [b"my"]])
def test_partner_words_are_str_words_not_a_text(partner, tiny):
    """S10 inputs: the partner line's words (by intake). A text would be split into its
    characters (review of slices 4 and 5, defect 8)."""
    stream = rng.Stream.for_walk("dev-20261119", 0)
    with pytest.raises(ValueError):
        run(tiny, partner, chooser=rng.StreamChooser(stream))
    assert stream.draws == 0


def test_the_seed_row_support_is_the_forward_source_list():
    """S12.5: src_0((), v) of the voice FORWARD table, in stored order. On the one line
    `a b a` the backward list of `a` has the other order (review R1)."""
    aba = tables_of([("seed", "a b a")])
    assert aba.by_class["seed"].bwd.src[0][()]["a"] == [("E00000000", 3), ("E00000000", 1)]
    seen = 0
    for res, _m, _c in branches(aba, ("a",), tau=(1, 1), maxlen=3):
        (row,) = [r for r in res.rows if r["dir"] == "seed"]
        assert row["support"] == [["E00000000", 1], ["E00000000", 3]]
        seen += 1
    assert seen > 1


def test_the_empty_voice_gives_no_voice_and_no_draw():
    for tabs in (tables.Tables(), tables_of([("partner:human", "hello there"), ("seed", "...")])):
        calls = []

        class Never:
            def choose(self, weights, total):
                calls.append(1)
        res = run(tabs, ("hello",), chooser=Never())
        assert res.as_dict() == {"status": "no_voice", "words": (), "seed_word": None,
                                 "seed_pos": None, "seed_reason": "no_voice",
                                 "seed_candidates": [], "N": tabs.N, "cut_fwd": False,
                                 "cut_bwd": False, "rows": [], "draws": 0}
        assert calls == []


def test_the_two_ledgers_of_s21_6(tiny):
    leaves = branches(tiny, (), tau=(1, 1), mode="none")
    hal = [r for r, _m, _c in leaves if r.words == ("i", "love", "my", "name", "is", "hal")][0]
    assert [(r["i"], r["sym"], r["depth"], r["ctx"], r["p"], r["draw"], r["first_fwd"])
            for r in hal.rows] == [
        (1, "i", 1, [START], [3, 4], 0, True), (2, "love", 2, [START, "i"], [10, 15], 1, False),
        (3, "my", 2, ["i", "love"], [6, 6], 2, False), (4, "name", 1, ["love", "my"], [2, 12], 3, False),
        (5, "is", 2, ["my", "name"], [2, 2], 4, False), (6, "hal", 2, ["name", "is"], [2, 2], 5, False),
        (7, END, 2, ["is", "hal"], [2, 2], 6, False)]
    assert hal.rows[0]["support"] == [["E00000000", 1], ["E00000001", 1], ["E00000003", 1]]
    assert hal.rows[3]["support"] == [["E00000002", 2]]
    seeded = [r for r, _m, _c in branches(tiny, ("name",), tau=(1, 1))
              if r.words == ("i", "love", "my", "name", "is", "hal")][0]
    assert [(r["i"], r["sym"], r["dir"], r["depth"], r["ctx"], r["p"], r["draw"], r["first_fwd"])
            for r in seeded.rows] == [
        (0, START, "bwd", 2, ["love", "i"], [9, 9], 7, False),
        (1, "i", "bwd", 2, ["my", "love"], [6, 6], 6, False),
        (2, "love", "bwd", 1, ["name", "my"], [2, 6], 5, False),
        (3, "my", "bwd", 2, ["is", "name"], [2, 2], 4, False),
        (4, "name", "seed", 0, [], None, 0, False),
        (5, "is", "fwd", 1, ["name"], [1, 1], 1, True),
        (6, "hal", "fwd", 2, ["name", "is"], [2, 2], 2, False),
        (7, END, "fwd", 2, ["is", "hal"], [2, 2], 3, False)]
    assert seeded.rows[4]["support"] == [["E00000002", 2]]
    assert (seeded.seed_pos, seeded.draws, seeded.cut_fwd, seeded.cut_bwd) == (4, 8, False, False)


def test_rows_are_plain_json_values_and_supports_are_copies(tiny):
    res = run(tiny, ("my",), tau=(1, 2))
    for row in res.rows:
        assert all(type(entry) is list and len(entry) == 2 for entry in row["support"])
        assert type(row["ctx"]) is list
    res.rows[-1]["support"].append(["E99999999", 9])
    assert ["E99999999", 9] not in [list(e) for t in (tiny.by_class["seed"].fwd, tiny.by_class["seed"].bwd)
                                     for k in (0, 1, 2) for row in t.src[k].values()
                                     for src in row.values() for e in src]


def test_from_start_at_tau_1_seven_replies_sum_to_one(tiny):
    got = by_reply(branches(tiny, (), tau=(1, 1), mode="none"))
    assert len(got) == 7 and sum(got.values()) == 1
    assert got[("i love my name is hal", False, False)] == Fraction(1, 12)
    got0 = by_reply(branches(tiny, (), tau=(0, 1), mode="none"))
    assert ("i love my name is hal", False, False) not in got0
    assert set(got0.values()) == {Fraction(1, 4)}


def test_the_guard_tests_before_each_draw():
    abcd = tables_of([("seed", "a b c d")])
    assert by_reply(branches(abcd, (), tau=(0, 1), mode="none", maxlen=4)) == {
        ("a b c d", True, False): 1}
    assert by_reply(branches(abcd, (), tau=(0, 1), mode="none", maxlen=5)) == {
        ("a b c d", False, False): 1}
    leaves = branches(tables_of([("seed", "a b c d e f g")]), ("d",), tau=(0, 1), maxlen=2)
    (res, mass, _c), = leaves
    assert (res.words, res.cut_fwd, res.cut_bwd, mass) == (("b", "c", "d", "e", "f"), True, True, 1)
    assert [r["sym"] for r in res.rows] == ["b", "c", "d", "e", "f"]       # no boundary row
    assert [r["i"] for r in res.rows] == [0, 1, 2, 3, 4]
    aba = tables_of([("seed", "a b a")])
    assert by_reply(branches(aba, (), tau=(1, 1), mode="none", maxlen=4)) == {
        ("a b a", False, False): Fraction(9, 16), ("a", False, False): Fraction(1, 4),
        ("a b a b", True, False): Fraction(3, 16)}
    assert by_reply(branches(aba, (), tau=(1, 2), mode="none", maxlen=3)) == {
        ("a", False, False): Fraction(1, 6), ("a b a", True, False): Fraction(5, 6)}


def test_an_empty_forward_half_gives_f1_end(tiny8):
    (res, mass, _c), = branches(tiny8, ("dog",), tau=(0, 1))
    assert res.words == ("i", "love", "my", "dog") and mass == 1
    fwd = [r for r in res.rows if r["dir"] == "fwd"]
    bwd = sorted((r for r in res.rows if r["dir"] == "bwd"), key=lambda r: r["draw"])
    assert [(r["sym"], r["first_fwd"], r["depth"], r["ctx"]) for r in fwd] == [(END, True, 1, ["dog"])]
    assert (bwd[0]["sym"], bwd[0]["ctx"], bwd[0]["depth"]) == ("my", [END, "dog"], 2)


def test_an_undefined_step_raises_walk_invariant_error_and_is_never_a_cut(tiny):
    broken = copy.deepcopy(tiny)
    bwd = broken.by_class["seed"].bwd
    for k in (1, 2):      # nothing is known before `love` in the backward table
        for ctx in [c for c in bwd.n[k] if c[-1] == "love"]:
            del bwd.n[k][ctx], bwd.c[k][ctx], bwd.src[k][ctx]
    with pytest.raises(errors.WalkInvariantError):
        walk.walk(broken, ("love",), tau=(1, 1), seed_mode="input_word", maxlen=40,
                  chooser=tape.Tape([0] * 10))
    assert walk.exact_prob(broken, ("i", "love", "my", "dog"), "love", (1, 1), 40) == 0


def test_the_walk_uses_the_chooser_and_the_stream_of_s21_4(tiny):
    stream = rng.Stream.for_walk("dev-20261119", 0, 0)
    assert stream.key_hex == "7ef969b61272a954c751937971dc2f133b43c867599f9253e01e0d52b94e0004"
    cands, total = walk.G(tiny.by_class["seed"].fwd, ("love", "my"), (1, 1))
    index, sym = rng.sample(cands, total, rng.StreamChooser(stream))
    assert (index, sym) == (1, "dog")
    a = run(tiny, ("my", "dog"), tau=(1, 2))
    b = run(tiny, ("my", "dog"), tau=(1, 2))
    assert a.as_dict() == b.as_dict()


def test_draw_order_and_row_order(tiny8):
    for res, _m, _c in branches(tiny8, ("my", "name"), tau=(1, 2)):
        draws = [r["draw"] for r in res.rows]
        assert sorted(draws) == list(range(res.draws)) == list(range(len(res.rows)))
        seed = [r for r in res.rows if r["dir"] == "seed"]
        fwd = [r["draw"] for r in res.rows if r["dir"] == "fwd"]
        bwd = [r["draw"] for r in res.rows if r["dir"] == "bwd"]
        assert seed[0]["draw"] == 0 and fwd == list(range(1, 1 + len(fwd)))
        assert bwd == sorted(bwd, reverse=True) and min(bwd) == 1 + len(fwd)
        z = [START] + list(res.words) + [END]
        assert [r["sym"] for r in res.rows] == z and [r["i"] for r in res.rows] == list(range(len(z)))
        assert res.words[res.seed_pos - 1] == res.seed_word
        assert sum(r["first_fwd"] for r in res.rows) == 1


def test_footprint_is_0_at_tau_0(tiny8):
    for partner in (("my",), ("dog",), ("name",), ()):
        for res, _m, _c in branches(tiny8, partner, tau=(0, 1)):
            assert sum(1 for r in res.rows if r["depth"] == 1 and not r["first_fwd"]) == 0
            assert sum(1 for r in res.rows if r["depth"] == 1) == 1


# ------------------------------------------------------------------ S10.15: exact_prob
def test_exact_prob_of_s21_5(tiny):
    hal = ("i", "love", "my", "name", "is", "hal")
    assert walk.exact_prob(tiny, hal, None, (1, 1), 40) == Fraction(1, 12)
    assert walk.exact_prob(tiny, hal, None, (0, 1), 40) == 0
    want = {"i": Fraction(1, 9), "love": Fraction(1, 6), "my": Fraction(1, 9),
            "name": Fraction(1, 3), "is": Fraction(1, 3), "hal": Fraction(1, 3)}
    for seed, p in want.items():
        assert walk.exact_prob(tiny, hal, seed, (1, 1), 40) == p
        assert walk.exact_prob(tiny, hal, seed, (0, 1), 40) == 0
    dog = ("i", "love", "my", "dog")
    assert [walk.exact_prob(tiny, dog, s, (1, 1), 40) for s in dog] == [
        Fraction(5, 18), Fraction(5, 12), Fraction(5, 18), Fraction(5, 6)]
    assert [walk.exact_prob(tiny, dog, s, (0, 1), 40) for s in dog] == [
        Fraction(1, 3), Fraction(1, 2), Fraction(1, 3), Fraction(1)]
    for tau in GRID:
        for seed in (None, "love", "zebra"):
            assert walk.exact_prob(tiny, ("i", "love", "zebra"), seed, tau, 40) == 0
    assert walk.exact_prob(tables.Tables(), ("a",), None, (1, 1), 40) == 0


def test_exact_prob_drops_the_splits_the_guard_cuts():
    abcd = tables_of([("seed", "a b c d")])
    assert walk.exact_prob(abcd, ("a", "b", "c", "d"), None, (0, 1), 4) == 0
    assert walk.exact_prob(abcd, ("a", "b", "c", "d"), None, (0, 1), 5) == 1
    assert walk.exact_prob(abcd, ("a", "b", "c", "d"), "a", (0, 1), 3) == 0     # 3 words after
    assert walk.exact_prob(abcd, ("a", "b", "c", "d"), "b", (0, 1), 3) == 1
    aaa = tables_of([("seed", "a a a")])
    each = [walk.exact_prob(aaa, ("a", "a", "a"), "a", (1, 1), m) for m in (1, 2, 3, 4)]
    assert each[0] == 0 and 0 < each[1] < each[2] == each[3]   # more splits kept as maxlen grows
    for m in (2, 3, 4):     # it adds over the positions of the seed word (S18.8)
        got = by_reply(branches(aaa, ("a",), tau=(1, 1), maxlen=m))
        assert got.get(("a a a", False, False), 0) == walk.exact_prob(aaa, ("a", "a", "a"), "a", (1, 1), m)


def test_exact_prob_equals_the_tape_mass_given_the_seed(tiny):
    for tau in GRID:
        for seed in ("i", "my", "name", "dog", "love"):
            got = by_reply(branches(tiny, (seed,), tau=tau))
            for (words, cut_fwd, cut_bwd), mass in got.items():
                assert not (cut_fwd or cut_bwd)
                assert walk.exact_prob(tiny, tuple(words.split()), seed, tau, 40) == mass
            assert sum(got.values()) == 1


# ------------------------------------------------------------------ the source of walk.py
def test_walk_py_holds_no_float_literal_no_estimator_and_no_clock():
    source = (paths.HERE / "parta" / "walk.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    floats = [node.value for node in ast.walk(tree)
              if isinstance(node, ast.Constant) and isinstance(node.value, float)]
    assert floats == [0.5]          # the rounding of S9.3; 2**32 comes from symbols.W_SCALE
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
            imported.update(node.module + "." + alias.name for alias in node.names)
    assert not any("estimator" in name for name in imported)      # S7.3
    assert not imported & {"random", "time", "datetime", "socket", "platform"}


def test_the_walk_never_calls_exact_prob(tiny, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the walk called exact_prob")
    monkeypatch.setattr(walk, "exact_prob", refuse)
    for partner in (("my", "dog"), (), ("zebra",)):
        run(tiny, partner, tau=(1, 2))
