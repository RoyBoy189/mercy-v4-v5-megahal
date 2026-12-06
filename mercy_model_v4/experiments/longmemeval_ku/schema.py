"""Typed, serializable boundaries for the LongMemEval-KU experiment."""

from __future__ import annotations

import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

_REPO = Path(__file__).resolve().parents[2]
_SRC = str(_REPO / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from mercy_v4.perception import canonical_key  # noqa: E402

OutcomeKind = Literal["observe", "abstain", "malformed", "error"]
EnvelopeKind = Literal["observations", "malformed", "error"]
Strength = Literal["weak", "confirmed", "correction"]
Subject = Literal["user", "assistant"]


def sanitize_error(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value)[:80] or "Error"


@dataclass(frozen=True)
class TurnInput:
    """The complete information the extractor may see for one turn."""

    turn_id: str
    session_id: str
    timestamp: str
    role: Subject
    content: str

    def __post_init__(self) -> None:
        if not all((self.turn_id, self.session_id, self.timestamp, self.content)):
            raise ValueError("turn fields must be non-empty")
        if self.role not in ("user", "assistant"):
            raise ValueError("role must be user or assistant")


@dataclass(frozen=True)
class HistoryInput:
    """Question-independent evidence history passed across the leakage seam."""

    question_id: str
    turns: tuple[TurnInput, ...]
    input_order_changed: bool = False

    def __post_init__(self) -> None:
        if not self.question_id or not self.turns:
            raise ValueError("history requires a question id and at least one turn")
        ids = [turn.turn_id for turn in self.turns]
        if len(ids) != len(set(ids)):
            raise ValueError("turn ids must be unique")

    def prompt_dict(self) -> dict:
        # Deliberately excludes question text, gold, has_answer, and answer ids.
        return {
            "history_id": self.question_id,
            "turns": [asdict(turn) for turn in self.turns],
        }


@dataclass(frozen=True)
class Observation:
    turn_id: str
    subject: Subject
    key: str
    value: str
    strength: Strength
    timestamp: str
    source_span: str

    def __post_init__(self) -> None:
        if self.subject not in ("user", "assistant"):
            raise ValueError("invalid observation subject")
        if self.strength not in ("weak", "confirmed", "correction"):
            raise ValueError("invalid observation strength")
        if not all((self.turn_id, self.key, self.value, self.timestamp, self.source_span)):
            raise ValueError("observation fields must be non-empty")
        if self.value != self.source_span:
            raise ValueError("value must equal its literal source span")

    @property
    def canonical_signature(self) -> str:
        return "|".join((
            self.subject,
            canonical_key(self.key),
            canonical_key(self.value),
            self.strength,
        ))


@dataclass(frozen=True)
class ObservationV2:
    """A source-grounded value with separate slot and presentation keys."""

    turn_id: str
    subject: Subject
    slot_key: str
    display_key: str
    value: str
    strength: Strength
    timestamp: str
    source_span: str

    def __post_init__(self) -> None:
        if self.subject not in ("user", "assistant"):
            raise ValueError("invalid observation subject")
        if self.strength not in ("weak", "confirmed", "correction"):
            raise ValueError("invalid observation strength")
        if not all(
            (
                self.turn_id,
                self.slot_key,
                self.display_key,
                self.value,
                self.timestamp,
                self.source_span,
            )
        ):
            raise ValueError("observation fields must be non-empty")
        if self.slot_key != canonical_key(self.display_key):
            raise ValueError("slot key must equal canonical display key")
        if self.value != self.source_span:
            raise ValueError("value must equal its literal source span")

    @property
    def canonical_signature(self) -> str:
        return "|".join(
            (
                self.subject,
                self.slot_key,
                canonical_key(self.value),
                self.strength,
            )
        )


@dataclass(frozen=True)
class TurnOutcome:
    kind: OutcomeKind
    turn_id: str
    observation: Observation | None = None
    error_type: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("observe", "abstain", "malformed", "error"):
            raise ValueError("invalid outcome kind")
        if not self.turn_id:
            raise ValueError("outcome requires a turn id")
        if self.kind == "observe" and self.observation is None:
            raise ValueError("observe requires an observation")
        if self.kind != "observe" and self.observation is not None:
            raise ValueError("only observe may carry an observation")
        if self.kind in ("malformed", "error") and not self.error_type:
            raise ValueError("failure outcomes require an error type")
        if self.kind in ("observe", "abstain") and self.error_type is not None:
            raise ValueError("valid outcomes cannot carry an error type")

    @classmethod
    def observe(cls, observation: Observation) -> TurnOutcome:
        return cls("observe", observation.turn_id, observation=observation)

    @classmethod
    def abstain(cls, turn_id: str) -> TurnOutcome:
        return cls("abstain", turn_id)

    @classmethod
    def malformed(cls, turn_id: str, reason: str) -> TurnOutcome:
        return cls("malformed", turn_id, error_type=sanitize_error(reason))

    @classmethod
    def error(cls, turn_id: str, error_type: str) -> TurnOutcome:
        return cls("error", turn_id, error_type=sanitize_error(error_type))

    @property
    def valid(self) -> bool:
        return self.kind in ("observe", "abstain")

    @property
    def canonical_signature(self) -> str | None:
        if self.kind == "abstain":
            return f"{self.turn_id}|abstain"
        if self.kind == "observe" and self.observation is not None:
            return f"{self.turn_id}|observe|{self.observation.canonical_signature}"
        return None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ExtractionBundle:
    question_id: str
    outcomes: tuple[TurnOutcome, ...]
    model: str
    prompt_version: str
    temperature: float
    seed: int
    cr_logprob: float | None = None
    cr_status: str = "missing"
    token_count: int = 0

    @property
    def valid(self) -> bool:
        return bool(self.outcomes) and all(outcome.valid for outcome in self.outcomes)

    @property
    def observations(self) -> tuple[Observation, ...]:
        return tuple(
            outcome.observation
            for outcome in self.outcomes
            if outcome.kind == "observe" and outcome.observation is not None
        )

    @property
    def canonical_signature(self) -> str | None:
        if not self.valid:
            return None
        return "\n".join(outcome.canonical_signature or "" for outcome in self.outcomes)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TurnEnvelopeV2:
    """One turn-level envelope carrying zero or more atomic observations."""

    kind: EnvelopeKind
    turn_id: str
    observations: tuple[ObservationV2, ...] = ()
    error_type: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("observations", "malformed", "error"):
            raise ValueError("invalid envelope kind")
        if not self.turn_id:
            raise ValueError("envelope requires a turn id")
        if self.kind == "observations" and self.error_type is not None:
            raise ValueError("valid envelopes cannot carry an error type")
        if self.kind in ("malformed", "error"):
            if not self.error_type or self.observations:
                raise ValueError("failure envelopes require only an error type")
        if any(observation.turn_id != self.turn_id for observation in self.observations):
            raise ValueError("envelope observations must share its turn id")
        keys = [observation.slot_key for observation in self.observations]
        if len(keys) != len(set(keys)):
            raise ValueError("envelope observation keys must be unique")

    @classmethod
    def observed(
        cls,
        turn_id: str,
        observations: tuple[ObservationV2, ...],
    ) -> TurnEnvelopeV2:
        ordered = tuple(sorted(observations, key=lambda item: item.canonical_signature))
        return cls("observations", turn_id, observations=ordered)

    @classmethod
    def abstain(cls, turn_id: str) -> TurnEnvelopeV2:
        return cls("observations", turn_id)

    @classmethod
    def malformed(cls, turn_id: str, reason: str) -> TurnEnvelopeV2:
        return cls("malformed", turn_id, error_type=sanitize_error(reason))

    @classmethod
    def error(cls, turn_id: str, error_type: str) -> TurnEnvelopeV2:
        return cls("error", turn_id, error_type=sanitize_error(error_type))

    @property
    def valid(self) -> bool:
        return self.kind == "observations"

    @property
    def canonical_signature(self) -> str | None:
        if not self.valid:
            return None
        if not self.observations:
            return f"{self.turn_id}|abstain"
        observations = "\n".join(
            observation.canonical_signature for observation in self.observations
        )
        return f"{self.turn_id}|observations|{observations}"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ExtractionBundleV2:
    question_id: str
    envelopes: tuple[TurnEnvelopeV2, ...]
    model: str
    prompt_version: str
    temperature: float
    seed: int
    cr_logprob: float | None = None
    cr_status: str = "missing"
    token_count: int = 0

    @property
    def valid(self) -> bool:
        return bool(self.envelopes) and all(envelope.valid for envelope in self.envelopes)

    @property
    def observations(self) -> tuple[ObservationV2, ...]:
        return tuple(
            observation
            for envelope in self.envelopes
            if envelope.valid
            for observation in envelope.observations
        )

    @property
    def canonical_signature(self) -> str | None:
        if not self.valid:
            return None
        return "\n".join(envelope.canonical_signature or "" for envelope in self.envelopes)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True, order=True)
