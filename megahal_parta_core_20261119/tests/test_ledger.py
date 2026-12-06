"""Tests of parta/ledger.py: the per-word ledger (BUILD_SPEC S12) and the writing of a record
(S15.1). Development only (PREREG P2.6).

The expected rows are those S21.6 prints (FIXTURES.json records them; check C4 compares the
registered sizes). The walk's own rows (parta/walk.py) are the second code path that
ledger_for_path must agree with (S12.10).
"""

import ast
import copy
import json

import pytest

from parta import ledger
from parta import paths
from parta import symbols
from parta import tables
from parta import walk
from tests import tape
from tests.test_tables import TINY, TINY8, event, plain, tables_of

START, END = symbols.START, symbols.END
GRID = ((0, 1), (1, 2), (1, 1))
HAL = ("i", "love", "my", "name", "is", "hal")


@pytest.fixture(scope="module")
def tiny():
    return tables_of([("seed", line) for line in TINY])


def leaves(tabs, partner=(), tau=(1, 1), mode="input_word", maxlen=40):
    return [res for res, _m, _c in tape.enumerate_branches(
        lambda ch: walk.walk(tabs, partner, tau=tau, seed_mode=mode, maxlen=maxlen, chooser=ch))]


def rebuilt(tabs, res, tau):
    return ledger.ledger_for_path(tabs, res.words, res.seed_pos, tau, res.cut_fwd, res.cut_bwd)


# ------------------------------------------------------------------ S12.10: the identity
def test_ledger_for_path_equals_the_rows_the_walk_wrote_on_every_branch(tiny):
    corpora = [(tiny, 40), (tables_of(TINY8), 40), (tables_of([("seed", "a b a")]), 3),
               (tables_of([("seed", "a b c d e f g")]), 2), (tables_of([("seed", "a b c d")]), 4),
               (tables_of([("seed", "a b a c"), ("seed", "b x"), ("partner:human", "a b c")]), 5)]
    count = 0
    for tabs, maxlen in corpora:
        vocab = sorted(tables.voice_vocab(tabs))
        for tau in GRID:
            for partner, mode in [((), "none")] + [((v,), "input_word") for v in vocab]:
                for res in leaves(tabs, partner, tau, mode, maxlen):
                    assert rebuilt(tabs, res, tau) == res.rows
                    count += 1
    assert count > 400


