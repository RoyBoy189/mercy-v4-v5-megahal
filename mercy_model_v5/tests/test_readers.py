import pytest

from mercy_v5.readers import (
    CausalEnderReader,
    NamedMoveReader,
    question_mark,
    self_query,
    you_share,
)


def test_readers_question_and_self_query_are_versioned_and_abstain_cleanly():
    question = question_mark("What is your core?", source_event_id="evt-1")
    assert question.labels == ("question",)
    assert question.version == "question-mark/v1"
    assert question.source_event_id == "evt-1"
    identity = self_query("What is your core?")
    assert identity.labels == ("self_query", "self")
    assert identity.version.startswith("self-query/")
    assert self_query("Bristol is rainy.").abstained


def test_readers_you_share_preserves_frozen_threshold_behavior():
    complaint = you_share("You keep asking your questions")
    giving = you_share("I grew up in Lisbon")
    assert complaint.labels == ("complaint_shaped",)
    assert complaint.metadata["share"] == pytest.approx(0.4)
    assert giving.labels == ("giving_shaped",)
    assert giving.version.startswith("you-share/")


def test_readers_named_move_uses_prior_lines_and_stable_identity():
    reader = NamedMoveReader()
    reader.add_mercy_line("move:patient", "Take your time; I am listening.")
    hit = reader.read("You always say take your time.")
    assert hit.labels == ("named_move", "move:patient")
    assert tuple(span.text for span in hit.evidence_spans) == ("take your",)
    assert hit.version.startswith("named-move/")
    assert reader.read("That was different.").abstained


def test_readers_causal_ender_scores_before_explicit_update():
    reader = CausalEnderReader()
    before = reader.read("dana", "abruptly")
    assert before.metadata["p_end"] == pytest.approx(0.5)
    # Observing a labelled consequence is a separate action after prediction.
    reader.observe("dana", "abruptly", ended_next=True)
    after = reader.read("dana", "abruptly")
    assert after.metadata["p_end"] > before.metadata["p_end"]
    assert after.version.startswith("causal-ender/")
