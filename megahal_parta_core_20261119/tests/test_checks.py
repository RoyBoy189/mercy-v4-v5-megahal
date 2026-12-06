"""The checks of PREREG P5, as pytest sees them: the same functions of parta/checks.py that
scripts/run_checks.py calls, and the same booleans. One implementation, two interfaces.

Development only (PREREG P2.6). Only the development seed of P4.3.1 is used.

C0 draws its input (e), the 300 corpora GENTEXT(j), with the package's Stream (P4.3.6).
test_c0 runs c0() exactly as registered, and the same c0() is also run with the hashlib
copy of the stream (tests/hashstream.py) in place of the package's: the two results must
be equal. The same holds for C1b, which draws GEN and GENTEXT, and for C1.

Every check C0 to C10 is built in full. C6.7 starts the three child processes once in a
session; c10 runs under pytest without its module audit (C10.3, C10.4; PREREG C10 "Under
pytest") and judges C10.2 on those three launches. C9 runs every fit PREREG C9 names (about
an hour).
"""

import codecs
import copy
import hashlib
import itertools
import json
import math

import pytest

from parta import checks
from parta import intake as intake_mod
from parta import log as log_mod
from parta import paths
from parta import symbols
from parta import tables
from tests import brute
from tests import gen
from tests import gentext
from tests import hashstream
from tests import oracle_load
from tests import rawindex
from tests import textsplit
from tests.test_tables import event as tables_event
from tests.test_tables import tables_of

C0_PARTS = ("C0.1", "C0.2", "C0.3", "C0.4", "C0.5")

# PREREG C0, inputs (a) and (b), as the Python literals written there.
C0_LITERALS = [
    "", "a", "...", "123", "abc123", "  leading and trailing  ",
    "double  spaces and\ttab", "line one\nline two", "caf\u00e9 \u2014 na\u00efve",
    "\u65e5\u672c\u8a9e\u306e\u30c6\u30ad\u30b9\u30c8", "\U0001F642 ok \U0001F642",
    ("the quick brown fox jumps over the lazy dog. " * 9)[:300],
    "\u0130stanbul", "Stra\u00dfe \u00df", "don't", "x_y",
    "a\u00a0b", "\uff21\uff22\uff23\u3000\uff11\uff12\uff13", "cafe\u0301 e\u0301",
    "\u00b2\u00b3", "\r\n\t", "\u01c5", "",
]
# PREREG C0.5, the word counts in order.
C0_COUNTS = [0, 1, 0, 1, 1, 3, 4, 4, 2, 1, 1, 60, 1, 2, 2, 2, 2, 2, 2, 1, 0, 1, 0]
# PREREG P3.5 / corpus/CORPUS_MANIFEST.json: the lines of the three pool sample files.
POOL_LINES = {
    "corpus/pool_sample_v1.jsonl": 7780,
    "corpus/pool_cues_v1.jsonl": 1534,
    "corpus/pool_voicecheck_v1.jsonl": 26878,
}


def test_the_package_stream_is_what_the_test_inputs_draw_with():
    """P4.3.6: GEN and GENTEXT draw with parta.rng.Stream.labelled (no stand-in left)."""
    from parta import rng
    st = gentext.labelled("dev-20261119", "gentext|0")
    assert type(st) is rng.Stream
    assert st.key_hex == hashstream.HashStream("dev-20261119", "gentext|0").key.hex()


def test_the_default_base_is_the_development_seed():
    assert checks.DEV_SEED == "dev-20261119"
    assert checks.c0.__defaults__ == ("dev-20261119",)
    assert checks._check(1, a=2) == {"pass": True, "a": 2}
    assert checks._check([], a=2) == {"pass": False, "a": 2}


# ================================================================================ C0
def c0_with(labelled, **patches):
    """checks.c0() with the stream of GENTEXT, and any attribute of parta.intake, replaced."""
    patch = pytest.MonkeyPatch()
    patch.setattr(gentext, "labelled", labelled)
    for name, value in patches.items():
        patch.setattr(intake_mod, name, value)
    try:
        return checks.c0()
    finally:
        patch.undo()


@pytest.fixture(scope="module")
def c0_copy():
    """c0() with the hashlib copy of the stream in place of the package's Stream."""
    return c0_with(hashstream.HashStream)


def test_c0(c0_copy):
    """C0 exactly as scripts/run_checks.py will call it."""
    res = checks.c0()
    assert res["pass"] is True
    for part in C0_PARTS:
        assert res["parts"][part] is True
    assert res == c0_copy  # the package's Stream and the hashlib copy draw the same corpora


def test_c0_passes_with_the_hashlib_copy_of_the_stream(c0_copy):
    assert c0_copy["pass"] is True
    assert c0_copy["check"] == "C0" and c0_copy["base"] == "dev-20261119"
    assert tuple(c0_copy["parts"]) == C0_PARTS


@pytest.mark.parametrize("part", C0_PARTS)
def test_c0_part(c0_copy, part):
    assert c0_copy["parts"][part] is True


def test_c0_4_counts(c0_copy):
    """C0.4: 23 of 23, 349 of 349, every pool line, every GENTEXT line; (d) and (e) recorded."""
    hand, seed, gen = c0_copy["hand_cases"], c0_copy["seed_lines"], c0_copy["gentext_lines"]
    assert [hand[k] for k in ("texts", "C0.1", "C0.2", "C0.3")] == [23] * 4
    assert [seed[k] for k in ("texts", "C0.1", "C0.2", "C0.3")] == [349] * 4
    assert {name: g["texts"] for name, g in c0_copy["pool_files"].items()} == POOL_LINES
    for g in c0_copy["pool_files"].values():
        assert g["C0.1"] == g["C0.2"] == g["C0.3"] == g["texts"]
        assert g["wordless"] == 0 and g["failed"] == []
    assert c0_copy["pool_lines"] == sum(POOL_LINES.values()) == 36192
    assert gen["corpora"] == 300
    assert gen["C0.1"] == gen["C0.2"] == gen["C0.3"] == gen["texts"]
    assert 600 <= gen["texts"] <= 2400          # 300 corpora of 2 to 8 lines
    assert 0 < gen["wordless"] < gen["texts"]   # GENTEXT brings the wordless lines
    assert hand["wordless"] == 4 and seed["wordless"] == 0
    assert hand["failed"] == seed["failed"] == gen["failed"] == []


def check_coverage(cov, lines, wordless):
    """The GENTEXT coverage tally of ruling B5: every lead, separator, trail and case form
    seen, wordless lines among the lines, and the counts add up."""
    assert cov["corpora"] == 300 and cov["lines"] == lines
    assert cov["wordless_lines"] == wordless == cov["words_per_line"]["0"] > 0
    assert sum(cov["words_per_line"].values()) == lines
    assert all(n > 0 for n in cov["words_per_line"].values())
    assert sum(cov["classes"].values()) == lines and all(cov["classes"].values())
    assert sorted(cov["leads"]) == sorted(gentext.LEADS) and all(cov["leads"].values())
    assert sorted(cov["separators"]) == sorted(gentext.SEPS) and all(cov["separators"].values())
    assert sorted(cov["trails"]) == sorted(gentext.TRAILS) and all(cov["trails"].values())
    assert sum(cov["leads"].values()) == sum(cov["trails"].values()) == lines
    assert list(cov["case_forms"]) == ["lower", "upper", "capitalize"]
    assert all(cov["case_forms"].values()) and cov["mixed_case_forms"] > 0
    words = sum(int(m) * n for m, n in cov["words_per_line"].items())
    assert sum(cov["case_forms"].values()) == words
    assert sum(cov["separators"].values()) == words - (lines - wordless)


def test_c0_records_what_gentext_drew(c0_copy):
    """Lead's ruling B5: the coverage of input (e) is in the evidence of C0."""
    e = c0_copy["gentext_lines"]
    check_coverage(e["coverage"], e["texts"], e["wordless"])


def test_c0_5_hand_cases(c0_copy):
    rows = c0_copy["hand_case_rows"]
    assert [row["words"] for row in rows] == C0_COUNTS == list(checks.C0_WORD_COUNTS)
    assert all(row["wrong"] == [] for row in rows)
    assert c0_copy["dont_ok"] is True and c0_copy["istanbul_ok"] is True


def test_c0_reads_the_inputs_that_prereg_c0_writes_out(fixtures):
    """P4.8.3: the literals of the clause and of FIXTURES.json are equal."""
    group = fixtures["groups"]["c0_intake"]
    assert len(group["order"]) == len(group["items"]) == 23
    assert sorted(group["order"]) == sorted(group["items"])
    assert [group["items"][name]["text"] for name in group["order"]] == C0_LITERALS
    assert [len(textsplit.split_intake(text)[0]) for text in C0_LITERALS] == C0_COUNTS
    assert checks.fixtures() == fixtures


def test_c0_lists_the_fixture_items_it_compared(c0_copy, fixtures):
    items = c0_copy["fixture_items"]
    assert items["c0_intake"] == fixtures["groups"]["c0_intake"]["order"]
    assert len(set(items["c0_intake"])) == fixtures["meta"]["counts"]["c0_intake"] == 23
    assert items["misc"] == ["intake_of_dont"]


def test_c0_evidence_is_json_and_labels_what_is_true_by_construction(c0_copy):
    assert json.loads(json.dumps(c0_copy)) == c0_copy
    tbc = c0_copy["true_by_construction"]
    assert "true by construction" in tbc["label"] and "not evidence" in tbc["label"]
    assert len(tbc["asserts"]) == 2 and tbc["distinct_words"] > 1000
    assert "true_by_construction" not in c0_copy["parts"]


def test_c0_draws_gentext_under_base_with_the_labels_of_p4_4_2():
    seen = []

    def labelled(base, label):
        seen.append((base, label))
        return hashstream.HashStream(base, label)

    c0_with(labelled)
    assert seen == [("dev-20261119", "gentext|%d" % j) for j in range(300)]


# ---- what a wrong intake does to C0: each stand-in below breaks one rule of S4 ----------
def _wrong_casefold(text):
    words, forms, seps = textsplit.split_intake(text)
    return intake_mod.Intake(tuple(f.casefold() for f in forms), forms, seps)


def _wrong_lowered_forms(text):
    words, forms, seps = textsplit.split_intake(text)
    return intake_mod.Intake(words, words, seps)


def _wrong_last_separator_dropped(text):
    words, forms, seps = textsplit.split_intake(text)
    return intake_mod.Intake(words, forms, seps[:-1] + ("",))


def _wrong_letters_only(text):
    """Words are runs of letters, not of alphanumeric characters."""
    forms, seps = [], [""]
    for is_word, run in itertools.groupby(text, key=str.isalpha):
        if is_word:
            forms.append("".join(run))
            seps.append("")
        else:
            seps[-1] += "".join(run)
    return intake_mod.Intake(tuple(f.lower() for f in forms), tuple(forms), tuple(seps))


def _wrong_refolded_and_resplit(text):
    """Folds the whole text first and splits after: the word of U+0130 is split in two."""
    return intake_mod.Intake(*textsplit.split_intake(text.lower()))


def _wrong_lists(text):
    return intake_mod.Intake(*[list(part) for part in textsplit.split_intake(text)])


def _wrong_wordless(text):
    words, forms, seps = textsplit.split_intake(text)
    return intake_mod.Intake(words, forms, seps if words else ("",))


@pytest.mark.parametrize("wrong, text, expected", [
    (_wrong_casefold, "Stra\u00dfe \u00df", (True, True, False)),
    (_wrong_lowered_forms, "Hello there", (False, True, False)),
    (_wrong_last_separator_dropped, "hello there.", (False, True, False)),
    (_wrong_letters_only, "abc123 x", (True, True, False)),
    (_wrong_refolded_and_resplit, "\u0130stanbul", (False, True, False)),
    (_wrong_lists, "hello there", (True, True, False)),
    (_wrong_lists, "...", (True, False, False)),
    (_wrong_wordless, "...", (False, False, False)),
])
def test_c0_parts_on_one_text_see_a_wrong_intake(monkeypatch, wrong, text, expected):
    assert checks._c0_text(text)[:3] == (True, True, True)
    monkeypatch.setattr(intake_mod, "intake", wrong)
    assert checks._c0_text(text)[:3] == expected


def test_c0_part_2_sees_each_of_its_conditions(monkeypatch):
    """Each stand-in gives back the text on rebuild (the rebuild here is a lenient
    stand-in) and breaks exactly one condition of C0.2."""
    def padded(text):  # one separator too many; no inner separator is empty
        return intake_mod.Intake(("a", "b"), ("a", "b"), ("", " ", ".", ""))

    def glued(text):  # an empty inner separator
        return intake_mod.Intake(("a", " b"), ("a", " b"), ("", "", "."))

    def empty_form(text):  # an empty form
        return intake_mod.Intake(("", "a"), ("", "a"), ("", " ", " b."))

    def wordless_as_list(text):  # a text with no word, not given as S4.5 says
        return intake_mod.Intake([], [], [text])

    monkeypatch.setattr(intake_mod, "rebuild", lambda forms, seps: "".join(
        a + b for a, b in zip(seps, tuple(forms) + ("",))) + "".join(seps[len(forms) + 1:]))
    for wrong, text in ((padded, "a b."), (glued, "a b."), (empty_form, " a b."),
                        (wordless_as_list, "?!")):
        monkeypatch.setattr(intake_mod, "intake", wrong)
        got = wrong(text)
        assert intake_mod.rebuild(got.forms, got.seps) == text
        assert checks._c0_text(text)[:3] == (True, False, False), wrong.__name__


def test_c0_1_to_c0_4_see_a_failure_in_each_input():
    """One text short in one part, in each of the inputs (a,b), (c), (d) per file and (e)."""
    def counts(n, **more):
        return dict({"texts": n, "C0.1": n, "C0.2": n, "C0.3": n}, **more)

    def inputs():
        return {"a_b": counts(23), "c": counts(349),
                "d_files": {"f1": counts(7780), "f2": counts(1534), "f3": counts(26878)},
                "e": counts(1575, corpora=300)}

    all_true = {"C0.1": True, "C0.2": True, "C0.3": True, "C0.4": True}
    assert checks._c0_counted_parts(**inputs()) == all_true
    for where in ("a_b", "c", "e", "f1", "f2", "f3"):
        for part in ("C0.1", "C0.2", "C0.3"):
            args = inputs()
            group = args["d_files"][where] if where in args["d_files"] else args[where]
            group[part] -= 1
            expected = dict(all_true, **{part: False, "C0.4": False})
            assert checks._c0_counted_parts(**args) == expected, (where, part)
    for where, key, value in (("a_b", "texts", 22), ("a_b", "texts", 24), ("c", "texts", 348),
                              ("e", "corpora", 299)):
        args = inputs()
        args[where].update({key: value} if key == "corpora" else counts(value))
        assert checks._c0_counted_parts(**args) == dict(all_true, **{"C0.4": False}), (where, key)


def test_c0_4_and_c0_5_need_all_23_hand_cases(monkeypatch):
    fx = copy.deepcopy(checks.fixtures())
    assert fx["groups"]["c0_intake"]["order"].pop() == "added_23_empty_again"
    monkeypatch.setattr(checks, "_FIXTURES", fx)
    res = c0_with(hashstream.HashStream)
    assert res["hand_cases"]["texts"] == 22
    assert res["parts"] == {"C0.1": True, "C0.2": True, "C0.3": True, "C0.4": False, "C0.5": False}
    assert res["pass"] is False


@pytest.mark.parametrize("wrong, failing", [
    (_wrong_casefold, {"C0.3", "C0.4", "C0.5"}),
    (_wrong_refolded_and_resplit, {"C0.1", "C0.3", "C0.4", "C0.5"}),
])
def test_c0_fails_as_a_whole_on_a_wrong_intake(wrong, failing):
    res = c0_with(hashstream.HashStream, intake=wrong)
    assert res["pass"] is False
    assert {part for part in C0_PARTS if not res["parts"][part]} == failing
    assert res["hand_cases"]["failed"] and len(res["hand_cases"]["failed"]) <= checks.KEEP


@pytest.mark.parametrize("which", ["istanbul", "dont"])
def test_c0_5_holds_the_words_the_clause_itself_writes_out(monkeypatch, which):
    """C0.5 writes out the words of "don't" and of U+0130 + "stanbul". A fixture that has
    been changed to agree with a wrong intake must not carry C0.5."""
    dot = chr(0x307)

    def wrong(text):
        words, forms, seps = textsplit.split_intake(text)
        if which == "istanbul":
            words = tuple(word.replace(dot, "") for word in words)
        elif words == ("don", "t"):
            words = ("don", "not")
        return intake_mod.Intake(words, forms, seps)

    fx = copy.deepcopy(checks.fixtures())
    items = fx["groups"]["c0_intake"]["items"]
    if which == "istanbul":
        item = items["added_13_capital_i_with_dot"]
        item["words"] = ["istanbul"]
        item["word_code_points"] = ["U+%04X" % ord(ch) for ch in "istanbul"]
        item["re_intake_of_the_word"] = {"text": "istanbul", "words": ["istanbul"], "seps": ["", ""]}
    else:
        items["added_15_apostrophe"]["words"] = ["don", "not"]
        fx["groups"]["misc"]["items"]["intake_of_dont"]["words"] = ["don", "not"]
    monkeypatch.setattr(checks, "_FIXTURES", fx)
    res = c0_with(hashstream.HashStream, intake=wrong)
    assert all(row["wrong"] == [] for row in res["hand_case_rows"])  # the fixture agrees
    assert (res["istanbul_ok"], res["dont_ok"]) == (which != "istanbul", which != "dont")
    assert res["parts"]["C0.5"] is False and res["pass"] is False


def test_c0_5_names_the_expected_value_that_differs(monkeypatch, fixtures):
    items = fixtures["groups"]["c0_intake"]["items"]
    istanbul = items["added_13_capital_i_with_dot"]
    assert checks._c0_hand_case(istanbul, 1)[0] == []
    assert checks._c0_hand_case(istanbul, 2)[0] == ["word_count"]
    changed = dict(istanbul, code_points=["U+0049"] + istanbul["code_points"][1:])
    assert checks._c0_hand_case(changed, 1)[0] == ["code_points"]
    changed = dict(istanbul, pieces=[["word", "I"], ["sep", "\u0307"], ["word", "stanbul"]])
    assert checks._c0_hand_case(changed, 1)[0] == ["pieces"]
    monkeypatch.setattr(intake_mod, "intake", _wrong_refolded_and_resplit)
    assert checks._c0_hand_case(istanbul, 1)[0] == [
        "pieces", "words", "forms", "seps", "word_count", "word_code_points",
        "re_intake_of_the_word"]
    monkeypatch.setattr(intake_mod, "intake", _wrong_casefold)
    assert checks._c0_hand_case(items["added_14_sharp_s"], 2)[0] == ["words"]
    assert checks._c0_hand_case(items["port_12"], 60)[0] == []


# ================================================================================ the run
# Slice 3: the log and the count tables. C1b in full; of C6 the parts C6.1, C6.2, C6.3 and
# C6.8; of C8 the rows C8.10, C8.14, C8.17 and the log and table halves of C8.2, C8.8, C8.16.
# The corpus logs of S and Q are built once per test session (conftest fixtures run_s and
# run_sq), in the session's run folder under the local data folder.
C1B_PARTS = ("C1b.1", "C1b.2", "C1b.3", "C1b.4", "C1b.5", "C1b.6")
# PREREG P4.1, the corpora TINY and TINY8 as written there
P4_1_TINY = [("seed", "i love my dog"), ("seed", "i love my cat"), ("seed", "my name is hal"),
             ("seed", "i like green tea")]
P4_1_TINY8 = [("partner:human", "do you like dogs"), ("seed", "i love my dog"),
              ("partner:human", "do you like cats"), ("seed", "i love my cat"),
              ("partner:human", "what is your name"), ("seed", "my name is hal"),
              ("partner:human", "do you like tea"), ("seed", "i like green tea")]
# BUILD_SPEC S21.9 / PREREG C6.1, C8.14, C8.17: lengths and sha256 written in the clauses
YES_SHA = "e1bb762b16051bdec6854ea1862f8417063f45050c47fe62073c678b8856c8ea"
C8_17_SHA = "b6740fd8ae022d3d8e7645b6f2393a4d4570eb9691341241d3ac0e811f707084"
C8_17_WRONG = {"sorted": "1d1a74f65284635f5eef3a734e68304365edba12329a29f924718703f299e2f9",
               "learning order": "96d0a2840417e0ae302b83b859abbc103c1ea2f8be3c16dfc7dc10a7a457b0e0"}


NOW8 = ["now"] * 8   # the learn values of the eight TINY8 lines


def with_ids(lines):
    return [("E%08d" % i, cls, text) for i, (cls, text) in enumerate(lines)]


def test_run_corpus_raises_when_the_log_is_not_built(tmp_path):
    """Lead's ruling B3: Run.corpus() never builds; the caller builds and times the build."""
    run = checks.Run(paths.new_run_dir("unbuilt", root=tmp_path))
    for name in ("S", "Q"):
        with pytest.raises(ValueError, match="not built"):
            run.corpus(name)
    assert run.built == {} and sorted(p.name for p in run.dir.iterdir()) == []
    for check in (checks.c1, checks.c1b):          # a check that needs a log fails at once
        with pytest.raises(ValueError, match="not built"):
            check(run)
    assert sorted(p.name for p in run.dir.iterdir()) == []      # nothing was written


def test_the_conftest_builds_and_times_both_logs(run_sq):
    from tests import conftest
    assert sorted(run_sq.built) == ["Q", "S"]
    assert sorted(conftest.BUILD_SECONDS) == ["Q", "S"]
    assert all(seconds > 0 for seconds in conftest.BUILD_SECONDS.values())
    assert run_sq.corpus("Q") is run_sq.built["Q"]


def test_c1b_precondition_every_line_has_learn_now():
    """Lead's ruling B4: CHK is fed log order, which is learned order only when every line
    has learn "now" (S3.9). Anything else raises, which fails the check (PREREG P5)."""
    oracles = oracle_load.load()
    tabs = tables_of(P4_1_TINY8)
    assert checks._c1b_corpus(oracles, with_ids(P4_1_TINY8), tabs, NOW8)["C1b.1"] is True
    for learn in (NOW8[:7], NOW8 + ["now"], ["on_answer"] + NOW8[1:], NOW8[:7] + ["never"]):
        with pytest.raises(AssertionError, match="precondition"):
            checks._c1b_corpus(oracles, with_ids(P4_1_TINY8), tabs, learn)


def test_c1b_takes_the_learn_values_from_the_log_itself(tmp_path):
    path, _live = checks._small_log(tmp_path, "tiny8", P4_1_TINY8)
    lines, learn = checks._log_lines(path)
    assert lines == with_ids(P4_1_TINY8) and learn == NOW8
    log = log_mod.LineLog(path)
    log.append_line("hello", "partner:human", "x", 8, learn="on_answer")
    lines, learn = checks._log_lines(path)
    assert learn[-1] == "on_answer"
    with pytest.raises(AssertionError):
        checks._c1b_corpus(oracle_load.load(), lines, checks._replay(path), learn)


def test_a_run_is_a_folder_under_the_local_data_folder(tmp_path):
    run = checks.Run(paths.new_run_dir("a_run", root=tmp_path))
    assert run.base == "dev-20261119" and run.built == {}
    first, second = run.new_dir("c1b"), run.new_dir("c1b")
    assert (first.name, second.name) == ("c1b_001", "c1b_002") and first.parent == run.dir
    assert first.is_dir() and second.is_dir()
    with pytest.raises(ValueError):
        checks.Run(paths.HERE / "results")
    assert checks.Run(run.dir, base="other|seed").base == "other|seed"


def test_a_corpus_log_is_built_once_in_the_run_folder(run_s):
    built = run_s.corpus("S")
    assert run_s.corpus("S") is built and built["events"] == 349
    assert paths.is_under(built["path"], run_s.dir) and paths.is_under(run_s.dir, paths.LOCAL_ROOT)
    assert not paths.is_under(built["path"], paths.HERE)
    assert sorted(built["live"]) == [0, 1, 100, 200, 349]
    assert built["path"].read_bytes().count(b"\n") == 349
    with pytest.raises(ValueError):
        run_s.build("S")                       # once per run (PREREG P4.1.1)
    with pytest.raises(FileExistsError):
        paths.new_run_dir("corpus_S", root=run_s.dir)   # the folder is never reused


def test_small_logs_are_new_files_and_replay_reads_the_file(tmp_path):
    path, live = checks._small_log(tmp_path, "tiny8", P4_1_TINY8)
    assert path == tmp_path / "tiny8.jsonl" and live.tables.N == 8
    with pytest.raises(FileExistsError):
        checks._small_log(tmp_path, "tiny8", P4_1_TINY8)
    assert tables.canonical_bytes(checks._replay(path)) == tables.canonical_bytes(live.tables)
    assert checks._replay(path, 3).learned == ["E00000000", "E00000001", "E00000002"]
    assert checks._replay(path, 0).N == 0


# ================================================================================ C1b
@pytest.fixture(scope="module")
def c1b_copy(run_sq):
    """(c1b() with the hashlib copy of the stream, the stream labels it drew)."""
    seen = []

    def labelled(base, label):
        seen.append((base, label))
        return hashstream.HashStream(base, label)

    patch = pytest.MonkeyPatch()
    patch.setattr(gentext, "labelled", labelled)
    try:
        return checks.c1b(run_sq), seen
    finally:
        patch.undo()


def test_c1b(run_sq, c1b_copy):
    """C1b exactly as scripts/run_checks.py will call it."""
    res = checks.c1b(run_sq)
    assert res["pass"] is True
    for part in C1B_PARTS + ("C1b.fixtures",):
        assert res["parts"][part] is True
    assert res == c1b_copy[0]   # the package's Stream and the hashlib copy draw the same corpora
    assert res["lead_added_conditions"] == checks.C1B_LEAD_ADDED              # lead's ruling E4
    assert checks.C1B_LEAD_ADDED[-1] == checks.E4_LINE and res["input_fidelity_guards"] == checks.C1B_GUARDS


def test_c1b_passes_with_the_hashlib_copy_of_the_stream(c1b_copy):
    res = c1b_copy[0]
    assert res["pass"] is True and res["check"] == "C1b" and res["base"] == "dev-20261119"
    assert tuple(res["parts"]) == C1B_PARTS + ("C1b.fixtures",)
    assert json.loads(json.dumps(res)) == res and res["true_by_construction"] == []


@pytest.mark.parametrize("part", C1B_PARTS + ("C1b.fixtures",))
def test_c1b_part(c1b_copy, part):
    assert c1b_copy[0]["parts"][part] is True