def test_the_two_ledgers_of_s21_6(tiny):
    rows = ledger.ledger_for_path(tiny, HAL, None, (1, 1))
    assert [(r["i"], r["sym"], r["dir"], r["depth"], r["ctx"], r["p"], r["draw"], r["first_fwd"])
            for r in rows] == [
        (1, "i", "fwd", 1, [START], [3, 4], 0, True),
        (2, "love", "fwd", 2, [START, "i"], [10, 15], 1, False),
        (3, "my", "fwd", 2, ["i", "love"], [6, 6], 2, False),
        (4, "name", "fwd", 1, ["love", "my"], [2, 12], 3, False),
        (5, "is", "fwd", 2, ["my", "name"], [2, 2], 4, False),
        (6, "hal", "fwd", 2, ["name", "is"], [2, 2], 5, False),
        (7, END, "fwd", 2, ["is", "hal"], [2, 2], 6, False)]
    assert [r["support"] for r in rows] == [
        [["E00000000", 1], ["E00000001", 1], ["E00000003", 1]],
        [["E00000000", 2], ["E00000001", 2]], [["E00000000", 3], ["E00000001", 3]],
        [["E00000002", 2]], [["E00000002", 3]], [["E00000002", 4]], [["E00000002", 5]]]
    assert all(r["table"] == "voice" for r in rows)
    assert (ledger.footprint(rows), ledger.depth1_total(rows)) == (1, 2)
    seeded = ledger.ledger_for_path(tiny, HAL, 4, (1, 1))
    assert [(r["i"], r["sym"], r["dir"], r["depth"], r["ctx"], r["p"], r["draw"], r["first_fwd"])
            for r in seeded] == [
        (0, START, "bwd", 2, ["love", "i"], [9, 9], 7, False),
        (1, "i", "bwd", 2, ["my", "love"], [6, 6], 6, False),
        (2, "love", "bwd", 1, ["name", "my"], [2, 6], 5, False),
        (3, "my", "bwd", 2, ["is", "name"], [2, 2], 4, False),
        (4, "name", "seed", 0, [], None, 0, False),
        (5, "is", "fwd", 1, ["name"], [1, 1], 1, True),
        (6, "hal", "fwd", 2, ["name", "is"], [2, 2], 2, False),
        (7, END, "fwd", 2, ["is", "hal"], [2, 2], 3, False)]
    assert [r["support"] for r in seeded] == [
        [["E00000000", 0], ["E00000001", 0]], [["E00000000", 1], ["E00000001", 1]],
        [["E00000000", 2], ["E00000001", 2]], [["E00000002", 1]], [["E00000002", 2]],
        [["E00000002", 3]], [["E00000002", 4]], [["E00000002", 5]]]
    assert (ledger.footprint(seeded), ledger.depth1_total(seeded)) == (1, 2)
    my = ledger.ledger_for_path(tiny, HAL, 3, (1, 1))
    assert (my[3]["sym"], my[3]["dir"]) == ("my", "seed")
    assert my[3]["support"] == [["E00000000", 3], ["E00000001", 3], ["E00000002", 1]]
    assert [(r["sym"], r["dir"], r["depth"], r["first_fwd"]) for r in my if r["depth"] == 1] == [
        ("love", "bwd", 1, False), ("name", "fwd", 1, True)]
    assert (ledger.footprint(my), ledger.depth1_total(my)) == (1, 2)
    dog = ledger.ledger_for_path(tiny, ("i", "love", "my", "dog"), None, (1, 1))
    assert (ledger.footprint(dog), ledger.depth1_total(dog)) == (0, 1)


def test_cut_paths_leave_out_the_undrawn_boundary_rows():
    line = tables_of([("seed", "a b c d e f g")])
    rows = ledger.ledger_for_path(line, ("a", "b", "c", "d"), None, (0, 1), cut_fwd=True)
    assert [(r["i"], r["sym"]) for r in rows] == [(1, "a"), (2, "b"), (3, "c"), (4, "d")]
    rows = ledger.ledger_for_path(line, ("b", "c", "d", "e", "f"), 3, (0, 1), True, True)
    assert [(r["i"], r["sym"], r["dir"], r["draw"]) for r in rows] == [
        (0, "b", "bwd", 4), (1, "c", "bwd", 3), (2, "d", "seed", 0), (3, "e", "fwd", 1),
        (4, "f", "fwd", 2)]
    assert rows[1]["depth"] == 2 and rows[1]["ctx"] == ["e", "d"]     # S12.6: (f_1, v)


def test_an_empty_forward_half_reads_f1_end():
    tiny8 = tables_of(TINY8)
    rows = ledger.ledger_for_path(tiny8, ("i", "love", "my", "dog"), 4, (0, 1))
    fwd = [r for r in rows if r["dir"] == "fwd"]
    assert [(r["sym"], r["depth"], r["first_fwd"], r["ctx"]) for r in fwd] == [(END, 1, True, ["dog"])]
    assert (rows[3]["sym"], rows[3]["ctx"], rows[3]["depth"], rows[3]["draw"]) == ("my", [END, "dog"], 2, 2)


