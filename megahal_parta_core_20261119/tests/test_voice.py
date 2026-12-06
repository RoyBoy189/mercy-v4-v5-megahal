"""Tests of parta/voice.py: the voice measure (BUILD_SPEC S17). Development only (PREREG P2.6).

The expected values come from the vendored LetterPrior and normalize called directly
(tests/voiceside.py) and from the text of S17.4 to S17.10; the registered sizes are check
C9's. Item ids are (id, text) pairs as S17.8 says.
"""

import ast
import codecs

import pytest

from parta import errors
from parta import paths
from parta import rng
from parta import voice
from tests import voiceside

BASE = "dev-20261119"
FX14 = "  Hello,  World!\n\t2nd "            # PREREG C9.1, FIXTURES misc (17 characters)


def items(prefix, texts):
    return [("%s:%d" % (prefix, i), text) for i, text in enumerate(texts)]


LINES_A = ["the cat sat on the mat", "a dog ran far", "cats and dogs and mats"]
LINES_B = [codecs.encode(t, "rot_13") for t in LINES_A] + ["zzz qqq"]


# ------------------------------------------------------------------ S17.2, S17.3
def test_chars_counts_normalised_characters():
    assert voice.chars(FX14) == 17 == voiceside.chars(FX14)
    assert voiceside.normalize(FX14) == "hello# world# #nd"
    assert voice.chars("") == 0 == voice.chars(" \t\n ")
    assert voice.chars("...") == 3                       # '#' per character
    with pytest.raises(ValueError):
        voice.chars(None)


def test_a_model_learns_each_line_from_an_empty_context_and_remembers_its_ids():
    model = voice.train(items("a", LINES_A), "a")
    side = voiceside.trained(LINES_A)
    assert model.prior.to_json().replace('"name":"a"', '"name":"test side"') == side.to_json()
    joined = voiceside.trained([" ".join(LINES_A)])
    assert model.prior.to_json() != joined.to_json().replace('"name":"test side"', '"name":"a"')
    assert model.ids == frozenset({"a:0", "a:1", "a:2"})
    assert model.chars == sum(voiceside.chars(t) for t in LINES_A)
    assert type(model.prior) is voiceside.letter_prior_class()     # the vendored class itself


@pytest.mark.parametrize("bad", [[("x", 1)], [("x",)], ["x"], [(1, "x")], [["x", "y"]]])
def test_an_item_is_an_id_text_pair_of_strings(bad):
    with pytest.raises(ValueError):
        voice.train(bad, "m")


# ------------------------------------------------------------------ S17.4
def test_bpc_scores_each_line_separately_and_never_joins_them():
    model = voice.train(items("a", LINES_A), "a")
    side = voiceside.trained(LINES_A)
    block = items("b", LINES_B)
    scores = [voiceside.line_score(side, t) for _i, t in block]
    want = sum(b for b, _c in scores) / sum(c for _b, c in scores)
    assert voice.bpc(model, block) == pytest.approx(want, abs=1e-12)
    two = block[:2]
    (b1, c1), (b2, c2) = scores[:2]
    assert voice.bpc(model, two) == (b1 + b2) / (c1 + c2)            # PREREG C9.2, exactly
    joined_bits, joined_chars = voiceside.line_score(side, " ".join(t for _i, t in block))
    assert abs(voice.bpc(model, block) - joined_bits / joined_chars) > 1e-6


def test_bpc_is_none_with_no_character_and_refuses_a_training_id():
    model = voice.train(items("a", LINES_A), "a")
    assert voice.bpc(model, []) is None
    assert voice.bpc(model, [("e:0", ""), ("e:1", "   ")]) is None
    with pytest.raises(errors.VoiceLeakError):
        voice.bpc(model, [("a:1", "anything")])