def test_c1b_inputs_are_those_of_the_clause(c1b_copy, fixtures):
    res, seen = c1b_copy
    assert res["inputs"] == {"TINY": 1, "TINY8": 1, "GEN": 300, "GENTEXT": 300, "S": 1, "Q": 1}
    lines = {group: t["lines"] for group, t in res["corpora"].items()}
    assert (lines["TINY"], lines["TINY8"], lines["S"], lines["Q"]) == (4, 8, 349, 7780)
    assert 300 <= lines["GEN"] <= 2400 and 600 <= lines["GENTEXT"] <= 2400
    for t in res["corpora"].values():
        assert t["failed"] == [] and all(t[part] == t["corpora"] for part in C1B_PARTS)
    # the streams: first the 15 anchors under the development seed, then GEN(c1b, j), then GENTEXT(j)
    anchors = [("dev-20261119", "gen|%s|%d" % (name, j))
               for name in ("c1", "c1b", "c2", "c3b", "c5") for j in range(3)]
    assert seen[:15] == anchors
    assert seen[15:315] == [("dev-20261119", "gen|c1b|%d" % j) for j in range(300)]
    assert seen[315:] == [("dev-20261119", "gentext|%d" % j) for j in range(300)]
    groups = fixtures["groups"]
    assert checks._lines_of(groups["tiny"]["items"]["corpus"]["log"]) == P4_1_TINY     # P4.8.3
    assert checks._lines_of(groups["seed_rule"]["items"]["corpus"]["log"]) == P4_1_TINY8
    assert res["fixture_items"] == {"tiny": ["cells", "corpus", "counts", "totals"],
                                    "seed_rule": ["corpus"],
                                    "generators": ["anchors_dev_seed", "generator_rule"]}
    assert res["literals_that_differ"] == {"tiny.corpus": [], "seed_rule.corpus": [],
                                           "tiny.cells, tiny.totals, tiny.counts": []}
    # ruling B5: what GENTEXT drew; ruling B4: the precondition is stated
    gentext_lines = res["corpora"]["GENTEXT"]["lines"]
    check_coverage(res["gentext_coverage"], gentext_lines, res["gentext_coverage"]["wordless_lines"])
    assert "learn 'now'" in res["precondition"]


def test_c1b_fails_when_the_generator_differs_from_its_anchors(run, monkeypatch):
    monkeypatch.setattr(gen, "anchors_differ", lambda fx: [["c1b", 1]])
    res = checks.c1b(run)
    assert res["pass"] is False and res["reason"] == "generator differs from its anchors"
    assert res["anchors_that_differ"] == [["c1b", 1]] and "parts" not in res


def _seed(t):
    return t.by_class["seed"]


def _heard(t):
    return t.by_class["partner:human"]


C1B_TAMPERS = {   # one change to correct TINY8 tables -> the parts of C1b that must fail
    "a count is one too high": (
        lambda t: _seed(t).fwd.c[1][("my",)].update(dog=2), {"C1b.1", "C1b.3"}),
    "a total is one too high": (
        lambda t: _seed(t).bwd.n[1].update({("my",): 4}), {"C1b.3"}),
    "a backward position is not the original one": (
        lambda t: _seed(t).bwd.src[2][("love", "i")]["<START>"].__setitem__(0, ("E00000001", 5)),
        {"C1b.2"}),
    "a source list is in another order": (
        lambda t: _seed(t).fwd.src[0][()]["i"].reverse(), {"C1b.2", "C1b.4"}),
    "a source entry is missing": (
        lambda t: _heard(t).fwd.src[1][("do",)]["you"].pop(), {"C1b.2", "C1b.3"}),
    "a context nobody learned": (
        lambda t: _seed(t).fwd.c[1].update({("zz",): {}}), {"C1b.1", "C1b.3"}),
    "a count is a float": (
        lambda t: _seed(t).fwd.c[0][()].update(i=3.0), {"C1b.6"}),
    "a first-seen index is a float": (
        lambda t: _heard(t).case["do"]["do"].__setitem__(2, 1.0), {"C1b.6"}),
    "a line is missing": (
        lambda t: _seed(t).lines.pop("E00000001"), {"C1b.4", "C1b.5"}),
    "a line has other words": (
        lambda t: _heard(t).lines.update(E00000000=("do", "you")), {"C1b.4", "C1b.5"}),
    "N is one too high": (lambda t: setattr(t, "N", 9), {"C1b.5"}),
    "a df is one too low": (lambda t: t.df.update(like=3), {"C1b.5"}),
    "learned is in another order": (lambda t: t.learned.reverse(), {"C1b.5"}),
}


@pytest.mark.parametrize("name", sorted(C1B_TAMPERS))
def test_c1b_parts_see_a_wrong_table(name):
    change, failing = C1B_TAMPERS[name]
    oracles = oracle_load.load()
    tabs = tables_of(P4_1_TINY8)
    good = checks._c1b_corpus(oracles, with_ids(P4_1_TINY8), tabs, NOW8)
    assert good == dict.fromkeys(C1B_PARTS, True)
    change(tabs)
    got = checks._c1b_corpus(oracles, with_ids(P4_1_TINY8), tabs, NOW8)
    assert {part for part in C1B_PARTS if not got[part]} == failing


def test_c1b_5_sees_a_wordless_line_that_was_counted_and_a_class_that_is_not_empty():
    oracles = oracle_load.load()
    lines = [("seed", "..."), ("seed", "a b"), ("seed", "")]
    assert checks._c1b_corpus(oracles, with_ids(lines), tables_of(lines), ["now"] * 3) == dict.fromkeys(C1B_PARTS, True)
    for change in (lambda t: t.learned.insert(0, "E00000000"),
                   lambda t: _seed(t).lines.update(E00000002=()),
                   lambda t: _heard(t).case.update(x={"x": [1, "E00000001", 1]}),
                   lambda t: _heard(t).sep.update({("a", "b"): {}}),
                   lambda t: _heard(t).bwd.src[2].update({("a", "b"): {}})):
        tabs = tables_of(lines)
        change(tabs)
        got = checks._c1b_corpus(oracles, with_ids(lines), tabs, ["now"] * 3)
        assert not got["C1b.5"] and got["C1b.6"]


def test_c1b_2_sees_a_build_that_stores_backward_positions_of_the_reversed_line(monkeypatch):
    real = tables._count
    monkeypatch.setattr(tables, "_count",
                        lambda tab, seq, lid, positions: real(tab, seq, lid, range(len(seq))))
    got = checks._c1b_corpus(oracle_load.load(), with_ids(P4_1_TINY8), tables_of(P4_1_TINY8), NOW8)
    assert {part for part in C1B_PARTS if not got[part]} == {"C1b.2"}


def test_c1b_literals_name_the_value_that_differs(fixtures):
    tiny = fixtures["groups"]["tiny"]["items"]
    tabs = tables_of(P4_1_TINY)
    assert checks._table_literals(tabs, tiny["corpus"]) == []
    assert checks._c1b_tiny_literals(tabs, tiny) == []
    assert checks._table_literals(tabs, dict(tiny["corpus"], N=5)) == ["N"]
    assert checks._table_literals(tabs, dict(tiny["corpus"], voice_V_n0_q0=[12, 21, 12])) == [
        "voice_V_n0_q0"]
    assert checks._table_literals(tables_of(P4_1_TINY[:3]), tiny["corpus"]) == [
        "N", "df", "learned", "voice_V_n0_q0", "lines"]
    assert checks._table_literals(tables_of(P4_1_TINY8), tiny["corpus"]) == [
        "N", "df", "learned", "lines"]
    other = copy.deepcopy(tiny)
    other["counts"]["n0"] = 21
    other["counts"]["voice_vocabulary"].append("zebra")
    other["totals"]["rows"][0][4] = 21
    other["cells"]["count"] = 85
    assert checks._c1b_tiny_literals(tabs, other) == ["cells", "totals", "n0", "voice_vocabulary"]


def test_count_floats():
    tabs = tables_of(P4_1_TINY8)
    assert checks._count_floats(tabs) == 0
    _seed(tabs).fwd.n[0][()] = 20.0
    tabs.said.append(("E00000009", (1.5,)))
    tabs.df[2.5] = 1
    assert checks._count_floats(tabs) == 3
    assert checks._count_floats({"a": [1, (2.0, "x", None, True)], 0.5: 1}) == 2


# ================================================================================ C1
C1_PARTS = ("C1.1", "C1.2", "C1.3", "C1.4", "C1.5", "C1.fixtures")
C1_ORDER_KEY = ("float P bit-equal to a test-side recomputation in the order of S7.1 "
                "(ruling C5; no pass rule)")


@pytest.fixture(scope="module")
def c1_run(run_sq):
    """(c1() as registered, the stream labels it drew). The labels are recorded around the
    package's own Stream; nothing is replaced."""
    seen = []
    real = gentext.labelled

    def labelled(base, label):
        seen.append((base, label))
        return real(base, label)

    patch = pytest.MonkeyPatch()
    patch.setattr(gentext, "labelled", labelled)
    try:
        return checks.c1(run_sq), seen
    finally:
        patch.undo()


def test_c1(c1_run):
    """C1 exactly as scripts/run_checks.py will call it."""
    res = c1_run[0]
    assert res["pass"] is True and res["check"] == "C1" and res["base"] == "dev-20261119"
    assert tuple(res["parts"]) == C1_PARTS
    assert res["inputs"] == checks.C1_INPUTS == {"FX1": 5, "GEN": 300, "GEN queries": 6000,
                                                 "S contexts": 400, "Q contexts": 400,
                                                 "FX2 rows": 6}
    assert res["query_counts_as_registered"] is True
    assert json.loads(json.dumps(res)) == res and res["true_by_construction"] == []
    assert res["lead_added_conditions"] == checks.C1_LEAD_ADDED               # lead's ruling E4
    assert checks.C1_LEAD_ADDED[-1] == checks.E4_LINE and res["input_fidelity_guards"] == checks.C1_GUARDS


@pytest.mark.parametrize("part", C1_PARTS)
def test_c1_part(c1_run, part):
    assert c1_run[0]["parts"][part] is True


def test_c1_counts_and_streams(c1_run):
    res, seen = c1_run
    q = res["queries"]
    assert q["queries"] == q["passed"] == {"C1.2": 800, "C1.3": 14005, "C1.4": 14005}
    assert q["failed"] == [] and q["largest_difference"]["C1.3"] <= 1e-12
    order = q[C1_ORDER_KEY]          # lead's ruling C5 of the 4-5 review (D9): no pass rule
    assert order["compared"] == 14005 and type(order["bit_equal"]) is int
    print("C1 float P bit-equal to the S7.1 order:", order["bit_equal"], "of", order["compared"])
    for key in ("S fwd", "S bwd", "Q fwd", "Q bwd"):
        assert res["contexts"][key]["contexts"] == 200
        assert res["contexts"][key]["by_kind"] == dict.fromkeys(("K1", "K2", "K3", "K4", "K5"), 40)
        assert res["contexts"][key]["V"] == res["contexts"][key]["list_sizes"]["PR"]
    anchors = [("dev-20261119", "gen|%s|%d" % (name, j))
               for name in ("c1", "c1b", "c2", "c3b", "c5") for j in range(3)]
    assert seen[:15] == anchors
    assert seen[15:615] == [("dev-20261119", label) for j in range(300)
                            for label in ("gen|c1|%d" % j, "c1|q|%d" % j)]
    assert seen[615:] == [("dev-20261119", "c1|ctx|%s|%s" % (c, d))
                          for c in ("S", "Q") for d in ("fwd", "bwd")]
    assert res["fixture_items"] == {
        "tiny": ["bits_per_word", "counts", "normalisation_at_love_my", "scoring_probabilities"],
        "generators": ["anchors_dev_seed", "generator_rule", "query_and_walk_streams"]}
    assert res["notes_read"]["generators.query_and_walk_streams"]["text"].startswith(
        "This file fixes the corpus generator only.")
    assert res["fixture_values_that_differ"] == []


def test_c1_tiny_values_as_the_clause_writes_them(c1_run, fixtures):
    tiny = c1_run[0]["tiny"]
    assert tiny["V_n0_q0"] == [12, 20, 12]
    assert [row["printed"] for row in tiny["FX1"]] == [0.060096, 0.196715, 0.348357, 0.098357, 0.007212]
    assert [row["exact"] for row in tiny["FX1"]] == ["25/416", "491/2496", "1739/4992", "491/4992", "3/416"]
    assert [(row["terms"], row["scope"]) for row in tiny["FX2"]] == [
        (5, "full"), (7, "full"), (5, "full"), (3, "cut_fwd"), (4, "cut_bwd"), (2, "cut_both")]
    assert checks.C1_UNCUT == ((("i", "love", "my", "dog"), 5, 0.74),
                               (("i", "love", "my", "name", "is", "hal"), 7, 0.899),
                               (("my", "dog", "is", "green"), 5, 4.086))
    saved = oracle_load.load().ref_saved_output
    for line in ("bits/word i love my dog 0.74", "bits/word i love my name is hal 0.899",
                 "bits/word my dog is green 4.086"):
        assert line in saved.split("\n")       # the three C1.5 literals are REF's printed values
    for row in fixtures["groups"]["tiny"]["items"]["scoring_probabilities"]["rows"]:
        assert row["printed"] in saved.split("\n")


def test_c1_lists_and_contexts_follow_the_clause():
    """PREREG C1: the lists from RAW and the draw order K1 .. K5, then nine symbols each."""
    raw = rawindex.Raw(with_ids(P4_1_TINY8)).classes["seed"]
    fwd, bwd = checks._c1_lists(raw, "fwd"), checks._c1_lists(raw, "bwd")
    assert fwd["B"] == "<START>" and bwd["B"] == "<END>"
    assert fwd["ED"] == ["i", "my"] and bwd["ED"] == ["cat", "dog", "hal", "tea"]
    assert fwd["PR"] == sorted(fwd["WD"] + ["<END>"]) and bwd["PR"] == sorted(bwd["WD"] + ["<START>"])
    assert fwd["C1"] == sorted(fwd["WD"] + ["<START>"]) and bwd["C1"] == sorted(bwd["WD"] + ["<END>"])
    assert ("<START>", "i") in fwd["C2"] and ("dog", "<END>") not in fwd["C2"]
    assert ("<END>", "dog") in bwd["C2"] and ("i", "<START>") not in bwd["C2"]
    assert len(fwd["C2"]) == 12 and len(set(fwd["C2"])) == len(fwd["C2"])

    class Script:
        def __init__(self):
            self.totals = []

        def below(self, total):
            self.totals.append(total)
            return 0

    st = Script()
    contexts = checks._c1_contexts(st, fwd)
    assert len(contexts) == 200 and [c[0] for c in contexts] == [k for k in
                                                                  ("K1", "K2", "K3", "K4", "K5")
                                                                  for _ in range(40)]
    c2, c1, wd, ed, pr = (len(fwd[k]) for k in ("C2", "C1", "WD", "ED", "PR"))
    # K3 with draw 0 for both gives (C1[0], C1[0]), a pair that is not seen: no redraw
    assert (fwd["C1"][0], fwd["C1"][0]) not in set(fwd["C2"])
    assert st.totals == [c2] * 40 + [c1] * 40 + [c1, c1] * 40 + [wd] * 40 + [ed] * 19 + [wd] * 19 + [pr] * 1800
    assert contexts[160][1] == () and contexts[161][1] == ("<START>",)
    assert contexts[162][1] == ("<START>", fwd["ED"][0]) and contexts[181][1] == (fwd["WD"][0],)
    assert contexts[40][1] == ("zz9", fwd["C1"][0]) and contexts[120][1] == (fwd["WD"][0], "zz9")


def test_c1_redraws_a_seen_pair_in_k3():
    raw = rawindex.Raw(with_ids(P4_1_TINY)).classes["seed"]
    lists = checks._c1_lists(raw, "fwd")
    first = lists["C2"][0]
    ia, ib = lists["C1"].index(first[0]), lists["C1"].index(first[1])

    class Script:
        def __init__(self):
            self.n = 0

        def below(self, total):
            self.n += 1
            # draws 81 and 82 make K3's first pair: a seen pair, then (C1[0], C1[0])
            return {81: ia, 82: ib}.get(self.n, 0)

    contexts = checks._c1_contexts(Script(), lists)
    assert contexts[80] == ("K3", (lists["C1"][0], lists["C1"][0]), [lists["PR"][0]] * 9)


def _small_c1(tmp_path, monkeypatch, name, change_fixture=None):
    """c1() on a run whose S and Q are both TINY8, with 3 GEN corpora."""
    fx = json.loads((paths.HERE / "FIXTURES.json").read_bytes().decode("utf-8"))
    fx["groups"]["generators"]["items"]["generator_rule"]["parameters"]["c1"]["corpora"] = 3
    if change_fixture is not None:
        change_fixture(fx["groups"]["tiny"]["items"])
    monkeypatch.setattr(checks, "_FIXTURES", fx)
    monkeypatch.setattr(checks, "C1_INPUTS", dict(checks.C1_INPUTS, GEN=3, **{"GEN queries": 60}))
    run = checks.Run(paths.new_run_dir(name, root=tmp_path))
    path, _live = checks._small_log(run.new_dir("corpus"), "small", P4_1_TINY8)
    built = {"name": "small", "path": path, "events": 8, "live": {},
             "items": [(text, cls, "small", turn, None) for turn, (cls, text) in enumerate(P4_1_TINY8)]}
    run.built.update(S=built, Q=built)
    return checks.c1(run)


def _failing(res):
    return [part for part, ok in res["parts"].items() if not ok]


def test_c1_on_a_small_run_passes(tmp_path, monkeypatch):
    res = _small_c1(tmp_path, monkeypatch, "good")
    assert res["pass"] is True and res["queries"]["queries"]["C1.3"] == 5 + 60 + 8000
    order = res["queries"][C1_ORDER_KEY]
    assert order["compared"] == order["bit_equal"] == 5 + 60 + 8000


def test_c1_s7_order_is_computed_from_raw_in_the_written_order():
    """The test-side float form of ruling C5 (D9): RAW counts, the operations of S7.1 in their
    written order from 1.0 / (V + 1). On TINY it is bit-equal to estimator.P everywhere."""
    from parta import estimator
    lines = with_ids(P4_1_TINY8)
    raw = rawindex.Raw(lines).classes["seed"]
    tabs = tables_of([(cls, text) for _lid, cls, text in lines])
    syms = sorted(raw.positions) + ["zz9"]
    for direction in ("fwd", "bwd"):
        order = checks._S7Order(raw, direction)
        tab = getattr(tabs.by_class["seed"], direction)
        for ctx in [()] + [(a,) for a in syms] + [(a, b) for a in syms for b in syms]:
            for w in syms:
                assert estimator.P(tab, w, ctx).hex() == order.p(w, ctx).hex()
    order = checks._S7Order(rawindex.Raw([]).classes["seed"], "fwd")
    assert order.p("a", ("b",)) == 1.0          # an empty table: the floor 1 / (0 + 1)


def test_c1_bit_equal_count_sees_another_operation_order_and_has_no_pass_rule(tmp_path, monkeypatch):
    """A float form with the same value in another operation order stays inside every C1
    tolerance: C1 passes, and only the count of ruling C5 (D9) shows it."""
    from parta import estimator
    real = estimator.P

    def reordered(tab, w, ctx, exact=False):
        if exact:
            return real(tab, w, ctx, exact)
        ctx = tuple(ctx)
        p = 1.0 / (len(tab.c[0].get((), {})) + 1)
        for k in range(min(len(ctx), 2) + 1):
            x = ctx[len(ctx) - k:]
            n = tab.n[k].get(x, 0)
            if n > 0:
                row = tab.c[k].get(x, {})
                q = len(row)
                p = row.get(w, 0) / (n + q) + p * (q / (n + q))
        return p

    monkeypatch.setattr(estimator, "P", reordered)
    res = _small_c1(tmp_path, monkeypatch, "reordered")
    order = res["queries"][C1_ORDER_KEY]
    assert res["pass"] is True and order["bit_equal"] < order["compared"]
    assert order["first_that_differ"]


def test_c1_sees_a_floor_of_1_over_v(tmp_path, monkeypatch):
    from parta import estimator
    real = estimator.P

    def floor_1_over_v(tab, w, ctx, exact=False):
        v = len(tab.c[0].get((), {}))
        p = real(tab, w, ctx, exact)
        return p * (v + 1) / v if v else p      # every value scaled as from a floor 1/V

    monkeypatch.setattr(estimator, "P", floor_1_over_v)
    res = _small_c1(tmp_path, monkeypatch, "floor")
    assert res["pass"] is False
    assert _failing(res) == ["C1.1", "C1.2", "C1.3", "C1.5", "C1.fixtures"]


def test_c1_sees_an_exact_form_that_is_a_float(tmp_path, monkeypatch):
    from parta import estimator
    real = estimator.P
    monkeypatch.setattr(estimator, "P", lambda tab, w, ctx, exact=False: float(real(tab, w, ctx, exact)))
    res = _small_c1(tmp_path, monkeypatch, "float")
    assert _failing(res) == ["C1.1", "C1.2", "C1.4", "C1.fixtures"]


def test_c1_sees_a_float_p_that_drifts_from_ref(tmp_path, monkeypatch):
    from parta import estimator
    real = estimator.P

    def drift(tab, w, ctx, exact=False):
        p = real(tab, w, ctx, exact)
        return p if exact else p * (1 + 1e-10)

    monkeypatch.setattr(estimator, "P", drift)
    res = _small_c1(tmp_path, monkeypatch, "drift")
    assert _failing(res) == ["C1.1", "C1.3", "C1.4", "C1.5"]


@pytest.mark.parametrize("fault,failing", [
    ("END kept after a forward cut", ["C1.5"]),
    ("y1 scored after START when the backward end was cut", ["C1.5"]),
    ("terms counts START", ["C1.5"]),
    ("scope full for every reply", ["C1.5"]),
])
def test_c1_5_sees_a_wrong_h(tmp_path, monkeypatch, fault, failing):
    from parta import estimator
    real = estimator.H

    def wrong(tab, words, cut_fwd=False, cut_bwd=False):
        if fault == "END kept after a forward cut":
            return dict(real(tab, words, False, cut_bwd), scope=estimator.SCOPES[(cut_fwd, cut_bwd)])
        if fault == "y1 scored after START when the backward end was cut":
            if not cut_bwd:
                return real(tab, words, cut_fwd, cut_bwd)
            got = real(tab, words, cut_fwd, False)
            return dict(got, terms=got["terms"], scope=estimator.SCOPES[(cut_fwd, True)])
        if fault == "terms counts START":
            got = real(tab, words, cut_fwd, cut_bwd)
            extra = 0 if cut_bwd else 1
            return dict(got, terms=got["terms"] + extra,
                        bits_per_word=got["bits"] / (got["terms"] + extra))
        return dict(real(tab, words, cut_fwd, cut_bwd), scope="full")

    monkeypatch.setattr(estimator, "H", wrong)
    res = _small_c1(tmp_path, monkeypatch, "h")
    assert _failing(res) == failing


def test_c1_fails_on_a_wrong_fixture_value(tmp_path, monkeypatch):
    """Ruling B1: a compared fixture value that differs fails the check."""
    def two_wrong(items):
        items["normalisation_at_love_my"]["unknown_bucket"] = "3/417"
        items["bits_per_word"]["rows"][4]["predicted"][1][2] = "1/2"

    res = _small_c1(tmp_path, monkeypatch, "wrong_fixture", two_wrong)
    assert _failing(res) == ["C1.fixtures"] and res["pass"] is False
    assert res["fixture_values_that_differ"] == ["tiny.normalisation_at_love_my",
                                                 "tiny.bits_per_word: love my dog"]
    for name, change, part in (
            ("fx1_exact", lambda items: items["scoring_probabilities"]["rows"][0].update(exact="26/416"), "C1.1"),
            ("fx1_float", lambda items: items["scoring_probabilities"]["rows"][2].update(float=0.3483), "C1.1"),
            ("v", lambda items: items["counts"].update(V=13), "C1.1"),
            ("floor", lambda items: items["counts"].update(floor="1/12"), "C1.fixtures"),
            ("fx2_bits", lambda items: items["bits_per_word"]["rows"][3].update(bits=1.8), "C1.5"),
            ("fx2_terms", lambda items: items["bits_per_word"]["rows"][0].update(terms=4), "C1.5"),
            ("fx2_scope", lambda items: items["bits_per_word"]["rows"][5].update(scope="cut_fwd"), "C1.5"),
            ("fx2_z", lambda items: items["bits_per_word"]["rows"][1]["z"].pop(), "C1.fixtures")):
        res = _small_c1(tmp_path, monkeypatch, "wrong_" + name, change)
        assert _failing(res) == [part], name


def test_c1_fails_with_the_reasons_of_p4_4_1_and_p4_7_2(run, monkeypatch):
    monkeypatch.setattr(gen, "anchors_differ", lambda fx: [["c1", 0]])
    res = checks.c1(run)
    assert res["pass"] is False and res["reason"] == "generator differs from its anchors"
    monkeypatch.undo()
    oracles = oracle_load.load()
    monkeypatch.setattr(oracles, "ref_output_ok", False)
    res = checks.c1(run)
    assert res["pass"] is False and res["reason"] == "oracle output differs" and "parts" not in res


# ================================================================================ C2
C2_PARTS = ("C2.1", "C2.2", "C2.3", "C2.4", "C2.5", "C2.6", "C2.fixtures")


@pytest.fixture(scope="module")
def c2_run(run_sq):
    """(c2() as registered, the labels of the test streams it drew)."""
    seen = []
    real = gentext.labelled

    def labelled(base, label):
        seen.append((base, label))
        return real(base, label)

    patch = pytest.MonkeyPatch()
    patch.setattr(gentext, "labelled", labelled)
    try:
        return checks.c2(run_sq), seen
    finally:
        patch.undo()


def test_c2(c2_run):
    """C2 exactly as scripts/run_checks.py will call it."""
    res = c2_run[0]
    assert res["pass"] is True and res["check"] == "C2" and res["base"] == "dev-20261119"
    assert tuple(res["parts"]) == C2_PARTS
    assert res["inputs"] == checks.C2_INPUTS == {
        "TINY": 1, "GEN": 300, "S tables": 2, "Q tables": 2,
        "unseen pairs per S or Q table": 200, "unseen x1 per S or Q table": 50}
    assert json.loads(json.dumps(res)) == res and res["true_by_construction"] == []
    assert res["fixture_values_that_differ"] == [] and res["failed"] == []


@pytest.mark.parametrize("part", C2_PARTS)
def test_c2_part(c2_run, part):
    assert c2_run[0]["parts"][part] is True


