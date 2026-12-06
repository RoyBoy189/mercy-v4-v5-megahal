"""Tests of parta/tables.py: the count tables, the learning schedule and the canonical
bytes (BUILD_SPEC S3.9 to S3.11, S4.7 to S4.10, S5, S6). Development only (PREREG P2.6).

Three independent sides are used: hand-written literals from the clauses; RAW
(tests/rawindex.py), built from raw lines with the vendored segment(); and a schedule of
S3.9 written out again in this file. Random inputs are drawn with the hashlib copy of the
stream (tests/hashstream.py), under the development seed only.
"""

import copy
import hashlib
import itertools
import json

import pytest

from parta import paths
from parta import symbols
from parta import tables
from parta.log import LineLog
from parta.vendor import load as vendor_load
from tests import gentext
from tests import hashstream
from tests import rawindex
from tests import textsplit

S, E = "<START>", "<END>"
DEV = "dev-20261119"
EMPTY = (b'{"N":0,"case":[],"cells":[],"df":[],"format":"parta-tables-v1","learned":[],'
         b'"lines":[],"said":[],"sep":[],"totals":[]}')
TINY = ["i love my dog", "i love my cat", "my name is hal", "i like green tea"]
CUES = ["do you like dogs", "do you like cats", "what is your name", "do you like tea"]
TINY8 = [pair for cue, reply in zip(CUES, TINY) for pair in (("partner:human", cue), ("seed", reply))]
S6_4 = {"Tables": {"N", "learned", "df", "said", "by_class"},
        "ClassTables": {"cls", "lines", "case", "sep", "fwd", "bwd"},
        "Tab": {"c", "src", "n"}}


def lid(i):
    return "E%08d" % i


def event(place, cls, text, learn="now", answers=None, status=None):
    """A vendored Event as LineLog would write it at `place` (no file)."""
    actor = {"seed": "operator", "self": "system"}.get(cls, "partner")
    return vendor_load.load("events").Event(
        event_id=lid(place), kind="line", session="t", turn=place, actor=actor,
        observed_at=float(place),
        payload={"text": text, "class": cls, "learn": learn, "answers": answers, "status": status})


def tables_of(lines):
    """Tables of lines [(class, text)], all with learn "now"."""
    return tables.build_tables([event(i, cls, text) for i, (cls, text) in enumerate(lines)])


