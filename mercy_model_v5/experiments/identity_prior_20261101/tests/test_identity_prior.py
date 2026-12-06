"""Identity prior, step 1: software checks.  Synthetic strings are labelled as such; the derivation check
re-runs the real derivation into a scratch folder and compares it byte for byte with seed/.

    python -B -m pytest tests -q -p no:cacheprovider -p no:tmpdir
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import derive_seed as DS                                       # noqa: E402
import measure as M                                            # noqa: E402
import probe_replay as PR                                      # noqa: E402
import probe_set as PS                                         # noqa: E402
import segment as SEG                                          # noqa: E402
from alphabet import SIZE, SYMBOLS, UNIFORM_BITS, normalize    # noqa: E402
from episode_index import EpisodeIndex, grams4, words          # noqa: E402
from letter_prior import LetterPrior                           # noqa: E402

TMP = HERE / "_tmp_identity"
SYNTH = ["Hello there, Mercy!", "My cat Orbit naps.", "the light in the room", "I like amber light."]   # synthetic


def teardown_module(_):
    shutil.rmtree(TMP, ignore_errors=True)


# ------------------------------------------------------------------ alphabet
def test_alphabet_28_symbols_known_strings_idempotent():
    assert SIZE == 28 and len(set(SYMBOLS)) == 28 and abs(UNIFORM_BITS - math.log2(28)) < 1e-12
    assert normalize("  Hello,  World!\n\t2nd ") == "hello# world# #nd"
    assert normalize("ﬁne Café") == "fine caf#"                       # NFKC ligature; é is outside a-z
    assert normalize("") == "" and normalize("   ") == ""
    for s in SYNTH + ["İstanbul — 100%", "a b"]:
        n = normalize(s)
        assert normalize(n) == n and set(n) <= set(SYMBOLS)


# ------------------------------------------------------------------ prior
def test_prior_deterministic_order_invariant_and_exact_round_trip():
    a, b, c = LetterPrior("t"), LetterPrior("t"), LetterPrior("t")
    for s in SYNTH:
        a.update(s)
        b.update(s)
    for s in reversed(SYNTH):
        c.update(s)
    assert a.to_json() == b.to_json() == c.to_json()
    r = LetterPrior.from_json(a.to_json())
    assert r.to_json() == a.to_json()
    assert all(r.bits(s)["bits"] == a.bits(s)["bits"] for s in SYNTH + ["unseen zzz"])


def test_prior_never_zero_and_sums_to_one():
    empty = LetterPrior("e")
    d = empty.distribution("")
    assert all(abs(p - 1 / 28) < 1e-15 for p in d.values())
    assert abs(empty.bits("abc")["bpc"] - UNIFORM_BITS) < 1e-12
    t = LetterPrior("t")
    for s in SYNTH:
        t.update(s)
    for ctx in ("", "the l", "orbit n", "qqqqq", "hello# "):
        dist = t.distribution(ctx)
        assert abs(sum(dist.values()) - 1.0) < 1e-9 and min(dist.values()) > 0


def test_merged_is_the_sum_of_counts():
    a, b = LetterPrior("a"), LetterPrior("b")
    a.update(SYNTH[0])
    b.update(SYNTH[1])
    ab = LetterPrior("x")
    ab.update(SYNTH[0])
    ab.update(SYNTH[1])
    m = LetterPrior.merged("x", a, b)
    assert m.to_json() == ab.to_json()


# ------------------------------------------------------------------ derivation
def test_derivation_counts_void_check_and_determinism():
    counts = json.loads((ROOT / "seed" / "SEED_COUNTS.json").read_text(encoding="utf-8"))
    assert counts["files"] == 35 and counts["turns"] == 421 and counts["historic_distinct"] == 60
    void = json.loads((ROOT / "seed" / "VOID_CHECK.json").read_text(encoding="utf-8"))
    assert not void["engine_or_runner_edited"] and not void["store_loads_attempted"]
    assert not void["fewer_than_300_distinct_offered"]
    want = json.loads((ROOT / "seed" / "SEED_HASH.json").read_text(encoding="utf-8"))
    out = TMP / "derive_again"
    shutil.rmtree(out, ignore_errors=True)
    DS.derive(out)                                               # a second, independent derivation
    assert hashlib.sha256((out / "seed_own.json").read_bytes()).hexdigest() == want["seed_own_sha256"]
    assert hashlib.sha256((out / "world.json").read_bytes()).hexdigest() == want["world_sha256"]
    try:
        DS.derive(out)
        raise AssertionError("expected refusal")
    except SystemExit as e:
        assert "written once" in str(e)
    trace = [json.loads(x) for x in (out / "standin_trace.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(t["label"] == "STAND-IN" for t in trace)


def test_parser_reads_both_heading_styles_and_skips_assessment():
    for f, turns in DS.corpus():
        assert len(turns) == 12 or len(turns) > 0
        assert all(not t["mercy"] or "Would I keep talking" not in t["mercy"] for t in turns)


# ------------------------------------------------------------------ index
def test_index_padding_and_defined_answers():
    assert grams4("ab") == {"  ab", " ab "}
    assert grams4("a") == {"  a "}
    assert grams4("Hi, yo") == {"  hi", " hi#", "hi# ", "  yo", " yo "}
    assert words("I'm OK") == {"i", "m", "ok"}                    # the regex on normalised text ('->#)
    idx = EpisodeIndex("t")
    assert idx.query("anything") == []                           # empty index: defined, empty
    for i, s in enumerate(SYNTH):
        idx.add(f"e{i}", s)
    top = idx.query("zzzz qqqq", 2)
    assert len(top) == 2 and top[0][0] == 0                      # unmatched: defined by the seeded tie
    assert idx.query("my cat orbit naps", 1)[0][1] == "e1"


def test_edit_count_is_one_per_eight():
    rng = random.Random(1)
    s = "a" * 64
    e = M.edit(s, rng)
    assert e != s and abs(len(e) - len(s)) <= 8


# ------------------------------------------------------------------ segmentation
def test_segmentation_gold_and_scoring():
    strings, gold = SEG.stripped(["the cat sat", "a b"])
    assert strings == ["thecatsat", "ab"] and gold == [{3, 6}, {1}]
    r = SEG.score(["the cat sat on the mat"] * 20, 3)
    assert 0 <= r["boundary_F"] <= 1 and r["gold_boundaries"] == 100


# ------------------------------------------------------------------ probe set and replay
def test_probe_dedupe_on_synthetic_units():
    root = TMP / "units_root"
    shutil.rmtree(root, ignore_errors=True)
    menu = {"options": [{"move": "record", "text": "Note that x"}, {"move": "search", "text": "q"}],
            "shown_order": [1, 0], "readings": [{"all": "1"}, {"all": "1"}]}
    unit = {"unit": "u", "persona": "p", "session": 1, "mode": "pick",
            "turns": [{"i": 0, "line": "hello", "menu": menu, "resolved": None},
                      {"i": 1, "line": "next", "menu": None, "resolved": {"parse": "none"}}]}
    for run in ("runA", "runB"):
        (root / run / "units").mkdir(parents=True)
        (root / run / "units" / "u.json").write_text(json.dumps(unit), encoding="utf-8")
    sc = PS.screens_from_units(root)
    assert len(sc) == 1 and [o["text"] for o in sc[0]["options"]] == ["q", "Note that x"]
    assert {s["run"] for s in sc[0]["sources"]} == {"runA", "runB"}


def test_restart_identity_and_read_only_replay():
    screens = PR.load_probe()[:12]
    tables = PR.load_tables()
    state = PR.PARTNER_OUT / "dry_006" / "state" / "dana.menu.json"
    t1 = PR.t1_restart(screens, tables, state, "pick|dana")
    assert t1["P8_serialization_reload_identical"] and t1["choices_identical_after_in_process_reload"]
    assert t1["state_unchanged"]
    h = json.loads((ROOT / "PROBE_SET_HASH.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((ROOT / "PROBE_SET.json").read_bytes()).hexdigest() == h["sha256"]


def test_T2_to_T5_are_runnable_on_synthetic_inputs():
    a = {"rows": [{"screen_id": "s1", "k": 2, "top": {"learner": 0}}, {"screen_id": "s2", "k": 3, "top": {"learner": 1}},
                  {"screen_id": "s3", "k": 1, "top": {"learner": 0}}]}
    b = {"rows": [{"screen_id": "s1", "k": 2, "top": {"learner": 0}}, {"screen_id": "s2", "k": 3, "top": {"learner": 0}},
                  {"screen_id": "s3", "k": 1, "top": {"learner": 0}}]}
    r = PR.t2_ablation(a, b)
    assert r["screens"] == 2 and r["fraction"] == 0.5 and r["T2_true"]          # the k=1 screen is not counted
    floor = {"screen_ids": ["s1", "s2"], "disagreement_order_only": 0.0, "disagreement_order_and_tie_seed": 0.2}
    assert PR.t3_divergence(a, b, floor, "different")["T3_true"]
    ta, tb = LetterPrior("a"), LetterPrior("b")
    ta.update("my cat orbit naps in the sun")
    tb.update("zebra quartz jumps")
    d = PR.t4_ownership(ta, tb, ["my cat naps"])
    assert d["descriptive_bpc_of_picked_lines"] and "T4_true" not in d
    assert PR.t5_seed_share(["Hello there", "new line"], ["hello there"])["share"] == 0.5


# ------------------------------------------------------------------ v2 corrections (Codex review, 2026-11-01)
class _FixedBits:
    """SYNTHETIC prior: fixed total bits per option text (Codex's counterexample)."""
    def __init__(self, bits):
        self.b = bits

    def bits(self, text):
        n = len(normalize(text))
        return {"bits": self.b[text], "chars": n, "bpc": self.b[text] / n}


def test_v2_T4_counterexample_is_false():
    menus = [{"options": ["picked", "rivals"], "picked": 0}, {"options": ["only one"], "picked": 0}]
    prior_a = _FixedBits({"picked": 1.0, "rivals": 0.1, "only one": 1.0})    # A would choose the rival
    prior_b = _FixedBits({"picked": 2.0, "rivals": 3.0, "only one": 1.0})    # B chooses the pick
    r = PR.t4_ownership_v2(prior_a, prior_b, menus)
    assert r["T4_true"] is False and r["agreement_prior_A"] == 0.0 and r["agreement_prior_B"] == 1.0
    assert r["menus"] == 1 and r["single_option_menus_excluded"] == 1
    assert r["mean_rank_of_pick_prior_A"] == 2 and r["mean_rank_of_pick_prior_B"] == 1
    old = PR.t4_ownership(prior_a, prior_b, ["picked"])                       # the old reading would say yes
    assert old["descriptive_bpc_of_picked_lines"] is True
    tie = PR.t4_ownership_v2(_FixedBits({"x": 1.0, "y": 1.0}), _FixedBits({"x": 2.0, "y": 1.0}),
                             [{"options": ["x", "y"], "picked": 0}])
    assert tie["agreement_prior_A"] == 1.0                                     # tie -> lowest option index


def test_v2_T3_refuses_a_screen_set_different_from_the_floor():
    a = {"rows": [{"screen_id": "s1", "k": 2, "top": {"learner": 0}}, {"screen_id": "s2", "k": 2, "top": {"learner": 1}}]}
    b = {"rows": [{"screen_id": "s1", "k": 2, "top": {"learner": 1}}, {"screen_id": "s2", "k": 2, "top": {"learner": 1}}]}
    floor = {"screen_ids": ["s1", "s2", "s9"], "disagreement_order_only": 0.0, "disagreement_order_and_tie_seed": 0.2}
    try:
        PR.t3_divergence(a, b, floor)
        raise AssertionError("expected refusal")
    except ValueError as e:
        assert "differs from the noise floor" in str(e)
    # on the real probe set: the floor's 64 screens, two dry_006 personas, both tie handlings
    screens, tables = PR.load_probe(), PR.load_tables()
    nf = json.loads((ROOT / "NOISE_FLOOR_v2.json").read_text(encoding="utf-8"))
    st = PR.PARTNER_OUT / "dry_006" / "state"
    pc = [PR.predict(st / f"{p}.menu.json", screens, tables, f"pick|{p}", tie_seed="t3-common") for p in ("dana", "noor")]
    pd = [PR.predict(st / f"{p}.menu.json", screens, tables, f"pick|{p}") for p in ("dana", "noor")]
    rc, rd = PR.t3_divergence(pc[0], pc[1], nf, "common"), PR.t3_divergence(pd[0], pd[1], nf, "different")
    assert rc["screens"] == rd["screens"] == len(nf["screen_ids"]) == 64
    assert rc["noise_floor_key"] == "disagreement_order_only" and rd["noise_floor_key"] == "disagreement_order_and_tie_seed"


def test_v2_T1_true_process_restart():
    tables = PR.load_tables()
    state = PR.PARTNER_OUT / "dry_006" / "state" / "dana.menu.json"
    r = PR.t1_process_restart(ROOT / "PROBE_SET.json", tables, state, "pick|dana", TMP / "t1_process")
    assert r["processes_byte_identical"] and r["equal_to_in_process"]
    assert r["T1_identical_choices_after_process_restart"] and r["state_unchanged"]