def test_the_seed_row_takes_the_forward_source_list_in_stored_order():
    """S12.5: src_0((), v) of the voice FORWARD table. In a line that holds v twice the
    backward list has the other order (S5.4), so taking it there is a visible mistake."""
    aba = tables_of([("seed", "a b a")])
    assert aba.by_class["seed"].bwd.src[0][()]["a"] == [("E00000000", 3), ("E00000000", 1)]
    for tau in GRID:
        for res in leaves(aba, ("a",), tau, maxlen=3):
            seed_rows = [r for r in res.rows if r["dir"] == "seed"]
            assert seed_rows[0]["support"] == [["E00000000", 1], ["E00000000", 3]]
            assert [r for r in rebuilt(aba, res, tau) if r["dir"] == "seed"] == seed_rows


# ------------------------------------------------------------------ S12.10: refusals
@pytest.mark.parametrize("words, seed_pos, cuts", [
    (("i", "love", "zebra"), None, (False, False)),          # zebra is no candidate
    (("i", "love", "my", "name", "is", "hal"), None, (False, False)),
    (("dog", "i"), None, (False, False)),                     # dog never follows START
    (("i", "love", "my", "dog", "i"), None, (False, False)),  # END is the only successor of dog
    (("zebra",), 1, (False, False)),                          # a seed in no seed line
    (("i", "love"), 0, (False, False)), (("i", "love"), 3, (False, False)),
    (("i", "love"), True, (False, False)), (("i", "love"), "1", (False, False)),
    (("i", "love"), None, (False, True)),                     # no backward half from START
    (("i", END), None, (True, False)), ((START, "i"), 2, (False, False)),
    (("i", 3), None, (False, False)),
    (("i", "love"), None, (0, False)), (("i", "love"), None, (False, None)),
])
def test_a_path_the_walk_cannot_take_is_refused(tiny, words, seed_pos, cuts):
    tau = (0, 1) if words[:3] == ("i", "love", "my") and len(words) == 6 else (1, 1)
    with pytest.raises(ValueError):
        ledger.ledger_for_path(tiny, words, seed_pos, tau, *cuts)


@pytest.mark.parametrize("tau", [(2, 4), (3, 2), 0.5, (1, 0), None])
def test_an_unreduced_or_bad_dial_is_refused(tiny, tau):
    with pytest.raises(ValueError):
        ledger.ledger_for_path(tiny, ("i", "love", "my", "dog"), None, tau)


def test_g_undefined_raises_value_error_not_walk_invariant_error(tiny):
    broken = copy.deepcopy(tiny)
    bwd = broken.by_class["seed"].bwd
    for k in (1, 2):
        for ctx in [c for c in bwd.n[k] if c[-1] == "love"]:
            del bwd.n[k][ctx], bwd.c[k][ctx], bwd.src[k][ctx]
    with pytest.raises(ValueError):
        ledger.ledger_for_path(broken, ("i", "love", "my", "dog"), 2, (1, 1))


def test_reading_never_creates_an_entry(tiny):
    tabs = copy.deepcopy(tiny)
    before = plain(tabs)
    for words, pos in ((HAL, None), (HAL, 4), (("i", "love", "zebra"), None), (("zebra",), 1),
                       (("my", "zebra"), 1)):
        for tau in GRID:
            try:
                ledger.ledger_for_path(tabs, words, pos, tau)
            except ValueError:
                pass
    ledger.whole_line_flags(tabs, ("zebra",))
    ledger.whole_line_flags(tables.Tables(), ("a",))
    assert plain(tabs) == before
    # the reviewer's fault R11 (review of slices 6 and 7; lead's ruling D1): on tables with
    # no seed line the seed row's read must not create src_0[()] (S5.12)
    empty = tables.Tables()
    empty_before = plain(empty)
    with pytest.raises(ValueError):
        ledger.ledger_for_path(empty, ("a",), 1, (1, 1))
    for words, pos in ((("a",), None), (("a", "b"), 2)):
        with pytest.raises(ValueError):
            ledger.ledger_for_path(empty, words, pos, (1, 1))
    assert plain(empty) == empty_before
    assert empty.by_class["seed"].fwd.src[0] == {} and empty.by_class["seed"].fwd.c[1] == {}


