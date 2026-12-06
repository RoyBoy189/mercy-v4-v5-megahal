"""Intake (BUILD_SPEC S4.1 to S4.6, S4.11; S20.2 row `intake`) and the test-side split of
PREREG C0.3 (DP 4, tests/textsplit.py)."""

import ast
import itertools

import pytest

from parta import corpus
from parta import errors
from parta import intake as intake_mod
from parta import paths
from parta import symbols
from parta.intake import Intake, fold, intake, rebuild
from parta.vendor import load as vload
from tests import textsplit
from tests.test_vendor import copy_of_vendor

ISTANBUL = "\u0130stanbul"            # S4.6: capital I with dot above
ISTANBUL_WORD = "i\u0307stanbul"      # "i", U+0307, "stanbul"

# A small alphabet of awkward characters for the exhaustive sweep of S4.4: a letter in
# each case, a digit, a space, an apostrophe, a line feed, U+0130 (its fold is two
# characters) and U+0301 (a combining mark, not alphanumeric).
SWEEP_ALPHABET = ("a", "B", "1", " ", "'", "\n", "\u0130", "\u0301")


def sweep_texts():
    """Every string of 0 to 4 characters over SWEEP_ALPHABET: 4,681 strings."""
    for n in range(5):
        for chars in itertools.product(SWEEP_ALPHABET, repeat=n):
            yield "".join(chars)


@pytest.fixture(scope="module")
def hand_items(fixtures):
    group = fixtures["groups"]["c0_intake"]
    return [(name, group["items"][name]) for name in group["order"]]


# ---------------------------------------------------------------- names and shapes (S20.2)
def test_names_of_s20_2():
    assert Intake._fields == ("words", "forms", "seps")
    got = intake("Hello, World")
    assert isinstance(got, Intake) and isinstance(got, tuple)
    assert got.words is got[0] and got.forms is got[1] and got.seps is got[2]
    for part in got:
        assert type(part) is tuple
        assert all(type(piece) is str for piece in part)
    assert rebuild(got.forms, got.seps) == "Hello, World"
    assert fold("HeLLo") == "hello"


# ---------------------------------------------------------------- S4.1 pieces
def test_s4_1_dont_gives_two_word_pieces_and_the_apostrophe():
    got = intake("don't")
    assert got == (("don", "t"), ("don", "t"), ("", "'", ""))


def test_s4_1_the_split_is_the_vendored_segment(hand_items):
    module = vload.load("segment")
    assert intake_mod._segmenter() == (module.segment, module.WORD)
    texts = [item["text"] for _, item in hand_items] + list(corpus.load_seed().texts()[:50])
    for text in texts:
        got = intake(text)
        pieces = module.segment(text)
        assert module.join(pieces) == text
        kinds = [kind for kind, _ in pieces]
        assert all(a != b for a, b in zip(kinds, kinds[1:]))  # pieces alternate
        assert got.forms == tuple(p for kind, p in pieces if kind == module.WORD)
        assert [s for s in got.seps if s] == [p for kind, p in pieces if kind == module.NONWORD]


def test_s20_3_a_changed_vendored_segment_is_refused_by_intake(tmp_path, monkeypatch):
    copy_of_vendor(tmp_path)
    target = tmp_path / "parta/vendor/megahal_port/segment.py"
    target.write_bytes(target.read_bytes() + b"\n")
    monkeypatch.setattr(vload, "ROOT", tmp_path)
    monkeypatch.setattr(intake_mod, "_SEGMENT", None)  # as on a first call
    with pytest.raises(errors.InputHashError):
        intake("a b")
    assert intake_mod._SEGMENT is None


# ---------------------------------------------------------------- S4.2 fold
def test_s4_2_fold_is_str_lower_once_per_piece():
    got = intake("Hello WORLD hElLo")
    assert got.words == ("hello", "world", "hello")
    assert got.forms == ("Hello", "WORLD", "hElLo")
    assert all(fold(form) == form.lower() == word for form, word in zip(got.forms, got.words))


