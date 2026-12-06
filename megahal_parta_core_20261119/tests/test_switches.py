"""Tests of parta/switches.py: minimum source switches X (BUILD_SPEC S13). Development only
(PREREG P2.6).

The expected values are those S21.7 prints (FIXTURES.json records them; check C5 compares
them and the registered random set). The exact searches of tests/brute.py, which never use
the pass, are the yardstick for the properties of S13.9 on small corpora listed here in full.
"""

import ast
import copy
import itertools

import pytest

from parta import paths
from parta import switches
from parta import symbols
from tests import brute
from tests import oracle_load
from tests.test_brute import HAND_CASES
from tests.test_tables import TINY

START, END = symbols.START, symbols.END
FIELDS = ["defined", "value", "reason", "missing", "open_start", "open_end", "runs"]   # S13.8


def lid(i):
    return "E%08d" % i


def index_of(lines, classes=None):
    """A SourceIndex of the lines [text] (or [(class, text)]), with ids E00000000 onward."""
    rows = [line if isinstance(line, tuple) else ("seed", line) for line in lines]
    return switches.SourceIndex({lid(i): tuple(text.split()) for i, (_c, text) in enumerate(rows)},
                                {lid(i): cls for i, (cls, _t) in enumerate(rows)})


def sources_of(lines):
    rows = [line if isinstance(line, tuple) else ("seed", line) for line in lines]
    return brute.Sources([(lid(i), cls, tuple(text.split())) for i, (cls, text) in enumerate(rows)])


def x(words, index, open_start=False, open_end=False):
    return switches.min_switches(tuple(words.split()) if isinstance(words, str) else words,
                                 index, open_start, open_end)


def runs_of(res):
    return [(run["symbols"], [tuple(h[:2]) for h in run["holders"]]) for run in res["runs"]]


@pytest.fixture(scope="module")
def tiny():
    return index_of(TINY)


# ------------------------------------------------------------------ S21.7, the table
def test_the_x_table_of_s21_7(tiny):
    every_end = [(lid(i), 5) for i in range(4)]
    res = x("i love my name is hal", tiny)
    assert res["value"] == 1 and runs_of(res) == [
        ([START, "i", "love", "my"], [(lid(0), 0), (lid(1), 0)]),
        (["name", "is", "hal", END], [(lid(2), 2)])]
    res = x("i love my dog", tiny)
    assert res["value"] == 0 and runs_of(res) == [([START, "i", "love", "my", "dog", END], [(lid(0), 0)])]
    res = x("my name is hal", tiny)
    assert res["value"] == 0 and runs_of(res) == [([START, "my", "name", "is", "hal", END], [(lid(2), 0)])]
    res = x("i love my", tiny)
    assert res["value"] == 1 and runs_of(res) == [
        ([START, "i", "love", "my"], [(lid(0), 0), (lid(1), 0)]), ([END], every_end)]
    res = x("i love my", tiny, open_end=True)
    assert res["value"] == 0 and runs_of(res) == [([START, "i", "love", "my"], [(lid(0), 0), (lid(1), 0)])]
    res = x("i love zebra", tiny)
    assert res == {"defined": False, "value": None, "reason": "missing_symbols", "missing": ["zebra"],
                   "open_start": False, "open_end": False, "runs": []}
    res = x("", tiny)          # S13.9 item 8: no word, both ends closed
    assert res["value"] == 1 and runs_of(res) == [([START], [(lid(i), 0) for i in range(4)]),
                                                  ([END], every_end)]
    res = x("", tiny, True, True)
    assert res == {"defined": False, "value": None, "reason": "empty_sequence", "missing": [],
                   "open_start": True, "open_end": True, "runs": []}