def test_c2_counts_and_streams(c2_run):
    res, seen = c2_run
    judged = res["judged"]
    assert judged["contexts"] == judged["passed"]
    assert judged["contexts"]["C2.5"] == 304            # TINY, 300 GEN, S, Q; TINY after FX3
    # ruling C12 is withdrawn (Roy's ruling of 2026-11-21; lead's ruling D1): no structural
    # comparison, and no lead-added condition for C2.5
    assert "table_sets_whose_containers_changed" not in res
    assert res["lead_added_conditions"] == checks.C2_LEAD_ADDED and len(checks.C2_LEAD_ADDED) == 2
    assert "compares 0 values" in checks.C2_LEAD_ADDED[0]                 # lead's ruling E9
    assert res["fixture_values_compared_by_c2_fixtures"] == 0
    assert checks.C2_LEAD_ADDED[1] == checks.E4_LINE                       # lead's ruling E4
    assert res["input_fidelity_guards"] == checks.C2_GUARDS and "C2_INPUTS" in checks.C2_GUARDS[0]
    assert not hasattr(checks, "_containers")
    assert res["fixture_values_counted_under"] == {"C2.6": [], "C2.fixtures": []}
    assert judged["contexts"]["C2.4"] == 4 * 3 * (200 + 50)       # four tables, three taus
    kinds = res["contexts_by_kind_and_tau"]
    for tau in ("0/1", "1/2", "1/1"):
        assert kinds["unseen pair " + tau] == 800 and kinds["unseen x1 " + tau] == 200
    assert res["largest_difference"]["CHK"] <= 1e-12 and res["largest_difference"]["REF"] <= 1e-12
    assert res["no_zz_symbol_is_in_a_line"] is True
    anchors = [("dev-20261119", "gen|%s|%d" % (name, j))
               for name in ("c1", "c1b", "c2", "c3b", "c5") for j in range(3)]
    assert seen[:15] == anchors
    assert seen[15:315] == [("dev-20261119", "gen|c2|%d" % j) for j in range(300)]
    assert seen[315:] == [("dev-20261119", "c2|unseen|%s|%s" % (c, d))
                          for c in ("S", "Q") for d in ("fwd", "bwd")]
    assert res["fixture_items"] == {
        "tiny": ["dial_inputs_love_my", "dial_table_backward_name_my", "dial_table_love_my"],
        "generators": ["anchors_dev_seed", "generator_rule", "query_and_walk_streams"]}
    assert "c2|unseen|" in res["notes_read"]["generators.query_and_walk_streams"][
        "what this check already does (stated; no pass condition)"]


def test_c2_unseen_contexts_follow_the_draw_order_of_the_clause():
    lists = {"C1": ["a", "b", "c"], "C2": [("a", "b"), ("b", "c")], "WD": ["a", "b", "c"]}
    twin = hashstream.HashStream("dev-20261119", "c2|unseen|X|fwd")
    got = checks._c2_unseen(gentext.labelled("dev-20261119", "c2|unseen|X|fwd"), lists)
    xd = lists["WD"] + ["zz9"]
    want = []
    for _ in range(200):
        while True:
            x1 = lists["C1"][twin.below(3)]
            x2 = xd[twin.below(4)]
            if (x2, x1) not in lists["C2"]:
                break
        want.append(("unseen pair", (x2, x1)))
    want += [("unseen x1", ("zz%d" % i,)) for i in range(25)]
    want += [("unseen x1", (xd[twin.below(4)], "zz%d" % i)) for i in range(25, 50)]
    assert got == want


def _c2_tiny_tally(tmp_path, s81=True):
    """C2 on TINY by the code of the check, with RAW's formula on (C2.2): the tally."""
    lines = P4_1_TINY
    path, _live = checks._small_log(paths.new_run_dir("c2", root=tmp_path), "tiny", lines)
    tabs = checks._replay(path)
    ided = checks._with_ids(lines)
    raw_cls = rawindex.Raw(ided).classes["seed"]
    fed = [(lid, tuple(text.split())) for lid, _cls, text in ided]
    oracles = oracle_load.load()
    refs = {"fwd": oracles.ref_tab(fed), "bwd": oracles.ref_tab(fed, backward=True)}
    tally = checks._C2Tally()
    checks._c2_table_set(tally, tabs, raw_cls, "T", oracles, oracles.chk_tables(fed, "seed"),
                         refs, s81=s81, base="dev-20261119")
    return tally


def test_c2_parts_pass_on_tiny(tmp_path):
    tally = _c2_tiny_tally(tmp_path)
    assert all(tally.passed(part) for part in checks.C2_PARTS) and tally.n["C2.2"] > 0


def _wrong_g(fault):
    from parta import walk
    real = walk._g

    def g(tab, ctx, a, b):
        if fault == "the dial is ignored":
            return real(tab, ctx, 1, 1)
        if fault == "G_1 for an unseen x1":
            got = real(tab, ctx, a, b)
            return got if got is not None else ([(symbols.END, 1)], 1)
        if fault == "candidates in reverse order":
            got = real(tab, ctx, a, b)
            return got if got is None else (got[0][::-1], got[1])
        if fault == "a read adds an entry to a row":
            tab.c[1].get(ctx[-1:], {}).setdefault("<read>", 0)
            return real(tab, ctx, a, b)
        if fault == "a weight of 0 is listed":
            got = real(tab, ctx, a, b)
            return got if got is None else (got[0] + [("~zero", 0)], got[1])
        raise ValueError(fault)
    return g


@pytest.mark.parametrize("fault, failing", [
    ("the dial is ignored", {"C2.2", "C2.3", "C2.6"}),
    ("G_1 for an unseen x1", {"C2.4"}),
    ("candidates in reverse order", {"C2.1"}),
    ("a read adds an entry to a row", {"C2.5"}),
    ("a weight of 0 is listed", {"C2.1"}),
])
def test_c2_parts_see_a_wrong_g(tmp_path, monkeypatch, fault, failing):
    from parta import walk
    monkeypatch.setattr(walk, "_g", _wrong_g(fault))
    tally = _c2_tiny_tally(tmp_path)
    assert {part for part in checks.C2_PARTS if not tally.passed(part)} >= failing


def _empty_container_on_read():
    """G with fault F10 as slice 5 found it: a read of an unseen two-symbol context leaves
    an empty row behind (S5.12). The canonical bytes have no row for it (S6)."""
    from parta import walk
    real = walk._g

    def g(tab, ctx, a, b):
        if len(ctx) == 2:
            tab.c[2].setdefault(ctx, {})
        return real(tab, ctx, a, b)
    return g


def test_c2_5_hash_alone_cannot_see_an_empty_container_created_on_read(tmp_path, monkeypatch):
    """The record of the limit of C2.5 as PREREG writes it (Roy's ruling of 2026-11-21; lead's
    ruling D1): tables_sha256 does not change when a read leaves an empty container behind,
    so C2.5 passes on fault F10. S5.12 is guarded on every read path by unit tests only
    (test_walk, test_estimator, test_ledger, test_surface: the no-entry tests)."""
    from parta import walk
    tabs = tables_of([("seed", text) for _cls, text in P4_1_TINY])
    before = checks._c2_snapshot(tabs)
    _empty_container_on_read()(tabs.by_class["seed"].fwd, ("zz", "dog"), 0, 1)
    assert ("zz", "dog") in tabs.by_class["seed"].fwd.c[2]          # the container is there
    assert tables.tables_sha256(tabs) == before                     # the hash cannot see it
    tally = checks._C2Tally()
    checks._c2_unchanged(tally, tabs, before, "T")
    assert tally.passed("C2.5")
    monkeypatch.setattr(walk, "_g", _empty_container_on_read())
    tally = _c2_tiny_tally(tmp_path)
    assert all(tally.passed(part) for part in checks.C2_PARTS)


def test_c2_fixtures_and_the_reasons_of_p4_4_1_and_p4_7_2(run_sq, monkeypatch, fixtures):
    tiny = copy.deepcopy(fixtures["groups"]["tiny"]["items"])
    tabs = tables_of([("seed", text) for _cls, text in P4_1_TINY])
    assert checks._c2_fx3(tabs, tiny) == []
    tiny["dial_table_love_my"]["rows"][1]["T"] = 9
    tiny["dial_inputs_love_my"]["q2"] = 3
    assert checks._c2_fx3(tabs, tiny) == ["tiny.dial_table_love_my", "tiny.dial_inputs_love_my.q2"]
    monkeypatch.setattr(gen, "anchors_differ", lambda fx: [["c2", 0]])
    res = checks.c2(run_sq)
    assert res["pass"] is False and res["reason"] == "generator differs from its anchors"
    monkeypatch.undo()
    monkeypatch.setattr(oracle_load.load(), "ref_output_ok", False)
    res = checks.c2(run_sq)
    assert res["pass"] is False and res["reason"] == "oracle output differs"


def test_c2_6_itself_fails_when_an_fx3_value_differs(run_sq, monkeypatch):
    """C2.6 names "on TINY (with the FX3 integers exact)": a wrong FX3 value fails C2.6 and
    only C2.6 (ruling C3 as worded; lead's ruling D4: a named value counts under its part
    only). The heavy table sets are stubbed out; every other part is made to pass."""
    monkeypatch.setattr(checks, "_c2_table_set", lambda *args, **kwargs: {})
    monkeypatch.setattr(checks._C2Tally, "passed", lambda self, part: True)
    res = checks.c2(run_sq)
    assert res["parts"]["C2.6"] is True and res["parts"]["C2.fixtures"] is True
    monkeypatch.setattr(checks, "_c2_fx3", lambda tabs, items: ["tiny.dial_table_love_my"])
    res = checks.c2(run_sq)
    assert [p for p, ok in res["parts"].items() if not ok] == ["C2.6"]
    assert res["fixture_values_counted_under"] == {"C2.6": ["tiny.dial_table_love_my"],
                                                   "C2.fixtures": []}


# ================================================================================ C3
C3_BUILT = ("C3.1", "C3.2", "C3.3", "C3.4", "C3.5", "C3.6", "C3.7", "C3.8", "C3.9",
            "C3.fixtures")


@pytest.fixture(scope="module")
def c3_result(run_sq):
    return checks.c3(run_sq)


@pytest.mark.parametrize("part", C3_BUILT)
def test_c3_part(c3_result, part):
    assert c3_result["parts"][part] is True


def test_c3_4_is_built_in_full(c3_result):
    """The X half of C3.4 (slice 7) is built: nothing of C3 waits any more."""
    assert c3_result["partly"] == {} and c3_result["waiting"] == [] and checks.C3_PARTLY == {}
    # PREREG's wording: X = 0 with the end open; no echo of the open_end passed in (D2)
    assert c3_result["evidence"]["b1"]["special"]["a b c d X with the ends of the cut flags"] == [0]


def test_c3_parts(c3_result):
    assert tuple(c3_result["parts"]) == C3_BUILT
    assert all(c3_result["parts"][part] is True for part in C3_BUILT)
    assert c3_result["pass"] is True and c3_result["base"] == "dev-20261119"
    assert c3_result["inputs"] == checks.C3_INPUTS and c3_result["inputs_as_registered"]
    assert checks.C3_INPUTS["W walks"] == 12000 and checks.C3_INPUTS["WC walks"] == 2400
    assert c3_result["fixture_values_that_differ"] == []
    assert json.loads(json.dumps(c3_result)) == c3_result


def test_c3_evidence(c3_result):
    ev = c3_result["evidence"]
    assert [row["weights"] for row in ev["C3.1 literal lists"]] == [
        [0, 3, 0, 2], [5, 0], [0, 0, 1], [1], [2, 0, 0, 7, 0]]
    assert all(row["hits"] == row["weights"] for row in ev["C3.1 literal lists"])
    assert len(ev["C3.1 S contexts"]) == 50 and all(row["ok"] for row in ev["C3.1 S contexts"])
    assert ev["C3.2"]["fx4_values_that_differ"] == []
    assert all(row["ok"] and row["draws"] == 1000 for row in ev["C3.2"]["streams"])
    assert ev["b1"]["enumerations"] == 64 and ev["b1"]["C3.4 clause values that fail"] == []
    b2 = ev["b2"]
    assert b2["corpora"] == 100 and b2["failed"] == []
    assert b2["largest difference from CHK"] <= 1e-12 and b2["compared with CHK"] > 0
    assert b2["left out of the CHK comparison (C3.6)"] > 0
    assert "mode_none" in c3_result["fixture_items"]["seed_rule"]          # P4.8.3: a note read
    assert c3_result["notes_read"]["seed_rule.mode_none"]["text"].startswith(
        "In seed mode 'none' the partner line is not consulted")
    assert "seed_rule.mode_none" not in c3_result["fixture_values_left_to_other_checks"]
    assert 1 <= b2["largest enumeration (leaves; read-out P6.5)"] <= b2["leaves"]   # P6.5
    measured = b2["measurement_dev_seed (read, no pass rule)"]   # dev seed only: not a pass rule
    assert measured["same_run_seed"] and measured["fixture"] == measured["this run, inputs (ii) and (iv)"]
    sets = ev["walk sets"]
    assert sets["walks"] == {"W S": 6000, "W Q": 6000, "WC S": 1200, "WC Q": 1200}
    assert sets["failed"] == [] and sets["seed_word_at_seed_pos"] and sets["draws_equal_rows"]
    assert sets["mode none walks that list candidates"] == 0       # S9.8; item 5 (ruling C2)
    assert ev["b1"]["special"]["a b c d whole_line.seed"] == [True]
    assert ev["d"]["FX10 values that differ (C3.8)"] == []
    items = sets["C3.7 items"]
    assert items["judged"] == items["passed"] and items["judged"]["7"] == 14400
    assert items["judged"]["5"] == 7200 and items["judged"]["4"] == 7200
    assert sum(v for k, v in sets["by_cut"].items() if "WC" in k and "True" in k) > 0
    assert len(ev["reply items compared"]) == 23
    assert ev["seed_rule reply values that differ (C3.8)"] == []
    assert ev["d"]["clause values that fail"] == []
    assert c3_result["lead_added_conditions"] == checks.C3_LEAD_ADDED
    assert len(checks.C3_LEAD_ADDED) == 4 and "ruling C2" in checks.C3_LEAD_ADDED[2]
    assert checks.C3_LEAD_ADDED[3] == checks.E4_LINE                       # lead's ruling E4
    assert c3_result["input_fidelity_guards"] == checks.C3_GUARDS


def test_c3_stream_parts_on_their_own():
    parts, ev = checks._c3_stream("dev-20261119")
    assert parts == {"C3.1 literal lists": True, "C3.2": True}
    assert [row["total"] for row in ev["C3.2"]["streams"]] == [
        "1", "2", "3", "7", "12", str(2 ** 64), str(2 ** 127 + 1), str(2 ** 128 - 1)]


def test_c3_1_sees_a_chooser_that_uses_less_or_equal(monkeypatch, run_s):
    from parta import rng

    def wrong(self, weights, total):
        u = self.stream.below(total)
        running = 0
        for index, weight in enumerate(weights):
            running += weight
            if u <= running:
                return index
        return len(weights) - 1

    lines = checks._with_ids([(item[1], item[0]) for item in run_s.corpus("S")["items"]])
    tabs = checks._replay(run_s.corpus("S")["path"])
    raw_cls = rawindex.Raw(lines).classes["seed"]
    assert checks._c3_1_s(tabs, raw_cls)[0] is True
    monkeypatch.setattr(rng.StreamChooser, "choose", wrong)
    parts, _ev = checks._c3_stream("dev-20261119")
    assert parts == {"C3.1 literal lists": False, "C3.2": True}   # u = 7 of FX4 gives 1 either way
    assert checks._c3_1_s(tabs, raw_cls)[0] is False


@pytest.mark.parametrize("fault", ["no rejection", "the block index restarts at the draw number",
                                   "little-endian u", "draws not counted"])
