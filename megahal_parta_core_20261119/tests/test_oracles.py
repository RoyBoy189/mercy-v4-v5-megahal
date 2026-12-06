"""The oracle loader and adapters (BUILD_SPEC S20.4; PREREG P3.2, P4.7, P8.5).

Each oracle is shown to work by reproducing numbers of FIXTURES.json through it: REF and
CHK core on group `tiny`; CHK walks on group `seed_rule`, which holds every value that
walks.py produced (group `tiny` has none).
"""

import json
import sys
from fractions import Fraction

import pytest

from parta import errors
from parta import paths
from parta import symbols
from tests import oracle_load

# PREREG P3.2: file -> (sha256, bytes)
P3_2 = {
    "oracles/ref2.py": (
        "072bdebc23f4b97cbc081923ce319fed77f4e51f584f530c909896b46e7df95e", 14978),
    "oracles/ref2_output.txt": (
        "170aac2b04813773e7f331e3c3db4074582bdddf145a7307f0875cac284b1be5", 4741),
    "oracles/v3check_rederive3/core.py": (
        "41f1df18ffece858d58761879155383097f952881e1e7954b76f9b6379580187", 10904),
    "oracles/v3check_rederive3/walks.py": (
        "f76cd3fb8109e438b882c60c6b640b11419bfb4016f4ffb1b824392dafbfd7fd", 12994),
}
TAUS = (Fraction(0), Fraction(1, 2), Fraction(1))


@pytest.fixture(scope="module")
def oracles():
    return oracle_load.load()


@pytest.fixture(scope="module")
def tiny(fixtures):
    return fixtures["groups"]["tiny"]["items"]


def lines_of(corpus_item, cls="seed"):
    """(line id, word tuple) of the lines of one class of a fixture corpus."""
    cls_of = {lid: c for lid, c, _ in corpus_item["log"]}
    return [(lid, tuple(words)) for lid, words in corpus_item["words"] if cls_of[lid] == cls]


def frac(text):
    a, b = text.split("/")
    return Fraction(int(a), int(b))


# ---------------------------------------------------------------- loading
def test_the_four_executed_files_are_those_of_p3_2(oracles, fixtures):
    assert oracle_load.EXECUTED == tuple(P3_2)
    assert oracles.files == [
        {"file": rel, "sha256": sha, "bytes": size} for rel, (sha, size) in P3_2.items()]
    assert oracles.files == fixtures["meta"]["oracles_executed"]


def test_ref_output_equals_the_saved_output(oracles):
    assert oracles.ref_output_ok is True
    saved = (paths.HERE / oracle_load.REF_OUTPUT_FILE).read_bytes()
    assert b"\r\n" in saved  # the saved file has CRLF line ends (P3.2)
    assert oracles.ref_output == saved.decode("utf-8").replace("\r\n", "\n")
    assert oracles.ref_output.splitlines()[0].startswith("V 12 n0 20 q0 12 floor ")


def test_core_alias_exists_only_while_walks_loads(oracles):
    assert "core" not in sys.modules
    assert oracles.walks.ClassTables is oracles.core.ClassTables  # from core import *
    assert paths.is_under(oracles.core.__file__, paths.HERE / "oracles")
    assert oracle_load.load() is oracles  # one load per process


def test_sentinel_map(oracles):
    assert (oracles.ref.START, oracles.ref.END) == ("<s>", "</s>")
    assert (oracles.core.START, oracles.core.END) == (symbols.START, symbols.END)
    assert oracles.to_ref("<START>") == "<s>" and oracles.to_ref("<END>") == "</s>"
    assert oracles.from_ref("<s>") == "<START>" and oracles.from_ref("</s>") == "<END>"
    assert oracles.to_ref("dog") == "dog" == oracles.from_ref("dog")


# ---------------------------------------------------------------- REF on group tiny
def test_ref_reproduces_the_scoring_probabilities(oracles, tiny):
    tab = oracles.ref_tab(lines_of(tiny["corpus"]))
    rows = tiny["scoring_probabilities"]["rows"]
    assert len(rows) == 5
    for row in rows:  # P(dog|-), P(dog|my), P(dog|love my), P(name|love my), P(zebra|love my)
        got = oracles.ref_P(tab, row["w"], row["ctx"])
        assert got == row["float"]
        assert abs(got - frac(row["exact"])) <= 1e-15


def test_ref_reproduces_bits_per_word_through_the_sentinel_map(oracles, tiny):
    tab = oracles.ref_tab(lines_of(tiny["corpus"]))
    checked = 0
    for row in tiny["bits_per_word"]["rows"]:
        for w, ctx, exact in row["predicted"]:  # contexts hold <START>, symbols hold <END>
            assert abs(oracles.ref_P(tab, w, ctx) - frac(exact)) <= 1e-15
        if "oracle_bits_per_word" in row:  # REF's own function, on its built-in TINY
            assert oracles.ref.bits_per_word(list(row["words"])) == row["oracle_bits_per_word"]
            checked += 1
    assert checked >= 3


def test_ref_reproduces_the_dial_table(oracles, tiny):
    tab = oracles.ref_tab(lines_of(tiny["corpus"]))
    item = tiny["dial_table_love_my"]
    assert [row["tau"] for row in item["rows"]] == [[0, 1], [1, 2], [1, 1]]
    for row in item["rows"]:
        tau = Fraction(*row["tau"])
        got = oracles.ref_G(tab, item["ctx"], float(tau))
        want = {w: frac(p) for w, _, p in row["candidates"]}
        assert set(got) == set(want)
        for w in want:
            assert abs(got[w] - want[w]) <= 1e-15
    assert oracles.ref_G(tab, ["zebra"], 0) is None
    end = oracles.ref_G(tab, ["my", "dog"], 0)  # the only successor is the boundary symbol
    assert end == {"<END>": 1.0}


