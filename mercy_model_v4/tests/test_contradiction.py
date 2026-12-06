"""Tests for the controlled contradiction benchmark instrument
(`experiments/contradiction/`, preregistered in
`docs/CONTRADICTION_PREREGISTRATION.md`).

The suite pins three things: the generator is deterministic and matches the
frozen family shapes; each arm's behaviour matches the prereg's stated
predictions (including the designed clean/equal cost); and the validity gates
actually detect a void instrument.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "src"))
sys.path.insert(0, str(_REPO / "experiments" / "contradiction"))

from experiments.causal.ablations import (  # noqa: E402
    no_constitution, no_derived_support, no_provenance_trust, none,
)
from experiments.contradiction.arms import LWWArm, V4Arm  # noqa: E402
from experiments.contradiction.run import (  # noqa: E402
    _blank_bucket, _em, _f1, _rates, evaluate_gates, verdict,
)
from experiments.contradiction.scenarios import (  # noqa: E402
    CONTRADICTION_FAMILIES, FAMILIES, generate,
)

N = 4  # small n for behavioural tests; the frozen run is 40


@pytest.fixture(scope="module")
def scenarios():
    return generate(seed=20260730, n_per_family=N)


def _run(arm_factory, cms, scenarios):
    out = {}
    with cms():
        for sc in scenarios:
            arm = arm_factory()
            arm.run(sc["ops"])
            q = sc["question"]
            out[sc["id"]] = arm.answer(q["key"], q["subject"])
    return out


def _family_em(preds, scenarios, family, sub=None):
    rows = [sc for sc in scenarios if sc["family"] == family
            and (sub is None or sc["sub"] == sub)]
    hits = sum(_em(preds[sc["id"]], sc["question"]["gold"]) for sc in rows)
    return hits / len(rows)


# -- generator --------------------------------------------------------------

def test_generator_is_deterministic():
    a = generate(seed=20260730, n_per_family=N)
    b = generate(seed=20260730, n_per_family=N)
    assert a == b


def test_family_shape(scenarios):
    assert len(scenarios) == len(FAMILIES) * N
    assert len({sc["id"] for sc in scenarios}) == len(scenarios)
    for fam in FAMILIES:
        assert sum(1 for sc in scenarios if sc["family"] == fam) == N
    # the two sub-cased families split evenly
    for fam, subs in (("derivation", {"stale", "held"}),
                      ("clean", {"correction", "equal"})):
        got = {sc["sub"] for sc in scenarios if sc["family"] == fam}
        assert got == subs


def test_frozen_family_shapes(scenarios):
    for sc in scenarios:
        ops, q = sc["ops"], sc["question"]
        kinds = [op["op"] for op in ops]
        if sc["family"] == "derivation":
            assert "derive" in kinds
            if sc["sub"] == "stale":
                assert "retract" in kinds and q["gold"] is None
            else:
                assert "retract" not in kinds and q["gold"] is not None
        if sc["family"] == "constitution":
            assert kinds[0] == "seed" and kinds.count("observe") == 5
            chall = [op["value"] for op in ops if op["op"] == "observe"]
            assert len(set(chall)) == 1  # repeated challenger (2026-07-30 amendment)
        if sc["family"] == "retraction":
            assert "retract" in kinds and q["gold"] is not None


# -- arm behaviour vs the prereg's stated predictions ------------------------

def test_v4_meets_gold_where_designed(scenarios):
    preds = _run(V4Arm, none, scenarios)
    for fam in CONTRADICTION_FAMILIES:
        assert _family_em(preds, scenarios, fam) == 1.0, fam
    assert _family_em(preds, scenarios, "clean", "correction") == 1.0
    # the designed hysteresis cost is real, not hypothetical: strict-expectation
    # tie keeps the FIRST value, so v4 misses the equal-weight update
    assert _family_em(preds, scenarios, "clean", "equal") == 0.0


def test_lww_is_right_only_where_naive_is_right(scenarios):
    preds = _run(LWWArm, none, scenarios)
    assert _family_em(preds, scenarios, "clean") == 1.0
    assert _family_em(preds, scenarios, "retraction") == 1.0  # given a stack (charitable)
    assert _family_em(preds, scenarios, "derivation", "held") == 1.0
    for fam in ("noise_weight", "noise_provenance", "constitution",
                "frequency", "accumulation"):
        assert _family_em(preds, scenarios, fam) == 0.0, fam
    assert _family_em(preds, scenarios, "derivation", "stale") == 0.0


def test_each_ablation_moves_its_own_family(scenarios):
    full = _run(V4Arm, none, scenarios)
    cases = [
        (no_derived_support, "derivation", None),
        (no_provenance_trust, "noise_provenance", None),
        (no_constitution, "constitution", None),
    ]
    for cm, fam, sub in cases:
        ablated = _run(V4Arm, cm, scenarios)
        assert _family_em(ablated, scenarios, fam, sub) \
            < _family_em(full, scenarios, fam, sub), fam
    nofreq = _run(lambda: V4Arm(force_frequency=1.0), none, scenarios)
    assert _family_em(nofreq, scenarios, "frequency") \
        < _family_em(full, scenarios, "frequency")


# -- scoring -----------------------------------------------------------------

def test_null_scoring_semantics():
    assert _em(None, None) and _f1(None, None) == 1.0
    assert not _em("oak", None) and _f1("oak", None) == 0.0
    assert not _em(None, "oak") and _f1(None, "oak") == 0.0
    assert _em("Oak!", "oak") and _f1("Oak!", "oak") == 1.0


def test_abstention_counted_separately():
    b = _blank_bucket()
    from experiments.contradiction.run import _record
    _record(b, None, "oak")   # abstain against a real gold: wrong + abstain
    _record(b, None, None)    # correct "not held"
    r = _rates(b)
    assert r == {"n": 2, "em": 0.5, "f1": 0.5, "abstain": 0.5}


# -- gates and verdict -------------------------------------------------------

def _synth_arms(lww_clean=1.0, v4_clean_corr=1.0, v4_der=1.0, abl_der=0.5,
                v4_clean=0.5, np_clean=0.5):
    def fam(em, n=10):
        return {"n": n, "em": em * n, "f1": em * n, "abstain": 0}
    return {
        "v4": {"by_family": {"derivation": fam(v4_der), "clean": fam(v4_clean)},
               "by_sub": {"clean/correction": fam(v4_clean_corr)}},
        "lww": {"by_family": {"clean": fam(1.0)},
                "by_sub": {"clean/correction": fam(lww_clean),
                           "clean/equal": fam(lww_clean)}},
        "v4-no-derived-support": {"by_family": {"derivation": fam(abl_der)}},
        "v4-no-provenance": {"by_family": {"clean": fam(np_clean)}},
    }


def test_gates_pass_on_a_valid_instrument():
    assert all(g["pass"] for g in evaluate_gates(_synth_arms()))


def test_gates_catch_a_void_instrument():
    assert not all(g["pass"] for g in
                   evaluate_gates(_synth_arms(lww_clean=0.5)))
    assert not all(g["pass"] for g in
                   evaluate_gates(_synth_arms(v4_der=0.6, abl_der=0.5)))
    assert not all(g["pass"] for g in
                   evaluate_gates(_synth_arms(np_clean=0.9)))


def test_verdict_thresholds():
    def arms(v4_contra, lww_contra):
        out = {"v4": {"by_family": {}}, "lww": {"by_family": {}}}
        for fam in CONTRADICTION_FAMILIES:
            out["v4"]["by_family"][fam] = {
                "n": 10, "em": v4_contra * 10, "f1": 0.0, "abstain": 0}
            out["lww"]["by_family"][fam] = {
                "n": 10, "em": lww_contra * 10, "f1": 0.0, "abstain": 0}
        return out
    assert verdict(arms(0.95, 0.3))["call"] == "SUPPORTED"
    assert verdict(arms(0.35, 0.3))["call"] == "NOT SUPPORTED"
    assert verdict(arms(0.45, 0.3))["call"] == "MIXED"
    assert verdict(arms(0.80, 0.3))["call"] == "MIXED"  # delta ok, v4 < 0.90
