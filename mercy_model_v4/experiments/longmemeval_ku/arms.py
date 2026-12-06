"""The two atomic-memory arms and their shared reader representation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from mercy_v4 import BeliefStore
from mercy_v4.beliefs import VALIDATED
from mercy_v4.subject import SELF, user

from .schema import MemoryRecord, Observation

STRENGTH_WEIGHT = {"weak": 1.0, "confirmed": 3.0, "correction": 6.0}
USER_SUBJECT = user("speaker")


def _mercy_subject(subject: str) -> str:
    return USER_SUBJECT if subject == "user" else SELF


def _public_subject(subject: str) -> str:
    return "user" if subject == USER_SUBJECT else "assistant"


@dataclass
class LastWriteWins:
    values: dict[tuple[str, str], str] = field(default_factory=dict)

    def observe(self, observation: Observation) -> None:
        self.values[(observation.subject, observation.key)] = observation.value

    def active_memory(self) -> tuple[MemoryRecord, ...]:
        return tuple(sorted(
            MemoryRecord(subject, key, value)
            for (subject, key), value in self.values.items()
        ))


def apply_lww(observation_bytes: bytes) -> tuple[MemoryRecord, ...]:
    arm = LastWriteWins()
    for observation in observations_from_bytes(observation_bytes):
        arm.observe(observation)
    return arm.active_memory()


def apply_mercy(observation_bytes: bytes) -> tuple[MemoryRecord, ...]:
    store = BeliefStore(capacity=2048)
    for observation in observations_from_bytes(observation_bytes):
        store.observe(
            observation.key,
            observation.value,
            STRENGTH_WEIGHT[observation.strength],
            provenance="input",
            subject=_mercy_subject(observation.subject),
            frequency=1.0,
        )
    records = (
        MemoryRecord(_public_subject(belief.subject), belief.key, belief.value)
        for belief in store.by_id.values()
        if belief.status == VALIDATED
    )
    return tuple(sorted(records))


def observations_to_bytes(observations: tuple[Observation, ...]) -> bytes:
    rows = [
        {
            "key": observation.key,
            "source_span": observation.source_span,
            "strength": observation.strength,
            "subject": observation.subject,
            "timestamp": observation.timestamp,
            "turn_id": observation.turn_id,
            "value": observation.value,
        }
        for observation in observations
    ]
    return (json.dumps(rows, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode()


def observations_from_bytes(data: bytes) -> tuple[Observation, ...]:
    rows = json.loads(data)
    if not isinstance(rows, list):
        raise TypeError("observation payload must be a list")
    observations = tuple(Observation(**row) for row in rows)
    # Input order is chronological and load-bearing. Timestamps are retained for
    # audit, not reparsed here, so equal-session turn order stays stable.
    return observations


def memory_json(records: tuple[MemoryRecord, ...]) -> str:
    return json.dumps([record.to_dict() for record in records], ensure_ascii=False, sort_keys=True)