def plain(obj):
    """Tables as nested plain values, for equality whatever the order inside a dict."""
    if isinstance(obj, dict):
        return {key: plain(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return type(obj)(plain(value) for value in obj)
    if hasattr(type(obj), "__slots__"):
        return {name: plain(getattr(obj, name)) for name in type(obj).__slots__}
    return obj


def sha(data):
    return hashlib.sha256(data).hexdigest()


def regroup(flat):
    """{ctx + (w,): value} as {ctx: {w: value}}."""
    out = {}
    for key, value in flat.items():
        out.setdefault(key[:-1], {})[key[-1]] = value
    return out


def right_to_left(where):
    """[(lid, position)] with the positions of each line in falling order (S5.4)."""
    return [entry for _lid, group in itertools.groupby(where, key=lambda e: e[0])
            for entry in reversed(list(group))]


def assert_equals_raw(tabs, raw):
    """The package's tables against RAW (PREREG P4.5): counts, sources, CASE, SEP, N, df."""
    assert tabs.N == raw.N and tabs.df == raw.df and tabs.learned == raw.learned
    for cls in ("seed", "partner:human"):
        ct, rc = tabs.by_class[cls], raw.classes[cls]
        assert ct.cls == cls and ct.lines == rc.lines
        assert ct.case == rc.forms and ct.sep == rc.seps
        for direction, edge in (("fwd", S), ("bwd", E)):
            tab = getattr(ct, direction)
            zero = {sym: where if direction == "fwd" else right_to_left(where)
                    for sym, where in rc.positions.items() if sym != edge}
            want = ({(): zero} if zero else {}, regroup(rc.pairs[direction]),
                    regroup(rc.windows[direction]))
            for k in (0, 1, 2):
                assert tab.src[k] == want[k], (cls, direction, k)
                assert tab.c[k] == {ctx: {w: len(v) for w, v in row.items()}
                                    for ctx, row in want[k].items()}
                assert tab.n[k] == {ctx: sum(len(v) for v in row.values())
                                    for ctx, row in want[k].items()}


# ---------------------------------------------------------------- S5.2 to S5.10: counting
def test_a_one_word_line_adds_exactly_the_ten_cells_of_s5_10():
    tabs = tables_of([("seed", "Yes.")])
    seed, heard = tabs.by_class["seed"], tabs.by_class["partner:human"]
    assert seed.fwd.c == ({(): {"yes": 1, E: 1}}, {(S,): {"yes": 1}, ("yes",): {E: 1}},
                          {(S, "yes"): {E: 1}})
    assert seed.bwd.c == ({(): {"yes": 1, S: 1}}, {(E,): {"yes": 1}, ("yes",): {S: 1}},
                          {(E, "yes"): {S: 1}})
    one, two, zero = [(lid(0), 1)], [(lid(0), 2)], [(lid(0), 0)]
    assert seed.fwd.src == ({(): {"yes": one, E: two}}, {(S,): {"yes": one}, ("yes",): {E: two}},
                            {(S, "yes"): {E: two}})
    assert seed.bwd.src == ({(): {"yes": one, S: zero}}, {(E,): {"yes": one}, ("yes",): {S: zero}},
                            {(E, "yes"): {S: zero}})
    assert seed.fwd.n == ({(): 2}, {(S,): 1, ("yes",): 1}, {(S, "yes"): 1})
    assert seed.bwd.n == ({(): 2}, {(E,): 1, ("yes",): 1}, {(E, "yes"): 1})
    assert seed.lines == {lid(0): ("yes",)}
    assert seed.case == {"yes": {"Yes": [1, lid(0), 1]}}
    assert seed.sep == {(S, "yes"): {"": [1, lid(0), 0]}, ("yes", E): {".": [1, lid(0), 1]}}
    assert (tabs.N, tabs.df, tabs.learned, tabs.said) == (1, {"yes": 1}, [lid(0)], [])
    assert plain(heard) == plain(tables.ClassTables("partner:human"))


def test_backward_positions_are_those_of_the_original_line():
    """S5.4 on the line a b c (START 0, a 1, b 2, c 3, END 4)."""
    bwd = tables_of([("seed", "a b c")]).by_class["seed"].bwd
    L = lid(0)
    assert bwd.src[0] == {(): {"c": [(L, 3)], "b": [(L, 2)], "a": [(L, 1)], S: [(L, 0)]}}
    assert bwd.src[1] == {(E,): {"c": [(L, 3)]}, ("c",): {"b": [(L, 2)]}, ("b",): {"a": [(L, 1)]},
                          ("a",): {S: [(L, 0)]}}
    assert bwd.src[2] == {(E, "c"): {"b": [(L, 2)]}, ("c", "b"): {"a": [(L, 1)]},
                          ("b", "a"): {S: [(L, 0)]}}   # the context is in backward reading order
    fwd = tables_of([("seed", "a b c")]).by_class["seed"].fwd
    assert fwd.src[2] == {(S, "a"): {"b": [(L, 2)]}, ("a", "b"): {"c": [(L, 3)]},
                          ("b", "c"): {E: [(L, 4)]}}
    assert S not in fwd.c[0][()] and E in fwd.c[0][()]          # START is context only
    assert E not in bwd.c[0][()] and S in bwd.c[0][()]          # END is context only


def test_the_worked_example_of_s21():
    tabs = tables_of([("seed", text) for text in TINY])
    fwd = tabs.by_class["seed"].fwd
    assert (len(fwd.c[0][()]), fwd.n[0][()]) == (12, 20)                       # S21.2: V, n_0
    assert fwd.c[1][("my",)] == {"dog": 1, "cat": 1, "name": 1}                # S21.4: n1 = 3
    assert fwd.c[2][("love", "my")] == {"dog": 1, "cat": 1} and fwd.n[2][("love", "my")] == 2
    assert fwd.src[1][(S,)]["i"] == [(lid(0), 1), (lid(1), 1), (lid(3), 1)]    # S21.6, row 1
    assert fwd.src[2][("love", "my")]["dog"] == [(lid(0), 4)]
    bwd = tabs.by_class["seed"].bwd
    assert bwd.src[2][("love", "i")][S] == [(lid(0), 0), (lid(1), 0)]          # S21.6, seeded row 0
    assert bwd.src[1][("name",)]["my"] == [(lid(2), 1)]
    assert tabs.df == {"i": 3, "love": 2, "my": 3, "dog": 1, "cat": 1, "name": 1, "is": 1,
                       "hal": 1, "like": 1, "green": 1, "tea": 1}
    assert list(tabs.df) == ["i", "love", "my", "dog", "cat", "name", "is", "hal", "like",
                             "green", "tea"]        # first-occurrence order, in every process


def test_duplicate_lines_add_and_keep_both_ids_in_log_order():
    fwd = tables_of([("seed", "a b"), ("seed", "a b")]).by_class["seed"].fwd
    cells = [(ctx, w, n, fwd.src[k][ctx][w]) for k in (0, 1, 2) for ctx, row in fwd.c[k].items()
             for w, n in row.items()]
    assert len(cells) == 8
    assert all(n == 2 and [e[0] for e in src] == [lid(0), lid(1)] for _c, _w, n, src in cells)


def test_a_word_twice_in_a_line():
    tabs = tables_of([("seed", "a b a")])
    seed = tabs.by_class["seed"]
    assert seed.fwd.src[0][()]["a"] == [(lid(0), 1), (lid(0), 3)]      # within a line: by position
    assert seed.bwd.src[0][()]["a"] == [(lid(0), 3), (lid(0), 1)]      # S5.4: read right to left
    assert tabs.df == {"a": 1, "b": 1} and tabs.N == 1                 # df counts lines, not words
    assert seed.case["a"] == {"a": [2, lid(0), 1]}


@pytest.mark.parametrize("texts", [["", "...", "yes", "?!"], ["   "], []])
def test_a_wordless_line_changes_no_table(texts):
    tabs = tables_of([("seed", text) for text in texts])
    worded = [("seed", text) for text in texts if any(ch.isalnum() for ch in text)]
    assert tabs.N == len(worded) == len(tabs.learned)
    if not worded:
        assert tables.canonical_bytes(tabs) == EMPTY
    else:
        assert tabs.learned == [lid(2)] and list(tabs.by_class["seed"].lines) == [lid(2)]
        alone = tables.canonical_bytes(tables_of([("seed", "yes")]))
        assert tables.canonical_bytes(tabs) == alone.replace(lid(0).encode(), lid(2).encode())


def test_tables_exist_for_two_classes_and_learn_line_refuses_the_others():
    tabs = tables.Tables()
    assert list(tabs.by_class) == ["seed", "partner:human"] == list(symbols.LEARNED_CLASSES)
    for cls in ("self", "partner:llm", "user", "", None, "SEED"):
        with pytest.raises(ValueError):
            tables.learn_line(tabs, lid(0), cls, "a b")
    assert tables.canonical_bytes(tabs) == EMPTY
    tables.learn_line(tabs, lid(0), "partner:human", "a b")
    assert tabs.by_class["partner:human"].lines == {lid(0): ("a", "b")} and tabs.N == 1
    assert _is_empty(tabs.by_class["seed"])


def _is_empty(ct):
    return plain(ct) == plain(tables.ClassTables(ct.cls))


# ---------------------------------------------------------------- against RAW
def test_tiny8_equals_raw():
    tabs = tables_of(TINY8)
    assert_equals_raw(tabs, rawindex.Raw([(lid(i), cls, text) for i, (cls, text) in enumerate(TINY8)]))
    assert tabs.N == 8 and tabs.df["like"] == 4 and tabs.df["dogs"] == 1


@pytest.mark.parametrize("j", range(40))
def test_gentext_corpora_equal_raw(monkeypatch, j):
    """Mixed case, varied separators, wordless lines and two classes (PREREG P4.4.2)."""
    monkeypatch.setattr(gentext, "labelled", hashstream.HashStream)
    lines = gentext.gentext(DEV, j)
    tabs = tables_of(lines)
    assert_equals_raw(tabs, rawindex.Raw([(lid(i), cls, text) for i, (cls, text) in enumerate(lines)]))
    assert tables.canonical_bytes(tables.from_canonical(tables.canonical_bytes(tabs))) \
        == tables.canonical_bytes(tabs)


def test_the_seed_corpus_equals_raw(run_s):
    built = run_s.corpus("S")
    events = LineLog(built["path"]).events()
    tabs = tables.build_tables(events)
    raw = rawindex.Raw([(e.event_id, e.payload["class"], e.payload["text"]) for e in events])
    assert_equals_raw(tabs, raw)
    assert tabs.N == 349 and not raw.wordless
    assert tables.canonical_bytes(tabs) == built["live"][349]


# ---------------------------------------------------------------- S3.9 to S3.11: the schedule
def schedule(rows):
    """S3.9 written out again: rows are (lid, class, learn, answers, text) in file order.
    Returns (lines in the order they are learned, said, pending)."""
    pending, learned, said = {}, [], []
    for line_id, cls, learn, answers, text in rows:
        if learn == "now":
            learned.append((line_id, cls, text))
        elif learn == "on_answer":
            pending[line_id] = (cls, text)
        if cls == "self":
            words = textsplit.split_intake(text)[0]
            if words:
                said.append((line_id, words))
            if answers in pending:
                learned.append((answers,) + pending.pop(answers))
    return learned, said, pending


def random_rows(j):
    """A random log in which lines are learned out of line-id order (hashlib stream)."""
    st = hashstream.HashStream(DEV, "test_tables|rows|" + str(j))
    letters = "abcd"[:2 + st.below(3)]

    def text():
        m = st.below(5)
        forms = [gentext.pick(st, [w, w.upper(), w.capitalize()])
                 for w in (gentext.pick(st, letters) * (1 + st.below(2)) for _ in range(m))]
        return gentext.pick(st, ["", " "]) + gentext.pick(st, [" ", ", ", "-"]).join(forms) \
            + gentext.pick(st, ["", ".", "!"])

    rows, open_lines = [], []
    for place in range(4 + st.below(12)):
        kind = st.below(6)
        if kind == 5 and open_lines:
            answers = open_lines.pop(st.below(len(open_lines)))
            rows.append((lid(place), "self", "never", answers, text()))
        elif kind == 4:
            rows.append((lid(place), "partner:llm", "never", None, text()))
            open_lines.append(lid(place))
        elif kind in (2, 3):
            learn = gentext.pick(st, ["on_answer", "on_answer", "now"])
            rows.append((lid(place), "partner:human", learn, None, text()))
            open_lines.append(lid(place))
        else:
            rows.append((lid(place), "seed", "now", None, text()))
    return rows


def test_random_rows_do_learn_out_of_line_id_order():
    orders = [[line[0] for line in schedule(random_rows(j))[0]] for j in range(60)]
    assert sum(order != sorted(order) for order in orders) >= 10


@pytest.mark.parametrize("j", range(60))
def test_live_tables_replay_and_every_prefix_agree(tmp_path, j):
    """S3.11: the replayed tables equal the live tables, for the whole log and for any
    prefix of it; and both equal RAW of the lines S3.9 says are learned, in that order."""
    rows = random_rows(j)
    log, live, snapshots = LineLog(tmp_path / "log.jsonl"), tables.Replayer(), []
    snapshots.append(tables.canonical_bytes(live.tables))
    for line_id, cls, learn, answers, text in rows:
        status = "ok" if cls == "self" else None
        ev = log.append_line(text, cls, "t", 0, learn=learn, answers=answers, status=status)
        assert ev.event_id == line_id
        live.apply(ev)
        snapshots.append(tables.canonical_bytes(live.tables))
    events = LineLog(log.path).events()
    for n in range(len(rows) + 1):
        again = tables.Replayer()
        for ev in events[:n]:
            again.apply(ev)
        assert tables.canonical_bytes(again.tables) == snapshots[n], n
        assert tables.canonical_bytes(tables.build_tables(events[:n])) == snapshots[n]
        learned, said, pending = schedule(rows[:n])
        assert_equals_raw(again.tables, rawindex.Raw(learned))
        assert again.tables.said == said and again.pending == pending


def test_the_schedule_step_by_step():
    """S3.9 on a hand-written log; S18.4, S18.12, S18.13, S16.4."""
    rep = tables.Replayer()
    assert tuple(tables.Replayer.__slots__) == ("tables", "pending")
    rep.apply(event(0, "seed", "Hal x"))
    assert rep.tables.learned == [lid(0)] and rep.pending == {}
    rep.apply(event(1, "partner:human", "b HAL", learn="on_answer"))
    assert rep.tables.learned == [lid(0)] and rep.pending == {lid(1): ("partner:human", "b HAL")}
    rep.apply(event(2, "partner:llm", "c c", learn="never"))             # logged, never learned
    assert rep.tables.learned == [lid(0)] and list(rep.pending) == [lid(1)]
    rep.apply(event(3, "self", "Hal, x!", learn="never", answers=lid(2), status="ok"))
    assert rep.tables.said == [(lid(3), ("hal", "x"))]                   # words by intake of the text
    assert rep.tables.learned == [lid(0)] and "c" not in rep.tables.df
    rep.apply(event(4, "partner:human", "...", learn="on_answer"))       # wordless partner line
    rep.apply(event(5, "self", "", learn="never", answers=lid(4), status="no_voice"))
    assert rep.tables.said == [(lid(3), ("hal", "x"))]                   # a wordless reply is not said
    assert rep.tables.learned == [lid(0)] and list(rep.pending) == [lid(1)]   # learning "..." adds nothing
    before = tables.canonical_bytes(rep.tables)
    rep.apply(event(6, "partner:human", "never answered", learn="on_answer"))
    assert tables.canonical_bytes(rep.tables) == before
    rep.apply(event(7, "self", "", learn="never", answers=lid(1), status="no_voice"))
    assert rep.tables.learned == [lid(0), lid(1)] and rep.tables.N == 2  # learned when answered (S16.4)
    assert rep.pending == {lid(6): ("partner:human", "never answered")}  # S18.13
    assert rep.tables.by_class["partner:human"].lines == {lid(1): ("b", "hal")}
    assert rep.tables.by_class["seed"].lines == {lid(0): ("hal", "x")}   # no self line is counted


@pytest.mark.parametrize("cls, learn", [("user", "now"), ("seed", "later"), ("seed", None),
                                        (None, "now"), ("self", "now"), ("partner:llm", "now"),
                                        ("user", "never"), ("user", "on_answer"), ("", "never"),
                                        ("SELF", "never")])
def test_apply_refuses_an_unknown_class_or_learn(cls, learn):
    class Fake:
        event_id = lid(0)
        payload = {"text": "a b", "class": cls, "learn": learn, "answers": None, "status": None}

    rep = tables.Replayer()
    with pytest.raises(ValueError):                                     # S18.16
        rep.apply(Fake())
    assert tables.canonical_bytes(rep.tables) == EMPTY and rep.pending == {}


C8_17 = [("seed", "Hal x", "now", None), ("partner:human", "b HAL", "on_answer", None),
         ("partner:human", "HAL c", "now", None), ("self", "hal x", "never", lid(1))]


def c8_17_tables():
    return tables.build_tables([
        event(i, cls, text, learn=learn, answers=answers, status="ok" if cls == "self" else None)
        for i, (cls, text, learn, answers) in enumerate(C8_17)])


def test_learned_order_differs_from_log_order():
    """PREREG C8.17, with the values the clause itself writes out (S5.13, S4.9, D 6)."""
    tabs = c8_17_tables()
    heard = tabs.by_class["partner:human"]
    assert tabs.learned == [lid(0), lid(2), lid(1)] and tabs.N == 3 and tabs.df["hal"] == 3
    assert tabs.said == [(lid(3), ("hal", "x"))]
    assert heard.fwd.c[0][()]["hal"] == 2
    assert heard.fwd.src[0][()]["hal"] == [(lid(2), 1), (lid(1), 2)]     # learned order, not sorted
    assert heard.case["hal"] == {"HAL": [2, lid(1), 2]}                  # the smallest (lid, index)
    assert heard.sep[(S, "hal")] == {"": [1, lid(2), 0]} and heard.sep[("hal", E)] == {"": [1, lid(1), 2]}
    data = tables.canonical_bytes(tabs)
    assert len(data) == 4628
    assert sha(data) == "b6740fd8ae022d3d8e7645b6f2393a4d4570eb9691341241d3ac0e811f707084"
    assert b'[1,"E00000002"],[2,"E00000001"]' in data
    assert tables.canonical_bytes(tables.from_canonical(data)) == data


def test_first_seen_is_the_smallest_lid_and_index_with_the_count():
    tabs = tables_of([("seed", "HAL"), ("seed", "Hal"), ("seed", "HAL"), ("seed", "hal HAL, HAL")])
    seed = tabs.by_class["seed"]
    assert seed.case == {"hal": {"HAL": [4, lid(0), 1], "Hal": [1, lid(1), 1], "hal": [1, lid(3), 1]}}
    assert seed.sep[("hal", "hal")] == {" ": [1, lid(3), 1], ", ": [1, lid(3), 2]}
    assert seed.sep[(S, "hal")] == {"": [4, lid(0), 0]}       # an empty boundary separator is an entry
    assert seed.sep[("hal", E)] == {"": [4, lid(0), 1]}
    # CASE and SEP are per class and are never merged (S4.10)
    both = tables_of([("seed", "hello there"), ("partner:human", "Hello, there")])
    assert both.by_class["seed"].case["hello"] == {"hello": [1, lid(0), 1]}
    assert both.by_class["partner:human"].case["hello"] == {"Hello": [1, lid(1), 1]}
    assert both.by_class["partner:human"].sep[("hello", "there")] == {", ": [1, lid(1), 1]}


# ---------------------------------------------------------------- S5.11, S5.12, S5.15: shapes
def walk(obj):
    yield obj
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from walk(key)
            yield from walk(value)
    elif isinstance(obj, (list, tuple)):
        for value in obj:
            yield from walk(value)
    elif hasattr(type(obj), "__slots__"):
        for name in type(obj).__slots__:
            yield from walk(getattr(obj, name))


def test_the_attributes_are_those_of_s6_4_and_are_declared_with_slots():
    for cls in (tables.Tables, tables.ClassTables, tables.Tab):
        assert set(cls.__slots__) == S6_4[cls.__name__]                  # S6.6
    tabs = tables_of(TINY8)
    for obj in (tabs, tabs.by_class["seed"], tabs.by_class["seed"].fwd):
        assert not hasattr(obj, "__dict__")
        with pytest.raises(AttributeError):
            obj.extra = 1


def test_containers_are_plain_and_no_value_is_a_float():
    tabs = c8_17_tables()
    kinds = {type(obj) for obj in walk(tabs)}
    assert kinds == {tables.Tables, tables.ClassTables, tables.Tab, dict, list, tuple, str, int}
    seed = tabs.by_class["seed"]
    assert type(seed.fwd.c) is tuple and len(seed.fwd.c) == len(seed.fwd.src) == len(seed.fwd.n) == 3
    assert all(type(ctx) is tuple and len(ctx) == k for k in (0, 1, 2) for ctx in seed.bwd.c[k])
    assert all(type(entry) is tuple and len(entry) == 2
               for k in (0, 1, 2) for row in seed.fwd.src[k].values() for src in row.values()
               for entry in src)
    assert type(tabs.said[0]) is tuple and type(tabs.said[0][1]) is tuple


def test_reading_a_table_never_changes_it():
    for tabs in (tables.Tables(), tables_of(TINY8), c8_17_tables()):
        before = copy.deepcopy(plain(tabs))
        order = [list(d) for d in walk(tabs) if isinstance(d, dict)]
        data = tables.canonical_bytes(tabs)
        assert tables.tables_sha256(tabs) == sha(data)
        tables.voice_vocab(tabs)
        tables.from_canonical(data)
        assert plain(tabs) == before
        assert [list(d) for d in walk(tabs) if isinstance(d, dict)] == order
    assert tables.voice_vocab(tables.Tables()) == frozenset()
    assert tables.canonical_bytes(tables.Tables()) == EMPTY


def test_voice_vocab_of_tables_with_no_seed_line_creates_no_entry():
    """S5.12: reading the empty seed forward table must not make the context () exist."""
    for tabs in (tables.Tables(), tables_of([("partner:human", "a b")]), tables_of([("seed", "...")])):
        before, data = plain(tabs), tables.canonical_bytes(tabs)
        assert tables.voice_vocab(tabs) == frozenset()
        assert () not in tabs.by_class["seed"].fwd.c[0] and tabs.by_class["seed"].fwd.c[0] == {}
        assert plain(tabs) == before and tables.canonical_bytes(tabs) == data


def test_voice_vocab_is_the_words_of_the_seed_forward_table():
    tabs = tables_of(TINY8)
    vocab = tables.voice_vocab(tabs)
    assert type(vocab) is frozenset
    assert vocab == {"i", "love", "my", "dog", "cat", "name", "is", "hal", "like", "green", "tea"}
    assert E not in vocab and S not in vocab and "dogs" not in vocab and "you" not in vocab
    assert len(tabs.by_class["seed"].fwd.c[0][()]) == len(vocab) + 1     # V counts END (S5.14)
    assert tables.voice_vocab(tables_of([("partner:human", "a b")])) == frozenset()


# ---------------------------------------------------------------- S6: the canonical bytes
def test_the_canonical_bytes_of_s21_9():
    spec = (paths.HERE / "BUILD_SPEC.md").read_text(encoding="utf-8")
    printed = [line.strip() for line in spec.split("\n") if line.strip().startswith('{"N":1,"case"')]
    assert len(printed) == 1
    data = tables.canonical_bytes(tables_of([("seed", "Yes.")]))
    assert data == printed[0].encode("utf-8")
    assert len(data) == 1068 and type(data) is bytes and not data.endswith(b"\n")
    assert sha(data) == "e1bb762b16051bdec6854ea1862f8417063f45050c47fe62073c678b8856c8ea"


@pytest.mark.parametrize("lines, size, digest", [
    ([("seed", text) for text in TINY], 8071,
     "fad380f6b86589c001f7350fe11a7f3d72808e97ecdf6d8315bdc127928a1ce3"),
    (TINY8, 16741, "5f6a180605ba6a0a118f135cb131c4500455249f00b2a1e54eee556c5147cae2")])
def test_the_canonical_bytes_of_tiny_and_tiny8(fixtures, lines, size, digest):
    tabs = tables_of(lines)
    data = tables.canonical_bytes(tabs)
    assert (len(data), sha(data)) == (size, digest) and tables.tables_sha256(tabs) == digest
    items = fixtures["groups"]["canonical_bytes"]["items"]
    assert {"bytes": size, "sha256": digest} in [
        {"bytes": item["bytes"], "sha256": item["sha256"]} for item in items.values()]


def test_the_canonical_form_is_compact_sorted_utf8_json():
    tabs = tables_of([("seed", "Café ÉTÉ!"), ("partner:human", "café zz"),
                      ("seed", "HAL Hal hal"), ("seed", "b  a"), ("seed", "b a")])
    data = tables.canonical_bytes(tabs)
    obj = json.loads(data.decode("utf-8"))
    assert list(obj) == sorted(obj) == sorted(tables.CANONICAL_KEYS) and len(obj) == 10
    assert "café".encode("utf-8") in data and b"\\u" not in data     # ensure_ascii is off
    assert data == json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                              allow_nan=False).encode("utf-8")
    assert [row[:3] for row in obj["case"] if row[1] == "hal"] == [
        ["seed", "hal", "HAL"], ["seed", "hal", "Hal"], ["seed", "hal", "hal"]]   # by code point
    assert [row[3] for row in obj["sep"] if row[:3] == ["seed", "b", "a"]] == [" ", "  "]
    assert [row[0] for row in obj["lines"]] == ["partner:human", "seed", "seed", "seed", "seed"]
    assert [row[:4] for row in obj["totals"]][:3] == [
        ["partner:human", "bwd", 0, []], ["partner:human", "bwd", 1, ["<END>"]],
        ["partner:human", "bwd", 1, ["café"]]]
    for key, width in (("df", 1), ("said", 1), ("lines", 2), ("cells", 5), ("totals", 4),
                       ("case", 3), ("sep", 4)):
        keys = [row[:width] for row in obj[key]]
        assert keys == sorted(keys) and len({json.dumps(k) for k in keys}) == len(keys)
    assert obj["learned"] == [[i, lid(i)] for i in range(5)]
    assert all(row[5] == len(row[6]) for row in obj["cells"])             # S5.13
    assert all(row[5] == sum(1 for c in obj["cells"] if c[:4] == row[:4]) for row in obj["totals"])
    assert all(row[4] == sum(c[5] for c in obj["cells"] if c[:4] == row[:4]) for row in obj["totals"])


def test_from_canonical_gives_the_same_tables():
    for tabs in (tables.Tables(), tables_of(TINY8), c8_17_tables()):
        data = tables.canonical_bytes(tabs)
        again = tables.from_canonical(data)
        assert plain(again) == plain(tabs) and tables.canonical_bytes(again) == data
        assert type(again) is tables.Tables and {type(x) for x in walk(again)} <= {
            tables.Tables, tables.ClassTables, tables.Tab, dict, list, tuple, str, int}
    assert tables.from_canonical(tables.canonical_bytes(c8_17_tables())).learned == [
        lid(0), lid(2), lid(1)]


def test_from_canonical_refuses_what_is_not_canonical_tables():
    data = tables.canonical_bytes(tables_of(TINY8))
    obj = json.loads(data)

    def dumped(**changes):
        return json.dumps(dict(obj, **changes), sort_keys=True, separators=(",", ":")).encode()

    less = {key: value for key, value in obj.items() if key != "said"}
    bad = [data.replace(b"parta-tables-v1", b"parta-tables-v2"), dumped(format="parta-reply-v1"),
           dumped(format=None), dumped(extra=[]), json.dumps(less).encode(), b"[]", b"{}", b"null",
           b"not json", b"\xff\xfe", data[:-1],
           dumped(lines=[["self", lid(0), ["a"]]]),
           dumped(cells=[["seed", "up", 0, [], "a", 1, [[lid(0), 1]]]])]
    for blob in bad:
        with pytest.raises(ValueError):
            tables.from_canonical(blob)
    assert tables.canonical_bytes(tables.from_canonical(dumped())) == data


def _one_row_changed(key, index, value=None, cut=False, extra=False):
    """Canonical bytes of TINY8 with one row of `key` changed at `index` (or shortened,
    or lengthened by one element)."""
    obj = json.loads(tables.canonical_bytes(tables_of(TINY8)))
    row = obj[key][0]
    if cut:
        row.pop()
    elif extra:
        row.append(0)
    else:
        row[index] = value
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


@pytest.mark.parametrize("key,index,value", [
    ("cells", 2, -1), ("cells", 2, 3), ("cells", 2, True), ("cells", 2, 0.0), ("cells", 2, "0"),
    ("cells", 2, None), ("totals", 2, -1), ("totals", 2, 3), ("totals", 2, False),
    ("cells", 3, ["x"]), ("totals", 3, ["x"]), ("cells", 3, "abc"), ("totals", 3, None)])
def test_from_canonical_refuses_a_bad_k_or_context(key, index, value):
    """Lead's ruling B6: k is an int, not a bool, in 0 .. 2, and the context has k symbols.
    The first cells and totals rows of TINY8 have k = 0 and the context []. Every such row
    raises ValueError, never IndexError or a silent write into another k."""
    with pytest.raises(ValueError):
        tables.from_canonical(_one_row_changed(key, index, value))


@pytest.mark.parametrize("key", ["learned", "df", "lines", "cells", "totals", "case", "sep"])
def test_from_canonical_refuses_a_row_of_another_length(key):
    """Lead's ruling B6: every row has the length of its S6.2 layout."""
    for change in ({"cut": True}, {"extra": True}):
        with pytest.raises(ValueError):
            tables.from_canonical(_one_row_changed(key, None, **change))
    assert tables.ROW_LENGTHS == {"learned": 2, "df": 2, "said": 2, "lines": 3, "cells": 7,
                                  "totals": 6, "case": 6, "sep": 7}


def test_from_canonical_refuses_a_said_row_of_another_length():
    obj = json.loads(tables.canonical_bytes(c8_17_tables()))
    assert obj["said"]
    for row in (obj["said"][0][:1], obj["said"][0] + [0], "ab"):
        bad = dict(obj, said=[row])
        with pytest.raises(ValueError):
            tables.from_canonical(json.dumps(bad, sort_keys=True, separators=(",", ":")).encode())


def test_from_canonical_accepts_every_k_and_context_length_that_s6_gives():
    """The good rows of k = 0, 1 and 2 all come back; nothing lands in another k."""
    tabs = tables_of(TINY8)
    data = tables.canonical_bytes(tabs)
    obj = json.loads(data)
    assert {row[2] for row in obj["cells"]} == {row[2] for row in obj["totals"]} == {0, 1, 2}
    again = tables.from_canonical(data)
    for ct, ct_again in zip(tabs.by_class.values(), again.by_class.values()):
        for direction in ("fwd", "bwd"):
            for k in (0, 1, 2):
                assert getattr(ct_again, direction).c[k] == getattr(ct, direction).c[k]
                assert all(len(ctx) == k for ctx in getattr(ct_again, direction).n[k])


def variants(value, keys=True):
    """Copies of `value` that each differ from it in exactly one str or int."""
    if isinstance(value, int):
        yield value + 1
    elif isinstance(value, str):
        yield value + "~"
    elif isinstance(value, (tuple, list)):
        for i, item in enumerate(value):
            for other in variants(item):
                yield value[:i] + type(value)([other]) + value[i + 1:]
    elif isinstance(value, dict):
        for key, item in value.items():
            for other in variants(item):
                yield {**value, key: other}
            for other in (variants(key) if keys else ()):
                yield {(other if k == key else k): v for k, v in value.items()}
    else:
        for name in type(value).__slots__:
            # a key of by_class is not written: a row's first element is ClassTables.cls (S6.4)
            for other in variants(getattr(value, name), keys=name != "by_class"):
                clone = copy.copy(value)
                setattr(clone, name, other)
                yield clone


@pytest.mark.parametrize("make, least", [(lambda: tables_of(TINY8), 1000), (c8_17_tables, 400)])
def test_every_value_of_the_tables_is_in_the_canonical_bytes(make, least):
    """S6.4, S6.6 (T17), stronger than C6.2: changing any one string or integer anywhere
    in the tables changes the canonical bytes."""
    tabs = make()
    before = tables.canonical_bytes(tabs)
    count = 0
    for changed in variants(tabs):
        count += 1
        assert tables.canonical_bytes(changed) != before
    assert count > least and tables.canonical_bytes(tabs) == before