def test_the_other_fixtures_of_s21_7():
    overlap = index_of(["a b c d e", "x b c d y"])
    res = x("a b c d y", overlap)
    assert res["value"] == 1 and runs_of(res) == [([START, "a", "b", "c", "d"], [(lid(0), 0)]),
                                                  (["y", END], [(lid(1), 5)])]
    voice = index_of([("seed", "a b z")])
    assert x("a b c", voice)["reason"] == "missing_symbols" and x("a b c", voice)["missing"] == ["c"]
    both = index_of([("seed", "a b z"), ("partner:human", "d b c")])
    res = x("a b c", both)
    assert res["value"] == 1 and res["runs"] == [
        {"symbols": [START, "a", "b"], "holders": [[lid(0), 0, "seed"]]},
        {"symbols": ["c", END], "holders": [[lid(1), 3, "partner:human"]]}]
    line = index_of(["a b c d e f g"])
    assert x("a b c d", line, open_end=True)["value"] == 0
    assert x("a b c d", line)["value"] == 1
    assert x("b c d e f", line, True, True)["value"] == 0
    assert x("b c d e f", line)["value"] == 2
    aba = index_of(["a b a"])
    assert x("a b a", aba)["value"] == 0 and x("a", aba)["value"] == 1
    assert x("a b a b", aba, open_end=True)["value"] == 1 and x("a b a b", aba)["value"] == 2


# ------------------------------------------------------------------ S13.4, the domain check
def test_the_first_reason_that_applies_is_given():
    empty = switches.SourceIndex({}, {})
    for words, ends in (("a b", (False, False)), ("", (True, True)), ("zz", (True, False))):
        assert x(words, empty, *ends)["reason"] == "empty_source_set"
    line = index_of(["a b"])
    assert x("", line, True, True)["reason"] == "empty_sequence"
    res = x("zz b qq zz a", line, True, True)
    assert res["reason"] == "missing_symbols" and res["missing"] == ["qq", "zz"]
    assert res["value"] is None and res["runs"] == [] and res["defined"] is False
    assert list(res) == FIELDS


def test_undefined_where_the_reference_greedy_passes_return_a_count():
    """S13.4: the oracles' greedy passes count across a word in no source line; X does not."""
    o = oracle_load.load()
    voice = [(lid(0), "seed", [START, "a", "b", "z", END])]
    assert o.core.X_greedy(["a", "b", "c"], voice) == 2
    assert o.ref.min_switches(["a", "b", "c"], o.ref.occ_index({lid(0): ["a", "b", "z"]}))[0] == 2
    assert x("a b c", index_of(["a b z"]))["defined"] is False


def test_a_read_creates_no_entry():
    line = index_of(["a b"])
    before = (dict(line.hold), dict(line.lines), dict(line.classes), line.starts)
    x("zz a qq", line)
    x("a b", line, True, True)
    assert (line.hold, line.lines, line.classes, line.starts) == before
    assert "zz" not in line.hold and "qq" not in line.hold


# ------------------------------------------------------------------ S13.5 to S13.7
def test_an_open_start_begins_at_every_place_that_holds_the_first_symbol():
    line = index_of(["a b c d", "x c d"])
    res = x("c d", line, open_start=True)
    assert res["value"] == 0 and res["runs"] == [
        {"symbols": ["c", "d", END], "holders": [[lid(0), 3, "seed"], [lid(1), 2, "seed"]]}]
    assert x("c d", line)["value"] == 1                 # closed: START cannot be followed by c
    res = x("", line, open_start=True)
    assert res["value"] == 0 and res["runs"] == [
        {"symbols": [END], "holders": [[lid(0), 5, "seed"], [lid(1), 4, "seed"]]}]


def test_each_run_extends_as_far_right_as_it_will_go():
    """S13.7: the runs are those of the left-to-right pass; a later cut point that also
    reaches the minimum is not the one recorded (S13.11)."""
    line = index_of(["a b c", "c d"])
    res = x("a b c d", line)
    assert res["value"] == 1 and [run["symbols"] for run in res["runs"]] == [
        [START, "a", "b", "c"], ["d", END]]


