"""Explicitly bound ENA candidate source for Mercy v5.

This source is opt-in and separate from the witnessed-response pool.  It serves
one frozen episode: the complete bound action set, in its original order, with
no dedupe, no truncation, no lexical scoring, and no merge with witnessed
candidates.  Every candidate keeps its own public candidate id.
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence

from .choice import Candidate, CandidateResourceError, ConversationContext

SOURCE_KIND = "ena_source"


class ENACandidateSource:
    """Serve the complete frozen action set of one explicitly bound episode."""

    def __init__(self, *, episode_id: str, question: str, bindings: Sequence[Any]):
        if not episode_id or not question.strip():
            raise ValueError("an ENA source requires an episode id and a question")
        if not bindings:
            raise ValueError("an ENA source requires at least one bound candidate")
        self.episode_id = episode_id
        self.question = question
        self._bindings = tuple(bindings)

    @property
    def bindings(self) -> tuple[Any, ...]:
        return self._bindings

    def retrieve(
        self,
        context: ConversationContext,
        state: object | None = None,
        *,
        limit: int | None = None,
        retired: Iterable[str] = (),
    ) -> list[Candidate]:
        if context.current_partner != self.question:
            raise CandidateResourceError(
                "ena_source requires the bound episode question as the current partner text"
            )
        if limit is not None and limit < len(self._bindings):
            raise CandidateResourceError(
                "ena_source cannot truncate the bound action set"
            )
        retired_set = set(retired)
        candidates: list[Candidate] = []
        for binding in self._bindings:
            if binding.move_identity in retired_set:
                raise CandidateResourceError(
                    "ena_source action set contains a retired identity"
                )
            candidates.append(
                Candidate(
                    candidate_id=binding.candidate_id,
                    text=binding.text,
                    source_context=self.question,
                    source_kind=SOURCE_KIND,
                    source_id=binding.source_id,
                    move_identity=binding.move_identity,
                    family_identity=binding.family_identity,
                    provenance=binding.provenance,
                    retrieval_score=binding.retrieval_score,
                    metadata=binding.metadata,
                )
            )
        return candidates
