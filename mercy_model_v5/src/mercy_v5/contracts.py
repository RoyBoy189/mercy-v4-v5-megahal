"""Stable, serializable contracts shared by the v5 core.

The contracts deliberately contain no I/O.  Validation happens at their
boundary so persisted events and downstream receipts cannot be ambiguous.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType

JsonValue = None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]


class Actor(str, Enum):
    PARTNER = "partner"
    MERCY = "mercy"
    OPERATOR = "operator"
    SYSTEM = "system"
    READER = "reader"


class AuthorizationRoute(str, Enum):
    PARTNER_ASSERTION = "explicit_partner_assertion"
    PARTNER_CORRECTION = "targeted_partner_correction"
    INDEPENDENT_CORROBORATION = "independent_corroboration"
    ROY_OPERATOR_POLICY = "roy_operator_policy"
    SOCIAL_ACCEPTANCE = "social_acceptance"
    SURFACE_LABEL = "surface_label_only"
    VIEW_OUTPUT = "view_output"
    UNAUTHORIZED = "unauthorized"


class OutputClass(str, Enum):
    HYPOTHESIS = "A"
    SELF_ANSWER = "B"
    INQUIRY = "C"
    RECALL = "D"
    ABSTAIN = "abstain"


class RetirementDecision(str, Enum):
    AVAILABLE = "available"
    RETIRED = "retired"
    TEMPLATE_UNAVAILABLE = "template_unavailable"
    INVALID_SLOTS = "invalid_slots"
    EXPLICIT_ABSTENTION = "explicit_abstention"


@dataclass(frozen=True, slots=True)
class EvidenceSpan:
    start: int
    end: int
    text: str = ""

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError("evidence span must satisfy 0 <= start <= end")


@dataclass(frozen=True, slots=True)
class ReaderResult:
    reader_name: str
    version: str
    source_event_id: str
    labels: tuple[str, ...] = ()
    evidence_spans: tuple[EvidenceSpan, ...] = ()
    abstained: bool = False
    metadata: Mapping[str, JsonValue] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.reader_name or not self.version or not self.source_event_id:
            raise ValueError("reader name, version, and source event are required")
        if self.abstained and (self.labels or self.evidence_spans):
            raise ValueError("an abstaining reader cannot emit labels or evidence")
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


@dataclass(frozen=True, slots=True)
class ProjectionProposal:
    proposal_id: str
    key: str
    value: JsonValue
    source_event_id: str
    route: AuthorizationRoute | str | None
    origin_view: str | None = None

    def __post_init__(self) -> None:
        if not self.proposal_id or not self.key or not self.source_event_id:
            raise ValueError("proposal id, key, and source event are required")


@dataclass(frozen=True, slots=True)
class WriteDecision:
    decision_id: str
    proposal_id: str
    accepted: bool
    reason: str
    source_event_id: str
    authorizing_event_id: str | None
    key: str
    value: JsonValue


@dataclass(frozen=True, slots=True)
class MovePlan:
    output_class: OutputClass
    move_identity: str
    template_identity: str
    source_event_ids: tuple[str, ...]
    slots: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.output_class, OutputClass):
            raise TypeError("output_class must be an OutputClass")
        if not self.move_identity or not self.template_identity:
            raise ValueError("move and template identities are required")
        if not self.source_event_ids or any(not item for item in self.source_event_ids):
            raise ValueError("at least one provenance source event is required")
        if any(not isinstance(k, str) or not isinstance(v, str) for k, v in self.slots.items()):
            raise TypeError("move slots must be string-to-string")
        object.__setattr__(self, "slots", MappingProxyType(dict(self.slots)))


@dataclass(frozen=True, slots=True)
class Emission:
    text: str
    move_identity: str | None
    output_class: OutputClass
    provenance: tuple[str, ...]
    retirement_decision: RetirementDecision
    template_identity: str | None = None
    abstained: bool = False
    reason: str = ""