# ------------------------------------------------------------------ S17.5, S17.8
def test_d_is_heard_minus_voice_so_it_is_positive_closer_to_the_voice():
    v = voice.train(items("v", ["aaaa aaaa", "abab abab"]), "voice")
    h = voice.train(items("h", ["zzzz zzzz", "zyzy zyzy"]), "heard")
    block = [("t:0", "aaaa abab")]
    d = voice.D(block, v, h)
    assert d > 0 and voice.D([("t:1", "zzzz zyzy")], v, h) < 0
    sv, sh = voiceside.trained(["aaaa aaaa", "abab abab"]), voiceside.trained(["zzzz zzzz", "zyzy zyzy"])
    bv, cv = voiceside.line_score(sv, "aaaa abab")
    bh, ch = voiceside.line_score(sh, "aaaa abab")
    assert d == bh / ch - bv / cv


def test_d_identities():
    """PREREG C9.2: the same lines give 0.0 exactly; a heard model with no character, or a
    block with no character, gives None; an id of either model raises."""
    a = voice.train(items("s", LINES_A), "a")
    b = voice.train(list(reversed(items("s", LINES_A))), "b")
    assert voice.D(items("t", LINES_B), a, b) == 0.0
    nothing, wordless = voice.train([], "n"), voice.train([("w:0", ""), ("w:1", "  ")], "w")
    assert voice.D(items("t", LINES_B), a, nothing) is None
    assert voice.D(items("t", LINES_B), a, wordless) is None
    assert voice.D([("t:0", ""), ("t:1", " ")], a, b) is None
    h = voice.train(items("h", LINES_B), "h")
    with pytest.raises(errors.VoiceLeakError):
        voice.D([("s:0", "x")], a, h)
    with pytest.raises(errors.VoiceLeakError):
        voice.D([("h:2", "x")], a, h)
    with pytest.raises(errors.VoiceLeakError):          # also when the heard model is empty
        voice.D([("s:0", "x")], a, nothing)


def test_no_function_scores_a_reply_record():
    """S17.8, S1.5: the public names of the module are those of S20.2 (and the model class)."""
    public = {n for n in dir(voice) if not n.startswith("_") and callable(getattr(voice, n))}
    assert public == {"train", "chars", "bpc", "D", "equalise", "block_statistic",
                      "permutation_test", "VoiceModel"}


# ------------------------------------------------------------------ S17.6, S17.7
def _expected_equalise(a, b, label):
    """S17.6 written out from the text, with the package's shuffle on a stream of its own."""
    ta, tb = (sum(voiceside.chars(t) for _i, t in s) for s in (a, b))
    if ta == tb:
        return list(a), list(b), {"larger": None, "target": ta, "taken": ta, "gap": 0,
                                  "not_taken_min": None}, 0
    larger = "a" if ta > tb else "b"
    other = a if larger == "a" else b
    target = min(ta, tb)
    stream = rng.Stream.labelled(BASE, label)
    kept, total, skipped = [], 0, []
    for item in rng.shuffle(other, stream):
        c = voiceside.chars(item[1])
        if total + c <= target:
            kept.append(item)
            total += c
        else:
            skipped.append(c)
    info = {"larger": larger, "target": target, "taken": total, "gap": target - total,
            "not_taken_min": min(skipped) if skipped else None}
    out = (kept, list(b), info) if larger == "a" else (list(a), kept, info)
    return out + (stream.draws,)


@pytest.mark.parametrize("a_texts, b_texts", [
    (["abc", "de"], ["abcdefghij", "a", "b", "cd", "efghijklmnop", "q"]),
    (["abcdefghij", "a", "b", "cd", "efghijklmnop", "q"], ["abc", "de"]),
    (["abcd"], ["dcba"]),
    (["xyz", "w"], ["hello world", "hi", "a", "bb", "ccc"]),
])
def test_equalise_walks_the_whole_seeded_order(a_texts, b_texts):
    a, b = items("a", a_texts), items("b", b_texts)
    stream = rng.Stream.labelled(BASE, "voice|test|eq")
    kept_a, kept_b, info = voice.equalise(a, b, stream)
    want_a, want_b, want_info, draws = _expected_equalise(a, b, "voice|test|eq")
    assert (kept_a, kept_b, info) == (want_a, want_b, want_info)
    assert stream.draws == draws
    faults, _w = voiceside.equalise_faults(a, b, kept_a, kept_b, info)
    assert faults == []


