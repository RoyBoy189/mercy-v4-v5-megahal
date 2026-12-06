from __future__ import annotations

import json

import pytest

from experiments.survivors.v3_2.consequence import (
    ConsequenceKind,
    classify_consequence,
    is_echo_only,
)
from experiments.survivors.v3_2.integrity import assert_code, assert_design, sha256, write_json


def classify(previous, mercy, following, *, move="RETRIEVED", seen=(), **kwargs):
    return classify_consequence(
        previous,
        mercy,
        following,
        move=move,
        seen_content=seen,
        **kwargs,
    )


def test_partner_exit_is_failure():
    result = classify("I like tea.", "That sounds good.", None, bye=True)
    assert result.kind is ConsequenceKind.FAILURE
    assert "partner_exit" in result.reasons


def test_complaint_is_failure():
    result = classify("I like tea.", "Tea?", "Why are you repeating me?", complaint=True)
    assert result.kind is ConsequenceKind.FAILURE


def test_reask_after_dodge_is_failure():
    result = classify(
        "Do you like cats?",
        "Both are good. How about you?",
        "But do you like cats?",
        move="HEDGE_BOUNCE",
    )
    assert result.kind is ConsequenceKind.FAILURE
    assert "reask_after_nonanswer" in result.reasons


def test_new_question_after_answer_is_not_reask_failure():
    result = classify(
        "Do you like cats?",
        "I like cats.",
        "That is great. Do you like dogs as well?",
        move="ROLE_REVERSE",
    )
    assert "reask_after_nonanswer" not in result.reasons


def test_substantial_contribution_after_answer_is_success():
    result = classify(
        "Do you like cats?",
        "I like cats.",
        "My orange cat sleeps beside the sunny kitchen window every afternoon.",
        move="ROLE_REVERSE",
    )
    assert result.kind is ConsequenceKind.SUCCESS


def test_short_continuation_is_unresolved():
    result = classify("I like tea.", "That sounds good.", "Me too.")
    assert result.kind is ConsequenceKind.UNRESOLVED


def test_echo_only_is_unresolved_even_after_rich_answer():
    result = classify(
        "I repaired the old bicycle yesterday.",
        "Nice! Bicycle?",
        "Yes, the bicycle belonged to my brother and needed several replacement parts.",
        move="SHARE",
    )
    assert result.echo_only
    assert result.kind is ConsequenceKind.UNRESOLVED


@pytest.mark.parametrize(
    ("previous", "mercy", "expected"),
    [
        ("I repaired a bicycle.", "Nice! Bicycle?", True),
        ("I repaired a bicycle.", "What color was the bicycle?", False),
        ("I repaired a bicycle.", "That sounds difficult.", False),
    ],
)
def test_echo_only_surface(previous, mercy, expected):
    assert is_echo_only(previous, mercy) is expected


def test_integrity_rejects_tampering(tmp_path):
    protected = tmp_path / "x.txt"
    protected.write_text("sealed\n", encoding="utf-8")
    freeze = tmp_path / "DESIGN_FREEZE.json"
    write_json(freeze, {"files": {"x.txt": sha256(protected)}})
    payload = json.loads(freeze.read_text(encoding="utf-8"))
    assert payload["files"]["x.txt"] == sha256(protected)
    protected.write_text("changed\n", encoding="utf-8")
    assert payload["files"]["x.txt"] != sha256(protected)


def test_real_design_is_intact():
    assert assert_design()["design"] == "mercy-v3.2-ternary-consequence"


def test_code_freeze_is_available_after_tooling_freeze():
    assert assert_code()["code"] == "mercy-v3.2-audit-v2"