class MemoryRecord:
    subject: Subject
    key: str
    value: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class StabilityResult:
    cs: float
    stable: bool
    majority_signature: str | None
    total_count: int
    valid_count: int
    failure_count: int

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class TurnStabilityV2:
    mean_cs: float
    minimum_cs: float
    turn_count: int
    below_floor_count: int

    def to_dict(self) -> dict:
        return asdict(self)


def outcome_from_dict(data: dict) -> TurnOutcome:
    observation_data = data.get("observation")
    observation = Observation(**observation_data) if isinstance(observation_data, dict) else None
    return TurnOutcome(
        kind=data["kind"],
        turn_id=data["turn_id"],
        observation=observation,
        error_type=data.get("error_type"),
    )


def envelope_v2_from_dict(data: dict) -> TurnEnvelopeV2:
    observations = tuple(ObservationV2(**item) for item in data.get("observations", ()))
    return TurnEnvelopeV2(
        kind=data["kind"],
        turn_id=data["turn_id"],
        observations=observations,
        error_type=data.get("error_type"),
    )


def bundle_from_dict(data: dict) -> ExtractionBundle:
    return ExtractionBundle(
        question_id=data["question_id"],
        outcomes=tuple(outcome_from_dict(item) for item in data["outcomes"]),
        model=data["model"],
        prompt_version=data["prompt_version"],
        temperature=float(data["temperature"]),
        seed=int(data["seed"]),
        cr_logprob=data.get("cr_logprob"),
        cr_status=data.get("cr_status", "missing"),
        token_count=int(data.get("token_count", 0)),
    )


def bundle_v2_from_dict(data: dict) -> ExtractionBundleV2:
    return ExtractionBundleV2(
        question_id=data["question_id"],
        envelopes=tuple(envelope_v2_from_dict(item) for item in data["envelopes"]),
        model=data["model"],
        prompt_version=data["prompt_version"],
        temperature=float(data["temperature"]),
        seed=int(data["seed"]),
        cr_logprob=data.get("cr_logprob"),
        cr_status=data.get("cr_status", "missing"),
        token_count=int(data.get("token_count", 0)),
    )
