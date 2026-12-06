"""Typed boundaries for the operational-identity perception-v6 experiment."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from experiments.longmemeval_ku.schema import Strength, Subject, TurnInput
from mercy_v4.perception import canonical_key


@dataclass(frozen=True, order=True)
class KnownSlotV6:
    index: int
    subject: Subject
    slot_key: str
    display_key: str
    active_value: str
    concept_key: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.index, bool) or self.index < 0:
            raise ValueError("known-slot index must be a non-negative integer")
        if self.subject not in ("user", "assistant"):
            raise ValueError("invalid known-slot subject")
        if not self.display_key or self.slot_key != canonical_key(self.display_key):
            raise ValueError("known-slot identity is not canonical")
        if not self.active_value:
            raise ValueError("known-slot active value must be non-empty")

    def prompt_dict(self) -> dict:
        return {
            "index": self.index,
            "subject": self.subject,
            "slot_key": self.slot_key,
            "display_key": self.display_key,
            "active_value": self.active_value,
        }


@dataclass(frozen=True, order=True)
class OperationalGoldFactV6:
    turn: int
    concept_key: str
    value: str
    expected_slot_kind: str
    expected_strength: Strength

    def __post_init__(self) -> None:
        if isinstance(self.turn, bool) or self.turn < 0:
            raise ValueError("gold turn must be a non-negative integer")
        if not self.concept_key or not self.value:
            raise ValueError("gold fact identity must be non-empty")
        if self.expected_slot_kind not in ("new", "known"):
            raise ValueError("invalid expected slot kind")
        if self.expected_strength not in ("weak", "confirmed", "correction"):
            raise ValueError("invalid expected strength")


@dataclass(frozen=True)
class OperationalSessionV6:
    session_id: str
    turns: tuple[TurnInput, ...]
    gold: tuple[OperationalGoldFactV6, ...]

    def __post_init__(self) -> None:
        if not self.session_id or not self.turns:
            raise ValueError("operational sessions require identity and turns")
        if len({turn.turn_id for turn in self.turns}) != len(self.turns):
            raise ValueError("turn ids must be unique")
        if any(fact.turn >= len(self.turns) for fact in self.gold):
            raise ValueError("gold fact turn is out of range")
        if any(fact.value not in self.turns[fact.turn].content for fact in self.gold):
            raise ValueError("gold values must be literal source spans")

    @property
    def character_count(self) -> int:
        return sum(len(turn.content) for turn in self.turns)

    def prompt_dict(self, known_slots: tuple[KnownSlotV6, ...]) -> dict:
        return {
            "session_id": self.session_id,
            "known_slots": [slot.prompt_dict() for slot in known_slots],
            "turns": [
                {
                    "turn": index,
                    "turn_id": turn.turn_id,
                    "timestamp": turn.timestamp,
                    "role": turn.role,
                    "content": turn.content,
                }
                for index, turn in enumerate(self.turns)
            ],
        }

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "turns": [asdict(turn) for turn in self.turns],
            "gold": [asdict(fact) for fact in self.gold],
            "character_count": self.character_count,
        }


@dataclass(frozen=True)
class OperationalPairV6:
    pair_id: str
    split: str
    category: str
    sessions: tuple[OperationalSessionV6, OperationalSessionV6]
    source_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.pair_id or self.split not in ("development", "heldout"):
            raise ValueError("invalid operational pair identity")
        if len(self.sessions) != 2:
            raise ValueError("operational cases require exactly two sessions")
        if len({session.session_id for session in self.sessions}) != 2:
            raise ValueError("pair session ids must be unique")

    def to_dict(self) -> dict:
        return {
            "pair_id": self.pair_id,
            "split": self.split,
            "category": self.category,
            "sessions": [session.to_dict() for session in self.sessions],
            "source_ids": list(self.source_ids),
        }


@dataclass(frozen=True)
class SlotProposalV6:
    turn: int
    slot_kind: str
    slot_index: int | None
    proposed_label: str | None
    value: str

    def __post_init__(self) -> None:
        if self.slot_kind not in ("new", "known"):
            raise ValueError("invalid slot proposal kind")
        if self.slot_kind == "new" and (self.proposed_label is None or self.slot_index is not None):
            raise ValueError("new slots require only a proposed label")
        if self.slot_kind == "known" and (
            self.slot_index is None or self.proposed_label is not None
        ):
            raise ValueError("known slots require only an index")


@dataclass(frozen=True)
class GateReceiptV6:
    artifact_version: str
    protocol: str
    passed: bool
    requests: int
    retries: int
    checks: dict[str, bool]
    metrics: dict[str, int | float | bool]

    def to_dict(self) -> dict:
        return asdict(self)


def operational_pair_from_dict(data: dict) -> OperationalPairV6:
    expected = {"pair_id", "split", "category", "sessions", "source_ids"}
    if set(data) != expected:
        raise ValueError("unexpected operational-pair fields")
    sessions = []
    for raw in data["sessions"]:
        if set(raw) != {"session_id", "turns", "gold", "character_count"}:
            raise ValueError("unexpected operational-session fields")
        session = OperationalSessionV6(
            session_id=str(raw["session_id"]),
            turns=tuple(TurnInput(**turn) for turn in raw["turns"]),
            gold=tuple(OperationalGoldFactV6(**fact) for fact in raw["gold"]),
        )
        if raw["character_count"] != session.character_count:
            raise ValueError("session character count mismatch")
        sessions.append(session)
    return OperationalPairV6(
        pair_id=str(data["pair_id"]),
        split=str(data["split"]),
        category=str(data["category"]),
        sessions=(sessions[0], sessions[1]),
        source_ids=tuple(str(item) for item in data["source_ids"]),
    )
