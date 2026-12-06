"""Typed contracts for witnessed candidate retrieval and always-choose ranking."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class ConversationContext:
    session: str
    turn: int
    current_partner: str
    previous_partner: str = ""
    previous_mercy: str = ""
    source_event_ids: tuple[str, ...] = ()
    #: Optional explicit partner identity.  Empty means "unknown": repetition is
    #: then tracked per session only, exactly as before 2026-11-08.
    partner: str = ""

    def __post_init__(self) -> None:
        if not self.session or self.turn < 0 or not self.current_partner.strip():
            raise ValueError("session, non-negative turn, and current partner text are required")


@dataclass(frozen=True, slots=True)
class Candidate:
    candidate_id: str
    text: str
    source_context: str
    source_kind: str
    source_id: str
    move_identity: str
    family_identity: str
    provenance: tuple[str, ...]
    retrieval_score: float = 0.0
    metadata: Mapping[str, str | int | float | bool | None] = field(default_factory=dict)

    def __post_init__(self) -> None:
        required = (
            self.candidate_id,
            self.text.strip(),
            self.source_context.strip(),
            self.source_kind,
            self.source_id,
            self.move_identity,
            self.family_identity,
        )
        if not all(required) or not self.provenance:
            raise ValueError("candidate text, identities, source, and provenance are required")
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


@dataclass(frozen=True, slots=True)
class ScoreBreakdown:
    candidate_id: str
    retrieval: float
    ctp: float
    portability: float
    thread: float
    self_history: float
    echo_cost: float
    generic_cost: float
    fatigue_cost: float
    total: float


@dataclass(frozen=True, slots=True)
class ChoiceReceipt:
    selected: Candidate
    scores: tuple[ScoreBreakdown, ...]
    exclusions: Mapping[str, str]
    winning_margin: float
    process_source_ids: tuple[str, ...]
    chooser_version: str = "deterministic-v2-no-replay"

    def __post_init__(self) -> None:
        object.__setattr__(self, "exclusions", MappingProxyType(dict(self.exclusions)))


class CandidateResourceError(RuntimeError):
    """The witnessed response resource is unavailable or has no legal candidate."""

