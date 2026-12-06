"""Typed corpus and model-facing boundaries for perception conformance v1."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from experiments.longmemeval_ku.schema import Strength, Subject, TurnInput


@dataclass(frozen=True, order=True)
class KnownSlot:
    subject: Subject
    slot_key: str
    display_key: str

    def __post_init__(self) -> None:
        if not self.slot_key or not self.display_key:
            raise ValueError("known slot fields must be non-empty")


@dataclass(frozen=True, order=True)
class GoldFact:
    turn: int
    subject: Subject
    slot_key: str
    value: str
    strength: Strength

    def __post_init__(self) -> None:
        if isinstance(self.turn, bool) or self.turn < 0:
            raise ValueError("gold turn must be a non-negative integer")
        if not self.slot_key or not self.value:
            raise ValueError("gold fact fields must be non-empty")


@dataclass(frozen=True)
class SessionCase:
    case_id: str
    split: str
    category: str
    turns: tuple[TurnInput, ...]
    known_slots: tuple[KnownSlot, ...]
    gold: tuple[GoldFact, ...]
    source_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.case_id or self.split not in ("development", "heldout"):
            raise ValueError("invalid session identity")
        if not self.turns:
            raise ValueError("sessions require at least one turn")
        if len({turn.turn_id for turn in self.turns}) != len(self.turns):
            raise ValueError("turn ids must be unique")
        if any(fact.turn >= len(self.turns) for fact in self.gold):
            raise ValueError("gold fact turn is out of range")
        if any(fact.value not in self.turns[fact.turn].content for fact in self.gold):
            raise ValueError("gold values must be literal source spans")

    @property
    def character_count(self) -> int:
        return sum(len(turn.content) for turn in self.turns)

    def prompt_dict(self) -> dict:
        return {
            "session_id": self.case_id,
            "known_slots": [asdict(slot) for slot in self.known_slots],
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
            "case_id": self.case_id,
            "split": self.split,
            "category": self.category,
            "turns": [asdict(turn) for turn in self.turns],
            "known_slots": [asdict(slot) for slot in self.known_slots],
            "gold": [asdict(fact) for fact in self.gold],
            "source_ids": list(self.source_ids),
            "character_count": self.character_count,
        }


def session_case_from_dict(data: dict) -> SessionCase:
    expected = {
        "case_id",
        "split",
        "category",
        "turns",
        "known_slots",
        "gold",
        "source_ids",
        "character_count",
    }
    if set(data) != expected:
        raise ValueError("unexpected session-case fields")
    case = SessionCase(
        case_id=str(data["case_id"]),
        split=str(data["split"]),
        category=str(data["category"]),
        turns=tuple(TurnInput(**turn) for turn in data["turns"]),
        known_slots=tuple(KnownSlot(**slot) for slot in data["known_slots"]),
        gold=tuple(GoldFact(**fact) for fact in data["gold"]),
        source_ids=tuple(str(item) for item in data["source_ids"]),
    )
    if data["character_count"] != case.character_count:
        raise ValueError("session character count mismatch")
    return case