def test_s4_2_fold_is_lower_and_not_casefold():
    got = intake("Stra\u00dfe \u00df")
    assert got.words == ("stra\u00dfe", "\u00df")          # casefold would give "strasse", "ss"
    assert fold("\u01c5") == "\u01c6"                       # titlecase digraph
    assert fold("\uff21\uff22\uff23") == "\uff41\uff42\uff43"  # fullwidth, no NFKC


# ---------------------------------------------------------------- S4.3 the three tuples
@pytest.mark.parametrize("text, words, forms, seps", [
    ("a", ("a",), ("a",), ("", "")),
    ("a b", ("a", "b"), ("a", "b"), ("", " ", "")),
    (" A,  b!", ("a", "b"), ("A", "b"), (" ", ",  ", "!")),
    ("  leading and trailing  ", ("leading", "and", "trailing"),
     ("leading", "and", "trailing"), ("  ", " ", " ", "  ")),
    ("x_y", ("x", "y"), ("x", "y"), ("", "_", "")),
    ("abc123", ("abc123",), ("abc123",), ("", "")),
    ("a\u00a0b", ("a", "b"), ("a", "b"), ("", "\u00a0", "")),
    ("cafe\u0301 e\u0301", ("cafe", "e"), ("cafe", "e"), ("", "\u0301 ", "\u0301")),
])
def test_s4_3_layout(text, words, forms, seps):
    assert intake(text) == (words, forms, seps)


def test_s4_3_seps_has_one_more_entry_and_no_empty_inner_separator():
    for text in sweep_texts():
        got = intake(text)
        assert len(got.forms) == len(got.words)
        assert len(got.seps) == len(got.words) + 1
        assert all(sep != "" for sep in got.seps[1:-1])
        assert all(form != "" for form in got.forms)
        assert all(form.isalnum() for form in got.forms)
        assert not any(ch.isalnum() for sep in got.seps for ch in sep)


# ---------------------------------------------------------------- S4.4 lossless rebuild
def test_s4_4_rebuild_on_every_short_string_of_the_sweep():
    n = 0
    for text in sweep_texts():
        got = intake(text)
        assert rebuild(got.forms, got.seps) == text
        assert got == textsplit.split_intake(text)
        n += 1
    assert n == 4681


def test_s4_4_rebuild_with_every_code_point_of_planes_0_to_2():
    """One text per code point (lone surrogates included): the character between a
    letter and a capital, so it is either joined to them or a separator between them."""
    for cp in range(0x30000):
        text = "a" + chr(cp) + "B"
        got = intake(text)
        assert rebuild(got.forms, got.seps) == text, hex(cp)
        assert got == textsplit.split_intake(text), hex(cp)


def test_s4_4_rebuild_on_the_seed_and_the_cue_file():
    texts = corpus.load_seed().texts() + corpus.load_cues().texts()
    assert len(texts) == 349 + 1534
    for text in texts:
        got = intake(text)
        assert rebuild(got.forms, got.seps) == text


def test_rebuild_refuses_a_wrong_number_of_separators():
    assert rebuild((), ("",)) == ""
    assert rebuild(("a",), ("", "")) == "a"
    for forms, seps in ((("a",), ("",)), (("a",), ("", "", "")), ((), ())):
        with pytest.raises(ValueError):
            rebuild(forms, seps)


def test_intake_refuses_what_is_not_a_string():
    for bad in (None, b"abc", 0, ["a"]):
        with pytest.raises(TypeError):
            intake(bad)


# ---------------------------------------------------------------- S4.5 wordless lines
@pytest.mark.parametrize("text", ["", "...", "?!", "   ", "\u2014 \u2014", "\r\n\t", "\u0301"])
def test_s4_5_a_line_with_no_word(text):
    assert intake(text) == ((), (), (text,))
    assert rebuild((), (text,)) == text


# ---------------------------------------------------------------- S4.6 the U+0130 case
def test_s4_6_the_word_of_istanbul_is_kept_whole():
    got = intake(ISTANBUL)
    assert got == ((ISTANBUL_WORD,), (ISTANBUL,), ("", ""))
    word = got.words[0]
    assert len(word) == 9 and word[1] == "\u0307"
    assert not word[1].isalnum()             # the word holds a character segment() splits on
    assert rebuild(got.forms, got.seps) == ISTANBUL