def test_equalise_skips_a_line_that_does_not_fit_and_goes_on():
    """S17.6 'otherwise skip that line and go on': with a target of 3 and lines of 10, 1, 1
    and 1 characters, the three short lines are taken in every seeded order."""
    for n in range(20):
        a, b = items("a", ["abc"]), items("b", ["abcdefghij", "x", "y", "z"])
        kept_a, kept_b, info = voice.equalise(a, b, rng.Stream.labelled(BASE, "voice|t|%d" % n))
        assert kept_a == a and sorted(kept_b) == [("b:1", "x"), ("b:2", "y"), ("b:3", "z")]
        assert info == {"larger": "b", "target": 3, "taken": 3, "gap": 0, "not_taken_min": 10}


def test_equalise_with_equal_totals_draws_nothing():
    stream = rng.Stream.labelled(BASE, "voice|t|equal")
    a, b = items("a", ["ab", "cd"]), items("b", ["wxyz"])
    assert voice.equalise(a, b, stream) == (a, b, {"larger": None, "target": 4, "taken": 4,
                                                   "gap": 0, "not_taken_min": None})
    assert stream.draws == 0


# ------------------------------------------------------------------ S17.9
def _blocks():
    return {"b0": items("b0", ["the cat sat", "on the mat"]),
            "b1": items("b1", [codecs.encode("the dog ran", "rot_13"), "far away"]),
            "b2": items("b2", ["a cat and a mat"]),
            "b3": items("b3", [codecs.encode("a dog and a log", "rot_13")]),
            "b4": items("b4", ["the mat sat"]),
            "b5": items("b5", [codecs.encode("the log ran", "rot_13")])}


LABELS = {"b0": "V", "b1": "H", "b2": "V", "b3": "H", "b4": "V", "b5": "H"}


def test_block_statistic_is_mean_d_of_v_minus_mean_d_of_h():
    blocks = _blocks()
    train, test = {"b0", "b1"}, {"b2", "b3", "b4", "b5"}
    got = voice.block_statistic(blocks, LABELS, train, test, rng.Stream.labelled(BASE, "voice|t|bs"))
    v_set, h_set = blocks["b0"], blocks["b1"]
    kept_v, kept_h, _info = voice.equalise(v_set, h_set, rng.Stream.labelled(BASE, "voice|t|bs"))
    want = voiceside.statistic(kept_v, kept_h, blocks, LABELS, test)
    assert got == pytest.approx(want, abs=1e-12) and got > 0
    # block-id order: the dict's order does not matter
    shuffled = {k: blocks[k] for k in ("b5", "b3", "b1", "b4", "b2", "b0")}
    assert voice.block_statistic(shuffled, LABELS, train, test,
                                 rng.Stream.labelled(BASE, "voice|t|bs")) == got


def test_block_statistic_leaves_out_a_test_block_with_no_character():
    blocks = dict(_blocks(), b6=[("b6:0", "...?")], b7=[("b7:0", "  ")])
    labels = dict(LABELS, b6="V", b7="H")
    stream = lambda: rng.Stream.labelled(BASE, "voice|t|left")
    with_empty = voice.block_statistic(blocks, labels, {"b0", "b1"},
                                       {"b2", "b3", "b4", "b5", "b7"}, stream())
    without = voice.block_statistic(blocks, labels, {"b0", "b1"}, {"b2", "b3", "b4", "b5"}, stream())
    assert with_empty == without
    with pytest.raises(ValueError):          # the H test group has no D left
        voice.block_statistic(blocks, labels, {"b0", "b1"}, {"b2", "b7"}, stream())


@pytest.mark.parametrize("case", ["ids meet", "heard set empty after equalising",
                                  "a test group is empty", "no train block labelled H",
                                  "an id with no block", "a label that is not V or H"])
