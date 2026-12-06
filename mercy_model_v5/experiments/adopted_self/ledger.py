"""Append-only, experiment-local historical self-commitment ledger."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from .schema import exact_signature, normalize_option, stable_id


@dataclass(frozen=True, slots=True)
class OfferedSelfQuestion:
    source_event_id: str
    raw_question: str
    mood: str
    options: tuple[str, ...]
    eligible: bool = True
    exclusion_reason: str = "none"

    @property
    def signature(self) -> str:
        if len(self.options) != 2:
            return ""
        return exact_signature((self.options[0], self.options[1]))


@dataclass(frozen=True, slots=True)
class LedgerEvent:
    event_id: str
    kind: str
    actor: str
    session: str
    turn: int
    payload: dict[str, Any]

    def __post_init__(self) -> None:
        if not self.event_id or not self.kind or not self.actor or not self.session:
            raise ValueError("ledger events require id, kind, actor, and session")
        if self.turn < 0:
            raise ValueError("turn must be non-negative")
        json.dumps(self.payload, allow_nan=False)


@dataclass(frozen=True, slots=True)
class SelfCommitment:
    commitment_id: str
    scope: str
    chosen_option: str
    chosen_index: int
    identity_signature: str
    mood: str
    source_question_event_id: str
    authorizing_mercy_event_id: str
    source_options: tuple[str, str]
    status: str = "active"
    supersedes: str | None = None


@dataclass(frozen=True, slots=True)
class ReactionObservation:
    event_id: str
    source_mercy_event_id: str
    raw_reaction: str
    session: str
    turn: int


@dataclass(frozen=True, slots=True)
class Match:
    probability: float
    alignment: str


@dataclass(frozen=True, slots=True)
class Resolution:
    route: str
    commitment: SelfCommitment | None
    aligned_option: str | None
    probability: float
    candidates: tuple[str, ...] = ()


Matcher = Callable[[OfferedSelfQuestion, SelfCommitment], Match]


def _exact_alignment(
    question: OfferedSelfQuestion, commitment: SelfCommitment
) -> str | None:
    source = tuple(normalize_option(item) for item in commitment.source_options)
    target = tuple(normalize_option(item) for item in question.options)
    if target == source:
        return "straight"
    if target == source[::-1]:
        return "crossed"
    return None


@dataclass(slots=True)
class LedgerState:
    observed_event_ids: list[str] = field(default_factory=list)
    offers: dict[str, OfferedSelfQuestion] = field(default_factory=dict)
    commitments: dict[str, SelfCommitment] = field(default_factory=dict)
    active_ids: list[str] = field(default_factory=list)
    reactions: list[ReactionObservation] = field(default_factory=list)


class SelfCommitmentLedger:
    def __init__(self, matcher: Matcher | None = None, ambiguity_margin: float = 0.05):
        self.state = LedgerState()
        self.matcher = matcher
        self.ambiguity_margin = ambiguity_margin
        self._events: list[LedgerEvent] = []
        self._seen: set[str] = set()

    def observe(self, event: LedgerEvent) -> tuple[SelfCommitment, ...]:
        if event.event_id in self._seen:
            raise ValueError(f"duplicate ledger event: {event.event_id}")
        self._seen.add(event.event_id)
        self._events.append(event)
        self.state.observed_event_ids.append(event.event_id)
        if event.kind == "partner_offer":
            self._observe_offer(event)
            return ()
        if event.kind == "mercy_self_answer":
            return (self._observe_answer(event),)
        if event.kind == "partner_reaction":
            self._observe_reaction(event)
            return ()
        # Partner contradictions and every unknown observational event are inert.
        return ()

    def _observe_offer(self, event: LedgerEvent) -> None:
        payload = event.payload
        options = tuple(payload.get("options", ()))
        eligible = bool(payload.get("eligible", False))
        if eligible and len(options) != 2:
            raise ValueError("partner_offer requires exactly two options")
        question = OfferedSelfQuestion(
            source_event_id=event.event_id,
            raw_question=str(payload.get("text", "")),
            mood=str(payload.get("mood", "none")),
            options=tuple(str(option) for option in options),
            eligible=eligible,
            exclusion_reason=str(payload.get("exclusion_reason", "none")),
        )
        self.state.offers[event.event_id] = question

    def _observe_answer(self, event: LedgerEvent) -> SelfCommitment:
        offer_id = str(event.payload.get("offer_event_id", ""))
        offer = self.state.offers.get(offer_id)
        if offer is None:
            raise ValueError("Mercy answer requires a witnessed offer")
        if not offer.eligible or offer.exclusion_reason != "none":
            raise ValueError("an ineligible offer cannot authorize a self-commitment")
        if len(offer.options) != 2:
            raise ValueError("eligible offer lost its two options")
        chosen = normalize_option(str(event.payload.get("chosen_option", "")))
        normalized = tuple(normalize_option(item) for item in offer.options)
        if chosen not in normalized:
            raise ValueError("Mercy answer must choose one offered option")
        index = normalized.index(chosen)
        supersedes = event.payload.get("supersedes")
        if supersedes is not None:
            supersedes = str(supersedes)
            previous = self.state.commitments.get(supersedes)
            if previous is None or previous.status != "active":
                raise ValueError("supersession requires an active commitment")
            self._replace_commitment(previous, status="superseded")
            self.state.active_ids.remove(previous.commitment_id)
        commitment = SelfCommitment(
            commitment_id=stable_id(event.event_id, offer_id, chosen, prefix="commitment"),
            scope="mercy_global",
            chosen_option=offer.options[index],
            chosen_index=index,
            identity_signature=offer.signature,
            mood=offer.mood,
            source_question_event_id=offer_id,
            authorizing_mercy_event_id=event.event_id,
            source_options=offer.options,
            supersedes=supersedes,
        )
        self.state.commitments[commitment.commitment_id] = commitment
        self.state.active_ids.append(commitment.commitment_id)
        return commitment

    def _replace_commitment(self, item: SelfCommitment, *, status: str) -> None:
        replacement = SelfCommitment(
            commitment_id=item.commitment_id,
            scope=item.scope,
            chosen_option=item.chosen_option,
            chosen_index=item.chosen_index,
            identity_signature=item.identity_signature,
            mood=item.mood,
            source_question_event_id=item.source_question_event_id,
            authorizing_mercy_event_id=item.authorizing_mercy_event_id,
            source_options=item.source_options,
            status=status,
            supersedes=item.supersedes,
        )
        self.state.commitments[item.commitment_id] = replacement

    def _observe_reaction(self, event: LedgerEvent) -> None:
        source_id = str(event.payload.get("source_mercy_event_id", ""))
        reaction = str(event.payload.get("reaction", ""))
        if not source_id or not reaction:
            raise ValueError("reaction requires a source Mercy event and raw reaction")
        self.state.reactions.append(
            ReactionObservation(event.event_id, source_id, reaction, event.session, event.turn)
        )

    def active(self) -> tuple[SelfCommitment, ...]:
        return tuple(self.state.commitments[item] for item in self.state.active_ids)

    def resolve(self, question: OfferedSelfQuestion) -> Resolution:
        exact: list[tuple[SelfCommitment, str]] = []
        for commitment in self.active():
            alignment = _exact_alignment(question, commitment)
            if alignment is not None:
                exact.append((commitment, alignment))
        if len(exact) == 1:
            commitment, alignment = exact[0]
            target_index = commitment.chosen_index if alignment == "straight" else 1 - commitment.chosen_index
            return Resolution("exact", commitment, question.options[target_index], 1.0)
        if len(exact) > 1:
            return Resolution(
                "ambiguous", None, None, 1.0, tuple(item.commitment_id for item, _ in exact)
            )
        if self.matcher is None:
            return Resolution("new", None, None, 0.0)
        scored = sorted(
            ((self.matcher(question, item), item) for item in self.active()),
            key=lambda row: (-row[0].probability, row[1].commitment_id),
        )
        if not scored or scored[0][0].probability <= 0.0:
            return Resolution("new", None, None, 0.0)
        if len(scored) > 1 and scored[0][0].probability - scored[1][0].probability <= self.ambiguity_margin:
            return Resolution(
                "ambiguous",
                None,
                None,
                scored[0][0].probability,
                tuple(item.commitment_id for _, item in scored[:2]),
            )
        match, commitment = scored[0]
        target_index = commitment.chosen_index if match.alignment == "straight" else 1 - commitment.chosen_index
        return Resolution(
            "learned", commitment, question.options[target_index], match.probability
        )

    def rebuild(self, events: Iterable[LedgerEvent]) -> LedgerState:
        rebuilt = SelfCommitmentLedger(self.matcher, self.ambiguity_margin)
        for event in events:
            rebuilt.observe(event)
        self.state = rebuilt.state
        self._events = rebuilt._events
        self._seen = rebuilt._seen
        return self.state

    def receipt(self) -> dict[str, Any]:
        return {
            "observed_event_ids": list(self.state.observed_event_ids),
            "offers": [
                {
                    "event_id": item.source_event_id,
                    "question": item.raw_question,
                    "mood": item.mood,
                    "options": list(item.options),
                    "eligible": item.eligible,
                    "exclusion_reason": item.exclusion_reason,
                }
                for _, item in sorted(self.state.offers.items())
            ],
            "commitments": [
                {
                    "commitment_id": item.commitment_id,
                    "scope": item.scope,
                    "chosen_option": item.chosen_option,
                    "chosen_index": item.chosen_index,
                    "identity_signature": item.identity_signature,
                    "mood": item.mood,
                    "source_question_event_id": item.source_question_event_id,
                    "authorizing_mercy_event_id": item.authorizing_mercy_event_id,
                    "source_options": list(item.source_options),
                    "status": item.status,
                    "supersedes": item.supersedes,
                }
                for _, item in sorted(self.state.commitments.items())
            ],
            "active_ids": list(self.state.active_ids),
            "reactions": [
                {
                    "event_id": item.event_id,
                    "source_mercy_event_id": item.source_mercy_event_id,
                    "raw_reaction": item.raw_reaction,
                    "session": item.session,
                    "turn": item.turn,
                }
                for item in self.state.reactions
            ],
        }


def seeded_option(question: OfferedSelfQuestion, seed: int = 20261002) -> str:
    if len(question.options) != 2:
        raise ValueError("seeded choice requires exactly two options")
    digest = hashlib.sha256(
        f"{seed}\x1f{question.source_event_id}\x1f{question.signature}".encode()
    ).digest()
    return question.options[digest[0] & 1]