def test_s4_6_intake_of_the_word_itself_gives_two_words():
    """What S14.9 describes for a forced case fallback: the word used as text."""
    assert intake(ISTANBUL_WORD) == (("i", "stanbul"), ("i", "stanbul"), ("", "\u0307", ""))


def test_s4_6_inside_a_line():
    got = intake("In \u0130stanbul, \u0130ST")
    assert got.words == ("in", ISTANBUL_WORD, "i\u0307st")
    assert got.forms == ("In", ISTANBUL, "\u0130ST")
    assert got.seps == ("", " ", ", ", "")


# ---------------------------------------------------------------- FX15 and FX14
def test_the_23_hand_cases_of_fx15(hand_items):
    assert len(hand_items) == 23
    for name, item in hand_items:
        got = intake(item["text"])
        assert list(got.words) == item["words"], name
        assert list(got.forms) == item["forms"], name
        assert list(got.seps) == item["seps"], name
        kinds = {True: "word", False: "sep"}
        assert [[kinds[w], p] for w, p in textsplit.pieces(item["text"])] == item["pieces"], name


def test_intake_of_dont_of_fx14(fixtures):
    item = fixtures["groups"]["misc"]["items"]["intake_of_dont"]
    got = intake(item["text"])
    assert list(got.words) == item["words"] == ["don", "t"]
    assert list(got.seps) == item["seps"]


# ---------------------------------------------------------------- the test-side split (DP 4)
def test_textsplit_pieces_are_maximal_runs():
    assert textsplit.pieces("") == []
    assert textsplit.pieces("don't") == [(True, "don"), (False, "'"), (True, "t")]
    assert textsplit.pieces("  a1 ,b") == [(False, "  "), (True, "a1"), (False, " ,"), (True, "b")]
    for text in sweep_texts():
        pieces = textsplit.pieces(text)
        assert "".join(piece for _, piece in pieces) == text
        assert all(piece != "" for _, piece in pieces)
        assert all(a[0] != b[0] for a, b in zip(pieces, pieces[1:]))
        for is_word, piece in pieces:
            assert all(ch.isalnum() == is_word for ch in piece)


def test_textsplit_layout_is_written_out_by_hand():
    assert textsplit.split_intake("") == ((), (), ("",))
    assert textsplit.split_intake("...") == ((), (), ("...",))
    assert textsplit.split_intake(" A,  b!") == (("a", "b"), ("A", "b"), (" ", ",  ", "!"))
    assert textsplit.split_intake(ISTANBUL) == ((ISTANBUL_WORD,), (ISTANBUL,), ("", ""))


def test_textsplit_is_independent_of_the_package_and_of_segment():
    """DP 4: the split uses itertools.groupby and nothing from the folder."""
    source = (paths.HERE / "tests" / "textsplit.py").read_bytes().decode("utf-8")
    imported, names = set(), set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
    assert imported == {"itertools"}
    assert "groupby" in names and "isalnum" in names
    assert not names & {"segment", "intake", "parta", "vload", "__import__", "importlib"}
    assert "groupby(text, key=str.isalnum)" in source


# ---------------------------------------------------------------- true by construction
def test_true_by_construction_s4_11_not_evidence(hand_items):
    """TRUE BY CONSTRUCTION (S4.11; PREREG C0). These asserts cannot fail and are not
    evidence: fold is idempotent, and no word equals <START> or <END>, because a word
    piece has only alphanumeric characters and "<" is not one. Kept and labelled."""
    texts = ([item["text"] for _, item in hand_items] + list(corpus.load_seed().texts())
             + ["<START>", "<END>", "<START> a <END>"] + list(sweep_texts()))
    for text in texts:
        for word in intake(text).words:
            assert fold(fold(word)) == fold(word)
            assert word != symbols.START and word != symbols.END


def test_the_boundary_strings_as_text_give_ordinary_words():
    """Not one of the asserts above: this one depends on the split and on the fold."""
    assert intake("<START>") == (("start",), ("START",), ("<", ">"))
    assert intake("<END> <START>").words == ("end", "start")
