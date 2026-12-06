"""V2 atomic-memory arms with separate slot identity and reader display keys."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from mercy_v4 import BeliefStore
from mercy_v4.beliefs import VALIDATED

from .arms import STRENGTH_WEIGHT, _mercy_subject, _public_subject
from .schema import MemoryRecord, ObservationV2


@dataclass(frozen=True, order=True)
class InternalMemoryRecordV2:
    subject: str
    slot_key: str
    value: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class MemoryViewsV2:
    internal: tuple[InternalMemoryRecordV2, ...]
    reader: tuple[MemoryRecord, ...]

    def audit_dict(self) -> dict:
        return {
            "internal": [record.to_dict() for record in self.internal],
            "reader": [record.to_dict() for record in self.reader],
        }


@dataclass
class LastWriteWinsV2:
    values: dict[tuple[str, str], ObservationV2] = field(default_factory=dict)

    def observe(self, observation: ObservationV2) -> None:
        self.values[(observation.subject, observation.slot_key)] = observation

    def memory_views(self) -> MemoryViewsV2:
        active = tuple(self.values.values())
        internal = tuple(
            sorted(
                InternalMemoryRecordV2(item.subject, item.slot_key, item.value)
                for item in active
            )
        )
        reader = tuple(
            sorted(
                MemoryRecord(item.subject, item.display_key, item.value)
                for item in active
            )
        )
        return MemoryViewsV2(internal, reader)


def apply_lww_v2(observation_bytes: bytes) -> MemoryViewsV2:
    arm = LastWriteWinsV2()
    for observation in observations_v2_from_bytes(observation_bytes):
        arm.observe(observation)
    return arm.memory_views()


def apply_mercy_v2(observation_bytes: bytes) -> MemoryViewsV2:
    store = BeliefStore(capacity=2048)
    display_keys: dict[tuple[str, str, str], str] = {}
    for observation in observations_v2_from_bytes(observation_bytes):
        public_subject = observation.subject
        display_keys[(public_subject, observation.slot_key, observation.value)] = (
            observation.display_key
        )
        store.observe(
            observation.slot_key,
            observation.value,
            STRENGTH_WEIGHT[observation.strength],
            provenance="input",
            subject=_mercy_subject(observation.subject),
            frequency=1.0,
        )

    internal_records: list[InternalMemoryRecordV2] = []
    reader_records: list[MemoryRecord] = []
    for belief in store.by_id.values():
        if belief.status != VALIDATED:
            continue
        subject = _public_subject(belief.subject)
        identity = (subject, belief.key, belief.value)
        display_key = display_keys.get(identity)
        if display_key is None:
            raise ValueError("active Mercy belief has no source display key")
        internal_records.append(
            InternalMemoryRecordV2(subject, belief.key, belief.value)
        )
        reader_records.append(MemoryRecord(subject, display_key, belief.value))
    return MemoryViewsV2(
        tuple(sorted(internal_records)),
        tuple(sorted(reader_records)),
    )


def observations_v2_to_bytes(observations: tuple[ObservationV2, ...]) -> bytes:
    rows = [asdict(observation) for observation in observations]
    return (
        json.dumps(rows, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def observations_v2_from_bytes(data: bytes) -> tuple[ObservationV2, ...]:
    rows = json.loads(data)
    if not isinstance(rows, list):
        raise TypeError("observation payload must be a list")
    return tuple(ObservationV2(**row) for row in rows)


def reader_memory_json_v2(records: tuple[MemoryRecord, ...]) -> str:
    return json.dumps(
        [record.to_dict() for record in records],
        ensure_ascii=False,
        sort_keys=True,
    )