def test_block_statistic_refuses_an_undefined_statistic(case):
    blocks, labels, train, test = _blocks(), dict(LABELS), {"b0", "b1"}, {"b2", "b3"}
    if case == "ids meet":
        test = {"b1", "b2", "b3"}
    elif case == "heard set empty after equalising":      # PREREG C8.16's call
        blocks = {"b0": [("b0:0", "ab")], "b1": [("b1:0", "abcdef"), ("b1:1", "ghijkl")],
                  "b2": [("b2:0", "cd")], "b3": [("b3:0", "ef")]}
    elif case == "a test group is empty":
        test = {"b2", "b4"}
    elif case == "no train block labelled H":
        train = {"b0", "b4"}
        test = {"b2", "b3"}
    elif case == "an id with no block":
        test = {"b2", "b3", "b9"}
    else:
        labels["b3"] = "X"
    with pytest.raises(ValueError):
        voice.block_statistic(blocks, labels, train, test, rng.Stream.labelled(BASE, "voice|t|e"))


# ------------------------------------------------------------------ S17.10
def _own_test(blocks, labels, train, test, b, label):
    """S17.10 written out from the text by test code, with the package's block_statistic."""
    train_o, test_o = sorted(train), sorted(test)
    t_obs = voice.block_statistic(blocks, labels, train, test, rng.Stream.labelled(BASE, label + "|obs"))
    count, seen = 0, []
    for r in range(1, b + 1):
        stem = label + "|perm|%d" % r
        new = dict(labels)
        for ids, part in ((train_o, "|train"), (test_o, "|test")):
            new.update(zip(ids, rng.shuffle([labels[x] for x in ids],
                                            rng.Stream.labelled(BASE, stem + part))))
        seen.append(new)
        t_r = voice.block_statistic(blocks, new, train, test, rng.Stream.labelled(BASE, stem + "|eq"))
        count += abs(t_r) >= abs(t_obs)
    return t_obs, count, seen


def test_permutation_test_is_what_s17_10_says():
    blocks = dict(_blocks(), b6=items("b6", ["the cat ran"]), b7=items("b7", ["a mat sat"]))
    labels = dict(LABELS, b6="V", b7="H")
    train, test = {"b0", "b1", "b4", "b5"}, {"b2", "b3", "b6", "b7"}
    res = voice.permutation_test(blocks, labels, train, test, 9, BASE, "voice|t|perm")
    t_obs, count, seen = _own_test(blocks, labels, train, test, 9, "voice|t|perm")
    assert res == {"T_obs": t_obs, "B": 9, "count_ge": count, "p": (1 + count) / 10}
    assert type(res["count_ge"]) is int and type(res["p"]) is float
    for new in seen:                       # group sizes are kept within train and within test
        assert sorted(new[x] for x in train) == ["H", "H", "V", "V"]
        assert sorted(new[x] for x in test) == ["H", "H", "V", "V"]
    assert any(new != labels for new in seen)


def test_each_permutation_equalises_with_a_subsample_of_its_own(monkeypatch):
    """S17.10 (slice 10's fault V07): the observed fit equalises with the stream
    label + "|obs", and fit r of the B permutations with label + "|perm|r|eq": B + 1 distinct
    streams, one per fit, in that order. A test that reused one subsample for every
    permutation would equalise B + 1 times with the same stream. Test-only guard; it adds no
    pass condition."""
    seen = []
    real = voice.equalise

    def spy(items_a, items_b, stream):
        seen.append(stream.key_hex)
        return real(items_a, items_b, stream)
    monkeypatch.setattr(voice, "equalise", spy)
    blocks = dict(_blocks(), b6=items("b6", ["the cat ran"]), b7=items("b7", ["a mat sat"]))
    labels = dict(LABELS, b6="V", b7="H")
    voice.permutation_test(blocks, labels, {"b0", "b1", "b4", "b5"}, {"b2", "b3", "b6", "b7"}, 5,
                           BASE, "voice|t|own")
    want = [rng.Stream.labelled(BASE, "voice|t|own|obs").key_hex] + [
        rng.Stream.labelled(BASE, "voice|t|own|perm|%d|eq" % r).key_hex for r in range(1, 6)]
    assert seen == want
    assert len(set(seen)) == 6