def test_holders_are_every_place_holding_the_whole_run_sorted_with_the_class():
    idx = switches.SourceIndex({"E00000009": ("a", "b"), "E00000002": ("a", "b", "a", "b"),
                                "E00000005": ("q", "a", "b")},
                               {"E00000009": "seed", "E00000002": "partner:human",
                                "E00000005": "seed"})
    res = switches.min_switches(("a", "b"), idx, True, True)
    assert res["value"] == 0 and res["runs"] == [{"symbols": ["a", "b"], "holders": [
        ["E00000002", 1, "partner:human"], ["E00000002", 3, "partner:human"],
        ["E00000005", 2, "seed"], ["E00000009", 1, "seed"]]}]


def test_the_order_the_lines_are_given_in_changes_nothing():
    lines = ["a b a c", "b a", "c a b", "a"]
    fwd = index_of(lines)
    rev = switches.SourceIndex(dict(reversed(list(fwd.lines.items()))), dict(fwd.classes))
    for n in range(0, 5):
        for words in itertools.product("abc", repeat=n):
            for ends in itertools.product((False, True), repeat=2):
                assert switches.min_switches(words, fwd, *ends) == switches.min_switches(words, rev, *ends)


# ------------------------------------------------------------------ S13.9 against the exact searches
SMALL = [["a b"], ["a b a"], ["a b c d e", "x b c d y"], ["a b a c", "b x", "y c", "a b c d"],
         ["a a a"], ["b a", "a b", "a"], [("seed", "a b c"), ("partner:human", "c a b")]]


@pytest.mark.parametrize("lines, words, open_start, open_end, want, reason, missing", HAND_CASES)
def test_the_package_gives_the_values_worked_by_hand(lines, words, open_start, open_end, want,
                                                     reason, missing):
    """The cases tests/test_brute.py works out by hand from S13.3 and S13.4, including guard
    cuts and source sets that miss a symbol."""
    res = x(words, index_of(lines), open_start, open_end)
    assert (res["value"], res["reason"], res["missing"]) == (want, reason, missing)
    assert res["defined"] is (want is not None)
    assert (res["open_start"], res["open_end"]) == (open_start, open_end)


@pytest.mark.parametrize("lines", SMALL)
def test_s13_9_against_both_exact_searches(lines):
    """S13.9 items 1 to 6 on every string of up to five symbols over the corpus's words and
    one unknown word, with every setting of the ends."""
    idx, src = index_of(lines), sources_of(lines)
    alphabet = sorted(src.words) + ["zz"]
    judged = 0
    for n in range(6):
        for words in itertools.product(alphabet, repeat=n):
            for os_, oe in itertools.product((False, True), repeat=2):
                res = switches.min_switches(words, idx, os_, oe)
                want = brute.path(words, src, os_, oe)
                assert res["value"] == want == brute.cuts(words, src, os_, oe)     # item 1
                assert res["defined"] is (want is not None)
                if want is None:
                    continue
                z = list(brute.scored(words, os_, oe))
                runs = res["runs"]
                assert [s for run in runs for s in run["symbols"]] == z and len(runs) == want + 1
                for run in runs:                                                   # item 3
                    assert run["holders"] == brute.holders(run["symbols"], src) != []
                if not (os_ or oe):                                                # item 4
                    assert (res["value"] == 0) == brute.whole_line(words, src)
                elif res["value"] == 0:                                            # item 5
                    assert tuple(z) in src.stretches()
                assert brute.unattested_windows(z, src) <= 2 * res["value"]         # item 6
                judged += 1
    assert judged > 20


