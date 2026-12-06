"""The rules-first cascade — equivalence, routing, and fail-closed behaviour.

The load-bearing test here is `test_stub_cascade_reproduces_rule_baseline`: a
cascade whose neural half always abstains must score *identically* to the rule
backend on all four frozen batteries. It is the acceptance test for
`cascade.py` and it needs no checkpoint, so the deployable artifact the gates
read (PARSER_PREREGISTRATION §5, amendment 2026-07-30) is gated before any
training run exists. Any deviation is a cascade bug, never a model result.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mercy_v4.parser import cascade, eval_parser

BATTERIES = Path(__file__).resolve().parents[1] / "parser_corpus" / "v1" / "batteries"

_FILES = {
    "b1": "b1_scaffold_replay.jsonl",
    "b2": "b2_paraphrase_holdout.jsonl",
    "b3": "b3_negative.jsonl",
    "b4": "b4_unseen_key.jsonl",
}


def _rows(name: str):
    path = BATTERIES / _FILES[name]
    if not path.exists():
        pytest.skip(f"{path} not built")
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


# -- equivalence: the acceptance test ---------------------------------------


@pytest.mark.parametrize("battery", ["b1", "b2", "b4"])
def test_stub_cascade_reproduces_rule_baseline(battery):
    """Rules-only cascade == rule backend, exactly, on the scored batteries."""
    rows = _rows(battery)
    stub = cascade.make_cascade(cascade.stub_neural)
    assert eval_parser.evaluate(rows, stub) == eval_parser.evaluate(rows, eval_parser._predict_rule)


def test_stub_cascade_reproduces_rule_baseline_b3():
    """B3 is scored on different axes (trap / junk / valence) — same rule."""
    rows = _rows("b3")
    stub = cascade.make_cascade(cascade.stub_neural)
    assert eval_parser.evaluate_b3(rows, stub) == eval_parser.evaluate_b3(
        rows, eval_parser._predict_rule)


def test_no_neural_half_is_the_same_as_an_abstaining_one():
    rows = _rows("b1")
    assert (eval_parser.evaluate(rows, cascade.make_cascade(None))
            == eval_parser.evaluate(rows, cascade.make_cascade(cascade.stub_neural)))


# -- routing: who gets consulted, and when ----------------------------------


def _row(text, **ctx):
    base = {"awaiting_value_for": None, "focus_key": None, "patterns": []}
    base.update(ctx)
    return {"text": text, "context": base}


def test_rules_win_and_the_model_is_never_consulted():
    """A rule commitment is final: the neural half must not even be called."""
    calls = []

    def spy(row):
        calls.append(row)
        return {"op": "abstain"}

    op = cascade.cascade_predict(_row("my favorite color is blue"), spy)
    assert op["op"] == "observe" and op["value"] == "blue"
    assert calls == [], "the model was consulted on a row the rules answered"


def test_model_is_consulted_only_on_the_abstention_residue():
    seen = []

    def spy(row):
        seen.append(row["text"])
        return {"op": "observe", "subject": "user", "strength": "confirmed",
                "frequency": None, "key": "mood", "value": "buoyant"}

    rows = [_row("my favorite color is blue"), _row("feeling pretty buoyant today")]
    ops = [cascade.cascade_predict(r, spy) for r in rows]
    assert seen == ["feeling pretty buoyant today"]
    assert ops[0]["key"] == "favorite color"      # rules
    assert ops[1]["key"] == "mood"                # model, on the residue


def test_decode_error_is_passed_through_not_laundered():
    """A fail-closed decode failure must reach G3, not hide inside an abstain."""
    def broken(_row):
        return {"op": "<decode_error>"}

    op = cascade.cascade_predict(_row("feeling pretty buoyant today"), broken)
    assert op["op"] == "<decode_error>"


def test_residue_split_matches_the_gate_arithmetic():
    """The residue share is the multiplier in `cascade B2 = base + share x residue`.

    UPDATED 2026-08-17 with the re-pin. B2 got harder — more held families and
    the `self_assertion` cue-lead repair — so the rule baseline fell 0.110 ->
    0.078 and the residue share rose 0.890 -> 0.922:

        old:  0.110 + 0.890 x residue-acc   (G1 0.310 => 0.225 on the residue)
        new:  0.078 + 0.922 x residue-acc   (G1 0.310 => 0.251 on the residue)

    Both G1 readings are live and the tie rule is preregistered; see the
    `PARSER_PREREGISTRATION.md` §6 note. This test pins the ARITHMETIC INPUT, so
    that a silent change to B2's composition cannot quietly move what the gate
    demands without anyone noticing.
    """
    rows = _rows("b2")
    handled, abstained = cascade.residue(rows)
    assert len(handled) + len(abstained) == len(rows)
    share = len(abstained) / len(rows)
    assert 0.91 <= share <= 0.93, f"residue share moved: {share:.3f}"
    base = len(handled) / len(rows)
    # the two readings the prereg keeps live
    assert abs((0.310 - base) / share - 0.251) < 0.01     # absolute G1
    assert abs((base + 0.20) - 0.278) < 0.01              # relative G1


def test_rule_failures_are_all_abstentions():
    """The premise the cascade rests on: rules never guess wrong on B2."""
    rows = _rows("b2")
    wrong_guesses = [
        r for r in rows
        if not eval_parser._fields_match(
            (p := cascade.rule_predict(r)), r["gold_op"], r["gold_fields"])
        and p.get("op") != "abstain"
    ]
    assert wrong_guesses == []