def test_supports_keep_learned_order_and_the_order_within_a_line():
    """S5.13, S12.4 (lead's ruling D8): a support list is the stored source list, in the order
    the lines were learned and, within a line, in the order S5.3 / S5.4 give: forward entries
    by rising position, backward entries by falling position. It is never sorted. The line
    `b a b a` holds the pair (b, a) twice; read right to left, (b) is followed by a at the
    positions 2 and 1 of the line `a a a b a`, stored in that order."""
    L0, L1, L2 = "E00000000", "E00000001", "E00000002"
    one = tables_of([("seed", "a a a b a")])
    bwd, fwd = one.by_class["seed"].bwd, one.by_class["seed"].fwd
    assert bwd.src[1][("a",)]["a"] == [(L0, 2), (L0, 1)]          # falling: not sorted
    assert fwd.src[1][("a",)]["a"] == [(L0, 2), (L0, 3)]          # rising within the line
    # the reply `a a` with seed a at position 2: its first backward row has the context
    # (END, a), which the line never shows before a, so it is depth 1 with support src_1
    walked = [res for res in leaves(one, ("a",), (1, 1), maxlen=4)
              if res.words == ("a", "a") and res.seed_pos == 2 and not res.cut_fwd]
    assert len(walked) == 1
    for rows in (walked[0].rows, ledger.ledger_for_path(one, ("a", "a"), 2, (1, 1))):
        row = [r for r in rows if r["dir"] == "bwd" and r["sym"] == "a"]
        assert [(r["ctx"], r["depth"], r["support"]) for r in row] == [
            ([END, "a"], 1, [[L0, 2], [L0, 1]])]
    # several lines: learned order, then the order within each line
    evs = [event(0, "seed", "x b a"), event(1, "seed", "b a y"), event(2, "seed", "b a z b a")]
    order = tables.build_tables(evs)
    assert order.by_class["seed"].fwd.src[1][("b",)]["a"] == [(L0, 3), (L1, 2), (L2, 2), (L2, 5)]
    late = tables.build_tables([
        event(0, "partner:human", "b a b a", learn="on_answer"), event(1, "partner:human", "b a"),
        event(2, "self", "ok", learn="never", answers="E00000000", status="ok")])
    heard = late.by_class["partner:human"]
    assert late.learned == [L1, L0]
    assert heard.fwd.src[1][("b",)]["a"] == [(L1, 2), (L0, 2), (L0, 4)]    # learned, not sorted
    assert heard.bwd.src[1][("a",)]["b"] == [(L1, 1), (L0, 3), (L0, 1)]


def test_rows_hold_copies_and_no_float(tiny):
    rows = ledger.ledger_for_path(tiny, HAL, 4, (1, 2))
    rows[0]["support"].append(["E99999999", 9])
    assert tiny.by_class["seed"].bwd.src[2][("love", "i")][START] == [("E00000000", 0), ("E00000001", 0)]
    assert json.loads(json.dumps(rows)) == rows
    assert not [v for r in rows for v in r.values() if isinstance(v, float)]


# ------------------------------------------------------------------ S12.7 and S12.8
def test_footprint_and_depth1_total_count_by_the_rows():
    rows = [{"depth": 1, "first_fwd": True}, {"depth": 1, "first_fwd": False},
            {"depth": 2, "first_fwd": False}, {"depth": 0, "first_fwd": False}]
    assert (ledger.footprint(rows), ledger.depth1_total(rows)) == (1, 2)
    assert (ledger.footprint([]), ledger.depth1_total([])) == (0, 0)