# ---------------------------------------------------------------- CHK core on group tiny
def test_chk_reproduces_the_counts(oracles, tiny):
    voice = oracles.chk_tables(lines_of(tiny["corpus"]), "seed")
    assert [voice.fwd.q(0, ()), voice.fwd.n(0, ()), voice.fwd.q(0, ())] == [12, 20, 12]
    assert [12, 20, 12] == tiny["corpus"]["voice_V_n0_q0"]
    counts = tiny["counts"]
    assert (counts["V"], counts["n0"], counts["q0"]) == (12, 20, 12)
    assert sorted(voice.vocab) == counts["voice_vocabulary"]
    inputs = tiny["dial_inputs_love_my"]
    assert voice.fwd.n(1, ("my",)) == inputs["n1"] == 3
    assert voice.fwd.n(2, ("love", "my")) == inputs["n2"] == 2
    assert voice.fwd.q(2, ("love", "my")) == inputs["q2"] == 2


def test_chk_reproduces_the_dial_table_exactly(oracles, tiny):
    voice = oracles.chk_tables(lines_of(tiny["corpus"]), "seed")
    item = tiny["dial_table_love_my"]
    for row in item["rows"]:
        got = oracles.core.G(voice.fwd, tuple(item["ctx"]), Fraction(*row["tau"]))
        want = {w: frac(p) for w, _, p in row["candidates"]}
        assert {w: Fraction(p) for w, p in got.items() if p != 0} == want  # 4/9, 4/9, 1/9 ...


def test_chk_exact_prob_with_empty_heard_table_and_beta_0(oracles, tiny):
    voice = oracles.chk_tables(lines_of(tiny["corpus"]), "seed")
    item = tiny["seeded_i_love_my_dog"]
    assert item["per_seed_layout"] == "[seed word, exact, ref2.p_seeded float, R3.exact_prob float]"
    seen = 0
    for row in item["rows"]:
        tau = Fraction(*row["tau"])
        plain = int(tau) if tau.denominator == 1 else float(tau)
        for seed, exact, _ref_float, chk_float in row["per_seed"]:
            got = oracles.chk_exact_prob(item["words"], voice, plain, seed)
            assert got == chk_float
            assert abs(got - frac(exact)) <= 1e-15
            seen += 1
    assert seen == 12
    assert oracles.chk_exact_prob(["i", "love", "zebra"], voice, 1, None) == 0.0


# ---------------------------------------------------------------- CHK walks on group seed_rule
def test_walks_reproduces_the_seed_weights(oracles, fixtures):
    items = fixtures["groups"]["seed_rule"]["items"]
    tiny8 = items["corpus"]
    voice = oracles.chk_tables(lines_of(tiny8, "seed"), "seed")
    df = {word: n for word, n in tiny8["df"]}
    assert tiny8["N"] == 8
    done = 0
    for name in ("do_you_like_birds", "my_dog", "i_love_my_dog_four_candidates",
                 "my_my_dog_repeated_word"):
        item = items[name]
        words, weights = oracles.walks.seed_weights(item["partner_words"], voice, 8, df)
        assert sorted(zip(words, weights)) == [tuple(p) for p in item["oracle_seed_weights"]]
        done += len(words)
    assert done == 9
    assert items["dogs"]["oracle_seed_weights"] is None  # no known word: no seed
    assert oracles.walks.seed_weights(items["dogs"]["partner_words"], voice, 8, df) is None


# ---------------------------------------------------------------- refusals (copies in basetemp)
def copy_of_oracles(dst_root):
    for rel in (oracle_load.MANIFEST,) + oracle_load.EXECUTED:
        target = dst_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((paths.HERE / rel).read_bytes())


def test_an_untouched_copy_verifies(tmp_path, monkeypatch):
    copy_of_oracles(tmp_path)
    monkeypatch.setattr(oracle_load, "ROOT", tmp_path)
    blobs = oracle_load.read_verified()
    assert {rel: len(data) for rel, data in blobs.items()} == {
        rel: size for rel, (_, size) in P3_2.items()}


@pytest.mark.parametrize("rel", sorted(P3_2))
def test_a_tampered_oracle_is_refused_before_anything_runs(rel, tmp_path, monkeypatch):
    copy_of_oracles(tmp_path)
    target = tmp_path / rel
    target.write_bytes(target.read_bytes() + b"\n# changed\n")
    executed = []
    monkeypatch.setattr(oracle_load, "ROOT", tmp_path)
    monkeypatch.setattr(oracle_load, "_CACHE", {})
    monkeypatch.setattr(oracle_load, "_run", lambda *args: executed.append(args[0]))
    with pytest.raises(errors.InputHashError):
        oracle_load.load()
    assert executed == []  # all four files are checked before the first one is executed
    assert oracle_load._CACHE == {} and "core" not in sys.modules


def test_a_file_whose_role_is_not_executed_is_refused(tmp_path, monkeypatch):
    copy_of_oracles(tmp_path)
    path = tmp_path / oracle_load.MANIFEST
    manifest = json.loads(path.read_bytes().decode("utf-8"))
    for row in manifest["files"]:
        if row["file"] == "oracles/v3check_rederive3/walks.py":
            row["role"] = "evidence only"
    path.write_bytes(json.dumps(manifest).encode("utf-8"))
    monkeypatch.setattr(oracle_load, "ROOT", tmp_path)
    monkeypatch.setattr(oracle_load, "_CACHE", {})
    with pytest.raises(errors.InputHashError):
        oracle_load.load()