def test_x_equals_the_oracles_inside_the_domain(tiny):
    """With both ends closed and every word held, the package equals CHK's greedy pass with
    its runs, CHK's two exhaustive searches and REF's two functions (FX7's sources)."""
    o = oracle_load.load()
    sources = [(lid(i), "seed", [START] + line.split() + [END]) for i, line in enumerate(TINY)]
    chk = o.core.SrcIndex(sources)
    occ = o.ref.occ_index({lid(i): line.split() for i, line in enumerate(TINY)})
    vocab = sorted({w for line in TINY for w in line.split()})
    for n in range(4):
        for words in itertools.product(vocab, repeat=n):
            res = switches.min_switches(words, tiny)
            value, runs = o.core.X_greedy(list(words), chk, with_runs=True)
            assert res["value"] == value == o.core.X_brute_cuts(list(words), chk)
            assert res["value"] == o.ref.min_switches(list(words), occ)[0]
            assert res["value"] == o.ref.min_switches_dp(list(words), occ)
            assert [run["symbols"] for run in res["runs"]] == [list(cur) for cur, _a in runs]
    assert o.ref_output_ok


def test_x_depends_only_on_z_and_the_source_set(tiny):
    """S13.9 item 7: the same z gives the same result, however it is reached."""
    a = x("i love my", tiny, open_end=True)
    b = switches.min_switches(["i", "love", "my"], tiny, False, True)
    assert a == b == x(("i", "love", "my"), tiny, open_end=True)


def test_a_whole_line_measured_with_an_open_end_is_a_stretch_not_a_whole_line(tiny):
    """S13.9 item 5."""
    assert x("i love my", tiny, open_end=True)["value"] == 0
    assert x("love my", tiny, True, True)["value"] == 0


# ------------------------------------------------------------------ S13.2 and refusals
def test_source_index_refuses_a_line_with_no_word():
    """S13.2, the call of C8.16: SourceIndex given the two lines () and (a)."""
    with pytest.raises(ValueError):
        switches.SourceIndex({lid(0): (), lid(1): ("a",)}, {lid(0): "seed", lid(1): "seed"})


@pytest.mark.parametrize("lines, classes", [
    ({lid(0): "a b"}, {lid(0): "seed"}),                     # a str: its characters
    ({lid(0): ("a", 3)}, {lid(0): "seed"}),
    ({lid(0): ("a", "")}, {lid(0): "seed"}),
    ({lid(0): ("a", START)}, {lid(0): "seed"}),
    ({lid(0): ("a",)}, {lid(0): "self"}),                    # own lines are never source lines
    ({lid(0): ("a",)}, {lid(0): "user"}),
    ({lid(0): ("a",)}, {}),
    ({lid(0): ("a",)}, {lid(0): "seed", lid(1): "seed"}),
    ({0: ("a",)}, {0: "seed"}),
    ([(lid(0), ("a",))], {lid(0): "seed"}),
])
def test_source_index_refuses_what_is_not_a_source_set(lines, classes):
    with pytest.raises(ValueError):
        switches.SourceIndex(lines, classes)


@pytest.mark.parametrize("call", [
    lambda idx: switches.min_switches("a b", idx),
    lambda idx: switches.min_switches(("a", None), idx),
    lambda idx: switches.min_switches(("a", END), idx),
    lambda idx: switches.min_switches(("a",), idx, 0, False),
    lambda idx: switches.min_switches(("a",), idx, False, None),
    lambda idx: switches.min_switches(("a",), {"E00000000": ("a",)}),
])
def test_min_switches_refuses_ill_formed_calls(call):
    with pytest.raises(ValueError):
        call(index_of(["a b"]))


def test_the_index_keeps_its_own_copies():
    lines = {lid(0): ["a", "b"]}
    idx = switches.SourceIndex(lines, {lid(0): "seed"})
    lines[lid(0)].append("c")
    assert idx.lines == {lid(0): ("a", "b")} and x("a b", idx)["value"] == 0


# ------------------------------------------------------------------ the module
def test_switches_py_holds_no_float_and_imports_only_its_allowed_modules():
    tree = ast.parse((paths.HERE / "parta" / "switches.py").read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, float)]
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
    assert names == {"parta"}
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "float"]


def test_a_result_holds_no_float_and_survives_a_copy(tiny):
    res = x("i love my name is hal", tiny)
    assert copy.deepcopy(res) == res
    stack = [res]
    while stack:
        item = stack.pop()
        assert not isinstance(item, float)
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