def test_whole_line_flags():
    evs = [event(0, "seed", "a b"), event(1, "partner:human", "x y", learn="on_answer"),
           event(2, "self", "A b!", learn="never", answers="E00000001", status="ok"),
           event(3, "partner:human", "c d"), event(4, "seed", "a b c")]
    tabs = tables.build_tables(evs)
    assert tabs.said == [("E00000002", ("a", "b"))]
    assert ledger.whole_line_flags(tabs, ("a", "b")) == {"seed": True, "self": True, "heard": False}
    assert ledger.whole_line_flags(tabs, ["x", "y"]) == {"seed": False, "self": False, "heard": True}
    assert ledger.whole_line_flags(tabs, ("c", "d")) == {"seed": False, "self": False, "heard": True}
    assert ledger.whole_line_flags(tabs, ("a",)) == {"seed": False, "self": False, "heard": False}
    assert ledger.whole_line_flags(tabs, ("a", "b", "c")) == {"seed": True, "self": False, "heard": False}
    assert ledger.whole_line_flags(tabs, ()) == {"seed": False, "self": False, "heard": False}
    both = tables_of([("seed", "a b c"), ("partner:human", "A, b c.")])
    assert ledger.whole_line_flags(both, ("a", "b", "c")) == {"seed": True, "self": False, "heard": True}
    before = tables.build_tables(evs[:2])       # the reply is not yet in `said`
    assert ledger.whole_line_flags(before, ("a", "b"))["self"] is False


# ------------------------------------------------------------------ S15.1
def test_append_record_writes_one_lf_line_of_sorted_compact_json(tmp_path):
    path = tmp_path / "ledger.jsonl"
    ledger.append_record(path, {"z": 1, "a": "é—", "m": [1.5, None, True]})
    ledger.append_record(path, {"b": {"y": 2, "x": 1}})
    data = path.read_bytes()
    assert data == ('{"a":"é—","m":[1.5,null,true],"z":1}\n'
                    '{"b":{"x":1,"y":2}}\n').encode("utf-8")
    assert b"\r" not in data
    with pytest.raises(ValueError):
        ledger.append_record(path, {"bits": float("nan")})
    assert path.read_bytes() == data


# ------------------------------------------------------------------ the source of ledger.py
def test_ledger_py_holds_no_float_literal_and_imports_only_its_allowed_modules():
    tree = ast.parse((paths.HERE / "parta" / "ledger.py").read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, float)]
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.update(node.module + "." + alias.name for alias in node.names)
    assert imported == {"copy", "json", "parta.estimator", "parta.switches", "parta.symbols",
                        "parta.tables", "parta.walk"}


# ------------------------------------------------------------------ S15: build_record
class _Cfg:
    """A stand-in for driver.RunConfig: build_record reads tau, seed_mode and maxlen."""

    def __init__(self, tau=(1, 2), seed_mode="input_word", maxlen=40):
        self.run_seed, self.tau, self.seed_mode, self.maxlen = "seed", tau, seed_mode, maxlen


RNG = {"run_seed": "seed", "turn": 3, "walk": 0, "key_sha256": "0" * 64, "draws": 0}
FIELDS = {"format", "reply_id", "answers", "status", "words", "text", "seed_mode", "seed", "tau",
          "beta", "K", "maxlen", "rng", "cut", "rows", "footprint", "depth1_total", "X",
          "whole_line", "H", "surface", "tables_sha256", "events_before"}       # S15.2, typed here


def _record(tabs, res, cfg=None, **kw):
    args = dict(reply_id="E00000009", answers="E00000008", text="t", fallbacks=[], from_heard=[],
                rng=dict(RNG, draws=res.draws), events_before=9)
    args.update(kw)
    return ledger.build_record(tabs, res, cfg or _Cfg(), **args)