def test_the_tie_case_of_c9_7_part_5():
    blocks = {"t0": [("t0:0", "aaaa")], "t1": [("t1:0", "bbbb")], "t2": [("t2:0", "aaaa")],
              "t3": [("t3:0", "bbbb")]}
    labels = {"t0": "V", "t1": "H", "t2": "V", "t3": "H"}
    res = voice.permutation_test(blocks, labels, {"t0", "t1"}, {"t2", "t3"}, 99, BASE, "voice|C9g|tie")
    assert res["T_obs"] != 0 and res["count_ge"] == 99 and res["p"] == 1.0


def test_permutation_test_refuses_a_block_with_no_character_before_step_1(monkeypatch):
    """PREREG C8.16's call: the test block b3 has no normalised character."""
    called = []
    real = voice._statistic
    monkeypatch.setattr(voice, "_statistic", lambda *a: called.append(a) or real(*a))
    blocks = {"b0": [("b0:0", "ab")], "b1": [("b1:0", "cd")], "b2": [("b2:0", "ef")],
              "b3": [("b3:0", "")]}
    labels = {"b0": "V", "b1": "H", "b2": "V", "b3": "H"}
    with pytest.raises(ValueError):
        voice.permutation_test(blocks, labels, {"b0", "b1"}, {"b2", "b3"}, 1, BASE, "voice|C8|s17_10")
    blocks["b3"] = [("b3:0", "gh")]
    blocks["b0"] = [("b0:0", "!? "), ("b0:1", "")]          # '!?' has two characters
    assert voice.permutation_test(blocks, labels, {"b0", "b1"}, {"b2", "b3"}, 1, BASE, "voice|t|ok")
    assert len(called) == 2
    called.clear()
    blocks["b0"] = [("b0:0", "   ")]                         # a train block with no character
    with pytest.raises(ValueError):
        voice.permutation_test(blocks, labels, {"b0", "b1"}, {"b2", "b3"}, 1, BASE, "voice|t|ok")
    assert called == []


def test_permutation_test_lets_an_undefined_permutation_through(monkeypatch):
    """S17.10: a permutation whose statistic raises is never skipped."""
    real = voice._statistic
    calls = []

    def flaky(blocks, labels, train, test, stream):
        calls.append(1)
        if len(calls) == 3:
            raise ValueError("undefined (S17.9)")
        return real(blocks, labels, train, test, stream)
    monkeypatch.setattr(voice, "_statistic", flaky)
    with pytest.raises(ValueError):
        voice.permutation_test(_blocks(), LABELS, {"b0", "b1"}, {"b2", "b3", "b4", "b5"}, 5, BASE,
                               "voice|t|through")
    assert len(calls) == 3


@pytest.mark.parametrize("b, label", [(0, "voice|x"), (-1, "voice|x"), (2.0, "voice|x"),
                                      (True, "voice|x"), (3, "C9|x")])
def test_permutation_test_refuses_a_bad_b_or_label(b, label):
    with pytest.raises(ValueError):
        voice.permutation_test(_blocks(), LABELS, {"b0", "b1"}, {"b2", "b3"}, b, BASE, label)


# ------------------------------------------------------------------ S17.11
def test_seed_against_pool_gives_d_only():
    out = voice._d_over_subsamples(items("v", LINES_A), items("h", LINES_B),
                                   {"seed": items("s", ["the mat"]), "pool": items("p", ["gur zng"])},
                                   BASE, ["voice|seedpool|%d" % s for s in range(10)])
    assert sorted(out) == ["mean", "values"]
    assert all(len(v) == 10 for v in out["values"].values())
    assert out["mean"]["seed"] == sum(out["values"]["seed"]) / 10
    assert out["mean"]["seed"] > 0 > out["mean"]["pool"]


# ------------------------------------------------------------------ S17.1, S20.3, C10.5
def test_the_letter_model_is_reached_through_the_vendor_loader_only():
    tree = ast.parse((paths.HERE / "parta" / "voice.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
    assert names == {"parta", "parta.vendor"}
    assert type(voice.train([], "x").prior).__module__.endswith("letter_prior")
    source = (paths.HERE / "parta" / "voice.py").read_text(encoding="utf-8")
    assert "log2" not in source and "def prob" not in source and "def update" not in source