def test_c3_2_sees_a_wrong_stream(monkeypatch, fault):
    from parta import rng
    real_below = rng.Stream.below

    def below(self, total):
        if fault == "draws not counted":
            got = real_below(self, total)
            self.draws -= 1
            return got
        limit = (2 ** 128 // total) * total
        if fault == "the block index restarts at the draw number":
            i = self.draws
            self.draws += 1
            while True:
                u = int.from_bytes(self.block(i)[:16], "big")
                i += 1
                if u < limit:
                    return u % total
        self.draws += 1
        while True:
            block = self.block(self._next_block)
            self._next_block += 1
            u = int.from_bytes(block[:16], "little" if fault == "little-endian u" else "big")
            if fault == "no rejection" or u < limit:
                return u % total

    monkeypatch.setattr(rng.Stream, "below", below)
    parts, _ev = checks._c3_stream("dev-20261119")
    assert parts == {"C3.1 literal lists": True, "C3.2": False}


def test_c3_2_compares_every_value_of_fx4(monkeypatch):
    fx = json.loads((paths.HERE / "FIXTURES.json").read_bytes().decode("utf-8"))
    lit = fx["groups"]["tiny"]["items"]["sampler_literal"]
    monkeypatch.setattr(checks, "_FIXTURES", fx)
    for key, value in (("key_hex", "0" * 64), ("block0_hex", "0" * 64), ("u", "1"),
                       ("limit", "12"), ("u_below_limit", False), ("below", 6),
                       ("choice_index", 0), ("choice", "cat"), ("label", "1|0")):
        old = lit[key]
        lit[key] = value
        parts, ev = checks._c3_stream("dev-20261119")
        assert parts["C3.2"] is False and key in ev["C3.2"]["fx4_values_that_differ"], key
        lit[key] = old
    assert checks._c3_stream("dev-20261119")[0]["C3.2"] is True


def _wrong_half(fault):
    """A walk half with one of the mistakes BUILD_SPEC warns about."""
    from parta import walk
    real = walk._Walker.half

    def half(self, tab, ctx, stop, maxlen, a, b, direction):
        if fault == "the guard draws first":
            return real(self, tab, ctx, stop, maxlen + 1, a, b, direction)
        if fault == "a cut keeps no flag":
            got, cut, rows = real(self, tab, ctx, stop, maxlen, a, b, direction)
            return got, False, rows
        raise ValueError(fault)
    return half


@pytest.mark.parametrize("fault, part", [
    ("the guard draws first", "C3.4"),
    ("a cut keeps no flag", "C3.4"),
])
def test_c3_b1_sees_a_wrong_walk(run, monkeypatch, fault, part):
    from parta import walk
    groups = checks.fixtures()["groups"]
    assert checks._c3_b1(run, groups)[0] == {"C3.3": True, "C3.4": True, "C3.5": True}
    monkeypatch.setattr(walk._Walker, "half", _wrong_half(fault))
    parts, wrong, _ev = checks._c3_b1(run, groups)
    assert parts[part] is False and wrong


def test_c3_5_sees_a_wrong_exact_prob(run, monkeypatch):
    from parta import walk
    real = walk.exact_prob
    monkeypatch.setattr(walk, "exact_prob", lambda t, w, s, tau, m: real(t, w, s, tau, m + 1))
    parts, _wrong, _ev = checks._c3_b1(run, checks.fixtures()["groups"])
    assert parts["C3.5"] is False


def test_c3_3_and_c3_6_see_a_walk_that_passes_a_wrong_total(run, monkeypatch):
    from parta import walk
    groups = checks.fixtures()["groups"]
    rule = groups["generators"]["items"]["generator_rule"]
    oracles = oracle_load.load()
    parts, rec = checks._c3_b2(run, oracles, rule, range(4))
    assert parts == {"C3.3": True, "C3.5": True, "C3.6": True} and rec["corpora"] == 4
    real = walk._g
    monkeypatch.setattr(walk, "_g", lambda tab, ctx, a, b: real(tab, ctx, 1, 1))
    parts, _rec = checks._c3_b2(run, oracles, rule, range(4))
    assert parts["C3.6"] is False


def test_c3_7_and_c3_9_see_a_wrong_walk(run_sq, monkeypatch):
    from parta import rng
    from parta import walk
    tabs_of = {name: checks._replay(run_sq.corpus(name)["path"]) for name in ("S", "Q")}
    small = (("W", 4, 40), ("WC", 2, 3))
    parts, rec = checks._c3_walk_sets(run_sq, tabs_of, sets=small)
    assert parts == {"C3.7": True, "C3.9": True} and rec["walks"]["W S"] == 24
    real = walk._g
    monkeypatch.setattr(walk, "_g", lambda tab, ctx, a, b: real(tab, ctx[-1:], a, b))
    parts, _rec = checks._c3_walk_sets(run_sq, tabs_of, sets=small)
    assert parts["C3.7"] is False and parts["C3.9"] is False       # windows; and T differs
    monkeypatch.undo()
    real_choose = rng.StreamChooser.choose

    def shifted(self, weights, total):
        self.stream.below(total)
        return real_choose(self, weights, total)
    monkeypatch.setattr(rng.StreamChooser, "choose", shifted)
    parts, _rec = checks._c3_walk_sets(run_sq, tabs_of, sets=small)
    assert parts == {"C3.7": True, "C3.9": False}


def test_c3_7_item_5_sees_candidates_listed_in_mode_none(run_sq, monkeypatch):
    """Ruling C2 (lead-added): in mode none the candidate list is empty (S9.8: the partner
    line is not consulted). A walk that lists the cue's candidates there, and is otherwise
    right, fails C3.7 item 5."""
    from parta import walk
    tabs_of = {name: checks._replay(run_sq.corpus(name)["path"]) for name in ("S", "Q")}
    small = (("W", 6, 40),)
    real = walk.walk

    def listing(tabs, partner_words, **kw):
        res = real(tabs, partner_words, **kw)
        if kw["seed_mode"] == "none":
            res.seed_candidates = walk.seed_candidates(partner_words, tabs)
        return res
    monkeypatch.setattr(walk, "walk", listing)
    parts, rec = checks._c3_walk_sets(run_sq, tabs_of, sets=small)
    assert rec["mode none walks that list candidates"] > 0
    assert parts == {"C3.7": False, "C3.9": True}
    items = rec["C3.7 items"]
    assert items["passed"]["5"] < items["judged"]["5"]
    assert all(items["passed"][k] == items["judged"][k] for k in items["judged"] if k != "5")


@pytest.mark.parametrize("fault", ["idf rounded down", "df counts the line being answered",
                                   "uniform when one weight is 0"])
def test_c3_8_sees_a_wrong_seed_rule(run, monkeypatch, fault):
    from parta import walk
    real = walk.seed_candidates

    def wrong(partner_words, tabs):
        got = real(partner_words, tabs)
        if fault == "idf rounded down":
            return [(w, math.floor(math.log((tabs.N + 1) / (df + 1)) * 2 ** 32), df) for w, _wi, df in got]
        if fault == "df counts the line being answered":
            return [(w, math.floor(math.log((tabs.N + 2) / (df + 2)) * 2 ** 32 + 0.5), df + 1)
                    for w, _wi, df in got]
        return [(w, 0 if wi == min(x[1] for x in got) else wi, df) for w, wi, df in got]
    groups = checks.fixtures()["groups"]
    assert checks._c3_seed_rule(run, groups)[1] == []
    monkeypatch.setattr(walk, "seed_candidates", wrong)
    parts, wrong_values, ev = checks._c3_seed_rule(run, groups)
    # the FX10 values C3.8 names count toward C3.8 itself, and only there (ruling D4)
    assert parts["C3.8"] is False and ev["FX10 values that differ (C3.8)"]
    assert not set(wrong_values) & set(ev["FX10 values that differ (C3.8)"])


def test_c3_8_counts_the_fx10_values_it_names(run, monkeypatch, fixtures):
    """A wrong FX10 value that C3.8 names (here the w_int of `like`) fails C3.8, even when
    the clause's own inequalities still hold, and is not counted under C3.fixtures as well
    (ruling D4); a wrong value of the a_b_a partner lines (a C3 (b1) input) fails only
    C3.fixtures."""
    groups = copy.deepcopy(fixtures["groups"])
    groups["seed_rule"]["items"]["do_you_like_birds"]["candidates"][0][1] += 1
    parts, wrong_values, ev = checks._c3_seed_rule(run, groups)
    assert parts["C3.8"] is False and ev["clause values that fail"] == []
    assert ev["FX10 values that differ (C3.8)"] == ["seed_rule.do_you_like_birds: candidates"]
    assert wrong_values == []
    groups = copy.deepcopy(fixtures["groups"])
    groups["guard_cuts"]["items"]["a_b_a_maxlen_3_all_starts"]["partner_lines"]["a"]["total"] = 2
    parts, wrong_values, ev = checks._c3_seed_rule(run, groups)
    assert parts["C3.8"] is True and wrong_values == [
        "guard_cuts.a_b_a_maxlen_3_all_starts.partner_lines.a: total"]


def test_c3_x_and_fallbacks_of_the_seed_rule_enumerations_count_under_c3_fixtures(run, fixtures):
    """Ruling D5: C3.8 names no X value, so the X of the seed_rule enumeration outcomes counts
    under C3.fixtures. Ruling D12: their fallbacks (S14) are compared there too. A wrong p of
    the same outcomes still counts under C3.8 (it names the reply with probability 1)."""
    groups = copy.deepcopy(fixtures["groups"])
    s = groups["seed_rule"]["items"]
    s["dogs"]["walks_from_START"][0]["outcomes"][0]["X"] += 1
    s["single_line_a_b_uniform"]["walks"][0]["outcomes"][0]["fallbacks"] = [["sep", 0]]
    parts, wrong_values, ev = checks._c3_seed_rule(run, groups)
    assert parts["C3.8"] is True and ev["FX10 values that differ (C3.8)"] == []
    assert len(wrong_values) == 2
    assert any("X of " in v for v in wrong_values) and any("fallbacks of " in v for v in wrong_values)
    groups = copy.deepcopy(fixtures["groups"])
    groups["seed_rule"]["items"]["dogs"]["walks_from_START"][0]["outcomes"][0]["p"] = "1/5"
    parts, wrong_values, ev = checks._c3_seed_rule(run, groups)
    assert parts["C3.8"] is False and wrong_values == []


def test_c3_compares_the_fallbacks_of_every_b1_enumeration(run, fixtures, monkeypatch):
    """Ruling D12: the fallbacks of the enumeration outcomes of tiny, overlap, guard_cuts,
    edge_cases and generators are compared by C3 under C3.fixtures (no C3 part names them;
    tiny, overlap, edge_cases and generators do not serve C7). A restore that drops the
    fallback of a cut end fails C3.fixtures, not C3.4."""
    from parta import surface
    groups = checks.fixtures()["groups"]
    assert checks._c3_b1(run, groups)[1] == []
    real = surface.restore
    monkeypatch.setattr(surface, "restore", lambda t, w, f=False, b=False: (
        lambda got: (got[0], [x for x in got[1] if not (f and x == ["sep", len(w)])], got[2]))(
        real(t, w, f, b)))
    parts, wrong, _ev = checks._c3_b1(run, groups)
    assert parts == {"C3.3": True, "C3.4": True, "C3.5": True}
    assert wrong and all("fallbacks of " in v for v in wrong)
    assert any(v.startswith("guard_cuts.start_maxlen_4") for v in wrong)


def test_c3_p_seed_floats_are_compared_with_the_package(fixtures):
    """Review 4-5, defect 10: the float column of P_seed is compared with the package's
    value, not with the fixture's own fraction."""
    item = copy.deepcopy(fixtures["groups"]["seed_rule"]["items"]["my_dog"])
    got = {key: item[key] for key in ("partner_words", "N", "candidates", "reason",
                                      "seed_draws", "total") if key in item}
    got["P_seed"] = [row[:2] for row in item["P_seed"]]
    assert checks._c3_seed_compare(got, item) == []
    item["P_seed"][0][2] += 1e-12          # the fixture's float moves; the package's does not
    assert checks._c3_seed_compare(got, item) == ["P_seed"]


def test_c3_bookkeeping_facts_raise_when_broken():
    """PREREG C3 "true by construction": a broken bookkeeping fact raises, so the check
    FAILs (P5) also when it is called directly (review 4-5, defect 4)."""
    from parta import walk as walk_mod
    good = walk_mod.WalkResult(status="ok", words=("a", "b"), seed_word="b", seed_pos=2,
                               seed_reason="drawn", seed_candidates=[], N=1, cut_fwd=False,
                               cut_bwd=False, rows=[{}, {}, {}, {}], draws=4)
    checks._bookkeeping(good)
    rec = {"seed_word_at_seed_pos": True, "draws_equal_rows": True}
    with pytest.raises(AssertionError):
        checks._bookkeeping(walk_mod.WalkResult(**dict(good.as_dict(), seed_pos=1)), rec)
    assert rec["seed_word_at_seed_pos"] is False
    with pytest.raises(AssertionError):
        checks._bookkeeping(walk_mod.WalkResult(**dict(good.as_dict(), draws=5)), rec)
    assert rec["draws_equal_rows"] is False


def test_c3_walk_sets_raise_on_a_walk_that_miscounts_its_draws(run_sq, monkeypatch):
    from parta import walk as walk_mod
    tabs_of = {name: checks._replay(run_sq.corpus(name)["path"]) for name in ("S", "Q")}
    real = walk_mod.walk

    def miscount(*args, **kwargs):
        res = real(*args, **kwargs)
        res.draws += 1
        return res
    monkeypatch.setattr(walk_mod, "walk", miscount)
    with pytest.raises(AssertionError):
        checks._c3_walk_sets(run_sq, tabs_of, sets=(("W", 1, 40),))


def test_c3_4_sees_a_wrong_whole_line_flag(run, monkeypatch):
    from parta import ledger
    groups = checks.fixtures()["groups"]
    monkeypatch.setattr(ledger, "whole_line_flags",
                        lambda tabs, words: {"seed": False, "self": False, "heard": False})
    parts, _wrong, ev = checks._c3_b1(run, groups)
    assert parts["C3.4"] is False
    assert ev["C3.4 clause values that fail"] == ["a b c d at maxlen 4: whole_line.seed true"]


# The case "the open end is closed" was removed (lead's ruling D2): on the one line a b c d
# the reply is the whole line, so X is 0 with the end open or closed and the fixture cannot
# tell them apart. The former extra condition only echoed the open_end the check itself
# passed in. C5.1 covers open ends (the reviewer's fault R9 fails seven C5 parts).
@pytest.mark.parametrize("fault", ["undefined at a cut end", "X counted one too high"])
def test_c3_4_sees_a_wrong_x(run, monkeypatch, fault):
    """The X half of C3.4: on the one line a b c d at maxlen 4, X = 0 with the end open."""
    from parta import switches
    real = switches.min_switches

    def wrong(words, index, open_start=False, open_end=False):
        got = real(words, index, open_start, open_end)
        if fault == "undefined at a cut end":
            if open_end:
                return dict(got, defined=False, value=None, reason="empty_sequence", runs=[])
            return got
        return dict(got, value=None if got["value"] is None else got["value"] + 1)
    monkeypatch.setattr(switches, "min_switches", wrong)
    parts, _wrong, ev = checks._c3_b1(run, checks.fixtures()["groups"])
    assert parts["C3.4"] is False
    assert ev["C3.4 clause values that fail"] == ["a b c d at maxlen 4: X = 0 with the end open"]


def test_c3_fixture_replies_see_a_wrong_row(run, monkeypatch):
    from parta import walk
    real = walk._Walker.half

    def half(self, tab, ctx, stop, maxlen, a, b, direction):
        got, cut, rows = real(self, tab, ctx, stop, maxlen, a, b, direction)
        for row in rows:
            if row["dir"] == "bwd" and row["depth"] == 2 and row is rows[0]:
                row["depth"] = 1          # the proposal's wrong first-step sentence (S12.6)
        return got, cut, rows
    groups = checks.fixtures()["groups"]
    assert checks._c3_replies(run, groups)[:2] == ([], [])
    monkeypatch.setattr(walk._Walker, "half", half)
    wrong, named, names = checks._c3_replies(run, groups)
    assert wrong and len(names) == 23
    # seed dog: its first backward row is depth 2; a seed_rule reply item counts toward C3.8
    assert named and all(n.startswith("seed_rule.") for n in named)


def test_c3_8_compares_h_whole_line_and_x_of_the_seed_rule_replies(run, fixtures):
    """Slice-6 gap G2: the H, whole_line and X_seed values of the three seed_rule reply
    items are compared by C3, under C3.8, which names those items. The items of other groups
    keep theirs for C4 and C5."""
    groups = copy.deepcopy(fixtures["groups"])
    s = groups["seed_rule"]["items"]
    birds = s["do_you_like_birds"]["reply_i_like_green_tea_tau_0"]
    birds["whole_line"]["seed"] = False
    s["seed_dog_empty_forward_half"]["tau_0"]["H"]["bits"] += 0.01
    s["seed_dog_empty_forward_half"]["tau_1"]["X_seed"]["result"]["runs"][0]["holders"] = []
    s["seed_dog_empty_forward_half"]["tau_1"]["X_seed"]["exact_searches"]["best_path"] = 1
    groups["tiny"]["items"]["ledgers"]["replies"]["start_i_love_my_dog_tau_1"]["H"]["bits"] += 1
    wrong, named, names = checks._c3_replies(run, groups)
    assert wrong == []                       # tiny's H is C4's
    assert named == [
        "seed_rule.do_you_like_birds.reply_i_like_green_tea_tau_0: whole_line",
        "seed_rule.seed_dog_empty_forward_half.tau_0: H.bits",
        "seed_rule.seed_dog_empty_forward_half.tau_1: X_seed: result",
        "seed_rule.seed_dog_empty_forward_half.tau_1: X_seed: exact_searches"]
    assert len(names) == 23


def test_c3_fails_with_the_reason_of_p4_4_1(run, monkeypatch):
    monkeypatch.setattr(gen, "anchors_differ", lambda fx: [["c3b", 0]])
    res = checks.c3(run)
    assert res["pass"] is False and res["reason"] == "generator differs from its anchors"


# ================================================================================ C4
C4_BUILT = tuple("C4.%d" % n for n in range(1, 14)) + ("C4.fixtures",)
C4_RECORDS = 225 + 60 + 30 + 40          # PREREG P4.6.3: the entries of D1 to D4


@pytest.fixture(scope="module")
def c4_result(run_sq):
    return checks.c4(run_sq)


@pytest.mark.parametrize("part", C4_BUILT)
def test_c4_part(c4_result, part):
    assert c4_result["parts"][part] is True


def test_c4(c4_result):
    """C4 exactly as scripts/run_checks.py will call it: every part is built and passes."""
    res = c4_result
    assert tuple(res["parts"]) == C4_BUILT and res["partly"] == {} and res["waiting"] == []
    assert set(res["parts"]) == set(checks.C4_PARTS) | {"C4.fixtures"}
    assert res["pass"] is True and res["base"] == "dev-20261119" and res["check"] == "C4"
    assert res["inputs"] == checks.C4_INPUTS == {
        "FX6 ledgers": 9, "FX8 and FX9 reply items": 11, "b1 enumerations": 64,
        "W walks": 12000, "WC walks": 2400, "D1 records": 225, "D2 records": 60,
        "D3 records": 30, "D4 records": 40}
    assert res["inputs_as_registered"] is True
    assert res["fixture_values_that_differ"] == []
    assert json.loads(json.dumps(res)) == res


def test_c4_evidence(c4_result):
    ev = c4_result["evidence"]
    walks = 14400
    leaves = ev["b1 leaves"]
    assert leaves > 300
    d = C4_RECORDS
    assert ev["judged"] == ev["passed"] == {
        "C4.2": walks + leaves, "C4.3": walks + leaves, "C4.4": walks + leaves + d,
        "C4.5": walks + leaves + d, "C4.6": walks // 3, "C4.7": walks + d, "C4.8": walks,
        "C4.9": d, "C4.10": d, "C4.11": d, "C4.12": d, "C4.13": d}
    rec = ev["records of D1 to D4"]
    assert rec["S15.6 records recomputed"] == d and rec["no_voice records"] == 0
    assert ev["failed"] == [] and ev["C4.1 values that differ"] == []
    assert ev["walks"] == {"W S": 6000, "W Q": 6000, "WC S": 1200, "WC Q": 1200}
    assert ev["largest_difference"]["C4.8 bits"] <= 1e-9
    assert ev["largest_difference"]["C4.8 bits_per_word"] <= 1e-12
    assert ev["S and Q tables unchanged by the reads of C4 (S5.12)"] is True
    flags = ev["whole-line replies (C4.7)"]
    assert flags.get("W S seed true", 0) > 0 and flags.get("WC S seed true", 0) > 0
    items = c4_result["fixture_items"]
    assert items["tiny"] == ["ledgers"] and "seed_b_voice_positions" in items["mixed"]
    assert sorted(items) == ["edge_cases", "guard_cuts", "mixed", "overlap", "tiny"]


def test_c4_lists_its_lead_added_conditions(c4_result):
    """Lead's rulings D3 and E4: C4 names the conditions it adds to PREREG's text, the class
    of input-fidelity guards and its reading of C4.9; E1: its reading of C4.11."""
    added = c4_result["lead_added_conditions"]
    assert added == checks.C4_LEAD_ADDED and len(added) == 6
    assert c4_result["input_fidelity_guards"] == checks.C4_GUARDS
    assert "build_record is not called" in c4_result["readings"]["C4.11"]
    for words in ("C4.fixtures", "C4.8: both H values", "C4.7: the tables' `said` is empty",
                  "C4.1: the rebuilt seed rows of the mixed seed b", "Input-fidelity guards",
                  "C4.9: the constants format, beta and K"):
        assert sum(item.startswith(words) for item in added) == 1, words


def test_c4_fails_with_the_reason_of_p4_7_2(run_sq, monkeypatch):
    monkeypatch.setattr(oracle_load.load(), "ref_output_ok", False)
    res = checks.c4(run_sq)
    assert res["pass"] is False and res["reason"] == "oracle output differs"


C4_SMALL = (("W", 6, 40), ("WC", 4, 3))


def _c4_small(run_sq, sets=C4_SMALL):
    """C4.2 to C4.8 on a few walks of W and WC, and on the b1 leaves: the tally."""
    tabs_of = {name: checks._replay(run_sq.corpus(name)["path"]) for name in ("S", "Q")}
    tally = checks._C4Tally()
    checks._c4_walk_sets(run_sq, tabs_of, oracle_load.load(), tally, sets=sets)
    checks._c4_b1(run_sq, checks.fixtures()["groups"], tally)
    return tally


def _c4_failing(tally):
    return {part for part in ("C4.2", "C4.3", "C4.4", "C4.5", "C4.6", "C4.7", "C4.8")
            if not tally.passed(part)}


def test_c4_small_sets_pass(run_sq):
    tally = _c4_small(run_sq)
    assert _c4_failing(tally) == set() and tally.n["C4.6"] == 2 * 2 * (6 + 4)


def _walk_with(fault):
    """The real walk with one of the mistakes BUILD_SPEC S12 warns about written into the
    rows it returns (the result is otherwise unchanged)."""
    from parta import walk as walk_mod
    real = walk_mod.walk

    def wrong(tabs, partner_words, **kwargs):
        res = real(tabs, partner_words, **kwargs)
        voice = tabs.by_class["seed"]
        for row in res.rows:
            if fault == "the seed row's support from the backward table" and row["dir"] == "seed":
                row["support"] = [list(e) for e in voice.bwd.src[0].get((), {}).get(row["sym"], ())]
            if fault == "the first backward step at depth 1 (the proposal's sentence)":
                bwd = sorted((r for r in res.rows if r["dir"] == "bwd"), key=lambda r: r["draw"])
                if bwd and row is bwd[0] and row["depth"] == 2:
                    row["depth"] = 1
                    row["support"] = [list(e) for e in voice.bwd.src[1].get(
                        (row["ctx"][-1],), {}).get(row["sym"], ())]
            if fault == "a support list shortened to its first entry" and row["dir"] != "seed":
                row["support"] = row["support"][:1]
            if fault == "backward and forward draws in one count" and row["dir"] == "bwd":
                row["draw"] = row["draw"] + 1
        if fault == "first_fwd on every forward row":
            for row in res.rows:
                if row["dir"] == "fwd":
                    row["first_fwd"] = True
        return res
    return wrong


@pytest.mark.parametrize("fault, failing", [
    ("the seed row's support from the backward table", {"C4.2", "C4.5"}),
    ("the first backward step at depth 1 (the proposal's sentence)", {"C4.2", "C4.4"}),
    ("a support list shortened to its first entry", {"C4.2", "C4.4"}),
    ("backward and forward draws in one count", {"C4.2", "C4.3"}),
    ("first_fwd on every forward row", {"C4.2", "C4.3"}),
])
def test_c4_parts_see_a_wrong_row(run_sq, monkeypatch, fault, failing):
    from parta import walk as walk_mod
    monkeypatch.setattr(walk_mod, "walk", _walk_with(fault))
    assert _c4_failing(_c4_small(run_sq)) >= failing


def test_c4_2_sees_a_wrong_ledger_for_path(run_sq, monkeypatch):
    from parta import ledger
    real = ledger.ledger_for_path

    def wrong(tabs, words, seed_pos, tau, cut_fwd=False, cut_bwd=False):
        rows = real(tabs, words, seed_pos, tau, cut_fwd, cut_bwd)
        for row in rows:
            row["p"] = None if row["p"] is None else [row["p"][0], row["p"][1] + 1]
        return rows
    monkeypatch.setattr(ledger, "ledger_for_path", wrong)
    assert _c4_failing(_c4_small(run_sq)) == {"C4.2"}


@pytest.mark.parametrize("fault", ["seed and heard swapped", "a prefix of a seed line counts"])
def test_c4_7_sees_wrong_whole_line_flags(run_sq, monkeypatch, fault):
    from parta import ledger
    real = ledger.whole_line_flags

    def wrong(tabs, words):
        got = real(tabs, words)
        if fault == "seed and heard swapped":
            return dict(got, seed=got["heard"], heard=got["seed"])
        words = tuple(words)
        prefix = bool(words) and any(line[:len(words)] == words
                                     for line in tabs.by_class["seed"].lines.values())
        return dict(got, seed=got["seed"] or prefix)
    monkeypatch.setattr(ledger, "whole_line_flags", wrong)
    # cut replies of WC (maxlen 3) are often prefixes of longer seed lines
    assert _c4_failing(_c4_small(run_sq, sets=(("W", 30, 40), ("WC", 40, 3)))) == {"C4.7"}


@pytest.mark.parametrize("fault", ["the scope is always full",
                                   "a cut backward end still predicts y1 after START",
                                   "bits_per_word over the words only"])
def test_c4_8_sees_a_wrong_h(run_sq, monkeypatch, fault):
    from parta import estimator
    real = estimator.H

    def wrong(tab, words, cut_fwd=False, cut_bwd=False):
        if fault == "a cut backward end still predicts y1 after START":
            got = real(tab, words, cut_fwd, False)
            return dict(got, scope=estimator.SCOPES[(cut_fwd, cut_bwd)])
        got = real(tab, words, cut_fwd, cut_bwd)
        if fault == "bits_per_word over the words only":
            return dict(got, bits_per_word=got["bits"] / max(1, len(words)))
        return dict(got, scope="full")
    monkeypatch.setattr(estimator, "H", wrong)
    assert "C4.8" in _c4_failing(_c4_small(run_sq))


def test_c4_fixtures_pass_and_see_wrong_values(run, monkeypatch, fixtures):
    groups = copy.deepcopy(fixtures["groups"])
    c4_1, other, counts, _items = checks._c4_fixtures(run, groups)
    assert c4_1 == [] and other == [] and counts == {"FX6 ledgers": 9, "FX8 and FX9 reply items": 11}
    replies = groups["tiny"]["items"]["ledgers"]["replies"]
    replies["start_i_love_my_name_is_hal_tau_1"]["rows"][3]["support"] = [["E00000002", 9]]
    replies["seed_my_i_love_my_name_is_hal_tau_1"]["footprint"] = 2
    replies["start_i_love_my_dog_tau_1"]["whole_line"]["seed"] = False
    replies["start_i_love_my_dog_tau_1"]["H"]["bits"] += 1e-6
    replies["start_i_love_my_dog_tau_1"]["H"]["predicted"][0][2] = "1/2"
    groups["mixed"]["items"]["seed_b_voice_positions"]["support"] = [["E00000001", 2]]
    groups["mixed"]["items"]["same_line_in_two_classes"]["whole_line"]["heard"] = False
    c4_1, other, _counts, _items = checks._c4_fixtures(run, groups)
    assert c4_1 == ["tiny.ledgers.seed_my_i_love_my_name_is_hal_tau_1: footprint (walk)",
                    "tiny.ledgers.seed_my_i_love_my_name_is_hal_tau_1: footprint (ledger_for_path)",
                    "tiny.ledgers.start_i_love_my_name_is_hal_tau_1: rows the walk wrote",
                    "tiny.ledgers.start_i_love_my_name_is_hal_tau_1: rows of ledger_for_path",
                    "mixed.seed_b_voice_positions tau 0/1", "mixed.seed_b_voice_positions tau 1/2",
                    "mixed.seed_b_voice_positions tau 1/1"]
    assert other == ["tiny.ledgers.start_i_love_my_dog_tau_1: whole_line",
                     "tiny.ledgers.start_i_love_my_dog_tau_1: H.bits",
                     "tiny.ledgers.start_i_love_my_dog_tau_1: H.predicted",
                     "mixed.same_line_in_two_classes: whole_line"]


def test_c4_1_holds_the_values_the_clause_writes_out(run, monkeypatch, fixtures):
    """C4.1 writes footprint 1, 1, 1 / depth1_total 2, 2, 2 and 0 / 1 out itself: a fixture
    moved to agree with a wrong ledger still fails C4.1 on those values."""
    from parta import ledger
    groups = copy.deepcopy(fixtures["groups"])
    replies = groups["tiny"]["items"]["ledgers"]["replies"]
    monkeypatch.setattr(ledger, "footprint", lambda rows: 7)
    for item in replies.values():
        item["footprint"] = 7
    for _name, _log, item in checks._c4_reply_items(groups):
        item["footprint"] = 7
    c4_1, _other, _counts, _items = checks._c4_fixtures(run, groups)
    assert c4_1 == ["tiny.ledgers.%s: the footprint and depth1_total C4.1 writes out" % key
                    for key in ("seed_my_i_love_my_name_is_hal_tau_1",
                                "seed_name_i_love_my_name_is_hal_tau_1",
                                "start_i_love_my_dog_tau_1",
                                "start_i_love_my_name_is_hal_tau_1")]


SMALL_SESSIONS = {  # stand-ins for D1 to D4 on TINY: (session, corpus, cue rows, tau, mode, maxlen)
    "T1": ("t1", "T", (0, 8), (0, 1), "none", 40),          # replies repeat: whole_line.self
    "T2": ("t2", "T", (8, 8), (1, 2), "input_word", 2),
}
C4_SESSION_PARTS = ("C4.4", "C4.5", "C4.7", "C4.9", "C4.10", "C4.11", "C4.12", "C4.13")


def _small_run(run_sq, tmp_path, monkeypatch, spec=SMALL_SESSIONS, script=None):
    """A run whose sessions are small ones on TINY (corpus "T"), sharing run_sq's logs."""
    small = checks.Run(paths.new_run_dir("small", root=tmp_path))
    small.built = dict(run_sq.built)
    path, _live = checks._small_log(tmp_path, "tiny_corpus", P4_1_TINY)
    small.built["T"] = {"name": "T", "path": path, "events": 4,
                        "items": [(t, c, "tiny", i, None) for i, (c, t) in enumerate(P4_1_TINY)]}
    monkeypatch.setattr(checks, "SESSIONS", spec)
    monkeypatch.setattr(checks, "C4_SESSIONS", tuple(spec))
    if script is not None:
        monkeypatch.setattr(checks, "_script", script)
    return small


def _c4_session_failing(small):
    tally = checks._C4Tally()
    counts, ev = checks._c4_sessions(small, tally)
    return {p for p in C4_SESSION_PARTS if not tally.passed(p)}, counts, ev


def test_c4_session_parts_pass_on_small_sessions(run_sq, tmp_path, monkeypatch):
    small = _small_run(run_sq, tmp_path, monkeypatch)
    failing, counts, ev = _c4_session_failing(small)
    assert failing == set() and counts == {"T1": 8, "T2": 8}
    assert ev["whole_line self true"] > 0            # T1 can see a whole_line.self fault


@pytest.mark.parametrize("fault, parts", [
    ("whole_line.self ignores said (review 6-7, R3)", {"C4.7"}),
    ("the partner line is learned before the reply", {"C4.12"}),
    ("rng.turn is the entry's turn", {"C4.13"}),
    ("the record's text is not the logged reply", {"C4.9"}),
    ("tables_sha256 after the reply is applied", {"C4.10", "C4.11"}),
    ("a record field missing", {"C4.9"}),
    ("Ba: H.terms written as a float (review 8-9)", {"C4.9", "C4.11"}),
    # Bb (X over seed and heard lines) is left out here: no reply of these small sessions has
    # another X over seed and heard lines. On D1 to D4 C4.11 sees it (slice 10 report);
    # test_ledger's E1 test sees it on build_record itself.
    ("Bc: X open flags swapped (review 8-9)", {"C4.11"}),
    ("Bd: H cut flags swapped (review 8-9)", {"C4.11"}),
])
def test_c4_session_parts_see_a_wrong_driver_or_record(run_sq, tmp_path, monkeypatch, fault, parts):
    """Lead's rulings E1 and E2: C4.11 assembles the record without build_record, and C4.9
    counts the floats inside H, so the review's faults Ba to Bd fail a C4 part."""
    from parta import driver, estimator, ledger, switches
    small = _small_run(run_sq, tmp_path, monkeypatch)
    if fault.startswith("whole_line.self"):
        real = ledger.whole_line_flags
        monkeypatch.setattr(ledger, "whole_line_flags",
                            lambda tabs, words: dict(real(tabs, words), self=False))
    elif fault.startswith("the partner line is learned"):
        monkeypatch.setattr(driver, "PARTNER_LEARN", dict(driver.PARTNER_LEARN, **{"partner:human": "now"}))
    else:
        real_build = ledger.build_record

        def build(tabs, res, cfg, **kw):
            if fault.startswith("rng.turn"):
                kw["rng"] = dict(kw["rng"], turn=0)
            rec = real_build(tabs, res, cfg, **kw)
            if fault.startswith("the record's text"):
                rec["text"] = rec["text"] + "!"
            if fault.startswith("a record field missing"):
                del rec["K"]
            if fault.startswith("Ba") and rec["H"] is not None:
                rec["H"]["terms"] = float(rec["H"]["terms"])
            seed = tabs.by_class["seed"]
            if fault.startswith("Bb"):
                lines = dict(seed.lines, **tabs.by_class["partner:human"].lines)
                classes = dict({lid: "seed" for lid in seed.lines},
                               **{lid: "partner:human" for lid in tabs.by_class["partner:human"].lines})
                rec["X"] = {"seed": switches.min_switches(
                    res.words, switches.SourceIndex(lines, classes), res.cut_bwd, res.cut_fwd)}
            if fault.startswith("Bc"):
                index = switches.SourceIndex(dict(seed.lines), {lid: "seed" for lid in seed.lines})
                rec["X"] = {"seed": switches.min_switches(res.words, index, res.cut_fwd, res.cut_bwd)}
            if fault.startswith("Bd") and rec["H"] is not None:
                rec["H"] = estimator.H(seed.fwd, res.words, res.cut_bwd, res.cut_fwd)
            return rec
        monkeypatch.setattr(ledger, "build_record", build)
        if fault.startswith("tables_sha256"):
            real_step = driver.scripted_step

            def step(log, replayer, entry, cfg, ledger_path):
                real_append = ledger.append_record

                def append(path, rec):   # step 6 runs after step 5: the reply is applied
                    real_append(path, dict(rec, tables_sha256=tables.tables_sha256(replayer.tables)))
                monkeypatch.setattr(ledger, "append_record", append)
                try:
                    return real_step(log, replayer, entry, cfg, ledger_path)
                finally:
                    monkeypatch.setattr(ledger, "append_record", real_append)
            monkeypatch.setattr(driver, "scripted_step", step)
    failing, _counts, _ev = _c4_session_failing(small)
    assert failing >= parts, (fault, failing)
    assert failing <= parts | {"C4.11"}, (fault, failing)


# ================================================================================ C5
C5_ALL = ("C5.1", "C5.2", "C5.3", "C5.4", "C5.5", "C5.6", "C5.7", "C5.8", "C5.fixtures")


@pytest.fixture(scope="module")
def c5_result(run_sq):
    return checks.c5(run_sq)


@pytest.mark.parametrize("part", C5_ALL)
def test_c5_part(c5_result, part):
    assert c5_result["parts"][part] is True


def test_c5(c5_result):
    """C5 exactly as scripts/run_checks.py will call it: built in full, and it passes."""
    res = c5_result
    assert tuple(res["parts"]) == C5_ALL and tuple(checks.C5_PARTS) == C5_ALL[:-1]
    assert res["pass"] is True and res["check"] == "C5" and res["base"] == "dev-20261119"
    assert res["waiting"] == [] and res["fixture_values_that_differ"] == []
    assert res["inputs"] == checks.C5_INPUTS == {
        "FX7 cases": 10, "GEN corpora": 300, "walked replies": 6000,
        "string measurements": 48000, "W replies": 12000, "WC replies": 2400}
    assert res["inputs_as_registered"] is True
    assert json.loads(json.dumps(res)) == res
    assert res["lead_added_conditions"] == checks.C5_LEAD_ADDED                # lead's ruling E4
    assert checks.C5_LEAD_ADDED[-1] == checks.E4_LINE and res["input_fidelity_guards"] == checks.C5_GUARDS


def test_c5_evidence(c5_result):
    ev = c5_result["evidence"]
    random_cases, walks = 6000 + 48000, 14400
    assert ev["judged"] == ev["passed"] and ev["failed"] == []
    assert ev["judged"]["C5.2"] == random_cases and ev["judged"]["C5.7"] == walks
    assert ev["judged"]["C5.5"] == ev["judged"]["C5.8"] == random_cases + walks
    assert 0 < ev["judged"]["C5.3"] <= random_cases and 0 < ev["judged"]["C5.4"] < random_cases
    assert walks < ev["judged"]["C5.6"] < random_cases + walks     # every W and WC reply is defined
    assert ev["walks"] == {"W S": 6000, "W Q": 6000, "WC S": 1200, "WC Q": 1200}
    assert ev["fixtures"] == {"X objects": 35, "enumeration outcomes": 334, "FX7 cases": 10}
    assert ev["C5.1 values that differ"] == [] and ev["C5.1 clause values that fail"] == []
    assert ev["S and Q tables unchanged by the reads of C5 (S5.12)"] is True
    rec = c5_result["recorded"]
    ran, total = rec["ASSIGN ran on"]
    assert total == random_cases and ran == ev["judged"]["C5.3"]
    cover = rec["CUTS coverage on W and WC (z <= 12 / z > 12)"]
    for key, count in ev["walks"].items():
        assert cover[key + " z <= 12"] + cover[key + " z > 12"] == count
    assert cover["WC S z > 12"] == cover["WC Q z > 12"] == 0       # maxlen 3: z <= 9
    items = c5_result["fixture_items"]
    assert sorted(items) == ["edge_cases", "generators", "guard_cuts", "mixed", "overlap", "tiny"]
    assert "c5_extras" in items["generators"] and "X" in items["tiny"]
    assert "query_and_walk_streams" in items["generators"]                 # P4.8.3: a note read
    assert sorted(c5_result["notes_read"]) == ["generators.query_and_walk_streams"]


def test_c5_fails_with_the_reasons_of_p4_4_1_and_p4_7_2(run_sq, monkeypatch):
    monkeypatch.setattr(gen, "anchors_differ", lambda fx: [["c5", 0]])
    res = checks.c5(run_sq)
    assert res["pass"] is False and res["reason"] == "generator differs from its anchors"
    monkeypatch.undo()
    monkeypatch.setattr(oracle_load.load(), "ref_output_ok", False)
    res = checks.c5(run_sq)
    assert res["pass"] is False and res["reason"] == "oracle output differs"


C5_SMALL_CORPORA = range(8)
C5_SMALL_SETS = (("W", 5, 40), ("WC", 5, 3))
C5_TALLIED = ("C5.2", "C5.3", "C5.4", "C5.5", "C5.6", "C5.7", "C5.8")


def _c5_small(run_sq):
    """C5.2 to C5.8 on a few GEN(c5) corpora and a few walks of W and WC: the tally."""
    groups = checks.fixtures()["groups"]
    items = groups["generators"]["items"]
    tally = checks._C5Tally()
    checks._c5_random(run_sq, oracle_load.load(), items["generator_rule"], items["c5_extras"],
                      tally, C5_SMALL_CORPORA)
    tabs_of = {name: checks._replay(run_sq.corpus(name)["path"]) for name in ("S", "Q")}
    checks._c5_walk_sets(run_sq, tabs_of, tally, sets=C5_SMALL_SETS)
    return tally


def _c5_failing(tally):
    return {part for part in C5_TALLIED if not tally.passed(part)}


def test_c5_small_sets_pass(run_sq):
    tally = _c5_small(run_sq)
    assert _c5_failing(tally) == set() and tally.n["C5.7"] == 2 * 2 * 3 * 2 * 5
    assert tally.n["C5.2"] == 8 * (20 + 20 * 8)


def _switches_with(fault):
    """parta.switches with one of the mistakes BUILD_SPEC S13 warns about."""
    from parta import switches
    real = switches.min_switches

    def wrong(words, index, open_start=False, open_end=False):
        if fault == "no domain check (the reference greedy's count)":
            held = {w for line in index.lines.values() for w in line}
            if index.lines and any(w not in held for w in words):
                seq = ([] if open_start else [symbols.START]) + list(words) + (
                    [] if open_end else [symbols.END])
                return {"defined": True, "value": len(seq) - 1, "reason": None, "missing": [],
                        "open_start": open_start, "open_end": open_end,
                        "runs": [{"symbols": [s], "holders": []} for s in seq]}
            return real(words, index, open_start, open_end)
        if fault == "an open start still starts at every (lid, 0)":
            got = real(words, index, open_start, open_end)
            if not got["defined"] or not open_start:
                return got
            z = list(words) + ([] if open_end else [symbols.END])
            active, current, x, runs = index.starts, [z[0]], 0, []
            for s in z[1:]:           # the pass of S13.5, with the wrong first active set
                nxt = switches._continue(active, index.hold[s])
                if not nxt:
                    x += 1
                    runs.append(switches._close(index, current, active))
                    current, nxt = [], index.hold[s]
                active = nxt
                current.append(s)
            runs.append(switches._close(index, current, active))
            return dict(got, value=x, runs=runs)
        if fault == "the open ends are ignored":
            return dict(real(words, index, False, False), open_start=open_start, open_end=open_end)
        got = real(words, index, open_start, open_end)
        if fault == "holders in the order of the index, not sorted":
            order = {lid: i for i, lid in enumerate(index.lines)}
            for run in got["runs"]:
                run["holders"].sort(key=lambda h: (order[h[0]], h[1]))
        elif fault == "only the first holder is kept":
            for run in got["runs"]:
                run["holders"] = run["holders"][:1]
        elif fault == "empty_sequence before empty_source_set":
            if not index.lines and not words and open_start and open_end:
                got = dict(got, reason="empty_sequence")
        return got
    return wrong


@pytest.mark.parametrize("fault, failing", [
    ("no domain check (the reference greedy's count)", {"C5.2", "C5.3", "C5.5"}),
    ("an open start still starts at every (lid, 0)", {"C5.2", "C5.3", "C5.6"}),
    ("the open ends are ignored", {"C5.2", "C5.3", "C5.5", "C5.6", "C5.7"}),
    ("holders in the order of the index, not sorted", {"C5.6", "C5.8"}),
    ("only the first holder is kept", {"C5.6"}),
])
def test_c5_parts_see_a_wrong_x(run_sq, monkeypatch, fault, failing):
    from parta import switches
    monkeypatch.setattr(switches, "min_switches", _switches_with(fault))
    assert _c5_failing(_c5_small(run_sq)) >= failing


def test_c5_5_sees_the_reasons_out_of_order(monkeypatch):
    """S13.4: the first reason that applies. A source set with no line and no word with both
    ends open is empty_source_set, not empty_sequence."""
    from parta import switches
    monkeypatch.setattr(switches, "min_switches",
                        _switches_with("empty_sequence before empty_source_set"))
    tally = checks._C5Tally()
    empty = switches.SourceIndex({}, {})
    checks._c5_judge(tally, (), True, True, empty, empty, brute.Sources([]), ["case"])
    assert not tally.passed("C5.5")


def test_c5_4_sees_a_pass_that_differs_from_the_oracles(run_sq, monkeypatch):
    """C5.4 compares with CHK X_brute_cuts and REF min_switches_dp: a pass whose closed value
    is one too high fails C5.4 (and C5.2)."""
    from parta import switches
    real = switches.min_switches

    def high(words, index, open_start=False, open_end=False):
        got = real(words, index, open_start, open_end)
        if got["defined"] and not open_start and not open_end:
            return dict(got, value=got["value"] + 1)
        return got
    monkeypatch.setattr(switches, "min_switches", high)
    assert {"C5.2", "C5.4"} <= _c5_failing(_c5_small(run_sq))


def test_c5_fixtures_see_wrong_values(run, fixtures):
    groups = copy.deepcopy(fixtures["groups"])
    c5_1, other, ev = checks._c5_fixtures(run, groups)
    assert c5_1 == [] and other == [] and ev["counted"]["X objects"] == 35
    t = groups["tiny"]["items"]
    t["X"]["cases"]["i_love_my_closed"]["result"]["runs"][0]["holders"].pop()
    t["X"]["cases"]["i_love_zebra"]["result"]["missing"] = ["zebra", "zz"]
    t["ledgers"]["replies"]["start_i_love_my_dog_tau_1"]["X_seed"]["exact_searches"]["best_path"] = 1
    groups["guard_cuts"]["items"]["start_maxlen_4"]["X_seed"]["closed_value"] = 0
    groups["mixed"]["items"]["X_over_seed_only"]["source_set"] = "seed and partner:human lines"
    groups["guard_cuts"]["items"]["a_b_a_tau_1_maxlen_4"]["enumeration"]["outcomes"][0]["X"] = 7
    t["enumerations"]["rows"][0]["outcomes"][0]["X"] = 7
    groups["edge_cases"]["items"]["unknown_word"]["see"] = "groups.tiny.items.X.cases.nothing"
    groups["generators"]["items"]["c5_extras"]["walk_maxlen"] = 7
    c5_1, other, _ev = checks._c5_fixtures(run, groups)
    assert c5_1 == ["tiny.X.cases.i_love_my_closed: result",
                    "tiny.X.cases.i_love_zebra: result",
                    "mixed.X_over_seed_only: source_set",
                    "guard_cuts.start_maxlen_4.X_seed: closed_value",
                    "guard_cuts.a_b_a_tau_1_maxlen_4 seed None tau 1/1 maxlen 4: X of a"]
    assert other == ["tiny.ledgers.replies.start_i_love_my_dog_tau_1.X_seed: exact_searches",
                     "tiny.enumerations seed None tau 0/1 maxlen 40: X of i like green tea",
                     "edge_cases.unknown_word: the case it points to",
                     "generators.c5_extras: walk_maxlen differs from PREREG C5"]


def test_c5_1_holds_the_values_the_clause_writes_out(run, monkeypatch, fixtures):
    """C5.1 writes values out itself: a pass that is wrong on them fails C5.1 by the clause,
    whatever the fixture says."""
    from parta import switches
    real = switches.min_switches

    def wrong(words, index, open_start=False, open_end=False):
        got = real(words, index, open_start, open_end)
        if got["defined"] and (open_start or open_end):
            return dict(got, value=got["value"] + 1)
        if not got["defined"] and got["reason"] == "empty_source_set":
            return dict(got, reason="missing_symbols")
        return got
    monkeypatch.setattr(switches, "min_switches", wrong)
    _c5_1, _other, ev = checks._c5_fixtures(run, copy.deepcopy(fixtures["groups"]))
    assert ev["C5.1 clause values that fail"] == [
        "i love my: 0 with the forward end open",
        "an empty source set: undefined (empty_source_set)",
        "a b c d cut forward: 0", "b c d e f cut at both ends: 0", "the cut reply a b a b: 1"]


# ================================================================================ C7
C7_ALL = ("C7.1", "C7.2", "C7.3", "C7.4", "C7.5", "C7.6", "C7.7", "C7.fixtures")
C7_SMALL = (("W", 5, 40), ("WC", 5, 3))


@pytest.fixture(scope="module")
def c7_result(run_sq):
    return checks.c7(run_sq)


@pytest.mark.parametrize("part", C7_ALL)
def test_c7_part(c7_result, part):
    assert c7_result["parts"][part] is True


def test_c7(c7_result):
    """C7 exactly as scripts/run_checks.py will call it. Built in full: nothing waits."""
    res = c7_result
    assert res["pass"] is True and res["check"] == "C7" and res["base"] == "dev-20261119"
    assert tuple(res["parts"]) == C7_ALL and res["waiting"] == []
    assert res["inputs"] == checks.C7_INPUTS == {
        "TINY8": 1, "GENTEXT": 300, "S": 1, "Q": 1, "W walks": 12000, "WC walks": 2400,
        "FX12 cases": 11, "FX8 cut cases": 2}
    assert res["inputs_as_registered"] is True and res["fixture_values_that_differ"] == []
    assert json.loads(json.dumps(res)) == res and res["true_by_construction"] == []
    assert res["lead_added_conditions"] == checks.C7_LEAD_ADDED and len(checks.C7_LEAD_ADDED) == 2
    assert checks.C7_LEAD_ADDED[1] == checks.E4_LINE and res["input_fidelity_guards"] == checks.C7_GUARDS


def test_c7_evidence(c7_result, fixtures):
    ev = c7_result["evidence"]
    sets = ev["walk sets"]
    assert sets["walks"] == {"W S": 6000, "W Q": 6000, "WC S": 1200, "WC Q": 1200}
    assert sets["judged"] == sets["passed"] == dict.fromkeys(("C7.2", "C7.3", "C7.4", "C7.5"), 14400)
    assert sets["failed"] == [] and sets["cut replies"] > 0 and sets["from_heard items"] == 0
    for group, corpora in (("TINY8", 1), ("GENTEXT", 300), ("S", 1), ("Q", 1)):
        t = ev["C7.1"][group]
        assert t["corpora"] == t["passed"] == corpora and t["failed"] == []
        assert t["entries"]["case"] > 0 and t["entries"]["sep"] > 0
    # the boundary pairs and the empty separator at a boundary are among the entries (C7.1)
    assert all(ev["C7.1"][g]["entries"]["boundary empty separators"] > 0 for g in ev["C7.1"])
    cov = ev["gentext_coverage"]
    assert cov["corpora"] == 300 and cov["mixed_case_forms"] > 0 and cov["wordless_lines"] > 0
    assert ev["S and Q tables unchanged by the reads of C7 (S5.12)"] is True
    assert c7_result["fixture_items"]["surface"] == sorted(fixtures["groups"]["surface"]["items"])
    assert len(c7_result["fixture_items"]["surface"]) == fixtures["meta"]["counts"]["surface"] == 11
    assert ev["C7.7"]["capital_i_with_dot_forced_fallback"]["split"] == ["i", "stanbul"]


def test_c7_6_and_c7_7_write_out_the_clause(fixtures):
    """The literals of PREREG C7.6 and C7.7 in the check equal FIXTURES.json (P4.8.3)."""
    items = fixtures["groups"]["surface"]["items"]
    assert set(checks.C7_6_CLAUSE) | set(checks.C7_7_CASES) == set(items)
    for name, (text, fallbacks, from_heard) in checks.C7_6_CLAUSE.items():
        assert [items[name][k] for k in ("text", "fallbacks", "from_heard")] == [text, fallbacks, from_heard]
    g = fixtures["groups"]["guard_cuts"]["items"]
    for name, (text, fallbacks) in checks.C7_6_FX8.items():
        assert [g[name]["surface"][k] for k in ("text", "fallbacks")] == [text, fallbacks]
    assert checks.C7_ISTANBUL == "İstanbul" and checks.C7_ISTANBUL_SPLIT == ("i", "stanbul")


def _c7_failing(tally):
    return {part for part in tally["judged"] if tally["passed"][part] != tally["judged"][part]}


def test_c7_small_walk_sets_pass(run_sq):
    tabs_of = {name: checks._replay(run_sq.corpus(name)["path"]) for name in ("S", "Q")}
    tally, walks = checks._c7_walk_sets(run_sq, tabs_of, sets=C7_SMALL)
    assert _c7_failing(tally) == set() and walks["W S"] == 30 and tally["cut replies"] > 0


def _restore_with(fault):
    """parta.surface.restore with one of the mistakes S14, S4 and S22 warn about."""
    from parta import surface
    real = surface.restore

    def wrong(tabs, words, cut_fwd=False, cut_bwd=False):
        words = tuple(words)
        if fault == "the cut ends are looked up":
            text, fb, fh = real(tabs, words, False, False)
            return text, [f for f in fb if f[1] not in (0, len(words))], fh
        text, fb, fh = real(tabs, words, cut_fwd, cut_bwd)
        if fault == "no fallback listed for a cut end":
            return text, [f for f in fb if f[0] != "sep"], fh
        if fault == "the text is folded":
            return text.lower(), fb, fh
        if fault == "a boundary separator is doubled":
            return text + (text[-1:] if text and not text[-1].isalnum() else ""), fb, fh
        raise ValueError(fault)
    return wrong


@pytest.mark.parametrize("fault, failing", [
    ("the cut ends are looked up", {"C7.3", "C7.4"}),
    ("no fallback listed for a cut end", {"C7.3"}),
    ("the text is folded", {"C7.4"}),
    ("a boundary separator is doubled", {"C7.4"}),
])
def test_c7_walk_parts_see_a_wrong_restore(run_sq, monkeypatch, fault, failing):
    from parta import surface
    tabs_of = {name: checks._replay(run_sq.corpus(name)["path"]) for name in ("S", "Q")}
    monkeypatch.setattr(surface, "restore", _restore_with(fault))
    tally, _walks = checks._c7_walk_sets(run_sq, tabs_of, sets=C7_SMALL)
    assert _c7_failing(tally) == failing


def test_c7_reply_parts_one_by_one():
    raw = rawindex.Raw([("E00000000", "seed", "Hello, World!"), ("E00000001", "partner:human", "x y")])
    words = ("hello", "world")
    good = ("Hello, World!", [], [])
    assert all(checks._c7_reply(words, False, False, good, raw).values())
    got = checks._c7_reply(words, False, False, ("Hello, World", [["sep", 2]], []), raw)
    assert [p for p, ok in got.items() if not ok] == ["C7.3", "C7.4"]
    got = checks._c7_reply(words, True, False, ("Hello, World", [["sep", 2]], []), raw)
    assert all(got.values())                                   # the forward end was cut
    got = checks._c7_reply(words, False, False, ("Hello, World!", [], [["case", 1]]), raw)
    assert [p for p, ok in got.items() if not ok] == ["C7.3"]
    got = checks._c7_reply(words, False, False, ("HelloWorld!", [], []), raw)
    assert [p for p, ok in got.items() if not ok] == ["C7.4", "C7.5"]
    # C7.2 against RAW of the seed lines: a word or a pair only heard is not enough
    got = checks._c7_reply(("x", "y"), False, False, ("x y", [], []), raw)
    assert got["C7.2"] is False


def test_c7_1_sees_a_wrong_surface_table(monkeypatch):
    """S4.9 and S4.8 mistakes in the tables: first seen kept as the latest place; the empty
    boundary separator dropped; a separator stored under the wrong pair."""
    lines = with_ids([("seed", "Hal, hal"), ("seed", "hal HAL."), ("partner:human", "  hal!"),
                      ("seed", "x")])
    tabs = tables_of([(cls, text) for _lid, cls, text in lines])
    assert checks._c7_surface_tables(tabs, lines)[0] is True
    real_note = tables._note

    def latest(entries, key, lid, index):
        entry = entries.get(key)
        if entry is None:
            entries[key] = [1, lid, index]
        else:
            entry[:] = [entry[0] + 1, lid, index]
    monkeypatch.setattr(tables, "_note", latest)
    assert checks._c7_surface_tables(tables_of([(c, t) for _l, c, t in lines]), lines)[0] is False

    def no_empty(entries, key, lid, index):
        if key != "":
            real_note(entries, key, lid, index)
    monkeypatch.setattr(tables, "_note", no_empty)
    assert checks._c7_surface_tables(tables_of([(c, t) for _l, c, t in lines]), lines)[0] is False
    monkeypatch.undo()
    tabs = tables_of([(cls, text) for _lid, cls, text in lines])
    voice = tabs.by_class["seed"]
    pair = sorted(voice.sep)[0]
    voice.sep[(pair[1], pair[0])] = voice.sep.pop(pair)
    assert checks._c7_surface_tables(tabs, lines)[0] is False


@pytest.mark.parametrize("fault, failing", [
    ("a tie goes to the latest", {"C7.6"}),
    ("heard first", {"C7.6"}),
    ("counts added across classes", {"C7.6"}),
    ("the fallback word is capitalised", {"C7.6", "C7.7"}),
])
def test_c7_6_and_c7_7_see_a_wrong_choice(run, monkeypatch, fault, failing):
    from parta import surface
    real_choose, real_lookup = surface._choose, surface._lookup

    def choose(entry):
        return max(entry.items(), key=lambda kv: (kv[1][0], kv[1][1], kv[1][2]))[0]

    def heard_first(voice, heard, key):
        got, by_voice = real_lookup(heard, voice, key)     # heard looked up first
        return got, got is not None and not by_voice

    def added(voice, heard, key):
        both = {}
        for table in (voice, heard):
            for item, (count, lid, index) in table.get(key, {}).items():
                old = both.get(item)
                both[item] = ([count, lid, index] if old is None else
                              [old[0] + count] + min([old[1], old[2]], [lid, index]))
        return (real_choose(both), key not in voice) if both else (None, False)

    groups = checks.fixtures()["groups"]
    out, _counts, _ev = checks._c7_fixtures(run, groups)
    assert out == {"C7.6": [], "C7.7": [], "C7.fixtures": []}
    if fault == "a tie goes to the latest":
        monkeypatch.setattr(surface, "_choose", choose)
    elif fault == "heard first":
        monkeypatch.setattr(surface, "_lookup", heard_first)
    elif fault == "counts added across classes":
        monkeypatch.setattr(surface, "_lookup", added)
    else:
        real = surface.restore

        def capital(tabs, words, cut_fwd=False, cut_bwd=False):
            text, fb, fh = real(tabs, words, cut_fwd, cut_bwd)
            return (text.capitalize() if ["case", 1] in fb else text), fb, fh
        monkeypatch.setattr(surface, "restore", capital)
    out, _counts, _ev = checks._c7_fixtures(run, groups)
    assert {part for part, wrong in out.items() if wrong} == failing


def test_c7_fixture_values_count_under_the_part_that_names_them(run, fixtures):
    """Ruling C3 (as worded; D4): a value C7.6 or C7.7 names counts there only; the surface
    of the cut reply a b a b (named by C8.7, not by a C7 part) counts under C7.fixtures."""
    groups = copy.deepcopy(fixtures["groups"])
    groups["surface"]["items"]["tie_goes_to_first_seen"]["case_rows"][0][3] = 2
    groups["surface"]["items"]["capital_i_with_dot_round_trip"]["intake_of_text"] = ["i"]
    groups["guard_cuts"]["items"]["a_b_a_tau_1_maxlen_4"]["a_b_a_b_cut"]["surface"]["fallbacks"] = []
    out, counts, _ev = checks._c7_fixtures(run, groups)
    assert out == {
        "C7.6": ["surface.tie_goes_to_first_seen: case_rows"],
        "C7.7": ["surface.capital_i_with_dot_round_trip: intake_of_text"],
        "C7.fixtures": ["guard_cuts.a_b_a_tau_1_maxlen_4.a_b_a_b_cut.surface: fallbacks"]}
    assert counts == {"FX12 cases": 11, "FX8 cut cases": 2}
    groups = copy.deepcopy(fixtures["groups"])
    groups["guard_cuts"]["items"]["seed_d_maxlen_2"]["surface"]["text"] = "b c d e f "
    out, _counts, _ev = checks._c7_fixtures(run, groups)
    assert out["C7.6"] == ["guard_cuts.seed_d_maxlen_2.surface: text"]


# ================================================================================ C6
C6_ALL = ("C6.1", "C6.2", "C6.3", "C6.4", "C6.5", "C6.5b", "C6.6", "C6.7", "C6.8")


@pytest.fixture(scope="module")
def c6_result(run_sq):
    """C6 exactly as scripts/run_checks.py calls it. C6.7 starts the three children of
    scripts/child_determinism.py here, once in the session: the only process launches of a
    pytest run (C10.2 is judged on them below)."""
    return checks.c6(run_sq)


@pytest.mark.parametrize("part", C6_ALL)
def test_c6_part(c6_result, part):
    assert c6_result["parts"][part] is True


def test_c6_passes_with_every_part_built(c6_result):
    assert tuple(c6_result["parts"]) == C6_ALL and c6_result["waiting"] == []
    assert checks.C6_WAITING == ()
    assert c6_result["pass"] is True
    assert json.loads(json.dumps(c6_result)) == c6_result
    assert c6_result["fixture_items"] == {
        "canonical_bytes": ["one_line_Yes", "tiny_eight_lines", "tiny_four_replies"],
        "c6_session": ["child_c", "prefixes_b", "session_a", "requirement_on_the_cue_file"]}
    assert "fixture_items_waiting" not in c6_result


def test_c6_7_evidence(c6_result, run_sq):
    """C6.7 as written: three complete reports, A and B with different hash seeds and the
    same twelve values, the main process's own hashes and replay, C's replies differ."""
    ev = c6_result["evidence"]["C6.7"]
    assert ev["parts"] == {"1": True, "2": True, "3": True, "4": True}
    assert ev["complete reports"] is True
    kids = ev["children"]
    assert sorted(kids) == ["A", "B", "C"]
    assert {name: kids[name]["run_seed"] for name in kids} == {
        "A": "dev-20261119|C6c", "B": "dev-20261119|C6c", "C": "dev-20261119|C6c-other"}
    for name in kids:
        argv = kids[name]["argv"]
        assert argv[:5] == [checks.isolation.EXECUTABLE, "-I", "-B", "-X", "utf8"]
        assert argv[5] == str(paths.HERE / "scripts" / "child_determinism.py")
        assert argv[6] == kids[name]["run_seed"] and kids[name]["returncode"] == 0
        assert paths.is_under(argv[7], run_sq.dir)
    assert ev["hash_a"]["A"] != ev["hash_a"]["B"]
    assert ev["steps per tau"] == {name: {"0/1": 500, "1/2": 500, "1/1": 500} for name in kids}
    assert ev["child script (FX16 child_c, read)"]["cue_rows_needed"] == [0, 499]
    assert len(ev["hashed and replayed by the main process"]) == 6
    assert ev["values"]["A"] == ev["values"]["B"]
    assert all(ev["values"]["C"][t]["replies"] != ev["values"]["A"][t]["replies"]
               for t in ("0/1", "1/2", "1/1"))
    assert ev["true_by_construction"]["C ledger differs from A's at every tau"] is True
    assert sorted(run_sq.children) == ["A", "B", "C"]
    assert all(child["complete"] for child in run_sq.children.values())


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _fake_children(tmp_path):
    """Three children made by hand (no process): real log and ledger files at each tau in
    each child's folder, and reports that match them. A and B agree in every value; C's
    replies and ledgers differ (C6.7)."""
    children = {}
    for name, suffix in checks.C6_7_CHILDREN:
        folder = tmp_path / ("child_" + name)
        taus = {}
        for tau in checks.C6_7_TAUS:
            here = folder / ("tau_" + tau.replace("/", "_"))
            here.mkdir(parents=True)
            path, live = checks._small_log(here, "log", [("seed", "i love my dog"),
                                                         ("partner:human", "do you " + tau)])
            ledger = here / "ledger.jsonl"
            ledger.write_bytes(('{"seed":"%s","tau":"%s"}\n' % (suffix, tau)).encode("utf-8"))
            taus[tau] = {"log": _sha(path.read_bytes()),
                         "tables": _sha(tables.canonical_bytes(live.tables)),
                         "ledger": _sha(ledger.read_bytes()),
                         "replies": _sha(("replies " + suffix + tau).encode("utf-8")),
                         "steps": 500}
        report = {"hash_a": {"A": 11, "B": 22, "C": 33}[name], "taus": taus, "error": None,
                  "audit": {}, "first_modules": [], "later_modules": [], "interpreter": {}}
        children[name] = {"run_seed": "x" + suffix, "folder": str(folder), "argv": [],
                          "returncode": 0, "report": report,
                          "complete": checks._c6_7_complete(report), "stderr_tail": ""}
    return children


def _c6_7_parts(children):
    return checks._c6_7(None, children)[0]


C6_7_FAULTS = {
    "A and B with the same hash seed": ({"1"}, lambda k: k["B"]["report"].update(hash_a=11)),
    "B's replies differ": ({"2"}, lambda k: k["B"]["report"]["taus"]["1/2"].update(replies="0" * 64)),
    "A and B report a log hash the main process does not get": (
        {"3"}, lambda k: [k[n]["report"]["taus"]["0/1"].update(log="0" * 64) for n in "AB"]),
    "A and B report a table hash the replay does not give": (
        {"3"}, lambda k: [k[n]["report"]["taus"]["1/1"].update(tables="0" * 64) for n in "AB"]),
    "A and B report a ledger hash the main process does not get": (
        {"3"}, lambda k: [k[n]["report"]["taus"]["1/2"].update(ledger="0" * 64) for n in "AB"]),
    "C uses A's seed (its replies equal A's)": (
        {"4"}, lambda k: [k["C"]["report"]["taus"][t].update(
            replies=k["A"]["report"]["taus"][t]["replies"]) for t in checks.C6_7_TAUS]),
}


def test_c6_7_parts_on_children_made_by_hand(tmp_path):
    assert _c6_7_parts(_fake_children(tmp_path)) == {"1": True, "2": True, "3": True, "4": True}


@pytest.mark.parametrize("fault", sorted(C6_7_FAULTS))
def test_c6_7_parts_see_each_fault(tmp_path, fault):
    failing, change = C6_7_FAULTS[fault]
    kids = _fake_children(tmp_path)
    change(kids)
    got = _c6_7_parts(kids)
    assert {part for part, ok in got.items() if not ok} == failing


def test_c6_7_needs_three_complete_reports(tmp_path):
    """P8.12: a child that did not report, or reported an error, leaves C6.7 failing."""
    kids = _fake_children(tmp_path)
    del kids["C"]
    assert set(_c6_7_parts(kids).values()) == {False}
    kids = _fake_children(tmp_path / "again")
    kids["A"]["report"]["error"] = "Traceback ..."
    kids["A"]["complete"] = checks._c6_7_complete(kids["A"]["report"])
    assert kids["A"]["complete"] is False and set(_c6_7_parts(kids).values()) == {False}
    for broken in (None, {}, {"taus": {}}, dict(kids["B"]["report"], hash_a="11")):
        assert checks._c6_7_complete(broken) is False


def test_c6_7_starts_three_children_with_pipes_and_never_devnull(tmp_path, monkeypatch):
    """C6.7 and C10.2: three launches of the pinned interpreter with the house flags and
    scripts/child_determinism.py, output to pipes. A stand-in for Popen records the calls,
    so no process is started here."""
    import subprocess
    calls = []

    class Recorder:
        returncode = 1

        def __init__(self, argv, **kwargs):
            calls.append((argv, kwargs))

        def communicate(self):
            return b"not json", b"stand-in"
    monkeypatch.setattr(subprocess, "Popen", Recorder)
    run = checks.Run(paths.new_run_dir("c6_7_start", root=tmp_path))
    started = checks._c6_7_start(run)
    assert sorted(started) == ["A", "B", "C"] and len(calls) == 3
    for (argv, kwargs), (name, suffix) in zip(calls, checks.C6_7_CHILDREN):
        assert kwargs["stdout"] is subprocess.PIPE and kwargs["stderr"] is subprocess.PIPE
        assert subprocess.DEVNULL not in kwargs.values() and "stdin" not in kwargs
        assert argv == checks._c6_7_argv(checks.DEV_SEED + suffix, started[name][1])
        assert checks._c10_launch_ok(["subprocess.Popen", None, argv]) is True
        # on Windows the audit event carries one command line (subprocess.list2cmdline)
        line = subprocess.list2cmdline(argv)
        assert checks._c10_split(line) == argv
        assert checks._c10_launch_ok(["subprocess.Popen", None, line]) is True
        assert checks._c10_launch_ok(["subprocess.Popen", None, line.replace(" -B", "")]) is False
    kids = checks._c6_7_collect(run, started)
    assert run.children is kids and not any(child["complete"] for child in kids.values())


def test_c6_7_waits_for_every_child_even_with_a_stream_that_is_not_a_pipe(tmp_path):
    """_c6_7_collect reads None for a stream that is not a pipe (slice 11 fault C3: a child
    started with stderr=DEVNULL made it raise before the other children were waited for)."""
    waited = []

    class Done:
        returncode = 0

        def __init__(self, name):
            self.name = name

        def communicate(self):
            waited.append(self.name)
            return None, None
    run = checks.Run(paths.new_run_dir("c6_7_none", root=tmp_path))
    started = {name: (Done(name), tmp_path, "s", []) for name in "ABC"}
    kids = checks._c6_7_collect(run, started)
    assert waited == ["A", "B", "C"] and not any(k["complete"] for k in kids.values())


def test_a_note_counts_as_compared_when_a_check_has_read_it(fixtures):
    """PREREG P4.8.3 and the lead's ruling of 2026-11-26: the two notes C1, C2, C5 and C3
    read are loaded from FIXTURES.json and listed."""
    for (group, item), what in ((checks.QUERY_STREAMS_NOTE, "x"), (checks.MODE_NONE_NOTE, "y")):
        notes, items = checks._notes_read(group, item, what)
        assert items == [item]
        assert notes[group + "." + item]["text"] == fixtures["groups"][group]["items"][item]["text"]


# ================================================================================ C10
C10_UNDER_PYTEST = {"C10.1": True, "C10.2": True, "C10.3": None, "C10.4": None,
                    "C10.5": True, "C10.6": True, "C10.7": True}


@pytest.fixture(scope="module")
def c10_result(c6_result, run_sq, audit_state):
    """C10 as pytest runs it: after C6.7 has run in this session, on the hook of
    tests/conftest.py, with no first-statement record (module audit skipped)."""
    return checks.c10(run_sq, audit_state)


def test_c10_under_pytest(c10_result):
    res = c10_result
    assert res["parts"] == C10_UNDER_PYTEST and res["pass"] is True and res["check"] == "C10"
    assert "C10.3: module audit skipped under pytest" in res["not_judged"]
    assert "C10.4: module audit skipped under pytest" in res["not_judged"]
    assert res["evidence"]["module audit"] == checks.C10_PYTEST_SENTENCE == (
        "module audit skipped under pytest")
    assert res["void_parts"] == ["C10.1", "C10.2", "C10.3", "C10.4"]
    assert res["fail_parts"] == ["C10.5", "C10.6", "C10.7"]
    assert json.loads(json.dumps(res)) == res


def test_c10_evidence_under_pytest(c10_result):
    ev = c10_result["evidence"]
    assert ev["C10.2"]["main process events"] == 3 and ev["C10.2"]["launches of C6.7"] == [True] * 3
    assert ev["C10.2"]["children with no process event"] == dict.fromkeys("ABC", True)
    assert ev["C10.1"] == {"main": True, "children": dict.fromkeys("ABC", True)}
    assert ev["C10.5"]["files"] >= 27 and ev["C10.5"]["bad imports"] == []
    assert ev["C10.6"]["imports from parta"] == {
        "tests/brute.py": ["parta.symbols"],
        "tests/rawindex.py": ["parta.symbols", "parta.vendor.load"]}
    assert sorted(ev["C10.7"]["files"]) == [
        "scripts/build_pool_sample.py", "scripts/child_determinism.py",
        "scripts/fixtures_build.py", "scripts/run_checks.py", "scripts/run_readouts.py",
        "scripts/vendor_copy.py"]


def _audit(**counts):
    state = {name: {"count": 0, "first": []} for name in (
        "write_open_outside", "file_change_outside", "socket", "process", "hook_errors")}
    state["events_seen"] = 1
    for name, count in counts.items():
        state[name]["count"] = count
    return state


def _launches(n=3):
    audit = _audit(process=n)
    audit["process"]["first"] = [["subprocess.Popen", None, checks._c6_7_argv("s", "f")]] * n
    return audit


def _reported(**child_counts):
    """Three children that reported, each with the audit counts given (default 0)."""
    import types
    kids = {}
    for name in "ABC":
        report = {"audit": _audit(**child_counts.get(name, {})), "first_modules": [],
                  "later_modules": []}
        kids[name] = {"report": report, "complete": True}
    return types.SimpleNamespace(children=kids, base=checks.DEV_SEED)


@pytest.mark.parametrize("main, kids, part", [
    (_launches(), {}, None),
    (dict(_launches(), write_open_outside={"count": 1, "first": [["open", "\\\\.\\nul"]]}), {}, "C10.1"),
    (dict(_launches(), file_change_outside={"count": 1, "first": []}), {}, "C10.1"),
    (dict(_launches(), socket={"count": 1, "first": []}), {}, "C10.1"),
    (_launches(), {"B": {"socket": 1}}, "C10.1"),
    (_launches(), {"C": {"write_open_outside": 2}}, "C10.1"),
    (_launches(4), {}, "C10.2"),
    (_launches(2), {}, "C10.2"),
    (_launches(), {"A": {"process": 1}}, "C10.2"),
])
def test_c10_1_and_c10_2_see_events(main, kids, part):
    got = checks.c10(_reported(**kids), main)
    failing = {p for p, ok in got["parts"].items() if ok is False}
    assert failing == (set() if part is None else {part})


def test_c10_2_judges_each_launch():
    for argv in (["C:/other/python.exe", "-I", "-B", "-X", "utf8", "x"],
                 [checks.isolation.EXECUTABLE, "-I", "-X", "utf8", "-B",
                  str(paths.HERE / "scripts" / "child_determinism.py")],
                 [checks.isolation.EXECUTABLE, "-I", "-B", "-X", "utf8",
                  str(paths.HERE / "scripts" / "run_checks.py")]):
        audit = _launches()
        audit["process"]["first"] = audit["process"]["first"][:2] + [["subprocess.Popen", None, argv]]
        assert checks.c10(_reported(), audit)["parts"]["C10.2"] is False
    audit = _launches()
    audit["process"]["first"][2] = ["os.system", "cmd"]
    assert checks.c10(_reported(), audit)["parts"]["C10.2"] is False
    assert checks._c10_split('"C:/a b/p.exe" -I "" x') == ["C:/a b/p.exe", "-I", "", "x"]
    import subprocess
    good = subprocess.list2cmdline(checks._c6_7_argv("dev|C6c", "C:/x y/child_A"))
    audit = _launches()
    audit["process"]["first"] = [["subprocess.Popen", None, good]] * 3        # as Windows sends it
    assert checks.c10(_reported(), audit)["parts"]["C10.2"] is True
    audit["process"]["first"][1] = ["subprocess.Popen", None, good.replace("utf8", "utf-8")]
    assert checks.c10(_reported(), audit)["parts"]["C10.2"] is False


def test_c10_without_children_under_pytest_leaves_c10_2_unjudged():
    import types
    got = checks.c10(types.SimpleNamespace(children=None, base=checks.DEV_SEED), _audit())
    assert got["parts"]["C10.2"] is None and got["parts"]["C10.1"] is True
    assert "C10.2: judged only in a pytest run that also ran C6.7" in got["not_judged"]


def test_c10_3_judges_the_start_up_modules_of_main_and_children():
    site = checks.isolation.SITE
    good = [["sys", None, []], ["_distutils_hack", site + "\\_distutils_hack\\__init__.py", []],
            ["pywin32_bootstrap", site + "\\win32\\lib\\pywin32_bootstrap.py", []],
            ["pywin32_system32", None, [site + "\\pywin32_system32"]]]
    run = _reported()
    for child in run.children.values():
        child["report"]["first_modules"] = good
    got = checks.c10(run, _launches(), first_modules=good)
    assert got["parts"]["C10.3"] is True
    assert got["evidence"]["C10.3"]["from site-packages"]["main"] == sorted(
        checks.isolation.STARTUP_FROM_SITE)
    extra = good + [["coloredlogs", site + "\\coloredlogs\\__init__.py", []]]
    assert checks.c10(run, _launches(), first_modules=extra)["parts"]["C10.3"] is False
    run.children["B"]["report"]["first_modules"] = good[:2]
    assert checks.c10(run, _launches(), first_modules=good)["parts"]["C10.3"] is False


def test_c10_4_classes_of_later_modules():
    iso = checks.isolation
    later = [["json", iso.PREFIX + "\\Lib\\json\\__init__.py", [iso.PREFIX + "\\Lib\\json"], "x"],
             ["_hashlib", iso.PREFIX + "\\DLLs\\_hashlib.pyd", [], "x"],
             ["_sha1", None, [], "built-in"], ["zipimport", None, [], "frozen"],
             ["typing.io", None, [], None], ["typing.re", None, [], None],
             ["parta.walk", str(paths.HERE / "parta" / "walk.py"), [], "x"],
             ["pytest", iso.SITE + "\\pytest\\__init__.py", [], "x"],
             ["elsewhere", "C:\\other\\elsewhere.py", [], "x"]]
    got = iso.later_judged(later, str(paths.HERE))
    assert got == {"json": "standard library", "_hashlib": "standard library",
                   "_sha1": "built-in or frozen", "zipimport": "built-in or frozen",
                   "typing.io": "typing entry", "typing.re": "typing entry",
                   "parta.walk": "the folder", "pytest": "outside", "elsewhere": "outside"}
    # a typing entry that has a file is a module like any other
    assert iso.later_judged([["typing.io", "C:\\other\\io.py", [], "x"]], str(paths.HERE)) == {
        "typing.io": "outside"}


def _tree(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return str(root)


def test_c10_5_scan_sees_each_rule(tmp_path):
    iso = checks.isolation
    ok = {"parta/__init__.py": "", "parta/a.py": "import json\nfrom collections import abc\n"
          "from . import b\nfrom parta.vendor import load\n",
          "parta/checks.py": "import subprocess\nimport ast\nfrom tests import brute\n",
          "parta/vendor/identity_prior/letter_prior.py": "from alphabet import ALPHABET\n",
          "scripts/s.py": "import sys\n"}
    got = iso.scan_package(_tree(tmp_path / "ok", ok))
    assert (got["part 1"], got["part 2"], got["part 3"]) == (True, True, True)
    for change, parts in (
            ({"parta/a.py": "import random\n"}, (False, False, True)),
            ({"parta/a.py": "def f():\n    import time\n"}, (False, False, True)),
            ({"parta/a.py": "from datetime import datetime\n"}, (False, False, True)),
            ({"parta/a.py": "import urllib.request\n"}, (False, False, True)),
            ({"parta/a.py": "import subprocess\n"}, (False, True, True)),
            ({"parta/a.py": "from alphabet import ALPHABET\n"}, (False, True, True)),
            ({"parta/a.py": "x = input()\n"}, (True, True, False)),
            ({"scripts/s.py": "import sys\ndata = sys.stdin.read()\n"}, (True, True, False))):
        root = _tree(tmp_path / str(len(list(tmp_path.iterdir()))), dict(ok, **change))
        got = iso.scan_package(root)
        assert (got["part 1"], got["part 2"], got["part 3"]) == parts, change


def test_c10_6_scan_sees_a_helper_that_imports_what_it_checks(tmp_path):
    iso = checks.isolation
    ok = {"tests/brute.py": "import itertools\nfrom parta import symbols\n",
          "tests/rawindex.py": "from parta import symbols\nfrom parta.vendor import load\n"
                               "from parta.vendor.load import x\n"}
    assert iso.scan_independence(_tree(tmp_path / "ok", ok))["ok"] is True
    for change in ({"tests/brute.py": "from parta import walk\n"},
                   {"tests/rawindex.py": "import parta.tables\n"},
                   {"tests/rawindex.py": "from parta.switches import min_switches\n"},
                   {"tests/brute.py": "import parta\n"}):
        root = _tree(tmp_path / str(len(list(tmp_path.iterdir()))), dict(ok, **change))
        assert iso.scan_independence(root)["ok"] is False, change


def test_c10_7_scan_sees_a_wrong_order(tmp_path):
    iso = checks.isolation
    head = "import os\nimport sys\nROOT = os.getcwd()\n"
    ok = {"freeze.py": "", "parta/__init__.py": "", "scripts/copy_oracles_0a.py": "import json\n",
          "scripts/s.py": head + "if ROOT not in sys.path:\n    sys.path.insert(0, ROOT)\n"
                          "import freeze\nfrom parta import checks\n"
                          "def f():\n    import json\n"}
    assert iso.scan_scripts(_tree(tmp_path / "ok", ok))["ok"] is True
    for text in (head + "import freeze\nsys.path.insert(0, ROOT)\n",        # folder before insert
                 head + "sys.path.insert(0, ROOT)\nimport json\nimport freeze\n",  # stdlib after
                 head + "import freeze\n",                                  # no insert
                 head + "sys.path.append(ROOT)\nimport freeze\n",          # not at the front
                 head + "sys.path.insert(1, ROOT)\nimport freeze\n"):
        root = _tree(tmp_path / str(len(list(tmp_path.iterdir()))), dict(ok, **{"scripts/s.py": text}))
        assert iso.scan_scripts(root)["ok"] is False, text


def test_c6_lists_its_lead_added_conditions_and_input_fidelity_guards(c6_result):
    """Lead's rulings E3 and E4: C6 names its input-fidelity guards (C6.4's prefix list and
    event count) and the class line in its lead-added conditions."""
    assert c6_result["lead_added_conditions"] == checks.C6_LEAD_ADDED == [checks.E4_LINE]
    guards = c6_result["input_fidelity_guards"]
    assert guards == checks.C6_GUARDS and len(guards) == 2
    assert "C6_4_PREFIXES" in guards[0] and "n_c + 2" in guards[1]


def test_c6_session_evidence(c6_result, fixtures):
    ev = c6_result["evidence"]
    assert fixtures["groups"]["c6_session"]["items"]["prefixes_b"]["event_counts"] == [
        349, 350, 439, 620, 798]                                         # C6.4 as written
    assert ev["C6.4"]["D1"]["prefixes"] == dict.fromkeys(["349", "350", "439", "620", "798"], True)
    assert {name: ev["C6.4"][name]["events"] for name in ("D1", "D2", "D3", "D4")} == {
        "D1": 799, "D2": 469, "D3": 409, "D4": 7780 + 80}
    assert ev["C6.5b"]["steps by kind"] == {"partner:human with words": 200, "partner:llm": 20,
                                            "wordless": 5}
    assert sorted(ev["C6.5"]) == ["350", "620", "798"]
    assert all(ev["C6.6"][name]["actors_that_differ"] == [] for name in ("D1", "D2", "D3", "D4"))
    assert ev["D1 entries equal the rule of P4.6.4 (read-out, no pass rule)"] is True
    assert ev["sessions"]["D3"] == {"entries": 30, "run_seed": "dev-20261119|D3"}


SMALL_D1 = {"D1": ("c6a", "T", None, (1, 2), "input_word", 40)}
SMALL_D1_SCRIPT = [("do you like dogs", "partner:human", "c6a", 0), ("...", "partner:human", "c6a", 1),
                   ("my cat", "partner:llm", "c6a", 2), ("i love tea", "partner:human", "c6a", 3)]


def _small_c6(run_sq, tmp_path, monkeypatch):
    small = _small_run(run_sq, tmp_path, monkeypatch, spec=SMALL_D1,
                       script=lambda name, cues: list(SMALL_D1_SCRIPT))
    monkeypatch.setattr(checks, "C6_4_PREFIXES", (4, 5, 7, 11))
    monkeypatch.setattr(checks, "C6_5_UNANSWERED", {5: 0, 11: 3})
    return {"C6.4": checks._c6_4(small, (4, 5, 7, 11))[0], "C6.5": checks._c6_5(small)[0],
            "C6.5b": checks._c6_5b(small)[0], "C6.6": checks._c6_6(small)[0]}


@pytest.mark.parametrize("fault, failing", [
    (None, set()),
    ("the actor of a self line is mercy (F15)", {"C6.6"}),
    ("the partner line is learned before the reply", {"C6.5"}),
    ("a partner:llm line is learned at its reply", {"C6.4", "C6.5b"}),
])
def test_c6_session_parts_on_a_small_d1(run_sq, tmp_path, monkeypatch, fault, failing):
    from parta import driver
    if fault and fault.startswith("the actor"):
        monkeypatch.setattr(log_mod, "ACTOR", dict(log_mod.ACTOR, self="mercy"))
    elif fault and fault.startswith("the partner line is learned"):
        monkeypatch.setattr(driver, "PARTNER_LEARN", dict(driver.PARTNER_LEARN, **{"partner:human": "now"}))
    elif fault:
        real_step = driver.scripted_step

        def step(log, replayer, entry, cfg, ledger_path):
            rec = real_step(log, replayer, entry, cfg, ledger_path)
            if entry[1] == "partner:llm":   # a driver with learning code of its own (S16.8)
                tables.learn_line(replayer.tables, rec["answers"], "partner:human", entry[0])
            return rec
        monkeypatch.setattr(driver, "scripted_step", step)
    got = _small_c6(run_sq, tmp_path, monkeypatch)
    assert {part for part, ok in got.items() if not ok} == failing


def test_c6_1_evidence(c6_result, fixtures):
    ev = c6_result["evidence"]["C6.1"]
    assert ev["bytes"]["one_line_Yes"] == 1068 and ev["sha256"]["one_line_Yes"] == YES_SHA
    items = fixtures["groups"]["canonical_bytes"]["items"]
    assert (items["one_line_Yes"]["bytes"], items["one_line_Yes"]["sha256"]) == (1068, YES_SHA)
    assert ev["round_trip"] == {"tiny_eight_lines": True, "S": True, "Q": True}
    assert ev["another_format_raises"] == "ValueError"
    assert ev["form_rules_broken"] == dict.fromkeys(
        ["one_line_Yes", "tiny_eight_lines", "tiny_four_replies", "S", "Q"], [])
    assert all(wrong == [] for wrong in ev["fx11_values_that_differ"].values())


def test_c6_3_evidence(c6_result, run_sq):
    ev = c6_result["evidence"]["C6.3"]
    assert [row["events"] for row in ev["S"]["prefixes"]] == [0, 1, 100, 200, 349]
    assert [row["events"] for row in ev["Q"]["prefixes"]] == [0, 1, 1000, 4000, 7780]
    assert all(row["equal"] for name in ("S", "Q") for row in ev[name]["prefixes"])
    assert ev["S"]["prefixes"][0]["bytes"] == 118 == ev["Q"]["prefixes"][0]["bytes"]
    assert ev["S"]["prefixes"][-1]["sha256"] == c6_result["evidence"]["C6.1"]["sha256"]["S"]
    assert c6_result["evidence"]["C6.8"] == {"events": 349, "kept": 348, "N": 348,
                                             "line_id_in_the_bytes": False}
    assert b"E00000100" in run_sq.corpus("S")["live"][349]   # C6.8 is not empty-handed


def test_c6_2_evidence(c6_result):
    ev = c6_result["evidence"]["C6.2"]
    assert ev["slots_equal_S6_4"] is True and len(ev["bytes_changed"]) == 14
    assert all(ev["bytes_changed"].values())
    assert {name: set(attrs) for name, attrs in checks.C6_ATTRIBUTES.items()} == {
        "Tables": {"N", "learned", "df", "said", "by_class"},
        "ClassTables": {"cls", "lines", "case", "sep", "fwd", "bwd"},
        "Tab": {"c", "src", "n"}}                                        # S6.4, typed here


def _redump(data, change, **dumps):
    obj = json.loads(data)
    change(obj)
    options = dict(sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    options.update(dumps)
    return json.dumps(obj, **options).encode("utf-8")


@pytest.mark.parametrize("change, dumps, broken", [
    (lambda o: None, {}, []),
    (lambda o: o["cells"].reverse(), {}, ["order of cells"]),
    (lambda o: o["df"].insert(0, o["df"][0]), {}, ["order of df"]),
    (lambda o: o["case"].sort(key=lambda r: r[2]), {}, ["order of case"]),
    (lambda o: o["learned"].__setitem__(0, [1, "E00000000"]), {}, ["order of learned", "learned index"]),
    (lambda o: o["totals"][0].__setitem__(4, 6.0), {}, ["float"]),
    (lambda o: o.__setitem__("N", 8.0), {}, ["float"]),
    (lambda o: o.__setitem__("extra", []), {}, ["keys"]),
    (lambda o: o.pop("said"), {}, ["keys"]),
    (lambda o: o.__setitem__("format", "parta-tables-v2"), {}, ["format"]),
    (lambda o: None, {"separators": (", ", ": ")}, ["byte form"]),
])
def test_c6_form_names_the_rule_that_is_broken(change, dumps, broken):
    data = tables.canonical_bytes(tables_of(P4_1_TINY8))
    assert checks._c6_form(_redump(data, change, **dumps)) == broken


def test_c6_form_sees_a_trailing_newline_and_keys_out_of_order():
    data = tables.canonical_bytes(tables_of(P4_1_TINY8))
    assert checks._c6_form(data + bytes([10])) == ["byte form"]    # one LF after the bytes
    obj = json.loads(data)
    unsorted = json.dumps(dict(reversed(list(obj.items()))), separators=(",", ":")).encode()
    assert unsorted != data and checks._c6_form(unsorted) == ["byte form"]


def test_c6_form_sees_escaped_non_ascii():
    data = tables.canonical_bytes(tables_of([("seed", "café")]))
    assert checks._c6_form(data) == []
    assert checks._c6_form(_redump(data, lambda o: None, ensure_ascii=True)) == ["byte form"]


def _c6_1_small(tmp_path, fixtures):
    fx11 = fixtures["groups"]["canonical_bytes"]["items"]
    small = {name: checks._small_log(tmp_path, name, checks._lines_of(item["log"]))[0]
             for name, item in fx11.items()}
    tiny = tables.canonical_bytes(tables_of(P4_1_TINY))
    return small, fx11, {"S": tiny, "Q": tiny}   # any canonical bytes stand in for S and Q here


def test_c6_1_sees_a_wrong_literal_a_lossy_round_trip_and_a_format_that_is_not_refused(
        tmp_path, fixtures, monkeypatch):
    small, fx11, big = _c6_1_small(tmp_path, fixtures)
    assert checks._c6_1(small, fx11, big)[0] is True
    for key, value, name in (("bytes", 1069, "bytes"), ("sha256", "0" * 64, "sha256"),
                             ("text", fx11["one_line_Yes"]["text"] + " ", "text")):
        other = copy.deepcopy(fx11)
        other["one_line_Yes"][key] = value
        ok, ev = checks._c6_1(small, other, big)
        assert ok is False and ev["fx11_values_that_differ"]["one_line_Yes"] == [name]
    other = copy.deepcopy(fx11)
    other["tiny_eight_lines"]["rows"]["cells"] = 157
    del other["one_line_Yes"]["object"]
    ok, ev = checks._c6_1(small, other, big)
    assert ok is False and ev["fx11_values_that_differ"]["tiny_eight_lines"] == ["rows"]
    assert checks._c6_1(small, {k: v for k, v in fx11.items() if k != "tiny_four_replies"}, big)[0] is False

    real = tables.from_canonical

    def lossy(data):
        tabs = real(data)
        tabs.learned.reverse()
        return tabs

    monkeypatch.setattr(tables, "from_canonical", lossy)
    ok, ev = checks._c6_1(small, fx11, big)
    assert ok is False and ev["round_trip"] == {"tiny_eight_lines": False, "S": False, "Q": False}
    monkeypatch.setattr(tables, "from_canonical", lambda data: real(
        data.replace(b"parta-tables-v2", b"parta-tables-v1")))
    ok, ev = checks._c6_1(small, fx11, big)
    assert ok is False and ev["another_format_raises"] == "NoneType"
    assert all(ev["round_trip"].values())


@pytest.mark.parametrize("key, attribute", [("N", "Tables.N"), ("said", "Tables.said"),
                                            ("df", "Tables.df"), ("sep", "ClassTables.sep")])
def test_c6_2_names_an_attribute_the_bytes_do_not_cover(monkeypatch, key, attribute):
    tabs = tables_of(P4_1_TINY8)
    assert checks._c6_2(tabs)[0] is True
    real = tables.canonical_bytes
    monkeypatch.setattr(tables, "canonical_bytes",
                        lambda t: _redump(real(t), lambda o: o.__setitem__(key, 0)))
    ok, ev = checks._c6_2(tabs)
    assert ok is False
    assert [name for name, changed in ev["bytes_changed"].items() if not changed] == [attribute]


def test_c6_2_sees_an_attribute_that_s6_4_does_not_list(monkeypatch):
    tabs = tables_of(P4_1_TINY8)
    monkeypatch.setattr(checks, "C6_ATTRIBUTES", dict(checks.C6_ATTRIBUTES, Tab=("c", "src")))
    ok, ev = checks._c6_2(tabs)
    assert ok is False and ev["slots_equal_S6_4"] is False
    monkeypatch.setattr(checks, "C6_ATTRIBUTES", dict(checks.C6_ATTRIBUTES, Tab=("c", "src", "n", "q")))
    assert checks._c6_2(tabs)[0] is False
    monkeypatch.undo()
    # a class that gains an attribute: only the list taken from __slots__ can show it (S6.6)
    wider = type("Tab", (tables.Tab,), {"__slots__": ("c", "src", "n", "q")})
    monkeypatch.setattr(tables, "Tab", wider)
    ok, ev = checks._c6_2(tabs)
    assert ok is False and ev["slots_equal_S6_4"] is False and all(ev["bytes_changed"].values())
    assert ev["slots"]["Tab"] == ["c", "n", "q", "src"]


class _OneCorpusRun:
    """A stand-in run whose S and Q are both the given built log (for the tests of C6.3)."""

    def __init__(self, built):
        self.built = built

    def corpus(self, name):
        return self.built


def test_c6_3_and_c6_8_see_a_difference(run_s, monkeypatch):
    monkeypatch.setattr(checks, "C6_3_PREFIXES", dict(checks.C6_3_PREFIXES, Q=(0, 1, 100, 200, 349)))
    built = run_s.corpus("S")
    ok, ev, full = checks._c6_3(_OneCorpusRun(built))
    assert ok is True and full["S"] == full["Q"] == built["live"][349]
    for change in (lambda live: live.update({100: live[100] + b" "}),
                   lambda live: live.update({0: live[1]}),
                   lambda live: live.pop(200),
                   lambda live: live.update({349: live[200]})):
        live = dict(built["live"])
        change(live)
        ok, ev, _full = checks._c6_3(_OneCorpusRun(dict(built, live=live)))
        assert ok is False and ev["S"]["ok"] is False
    assert checks._c6_3(_OneCorpusRun(dict(built, events=348)))[0] is False
    # a replay that learns differently from the live tables
    real = tables.build_tables
    monkeypatch.setattr(tables, "build_tables", lambda events: real(events[1:]))
    assert checks._c6_3(_OneCorpusRun(built))[0] is False
    monkeypatch.setattr(tables, "build_tables", real)
    assert checks._c6_8(_OneCorpusRun(built))[0] is True
    monkeypatch.setattr(checks, "C6_8_LINE", "E00009999")          # no such event: nothing dropped
    assert checks._c6_8(_OneCorpusRun(built))[0] is False
    monkeypatch.setattr(checks, "C6_8_LINE", "E00000100")
    monkeypatch.setattr(checks, "C6_8_N", 349)
    assert checks._c6_8(_OneCorpusRun(built))[0] is False


def test_c6_8_needs_exactly_one_event_dropped(tmp_path):
    """A log of 100 lines has no event E00000100: nothing is dropped, although the id is
    absent; with C6_8_N set to its N the row must still fail."""
    path, _live = checks._small_log(tmp_path, "hundred", [("seed", "w%d" % i) for i in range(100)])
    short = {"path": path}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(checks, "C6_8_N", 100)
        ok, ev = checks._c6_8(_OneCorpusRun(short))
    assert ok is False and ev == {"events": 100, "kept": 100, "N": 100, "line_id_in_the_bytes": False}


# ================================================================================ C8
C8_ROWS = tuple("C8.%d" % n for n in range(1, 18))
C8_WAITING = []
# PREREG C8.16, the cases of its list that are calls of LineLog or of the run folder
C8_16_LOG_CASES = [
    "class user", "learn later", "a seed line with learn on_answer",
    "a partner:llm line with learn now", "a self line with no answers",
    "a self line with status null", "a partner:human line with answers set",
    "answers naming an event that does not exist", "answers naming a seed line",
    "a second self line answering the same partner line", "appending the text \\ud800",
    "opening a log file whose second event id is E00000005",
    "opening a log file whose kind is note", "opening a log file whose payload lacks learn",
    "opening a log file whose payload has a sixth key", "creating a run folder that exists"]
C8_16_H = "H of the TINY voice forward table with no word and both ends cut (S7.9)"
C8_16_WALK_CASES = ["maxlen 0", "maxlen -1", "tau (3, 2)", "tau (-1, 2)", "tau (1, 0)",
                    "tau (2, 4)", "tau (0, 2)", "tau 0.5", "seed mode keyword"]
C8_16_MORE_CASES = [
    "ledger_for_path on TINY from START with i love zebra at tau 1/1 (S12.10)",
    "ledger_for_path on TINY from START with i love my name at tau 0/1 (S12.10)",
    "SourceIndex given the two lines () and (a) (S13.2)",
    "permutation_test (S17.10)", "block_statistic (S17.9)"]


@pytest.fixture(scope="module")
def c8_result(run_sq):
    return checks.c8(run_sq)


@pytest.fixture()
def c8_items(fixtures):
    return fixtures["groups"]["c8_degenerate"]["items"]


@pytest.mark.parametrize("row", C8_ROWS)
def test_c8_row(c8_result, row):
    assert c8_result["parts"][row] is True


def test_c8_passes_with_every_row_built(c8_result):
    """Slice 10 built the S17.9 and S17.10 calls of C8.16: every row is a part and C8 passes."""
    assert tuple(c8_result["parts"]) == C8_ROWS and c8_result["partly"] == {}
    assert c8_result["waiting"] == C8_WAITING and c8_result["pass"] is True
    assert list(C8_ROWS) == ["C8.%d" % n for n in range(1, 18)]   # every row of the table
    assert json.loads(json.dumps(c8_result)) == c8_result
    ev = c8_result["evidence"]
    for row in C8_ROWS:
        if "tables" in ev[row]:
            assert ev[row]["tables"]["values_that_differ"] == [] == ev[row]["walks"]["values_that_differ"]
        elif "values_that_differ" in ev[row]:
            assert ev[row]["values_that_differ"] == [], row
    assert ev["C8.4"]["tables"]["forward_sources_of_a"] == [
        ["E00000000", 1], ["E00000000", 2], ["E00000000", 3]]            # PREREG C8.4, as written
    assert "waiting" not in ev["C8.16"]
    assert c8_result["fixture_items"]["c8_degenerate"] == sorted(
        checks.fixtures()["groups"]["c8_degenerate"]["items"])


def test_c8_records_and_logs_of_its_scripted_steps(c8_result):
    ev = c8_result["evidence"]
    rec = ev["C8.1"]["record"]
    assert rec["status"] == "no_voice" and rec["text"] == "" and rec["H"] is None
    assert rec["X"]["seed"]["reason"] == "empty_source_set" and rec["rng"]["draws"] == 0
    assert ev["C8.1"]["log"] == [["E00000000", "partner:human", "on_answer", None, None, "hello there"],
                                 ["E00000001", "self", "never", "E00000000", "no_voice", ""]]
    assert ev["C8.5"]["keys changed per step"] == [["said"], ["said"], ["said"]]
    assert [row[:3] for row in ev["C8.9"]["log"]] == [["E00000004", "partner:llm", "never"],
                                                      ["E00000005", "self", "never"]]
    assert [f["self"] for f in ev["C8.15"]["whole_line"]] == [False, True]
    assert ev["C8.6"]["absent_from_RAW"] == {"S": True, "Q": True}
    assert ev["C8.8"]["walks"]["exact_prob_w0_w1"] == "1/715"
    assert ev["C8.12"]["candidates"] == [["dog", 6459963230, 1]]


def test_c8_reads_the_step_inputs_that_prereg_c8_writes_out(c8_items):
    """P4.8.3: the scripts and settings of FX13 equal the literals of the C8 rows."""
    assert c8_items["empty_corpus"]["script"] == [list(checks.C8_1_PARTNER)]
    assert c8_items["empty_corpus"]["settings"] == {"maxlen": 40, "seed_mode": "input_word", "tau": [1, 1]}
    assert c8_items["partner_llm_line"]["script"] == [[checks.C8_9_PARTNER, "partner:llm"]]
    assert c8_items["partner_llm_line"]["settings"]["tau"] == [0, 1]
    assert c8_items["repeated_own_reply"]["script"] == [["no", "partner:human"], ["maybe", "partner:human"]]
    assert c8_items["repeated_own_reply"]["settings"]["tau"] == [1, 2]
    assert sorted(item["partner_text"] for key, item in c8_items["wordless_partner"].items()
                  if key.startswith("partner_")) == sorted(checks.C8_5_SCRIPT)
    assert c8_items["repeated_partner_word"]["seed"]["partner_text"] == checks.C8_12_PARTNER


def _c8_row_fails(tmp_path, call):
    ok, ev = call(paths.new_run_dir("row", root=tmp_path))
    return ok, ev


@pytest.mark.parametrize("fault, row", [
    ("the empty voice is tested by N (review 4-5, R10)", None),          # nothing catches it
    ("said takes wordless self lines (F8)", "C8.1"),
    ("the empty voice gives a text", "C8.1"),
    ("an llm line is learned at its reply", "C8.9"),
    ("whole_line.self ignores said (review 6-7, R3)", "C8.15"),
    ("a wordless partner gets a seed from the voice", "C8.5"),
])
def test_c8_step_rows_see_a_wrong_driver(tmp_path, monkeypatch, fixtures, fault, row):
    from parta import driver, ledger, walk as walk_mod
    items = fixtures["groups"]["c8_degenerate"]["items"]
    tiny = checks._lines_of(fixtures["groups"]["tiny"]["items"]["corpus"]["log"])
    rows = {
        "C8.1": lambda folder: checks._c8_1(folder, items["empty_corpus"], checks.DEV_SEED),
        "C8.5": lambda folder: checks._c8_5(folder, items["wordless_partner"], tiny, checks.DEV_SEED),
        "C8.9": lambda folder: checks._c8_9(folder, items["partner_llm_line"], tiny, checks.DEV_SEED),
        "C8.15": lambda folder: checks._c8_15(folder, items["repeated_own_reply"], checks.DEV_SEED)}
    if fault.startswith("the empty voice is tested by N"):
        real = walk_mod.walk

        def by_n(tabs, words, **kw):     # R10: `if tables.N == 0` in place of `if not voice.lines`
            if tabs.N == 0 or tabs.by_class["seed"].lines:
                return real(tabs, words, **kw)
            raise checks.WalkInvariantError("R10: N > 0 and no voice: G is undefined at START")
        monkeypatch.setattr(walk_mod, "walk", by_n)
    elif fault.startswith("said takes wordless"):
        real_apply = tables.Replayer.apply

        def apply(self, event):
            real_apply(self, event)
            p = event.payload
            if p["class"] == "self" and not intake_mod.intake(p["text"]).words:
                self.tables.said.append((event.event_id, ()))
        monkeypatch.setattr(tables.Replayer, "apply", apply)
    elif fault.startswith("the empty voice gives a text"):
        real_restore = driver.surface.restore
        monkeypatch.setattr(driver.surface, "restore",
                            lambda tabs, words, f=False, b=False: real_restore(tabs, words, f, b)
                            if words else ("...", [], []))
    elif fault.startswith("an llm line"):
        real_step = driver.scripted_step

        def step(log, replayer, entry, cfg, ledger_path):
            rec = real_step(log, replayer, entry, cfg, ledger_path)
            if entry[1] == "partner:llm":
                tables.learn_line(replayer.tables, rec["answers"], "partner:human", entry[0])
            return rec
        monkeypatch.setattr(driver, "scripted_step", step)
    elif fault.startswith("whole_line.self"):
        real_flags = ledger.whole_line_flags
        monkeypatch.setattr(ledger, "whole_line_flags", lambda t, w: dict(real_flags(t, w), self=False))
    else:
        real = walk_mod.walk
        monkeypatch.setattr(walk_mod, "walk", lambda tabs, words, **kw: real(
            tabs, words or ("dog",), **kw))
    results = {name: _c8_row_fails(tmp_path / name.replace(".", "_"), call)[0]
               for name, call in rows.items() if (tmp_path / name.replace(".", "_")).mkdir() is None}
    assert {name for name, ok in results.items() if not ok} == ({row} if row else set()), results


def test_c8_16_runs_every_log_case_of_the_list(c8_result):
    ev = c8_result["evidence"]["C8.16"]
    assert [row["case"] for row in ev["cases"]] == (C8_16_LOG_CASES + [C8_16_H] + C8_16_WALK_CASES
                                                    + C8_16_MORE_CASES)
    assert all(row["ok"] and row["unchanged"] for row in ev["cases"])
    assert [row["raised"] for row in ev["cases"][:15]] == ["ValueError"] * 15
    assert ev["cases"][15]["raised"] == "FileExistsError" and ev["cases"][16]["raised"] == "ValueError"
    assert [row["raised"] for row in ev["cases"][17:]] == ["ValueError"] * 14
    assert all(row["draws_before_the_refusal"] == 0 for row in ev["cases"][17:26])
    assert ev["the_file_with_no_fault_is_a_good_log"] is True


def test_c8_16_says_which_cases_run_on_more_than_the_tiny_log_and_why(c8_result):
    """Lead's ruling B7."""
    rows = {row["case"]: row for row in c8_result["evidence"]["C8.16"]["cases"][:11]}
    plus = ["a self line with no answers", "a self line with status null",
            "a partner:human line with answers set",
            "a second self line answering the same partner line"]
    for case, row in rows.items():
        if case in plus:
            assert row["log"].startswith("a fresh copy of the TINY log plus") and row["why"]
        else:
            assert row["log"] == "a fresh copy of the TINY log" and "why" not in row
    for case in plus[:2]:
        assert "partner:human line E00000004" in rows[case]["log"]
        assert "stricter than PREREG C8.16" in rows[case]["why"]


def test_c8_16_sees_an_h_that_does_not_refuse(tmp_path, monkeypatch):
    """The S7.9 case: H of no word with both ends cut must raise ValueError."""
    from parta import estimator
    real = estimator.H

    def lax(tab, words, cut_fwd=False, cut_bwd=False):
        if not words and cut_fwd and cut_bwd:
            return {"bits": 0.0, "terms": 0, "bits_per_word": 0.0, "scope": "cut_both"}
        return real(tab, words, cut_fwd, cut_bwd)

    monkeypatch.setattr(estimator, "H", lax)
    ok, ev = checks._c8_16_log(paths.new_run_dir("lax_h", root=tmp_path), P4_1_TINY)
    assert ok is False and [row["case"] for row in ev["cases"] if not row["ok"]] == [C8_16_H]
    monkeypatch.setattr(estimator, "H", lambda *a, **k: (_ for _ in ()).throw(TypeError("x")))
    ok, ev = checks._c8_16_log(paths.new_run_dir("type_h", root=tmp_path), P4_1_TINY)
    assert ok is False and [row["raised"] for row in ev["cases"] if row["case"] == C8_16_H] == ["TypeError"]


@pytest.mark.parametrize("lax, cases", [
    ("dial", [c for c in C8_16_WALK_CASES if c.startswith("tau")]),
    ("guard", ["maxlen 0", "maxlen -1"]),
])
def test_c8_16_sees_a_walk_that_does_not_refuse(tmp_path, monkeypatch, lax, cases):
    from parta import walk
    if lax == "dial":
        monkeypatch.setattr(walk, "dial", lambda tau: (1, 2))
    else:
        monkeypatch.setattr(walk, "guard", lambda maxlen: maxlen)
    ok, ev = checks._c8_16_log(paths.new_run_dir("lax_" + lax, root=tmp_path), P4_1_TINY)
    assert ok is False and [row["case"] for row in ev["cases"] if not row["ok"]] == cases


@pytest.mark.parametrize("lax", ["permutation_test", "block_statistic"])
def test_c8_16_sees_a_voice_measure_that_does_not_refuse(tmp_path, monkeypatch, lax):
    """The S17.10 and S17.9 cases of C8.16: a permutation test that returns a result for a
    block with no character, and a statistic that does not refuse an empty heard set, fail
    them. (A permutation test that only skips its check before step 1 still raises there,
    from S17.9, so C8.16 cannot see that; test_voice does.)"""
    from parta import voice
    if lax == "permutation_test":
        real_test = voice.permutation_test

        def returns(*args, **kwargs):
            try:
                return real_test(*args, **kwargs)
            except ValueError:
                return {"T_obs": 0.0, "B": 1, "count_ge": 0, "p": 1.0}
        monkeypatch.setattr(voice, "permutation_test", returns)
        case = "permutation_test (S17.10)"
    else:
        real = voice.train
        monkeypatch.setattr(voice, "train", lambda items, name: real(items or [("x:0", "x")], name))
        case = "block_statistic (S17.9)"
    ok, ev = checks._c8_16_more(paths.new_run_dir("lax_" + lax, root=tmp_path), P4_1_TINY)
    assert ok is False and [row["case"] for row in ev["cases"] if not row["ok"]] == [case]


def test_c8_16_s17_calls_are_those_prereg_c8_writes_out():
    blocks, labels, train, test = checks.C8_16_BLOCK_STATISTIC
    assert blocks == {"b0": [("b0:0", "ab")], "b1": [("b1:0", "abcdef"), ("b1:1", "ghijkl")],
                      "b2": [("b2:0", "cd")], "b3": [("b3:0", "ef")]}
    assert (labels, train, test) == ({"b0": "V", "b1": "H", "b2": "V", "b3": "H"},
                                     {"b0", "b1"}, {"b2", "b3"})
    assert checks.C8_16_BLOCK_STATISTIC_LABEL == "voice|C8|s17_9"
    blocks, labels, train, test = checks.C8_16_PERMUTATION_TEST
    assert blocks["b3"] == [("b3:0", "")] and blocks["b0"] == [("b0:0", "ab")]
    assert (checks.C8_16_PERMUTATION_B, checks.C8_16_PERMUTATION_LABEL) == (1, "voice|C8|s17_10")


def test_c8_lists_its_lead_added_conditions_and_input_fidelity_guards(c8_result):
    """Lead's rulings E3 and E4."""
    assert c8_result["lead_added_conditions"] == checks.C8_LEAD_ADDED
    assert "ruling B7" in checks.C8_LEAD_ADDED[0] and checks.C8_LEAD_ADDED[1] == checks.E4_LINE
    guards = c8_result["input_fidelity_guards"]
    assert guards == checks.C8_GUARDS
    assert [g.split(":")[0] for g in guards] == ["C8.1", "C8.2", "C8.3", "C8.4", "C8.6", "C8.7",
                                                 "C8.9", "C8.12", "C8.17"]


def test_c8_17_and_the_step_rows_refuse_an_existing_file(tmp_path, fixtures):
    """Lead's ruling E11: _c8_17 and _c8_steps refuse a file that exists, as _small_log does."""
    items = fixtures["groups"]["c8_degenerate"]["items"]
    (tmp_path / "c8_17.jsonl").write_bytes(b"")
    with pytest.raises(FileExistsError):
        checks._c8_17(tmp_path, items["learned_order_differs_from_log_order"])
    (tmp_path / "c8_1_ledger.jsonl").write_bytes(b"")
    with pytest.raises(FileExistsError):
        checks._c8_1(tmp_path, items["empty_corpus"], checks.DEV_SEED)
    assert not (tmp_path / "c8_1.jsonl").exists()


def test_c8_reads_the_inputs_that_prereg_c8_writes_out(c8_items):
    """P4.8.3: the literals of the clause and of FIXTURES.json are equal."""
    item = c8_items["learned_order_differs_from_log_order"]
    assert item["log"] == [
        ["E00000000", "seed", "now", None, None, "Hal x"],
        ["E00000001", "partner:human", "on_answer", None, None, "b HAL"],
        ["E00000002", "partner:human", "now", None, None, "HAL c"],
        ["E00000003", "self", "never", "E00000001", "ok", "hal x"]]
    exp = item["expected"]
    assert exp["learned"] == [[0, "E00000000"], [1, "E00000002"], [2, "E00000001"]]
    assert (exp["N"], dict(exp["df"])["hal"], exp["pending_after"]) == (3, 3, [])
    assert exp["said"] == [["E00000003", ["hal", "x"]]]
    assert exp["heard_forward_cell_c0_hal"][5:] == [2, [["E00000002", 1], ["E00000001", 2]]]
    assert exp["heard_case_row_hal"] == ["partner:human", "hal", "HAL", 2, "E00000001", 2]
    assert exp["canonical"] == {"bytes": 4628, "sha256": C8_17_SHA}
    wrong = item["wrong_builds"]
    assert wrong["source_lists_sorted_by_line_id"]["canonical"]["sha256"] == C8_17_WRONG["sorted"]
    assert (wrong["first_seen_taken_in_learning_order"]["canonical"]["sha256"]
            == C8_17_WRONG["learning order"])
    assert checks._lines_of(c8_items["wordless_corpus_lines"]["corpus"]["log"]) == [
        ("seed", ""), ("seed", "..."), ("seed", "yes"), ("seed", "?!")]
    assert c8_items["unanswered_partner_line"]["appended"] == [
        "E00000004", "partner:human", "on_answer", None, None, "hello"]
    assert c8_items["unanswered_partner_line"]["expected_canonical_after_replay"]["bytes"] == 8071
    assert checks._lines_of(c8_items["one_word_line"]["corpus"]["log"]) == [("seed", "Yes.")]
    assert checks._lines_of(c8_items["duplicate_lines"]["corpus"]["log"]) == [("seed", "a b")] * 2
    assert [len(case) for case in checks.C8_16_APPENDS] == [7] * 11 and len(checks.C8_16_FILES) == 4


def test_c8_17_evidence(c8_result):
    assert c8_result["evidence"]["C8.17"]["canonical"] == {
        "live": {"bytes": 4628, "sha256": C8_17_SHA}, "replay": {"bytes": 4628, "sha256": C8_17_SHA}}
    assert c8_result["evidence"]["C8.14"]["sha256"] == (
        "fad380f6b86589c001f7350fe11a7f3d72808e97ecdf6d8315bdc127928a1ce3")


def test_c8_17_tells_the_two_wrong_builds_apart(tmp_path, c8_items, monkeypatch):
    """PREREG C8.17 "What C8.17 tells apart": each wrong build gives exactly the sha256 that
    FIXTURES.json records for it, and the row fails."""
    item = c8_items["learned_order_differs_from_log_order"]
    assert checks._c8_17(paths.new_run_dir("good", root=tmp_path), item)[0] is True

    def first_wins(entries, key, lid, index):       # "first seen" taken in learning order
        entry = entries.setdefault(key, [0, lid, index])
        entry[0] += 1

    with monkeypatch.context() as patch:
        patch.setattr(tables, "_note", first_wins)
        ok, ev = checks._c8_17(paths.new_run_dir("first_seen", root=tmp_path), item)
    assert ok is False
    assert ev["canonical"]["live"]["sha256"] == ev["canonical"]["replay"]["sha256"] \
        == C8_17_WRONG["learning order"]
    assert "live: heard_case_row_hal" in ev["values_that_differ"]
    assert "replay: canonical" in ev["values_that_differ"]

    real = tables.learn_line

    def sorting(tabs, lid, cls, text):               # source lists sorted by line id
        real(tabs, lid, cls, text)
        for tab in (tabs.by_class[cls].fwd, tabs.by_class[cls].bwd):
            for k in (0, 1, 2):
                for row in tab.src[k].values():
                    for src in row.values():
                        src.sort()

    with monkeypatch.context() as patch:
        patch.setattr(tables, "learn_line", sorting)
        ok, ev = checks._c8_17(paths.new_run_dir("sorted", root=tmp_path), item)
    assert ok is False and ev["canonical"]["live"]["sha256"] == C8_17_WRONG["sorted"]
    assert "live: heard_forward_cell_c0_hal" in ev["values_that_differ"]
    assert "live: heard_case_row_hal" not in ev["values_that_differ"]


def test_c8_14_and_c8_10_see_a_wrong_schedule(tmp_path, c8_items, monkeypatch):
    item14, item10 = c8_items["unanswered_partner_line"], c8_items["wordless_corpus_lines"]
    assert checks._c8_14(tmp_path, item14, P4_1_TINY)[0] is True
    assert checks._c8_10(tmp_path, item10)[0] is True
    real_apply, real_learn = tables.Replayer.apply, tables.learn_line

    def eager(self, event):                          # learns a partner line before its answer
        payload = event.payload
        if payload["learn"] == "on_answer":
            return tables.learn_line(self.tables, event.event_id, payload["class"], payload["text"])
        return real_apply(self, event)

    def counting_wordless(tabs, lid, cls, text):     # counts a wordless line in N and learned
        real_learn(tabs, lid, cls, text)
        if not any(ch.isalnum() for ch in text):
            tabs.N += 1
            tabs.learned.append(lid)

    with monkeypatch.context() as patch:
        patch.setattr(tables.Replayer, "apply", eager)
        ok, ev = checks._c8_14(paths.new_run_dir("eager", root=tmp_path), item14, P4_1_TINY)
        assert ok is False and ev["replay_equals_tiny_alone"] is False and ev["pending"] == []
    with monkeypatch.context() as patch:
        patch.setattr(tables, "learn_line", counting_wordless)
        ok, ev = checks._c8_10(paths.new_run_dir("wordless", root=tmp_path), item10)
        assert ok is False and ev["N"] == 4
        assert ev["ids_named_in_the_canonical_form"] == ["E%08d" % i for i in range(4)]


def _agreeing(item, key, data):
    """A copy of a fixture item whose canonical literal `key` is changed to agree with `data`
    (the bytes of a wrong build): what is left to catch the build is the clause's own rule."""
    other = copy.deepcopy(item)
    other[key] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return other


def test_c8_10_and_c8_14_hold_the_rules_the_clauses_write_out(tmp_path, c8_items, monkeypatch):
    """Each wrong build below gets past every fixture value (the canonical literal is changed
    to agree with it); the rule written in the row itself must still fail it."""
    item10, item14 = c8_items["wordless_corpus_lines"], c8_items["unanswered_partner_line"]
    other = copy.deepcopy(item10)
    other["canonical"]["sha256"] = "0" * 64
    ok, ev = checks._c8_10(paths.new_run_dir("c8_10_literal", root=tmp_path), other)
    assert ok is False and ev["values_that_differ"] == ["canonical"]

    real_learn, real_apply = tables.learn_line, tables.Replayer.apply

    def names_wordless(tabs, lid, cls, text):        # a wordless line leaves its id in SEP
        real_learn(tabs, lid, cls, text)
        if not any(ch.isalnum() for ch in text):
            tabs.by_class[cls].sep.setdefault(("<START>", "<END>"), {})[text] = [1, lid, 0]

    with monkeypatch.context() as patch:
        patch.setattr(tables, "learn_line", names_wordless)
        wrong = tables.canonical_bytes(tables_of([("seed", t) for _l, _c, t in item10["corpus"]["log"]]))
        ok, ev = checks._c8_10(paths.new_run_dir("c8_10_named", root=tmp_path),
                               _agreeing(item10, "canonical", wrong))
    assert ok is False and ev["values_that_differ"] == [] and ev["N"] == 1
    assert ev["ids_named_in_the_canonical_form"] == ["E00000000", "E00000001", "E00000002", "E00000003"]

    def learns_and_keeps(self, event):               # learns an on_answer line at once, and
        real_apply(self, event)                      # still keeps it pending
        payload = event.payload
        if payload["learn"] == "on_answer":
            tables.learn_line(self.tables, event.event_id, payload["class"], payload["text"])

    with monkeypatch.context() as patch:
        patch.setattr(tables.Replayer, "apply", learns_and_keeps)
        rep = tables.Replayer()
        for i, (cls, text) in enumerate(P4_1_TINY + [("partner:human", "hello")]):
            rep.apply(tables_event(i, cls, text, "on_answer" if i == 4 else "now"))
        wrong = tables.canonical_bytes(rep.tables)
        ok, ev = checks._c8_14(paths.new_run_dir("c8_14_kept", root=tmp_path),
                               _agreeing(item14, "expected_canonical_after_replay", wrong), P4_1_TINY)
    assert ok is False and ev["pending"] == ["E00000004"] and ev["replay_equals_tiny_alone"] is False
    assert ev["sha256"] == hashlib.sha256(wrong).hexdigest()


def test_c8_8_compares_the_forward_cells_with_the_fixture(tmp_path, c8_items, monkeypatch):
    """A build whose forward cells of `a b`, `a b` have count 2 and both ids in order, but
    another position, passes every other rule of the row; the fixture's cells catch it."""
    real_learn = tables.learn_line

    def shifted(tabs, lid, cls, text):
        real_learn(tabs, lid, cls, text)
        if text == "a b":
            row = tabs.by_class[cls].fwd.src[1][("<START>",)]["a"]
            row[-1] = (row[-1][0], row[-1][1] + 1)

    with monkeypatch.context() as patch:
        patch.setattr(tables, "learn_line", shifted)
        ok, ev = checks._c8_8_tables(paths.new_run_dir("c8_8_shift", root=tmp_path),
                                     c8_items["duplicate_lines"], c8_items["line_of_5000_words"],
                                     oracle_load.load())
    assert ok is False and ev["values_that_differ"] == ["duplicate_lines.cells"]


def test_c8_2_and_c8_8_see_a_wrong_table(tmp_path, c8_items, fixtures, monkeypatch):
    fx11 = fixtures["groups"]["canonical_bytes"]["items"]["one_line_Yes"]
    oracles = oracle_load.load()
    assert checks._c8_2_tables(tmp_path, c8_items["one_word_line"], fx11)[0] is True
    assert checks._c8_8_tables(tmp_path, c8_items["duplicate_lines"],
                               c8_items["line_of_5000_words"], oracles)[0] is True
    real = tables._count
    with monkeypatch.context() as patch:             # backward positions of the reversed line
        patch.setattr(tables, "_count",
                      lambda tab, seq, lid, positions: real(tab, seq, lid, range(len(seq))))
        folder = paths.new_run_dir("wrong", root=tmp_path)
        ok, ev = checks._c8_2_tables(folder, c8_items["one_word_line"], fx11)
        assert ok is False and ev["values_that_differ"] == ["canonical"]
        ok, ev = checks._c8_8_tables(folder, c8_items["duplicate_lines"],
                                     c8_items["line_of_5000_words"], oracles)
        assert ok is False
        assert ev["values_that_differ"] == ["line_of_5000_words: C1b.1 to C1b.4"]
        assert ev["long_line_C1b"]["C1b.2"] is False
    other = copy.deepcopy(c8_items["one_word_line"])
    other["cells_of_S5_10"].pop()
    ok, ev = checks._c8_2_tables(paths.new_run_dir("nine", root=tmp_path), other, fx11)
    assert ok is False and ev["values_that_differ"] == ["cells_of_S5_10"]
    long_line = copy.deepcopy(c8_items["line_of_5000_words"])
    long_line["expected"]["n0"] = 5000
    ok, ev = checks._c8_8_tables(paths.new_run_dir("n0", root=tmp_path), c8_items["duplicate_lines"],
                                 long_line, oracles)
    assert ok is False and ev["values_that_differ"] == ["line_of_5000_words.n0"]


def test_c8_3_and_c8_4_table_halves_see_a_wrong_table(tmp_path, c8_items, monkeypatch):
    two, one, aaa = c8_items["two_word_line"], c8_items["one_line"], c8_items["line_a_a_a"]
    assert checks._c8_3_tables(paths.new_run_dir("good3", root=tmp_path), two, one) == (
        True, {"values_that_differ": []})
    assert checks._c8_4_tables(paths.new_run_dir("good4", root=tmp_path), aaa)[0] is True
    real = tables._count
    with monkeypatch.context() as patch:             # backward positions of the reversed line
        patch.setattr(tables, "_count",
                      lambda tab, seq, lid, positions: real(tab, seq, lid, range(len(seq))))
        ok, ev = checks._c8_3_tables(paths.new_run_dir("bwd3", root=tmp_path), two, one)
        assert ok is False and ev["values_that_differ"] == ["one_line.canonical"]
    with monkeypatch.context() as patch:             # positions counted from 0 at the first word
        patch.setattr(tables, "_count", lambda tab, seq, lid, positions: real(
            tab, seq, lid, [p - 1 for p in positions]))
        ok, ev = checks._c8_4_tables(paths.new_run_dir("pos4", root=tmp_path), aaa)
        assert ok is False
        assert ev["values_that_differ"] == ["seed_row_support: the forward source list of a"]
        assert ev["forward_sources_of_a"] == [["E00000000", 0], ["E00000000", 1], ["E00000000", 2]]
    real_learn = tables.learn_line

    def descending(tabs, lid, cls, text):           # forward source lists put in falling order
        real_learn(tabs, lid, cls, text)
        for row in tabs.by_class[cls].fwd.src[0].values():
            for src in row.values():
                src.sort(reverse=True)

    with monkeypatch.context() as patch:
        patch.setattr(tables, "learn_line", descending)
        ok, ev = checks._c8_4_tables(paths.new_run_dir("desc4", root=tmp_path), aaa)
        assert ok is False and ev["forward_sources_of_a"][0] == ["E00000000", 3]
    other = copy.deepcopy(aaa)
    other["corpus"]["voice_V_n0_q0"] = [2, 3, 2]
    ok, ev = checks._c8_4_tables(paths.new_run_dir("n0_4", root=tmp_path), other)
    assert ok is False and ev["values_that_differ"] == ["voice_V_n0_q0"]
    two_wrong, one_wrong = copy.deepcopy(two), copy.deepcopy(one)
    two_wrong["corpus"]["df"][0][1] = 2
    one_wrong["canonical"]["sha256"] = "0" * 64
    ok, ev = checks._c8_3_tables(paths.new_run_dir("wrong3", root=tmp_path), two_wrong, one_wrong)
    assert ok is False and ev["values_that_differ"] == ["two_word_line.corpus.df", "one_line.canonical"]


def test_c8_16_sees_a_log_that_refuses_nothing(tmp_path, monkeypatch):
    assert checks._c8_16_log(paths.new_run_dir("good", root=tmp_path), P4_1_TINY)[0] is True
    real_check = log_mod._Lines.check

    def lax_check(self, cls, learn, answers, status):   # nothing of S3.7 and S3.8 for a self line
        if cls != "self":
            real_check(self, cls, learn, answers, status)

    def lax_checked(events):                             # opening checks nothing of S3.12
        lines = log_mod._Lines()
        for event in events:
            lines.add(event.event_id, event.payload.get("class"), event.payload.get("answers"))
        return lines

    with monkeypatch.context() as patch:
        patch.setattr(log_mod._Lines, "check", lax_check)
        ok, ev = checks._c8_16_log(paths.new_run_dir("lax_append", root=tmp_path), P4_1_TINY)
    assert ok is False
    assert [row["case"] for row in ev["cases"] if not row["ok"]] == [
        "a self line with no answers", "a self line with status null",
        "answers naming an event that does not exist", "answers naming a seed line",
        "a second self line answering the same partner line"]
    assert all(row["raised"] == "NoneType" and not row["unchanged"]
               for row in ev["cases"] if not row["ok"])
    with monkeypatch.context() as patch:
        patch.setattr(log_mod, "_checked", lax_checked)
        ok, ev = checks._c8_16_log(paths.new_run_dir("lax_open", root=tmp_path), P4_1_TINY)
    assert ok is False
    assert [row["case"] for row in ev["cases"] if not row["ok"]] == C8_16_LOG_CASES[11:15]
    with monkeypatch.context() as patch:             # a run folder that may be used again
        patch.setattr(paths, "new_run_dir", lambda name, root=None: (
            (root / name).mkdir(exist_ok=True), root / name)[1])
        ok, ev = checks._c8_16_log(tmp_path / "reuse", P4_1_TINY)
    assert ok is False and [row["case"] for row in ev["cases"] if not row["ok"]] == [
        "creating a run folder that exists"]
    for fault in ("event id", "kind", "lacks learn", "sixth key"):
        assert checks._c8_16_file(fault) != checks._c8_16_file()
    with pytest.raises(ValueError):
        checks._c8_16_file("no such fault")


def test_c8_16_needs_a_value_error_and_an_unchanged_file(tmp_path, monkeypatch):
    real_check, real_append = log_mod._Lines.check, log_mod.LineLog.append_line

    def type_error(self, cls, learn, answers, status):      # refuses, but not with ValueError
        try:
            real_check(self, cls, learn, answers, status)
        except ValueError as exc:
            raise TypeError(str(exc)) from None

    def writes_first(self, text, cls, session, turn, **kwargs):   # refuses after it has written
        try:
            return real_append(self, text, cls, session, turn, **kwargs)
        except ValueError:
            real_append(self, "written all the same", "seed", session, turn, learn="now")
            raise

    with monkeypatch.context() as patch:
        patch.setattr(log_mod._Lines, "check", type_error)
        ok, ev = checks._c8_16_log(paths.new_run_dir("type_error", root=tmp_path), P4_1_TINY)
    assert ok is False
    assert [row["raised"] for row in ev["cases"][:10]] == ["TypeError"] * 10
    assert all(row["unchanged"] and not row["ok"] for row in ev["cases"][:10])
    with monkeypatch.context() as patch:
        patch.setattr(log_mod.LineLog, "append_line", writes_first)
        ok, ev = checks._c8_16_log(paths.new_run_dir("writes_first", root=tmp_path), P4_1_TINY)
    assert ok is False
    assert all(row["raised"] == "ValueError" and not row["unchanged"] and not row["ok"]
               for row in ev["cases"][:11])
    assert all(row["ok"] for row in ev["cases"][11:])


# ---- C1b as a whole on a small stand-in run (the registered sizes are in test_c1b above) ----
def _small_c1b(tmp_path, monkeypatch, name, lines=None, change_fixture=None):
    """c1b() on a run whose S and Q are both a small corpus, with 3 GEN and 3 GENTEXT corpora."""
    lines = P4_1_TINY8 if lines is None else lines
    fx = json.loads((paths.HERE / "FIXTURES.json").read_bytes().decode("utf-8"))   # the file itself
    fx["groups"]["generators"]["items"]["generator_rule"]["parameters"]["c1b"]["corpora"] = 3
    if change_fixture is not None:
        change_fixture(fx["groups"])
    monkeypatch.setattr(checks, "_FIXTURES", fx)
    monkeypatch.setattr(gentext, "CORPORA", 3)
    monkeypatch.setattr(gentext, "labelled", hashstream.HashStream)
    run = checks.Run(paths.new_run_dir(name, root=tmp_path))
    path, _live = checks._small_log(run.new_dir("corpus"), "small", lines)
    built = {"name": "small", "path": path, "events": len(lines), "live": {},
             "items": [(text, cls, "small", turn, None) for turn, (cls, text) in enumerate(lines)]}
    run.built.update(S=built, Q=built)
    return checks.c1b(run)


def test_c1b_needs_every_input_of_the_clause(tmp_path, monkeypatch):
    res = _small_c1b(tmp_path, monkeypatch, "sizes")
    assert res["inputs"] == {"TINY": 1, "TINY8": 1, "GEN": 3, "GENTEXT": 3, "S": 1, "Q": 1}
    assert all(res["parts"].values()) and res["pass"] is False      # 3 corpora are not 300
    monkeypatch.setattr(checks, "C1B_INPUTS", res["inputs"])
    assert _small_c1b(tmp_path, monkeypatch, "sizes_again")["pass"] is True


def test_c1b_as_a_whole_sees_a_wrong_literal_and_a_wrong_build(tmp_path, monkeypatch):
    monkeypatch.setattr(checks, "C1B_INPUTS", {"TINY": 1, "TINY8": 1, "GEN": 3, "GENTEXT": 3,
                                               "S": 1, "Q": 1})

    def wrong_n0(groups):
        groups["tiny"]["items"]["counts"]["n0"] = 21

    def wrong_df(groups):
        groups["seed_rule"]["items"]["corpus"]["df"][0][1] = 2

    res = _small_c1b(tmp_path, monkeypatch, "n0", change_fixture=wrong_n0)
    assert res["pass"] is False and res["parts"] == dict(
        dict.fromkeys(C1B_PARTS, True), **{"C1b.fixtures": False})
    assert res["literals_that_differ"]["tiny.cells, tiny.totals, tiny.counts"] == ["n0"]
    res = _small_c1b(tmp_path, monkeypatch, "df", change_fixture=wrong_df)
    assert res["pass"] is False and res["literals_that_differ"]["seed_rule.corpus"] == ["df"]

    real = tables._count
    monkeypatch.setattr(tables, "_count",
                        lambda tab, seq, lid, positions: real(tab, seq, lid, range(len(seq))))
    res = _small_c1b(tmp_path, monkeypatch, "wrong_build")
    assert res["pass"] is False
    assert [part for part, ok in res["parts"].items() if not ok] == ["C1b.2", "C1b.fixtures"]
    assert res["literals_that_differ"]["tiny.cells, tiny.totals, tiny.counts"] == ["cells"]
    for group, tally in res["corpora"].items():
        assert tally["C1b.2"] == 0 and tally["C1b.1"] == tally["corpora"], group
        assert len(tally["failed"]) == min(tally["corpora"], checks.KEEP)
        assert tally["failed"][0]["parts"] == ["C1b.2"]

    # a build that counts a wordless line: only a corpus that has one shows it
    monkeypatch.setattr(tables, "_count", real)
    real_learn = tables.learn_line

    def counting_wordless(tabs, lid, cls, text):
        real_learn(tabs, lid, cls, text)
        if not any(ch.isalnum() for ch in text):
            tabs.N += 1

    monkeypatch.setattr(tables, "learn_line", counting_wordless)
    res = _small_c1b(tmp_path, monkeypatch, "wordless", lines=[("seed", "a b"), ("seed", "...")])
    assert [part for part, ok in res["parts"].items() if not ok] == ["C1b.5"]
    assert res["corpora"]["S"]["C1b.5"] == 0 and res["corpora"]["TINY8"]["C1b.5"] == 1


# ================================================================================ C9
C9_ALL = ("C9.1", "C9.2", "C9.3", "C9.6", "C9.7")
C9_WORDS = {"WITHIN_RANGE", "OUTSIDE_RANGE"}


@pytest.fixture(scope="module")
def c9_result():
    """C9 exactly as scripts/run_checks.py will call it (about an hour: 7,800 fits and the
    repetitions of C9.7, PREREG C9; nothing is shrunk)."""
    return checks.c9()


@pytest.mark.parametrize("part", C9_ALL)
def test_c9_part(c9_result, part):
    assert c9_result["parts"][part] is True


def test_c9(c9_result):
    res = c9_result
    assert tuple(res["parts"]) == C9_ALL == checks.C9_PARTS and res["waiting"] == []
    assert res["pass"] is True and res["check"] == "C9" and res["base"] == "dev-20261119"
    assert res["inputs"] == {"blocks": 3600, "lines": 26878, "permutation tests": 65,
                             "fits (C9.6)": 7800, "labellings (C9.7 part 3)": 7735,
                             "tests repeated (C9.7 part 1)": 6, "fits of part 4": 384,
                             "S lines": 349}                    # PREREG C9.6, C9.7 as written
    assert json.loads(json.dumps(res)) == res
    assert res["fixture_items"] == {"misc": ["normalised_characters_example"]}
    assert res["lead_added_conditions"] == [] and res["input_fidelity_guards"] == []


def test_c9_evidence(c9_result):
    ev = c9_result["evidence"]
    assert ev["C9.1"]["contexts"] == 220 and ev["C9.1"]["largest |sum - 1|"] <= 1e-9
    assert ev["C9.2"]["blocks judged"] == 3600
    assert ev["C9.6"]["fits"] == ev["C9.6"]["fits that hold"] == 7800 and ev["C9.6"]["failed"] == []
    seven = ev["C9.7"]
    assert all(seven["parts"].values()) and len(seven["parts"]) == 5
    assert sorted(seven["part 1"]) == sorted(checks.C9_REPEATED)
    assert seven["part 2 tests"] == 65 and seven["part 2 failing"] == []
    assert seven["part 3 labellings"] == seven["part 3 labellings that hold"] == 7735
    assert seven["part 4 fits"] == seven["part 4 fits that hold"] == 64 * 6
    assert seven["part 5"]["count_ge"] == 99 and seven["part 5"]["p"] == 1.0
    assert len(ev["tests"]) == 65
    assert [t["group_sizes"] for t in ev["tests"].values()] == [[80, 80, 40, 40]] * 5 + [[20, 20, 10, 10]] * 60
    # PREREG C9, "The one statistical part": under the development seed the scratch run of
    # P11.4 gave 10.70 bits per character and p = 0.005 at f = 1/1 (a note, not a pass rule)
    assert round(ev["C9.3"]["T_obs"], 2) == 10.70


def test_c9_reports_the_calibration_readouts_with_their_words(c9_result):
    """P6.7 and P6.11 to P6.13 are computed inside C9 in every run and reported with their
    words (P6.14); the words are values, not pass rules."""
    ro = c9_result["calibration_readouts"]
    assert sorted(ro) == ["P6.11", "P6.12", "P6.13", "P6.7"]
    assert ro["P6.7"]["word"] == "NO_RANGE"
    words = (list(ro["P6.11"]["words"].values()) + list(ro["P6.12"]["words"].values())
             + list(ro["P6.13"]["words"].values()))
    assert len(words) == 6 and set(words) <= C9_WORDS
    assert len(ro["P6.13"]["tests"]) == 60
    outside = [name for name in c9_result["outside_range"]]
    assert len(outside) == sum(w == "OUTSIDE_RANGE" for w in words)
    gap = c9_result["readout_P6_8"]
    assert gap["largest remaining gap"] >= 0 and 0 <= gap["largest gap as a share of its target"] < 1


SMALL_C9 = tuple((name, first, last, share, 1, label)
                 for name, first, last, share, _b, label in checks.C9_TESTS)   # B = 1 each


def test_c9_verdict_does_not_read_the_readout_words(monkeypatch):
    """P6.14, P7.5: a read-out outside its range is not a FAIL. C9 run with B = 1 in every
    test (a stand-in, not the registered sizes) and every word made OUTSIDE_RANGE."""
    monkeypatch.setattr(checks, "C9_TESTS", SMALL_C9)

    def all_outside(results):
        got, _outside = real(results)
        return got, ["everything (made OUTSIDE_RANGE by this test)"]
    real = checks._c9_readouts
    monkeypatch.setattr(checks, "_c9_readouts", all_outside)
    res = checks.c9()
    assert res["outside_range"] == ["everything (made OUTSIDE_RANGE by this test)"]
    assert res["pass"] is (all(res["parts"].values()))
    assert res["inputs"]["fits (C9.6)"] == 130 and res["inputs"]["fits of part 4"] == 128
    # with B = 1, p is 0.5 or 1.0, so C9.3 fails; every exact part holds
    assert res["parts"] == {"C9.1": True, "C9.2": True, "C9.3": False, "C9.6": True, "C9.7": True}


def _c9_one(spec, repeated=(), part4=()):
    from parta import rng
    blocks, order = checks._c9_blocks()
    ordered = rng.shuffle(order, rng.Stream.labelled(checks.DEV_SEED, checks.C9_ORDER_LABEL))
    tally = checks._C9Tally()
    res = checks._c9_test(checks.DEV_SEED, spec, blocks, ordered, tally, repeated, part4)
    return res, tally


C9_NULL0 = ("P6.13 d=0", 0, 60, None, 4, "voice|C9e|0")


def test_c9_parts_on_one_small_test():
    res, tally = _c9_one(C9_NULL0, repeated=("P6.13 d=0",), part4=("P6.13 d=0",))
    assert tally.fits == tally.fits_ok == 5 and tally.labellings == tally.labellings_ok == 4
    assert tally.part2 == {"P6.13 d=0": True} and tally.part4 == tally.part4_ok == 5
    assert all(v for k, v in tally.part1["P6.13 d=0"].items() if k != "count")
    assert res["B"] == 4 and res["p"] == (1 + res["count_ge"]) / 5


def test_c9_6_sees_an_equalise_that_stops_at_the_first_line_that_does_not_fit(monkeypatch):
    from parta import voice
    real_shuffle = voice.rng.shuffle

    class Stop(Exception):
        pass

    def equalise(items_a, items_b, stream):
        ta = sum(voice.chars(t) for _i, t in items_a)
        tb = sum(voice.chars(t) for _i, t in items_b)
        if ta == tb:
            return list(items_a), list(items_b), {"larger": None, "target": ta, "taken": ta,
                                                  "gap": 0, "not_taken_min": None}
        larger = "a" if ta > tb else "b"
        other = items_a if larger == "a" else items_b
        kept, taken, left = [], 0, []
        order = real_shuffle(other, stream)
        for n, item in enumerate(order):
            if taken + voice.chars(item[1]) > min(ta, tb):
                left = [voice.chars(t) for _i, t in order[n:]]
                break
            kept.append(item)
            taken += voice.chars(item[1])
        info = {"larger": larger, "target": min(ta, tb), "taken": taken,
                "gap": min(ta, tb) - taken, "not_taken_min": min(left) if left else None}
        return (kept, list(items_b), info) if larger == "a" else (list(items_a), kept, info)
    monkeypatch.setattr(voice, "equalise", equalise)
    _res, tally = _c9_one(C9_NULL0)
    assert tally.fits == 5 and tally.fits_ok < 5
    assert "the gap is smaller than the shortest line not taken" in tally.fit_faults[0][2]


def test_c9_7_part_4_sees_d_with_its_sign_reversed(monkeypatch):
    from parta import voice
    real = voice.D
    monkeypatch.setattr(voice, "D", lambda items, v, h: (lambda d: None if d is None else -d)(
        real(items, v, h)))
    _res, tally = _c9_one(C9_NULL0, part4=("P6.13 d=0",))
    assert tally.part4 == 5 and tally.part4_ok == 0


def test_c9_7_part_1_sees_a_test_that_counts_with_another_comparison(monkeypatch):
    from parta import voice
    real = voice.permutation_test
    monkeypatch.setattr(voice, "permutation_test", lambda *a: dict(
        real(*a), count_ge=real(*a)["count_ge"] + 1))
    _res, tally = _c9_one(C9_NULL0, repeated=("P6.13 d=0",))
    assert tally.part1["P6.13 d=0"]["count_ge equals the count of check code"] is False
    assert tally.part2["P6.13 d=0"] is False          # p no longer follows from count_ge


def test_c9_inputs_are_those_of_the_clause():
    """PREREG C9 and P6.7, P6.11 to P6.13: the 65 tests, their blocks, B and labels."""
    specs = {spec[0]: spec[1:] for spec in checks.C9_TESTS}
    assert len(specs) == 65
    assert specs["C9.3"] == (0, 240, (1, 1), 199, "voice|C9c|1/1")
    assert specs["P6.7"] == (0, 240, (1, 10), 199, "voice|C9c|1/10")
    assert specs["P6.11 f=1/2"] == (0, 240, (1, 2), 199, "voice|C9c|1/2")
    assert specs["P6.11 f=1/4"] == (0, 240, (1, 4), 199, "voice|C9c|1/4")
    assert specs["P6.12"] == (240, 480, None, 999, "voice|C9d")
    for d in range(60):
        assert specs["P6.13 d=%d" % d] == (60 * d, 60 * d + 60, None, 99, "voice|C9e|%d" % d)
    assert sum(1 + spec[4] for spec in checks.C9_TESTS) == 7800          # C9.6
    assert sum(spec[4] for spec in checks.C9_TESTS) == 7735              # C9.7 part 3
    assert checks.C9_REPEATED == ("P6.11 f=1/4",) + tuple("P6.13 d=%d" % d for d in range(5))
    assert len(checks.C9_PART4) == 64 and "P6.7" not in checks.C9_PART4
    assert checks.C9_ORDER_LABEL == "voice|C9|order" and checks.C9_TIE_LABEL == "voice|C9g|tie"
    # the planted change: f = 1 every line; 1/2 lines 1, 3, 5; 1/4 lines 3, 7; 1/10 lines 9, 19
    for share, rule in (((1, 1), lambda j: True), ((1, 2), lambda j: j % 2 == 1),
                        ((1, 4), lambda j: j % 4 == 3), ((1, 10), lambda j: j % 10 == 9)):
        assert [j for j in range(40) if checks._c9_rotated(j, share)] == [
            j for j in range(40) if rule(j)]


def test_c9_blocks_labels_and_splits():
    from parta import rng
    blocks, order = checks._c9_blocks()
    assert len(order) == 3600 and sum(len(v) for v in blocks.values()) == 26878
    first = blocks[order[0]][0]
    assert first[0].startswith(order[0] + ":") and first[0].count(":") >= 2
    ordered = rng.shuffle(order, rng.Stream.labelled(checks.DEV_SEED, checks.C9_ORDER_LABEL))
    data, labels, train, test = checks._c9_input(blocks, ordered, 0, 240, (1, 1))
    assert len(train) == 160 and len(test) == 80 and not train & test
    assert [labels[b] for b in ordered[:4]] == ["V", "H", "V", "H"]
    assert set(train) == set(ordered[:160])
    h = ordered[1]
    assert data[h][0][1] == codecs.encode(blocks[h][0][1], "rot_13") and data[ordered[0]] == blocks[ordered[0]]