def test_build_record_has_the_fields_of_s15_2_and_takes_them_from_the_walk(tiny):
    from parta import estimator, switches
    for res in leaves(tiny, ("my", "dog"), (1, 2)):
        rec = _record(tiny, res)
        assert set(rec) == FIELDS and json.loads(json.dumps(rec)) == rec
        assert rec["format"] == "parta-reply-v1" and rec["beta"] == [0, 1] and rec["K"] == 1
        assert rec["tau"] == [1, 2] and rec["maxlen"] == 40 and rec["seed_mode"] == "input_word"
        assert rec["rows"] == res.rows and rec["rows"] is not res.rows
        assert rec["words"] == list(res.words) and rec["status"] == "ok"
        assert rec["seed"] == {"word": res.seed_word, "reason": res.seed_reason, "N": 4,
                               "candidates": [list(c) for c in res.seed_candidates]}
        assert rec["cut"] == {"fwd": res.cut_fwd, "bwd": res.cut_bwd}
        assert rec["footprint"] == ledger.footprint(res.rows)
        assert rec["depth1_total"] == ledger.depth1_total(res.rows)
        assert rec["H"] == estimator.H(tiny.by_class["seed"].fwd, res.words, res.cut_fwd, res.cut_bwd)
        index = switches.SourceIndex(dict(tiny.by_class["seed"].lines),
                                     {lid: "seed" for lid in tiny.by_class["seed"].lines})
        assert rec["X"] == {"seed": switches.min_switches(res.words, index, res.cut_bwd, res.cut_fwd)}
        assert rec["whole_line"] == ledger.whole_line_flags(tiny, res.words)
        assert rec["tables_sha256"] == tables.tables_sha256(tiny) and rec["events_before"] == 9
        assert rec["rng"] == dict(RNG, draws=res.draws)
        floats = [v for v in (rec["H"]["bits"], rec["H"]["bits_per_word"])]
        assert all(isinstance(v, float) for v in floats)
    assert _record(tiny, res, tables_hash="cached")["tables_sha256"] == "cached"     # S15.3


def test_build_record_for_an_empty_voice_is_that_of_s15_4():
    empty = tables.build_tables([event(0, "partner:human", "hello there", learn="on_answer")])
    res = walk.walk(empty, ("hello", "there"), tau=(1, 1), seed_mode="input_word", maxlen=40,
                    chooser=tape.Tape([]))
    rec = _record(empty, res, text="")
    assert rec["status"] == "no_voice" and rec["words"] == [] and rec["text"] == ""
    assert rec["seed"] == {"word": None, "reason": "no_voice", "candidates": [], "N": 0}
    assert rec["rows"] == [] and rec["footprint"] == 0 == rec["depth1_total"]
    assert rec["cut"] == {"fwd": False, "bwd": False} and rec["H"] is None
    assert rec["X"]["seed"] == {"defined": False, "value": None, "reason": "empty_source_set",
                                "missing": [], "open_start": False, "open_end": False, "runs": []}
    assert rec["whole_line"] == {"seed": False, "self": False, "heard": False}
    assert rec["surface"] == {"fallbacks": [], "from_heard": []} and rec["rng"]["draws"] == 0


def test_build_record_refuses_a_wrong_rng_object_or_status(tiny):
    res = leaves(tiny, ("dog",))[0]
    with pytest.raises(ValueError):
        _record(tiny, res, rng={"run_seed": "x"})
    res.status = "maybe"
    with pytest.raises(ValueError):
        _record(tiny, res)


# Seed lines and heard lines that share stretches, so that cut replies at maxlen 2 have X over
# the seed lines that differs from X over seed and heard lines, and one-sided cuts whose
# swapped flags give another X and another H (lead's ruling E1; review faults Bb, Bc, Bd).
HEARD = [("seed", "a b c d e f"), ("seed", "x c d y"), ("seed", "b c d e x"),
         ("partner:human", "b c d e f"), ("partner:human", "a b c d e f"),
         ("partner:human", "c d y"), ("partner:human", "y c d e")]


