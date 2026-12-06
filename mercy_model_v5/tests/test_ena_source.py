"""Mechanical checks for the explicitly bound ENA candidate source.

Authored fixtures only: no saved question, answer, reward, or outcome file.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ena_study_20261013"))

import pytest

from ena.quote_renderer import bind
from ena.synth.quote_fixtures import Snapshot, build_candidate, build_document
from mercy_v5 import CandidateResourceError, ConversationContext
from mercy_v5.ena_source import ENACandidateSource

DOCUMENT = build_document(
    "c_0",
    "Fixture Gazette",
    "The committee did not approve the plan. A spokesperson denied that the plant was closing.",
    "https://example.invalid/fixture",
)
FIRST = "The committee did not approve the plan."
SECOND = "A spokesperson denied that the plant was closing."


def candidates():
    return [
        build_candidate("cand_1", DOCUMENT, FIRST, "approve"),
        build_candidate("cand_2", DOCUMENT, SECOND, "denied"),
    ]


def source():
    view = Snapshot([DOCUMENT])
    bindings = [bind("ep_1", candidate, view) for candidate in candidates()]
    return ENACandidateSource(
        episode_id="ep_1", question="Did the committee approve the plan?", bindings=bindings
    )


def test_every_field_is_derived_from_the_bound_candidate():
    view = Snapshot([DOCUMENT])
    binding = bind("ep_1", candidates()[1], view)
    result = source().retrieve(ConversationContext("s", 1, "Did the committee approve the plan?"))
    assert len(result) == 2
    second = result[1]
    assert second.candidate_id == "cand_2"
    assert second.text == binding.text
    assert second.source_context == "Did the committee approve the plan?"
    assert second.source_kind == "ena_source"
    assert second.source_id == binding.source_id
    assert second.move_identity == binding.move_identity
    assert second.move_identity.startswith("enaq:")
    assert second.family_identity == "ena_quote:v1"
    assert second.retrieval_score == 0.0
    assert second.provenance == binding.provenance
    assert second.provenance[0].startswith("ena:document:")
    assert second.provenance[4].startswith("ena:span:")


def test_provenance_tags_round_trip():
    from urllib.parse import unquote

    result = source().retrieve(ConversationContext("s", 1, "Did the committee approve the plan?"))
    values = {}
    for item in result[0].provenance:
        tag, _, value = item.partition(":")
        prefix = tag + ":"
        if item.startswith("ena:document:"):
            prefix = "ena:document:"
        elif item.startswith("ena:sha256:"):
            prefix = "ena:sha256:"
        elif item.startswith("ena:url:"):
            prefix = "ena:url:"
        elif item.startswith("ena:title:"):
            prefix = "ena:title:"
        elif item.startswith("ena:span:"):
            prefix = "ena:span:"
        elif item.startswith("ena:candidate:"):
            prefix = "ena:candidate:"
        elif item.startswith("ena:episode:"):
            prefix = "ena:episode:"
        values[prefix] = item[len(prefix) :]
    assert unquote(values["ena:document:"]) == "c_0"
    assert unquote(values["ena:url:"]) == DOCUMENT["url"]
    assert unquote(values["ena:title:"]) == DOCUMENT["title"]
    assert unquote(values["ena:candidate:"]) == "cand_1"
    assert unquote(values["ena:episode:"]) == "ep_1"
    assert values["ena:span:"].count(":") == 1


def test_identical_sentences_under_different_ids_are_both_kept_in_order():
    view = Snapshot([DOCUMENT])
    same = build_candidate("cand_a", DOCUMENT, FIRST, "approve")
    also = build_candidate("cand_b", DOCUMENT, FIRST, "approve")
    bindings = [bind("ep_1", same, view), bind("ep_1", also, view)]
    result = ENACandidateSource(
        episode_id="ep_1", question="q", bindings=bindings
    ).retrieve(ConversationContext("s", 1, "q"))
    assert [item.candidate_id for item in result] == ["cand_a", "cand_b"]
    assert result[0].text == result[1].text
    assert result[0].move_identity == result[1].move_identity


def test_a_different_partner_text_is_refused_instead_of_guessed():
    with pytest.raises(CandidateResourceError, match="bound episode question"):
        source().retrieve(ConversationContext("s", 1, "something else entirely"))


def test_a_smaller_limit_is_an_error_never_a_truncation():
    with pytest.raises(CandidateResourceError, match="cannot truncate"):
        source().retrieve(ConversationContext("s", 1, "Did the committee approve the plan?"), limit=1)


def test_a_retired_action_fails_the_whole_episode():
    view = Snapshot([DOCUMENT])
    binding = bind("ep_1", candidates()[0], view)
    with pytest.raises(CandidateResourceError, match="retired identity"):
        source().retrieve(
            ConversationContext("s", 1, "Did the committee approve the plan?"),
            retired={binding.move_identity},
        )