def _cut_records(tabs):
    """(result, record) of every branch of every seeded and unseeded walk at maxlen 2."""
    vocab = sorted(tables.voice_vocab(tabs))
    out = []
    for tau in GRID:
        for partner, mode in [((), "none")] + [((v,), "input_word") for v in vocab]:
            for res in leaves(tabs, partner, tau, mode, maxlen=2):
                out.append((res, _record(tabs, res, _Cfg(tau=tau, seed_mode=mode, maxlen=2))))
    return out


def test_build_record_takes_x_and_h_with_the_cut_flags_over_tables_with_heard_lines():
    """Lead's ruling E1 (review defect 1): on cut replies (maxlen 2) over tables that hold
    heard lines, X is over the seed lines only, with open_start = cut_bwd and open_end =
    cut_fwd (S13.6, S15.2), and H is taken with the cut flags in their places (S7.7); H.terms
    is an int (S15.5). The test also shows it can see each fault: some replies are cut at
    one end only and swapping the flags changes X or H, and some have another X over seed
    and heard lines."""
    from parta import estimator, switches
    tabs = tables_of(HEARD)
    seed, heard = tabs.by_class["seed"], tabs.by_class["partner:human"]
    assert heard.lines                                    # the tables hold heard lines
    index = switches.SourceIndex(dict(seed.lines), {lid: "seed" for lid in seed.lines})
    both_lines = dict(seed.lines, **heard.lines)
    both = switches.SourceIndex(both_lines, dict({lid: "seed" for lid in seed.lines},
                                                 **{lid: "partner:human" for lid in heard.lines}))
    seen = {"cut": 0, "one end cut": 0, "swapped flags change X": 0,
            "swapped flags change H": 0, "heard lines change X": 0}
    for res, rec in _cut_records(tabs):
        if res.status != "ok":
            continue
        x = switches.min_switches(res.words, index, open_start=res.cut_bwd, open_end=res.cut_fwd)
        h = estimator.H(seed.fwd, res.words, res.cut_fwd, res.cut_bwd)
        assert rec["X"] == {"seed": x}
        assert rec["H"] == h
        assert type(rec["H"]["terms"]) is int
        assert type(rec["H"]["bits"]) is float and type(rec["H"]["bits_per_word"]) is float
        seen["cut"] += res.cut_fwd or res.cut_bwd
        if res.cut_fwd != res.cut_bwd:
            seen["one end cut"] += 1
            swapped = switches.min_switches(res.words, index, open_start=res.cut_fwd,
                                            open_end=res.cut_bwd)
            seen["swapped flags change X"] += swapped != x
            if res.words:
                seen["swapped flags change H"] += (
                    estimator.H(seed.fwd, res.words, res.cut_bwd, res.cut_fwd) != h)
        seen["heard lines change X"] += switches.min_switches(
            res.words, both, open_start=res.cut_bwd, open_end=res.cut_fwd) != x
    assert all(seen.values()), seen


def test_build_record_reads_without_creating_an_entry(tiny):
    """S5.12 on the record's read paths (X, flags, H, hash): a deep comparison, because the
    canonical hash cannot see an empty container (Roy's ruling of 2026-11-21; fault F10).
    Widened by the lead's ruling E12: cut replies (maxlen 2) over tables with heard lines."""
    tabs = copy.deepcopy(tiny)
    before = plain(tabs)
    for partner in (("my", "dog"), ("zebra",), ()):
        for res in leaves(tabs, partner, (1, 2)):
            _record(tabs, res)
    heard_tabs = tables_of(HEARD)
    heard_before = plain(heard_tabs)
    records = _cut_records(heard_tabs)
    assert any(res.cut_fwd or res.cut_bwd for res, _rec in records)
    assert plain(heard_tabs) == heard_before
    empty = tables.Tables()
    empty_before = plain(empty)
    _record(empty, walk.walk(empty, ("a",), tau=(1, 1), seed_mode="input_word", maxlen=40,
                             chooser=tape.Tape([])))
    assert plain(tabs) == before and plain(empty) == empty_before
