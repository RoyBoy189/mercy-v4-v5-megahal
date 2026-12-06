"""Small exclusive-belief store preserving Mercy v4's measured core rules.

This is deliberately narrower than the v4 belief subsystem.  It provides the
assertion, correction, replay, and unlimited-capacity behavior used by the
C5/C6 record family without importing v4's constitution, policy, or parser.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any
from uuid import uuid4

COMMIT_ACTIVE_NEW = "commit_active_new"
NO_WRITE = "no_write"
CREATE_NEEDS_CHECK_PRESERVE_ACTIVE = "create_needs_check_preserve_active"
SUPERSEDE_ACTIVE = "supersede_active"
REMAIN_NEEDS_CHECK = "remain_needs_check"
RESOLVE_NEEDS_CHECK_TO_ACTIVE = "resolve_needs_check_to_active"

VALIDATED = "validated"
PROVISIONAL = "provisional"
SUPERSEDED = "superseded"
REJECTED = "rejected"
LIVE = frozenset({VALIDATED, PROVISIONAL})

STRENGTH_WEIGHT = {"weak": 1.0, "confirmed": 3.0, "correction": 6.0}
CORRECTION_MARGIN = 2.0


@dataclass(frozen=True, slots=True)
class Truth:
    frequency: float
    confidence: float

    def expectation(self) -> float:
        return self.confidence * (self.frequency - 0.5) + 0.5


def evidence_to_truth(positive: float, negative: float = 0.0) -> Truth:
    total = positive + negative
    frequency = 0.5 if total == 0 else positive / total
    return Truth(frequency, total / (total + 1.0))


def truth_to_evidence(truth: Truth) -> tuple[float, float]:
    confidence = min(truth.confidence, 0.9999)
    total = confidence / (1.0 - confidence)
    return truth.frequency * total, (1.0 - truth.frequency) * total


def revise(left: Truth, right: Truth) -> Truth:
    left_positive, left_negative = truth_to_evidence(left)
    right_positive, right_negative = truth_to_evidence(right)
    return evidence_to_truth(
        left_positive + right_positive, left_negative + right_negative
    )


@dataclass(slots=True)
class Belief:
    bid: str
    key: str
    value: str
    subject: str
    truth: Truth
    status: str
    provenance: str
    confirmations: int = 0
    superseded_by: str | None = None

    def is_live(self) -> bool:
        return self.status in LIVE


class BeliefStore:
    """Exclusive-key evidence store with optional, deterministic capacity.

    ``capacity=None`` disables eviction completely, which is the v5 port used
    by the record family.  A finite capacity evicts oldest non-active records;
    it is provided only for compatibility and is not presented as full v4
    salience parity.
    """

    def __init__(self, capacity: int | None = None) -> None:
        if capacity is not None and capacity < 1:
            raise ValueError("capacity must be positive or None")
        self.capacity = capacity
        self.by_id: dict[str, Belief] = {}
        self.order: list[str] = []
        self._active: dict[tuple[str, str], str] = {}
        self._live_value: dict[tuple[str, str, str], str] = {}

    def active_for(self, key: str, subject: str = "user:speaker") -> Belief | None:
        bid = self._active.get((subject, key))
        return self.by_id.get(bid) if bid is not None else None

    def live_for_key_value(
        self, key: str, value: str, subject: str = "user:speaker"
    ) -> Belief | None:
        bid = self._live_value.get((subject, key, value))
        return self.by_id.get(bid) if bid is not None else None

    def _new(
        self,
        key: str,
        value: str,
        subject: str,
        truth: Truth,
        status: str,
        provenance: str,
    ) -> Belief:
        belief = Belief(
            bid=uuid4().hex,
            key=key,
            value=value,
            subject=subject,
            truth=truth,
            status=status,
            provenance=provenance,
        )
        self.by_id[belief.bid] = belief
        self.order.append(belief.bid)
        self._live_value[(subject, key, value)] = belief.bid
        if status == VALIDATED:
            self._active[(subject, key)] = belief.bid
        self._enforce_capacity()
        return belief

    def _enforce_capacity(self) -> None:
        if self.capacity is None:
            return
        while len(self.order) > self.capacity:
            victim_index = next(
                (
                    index
                    for index, bid in enumerate(self.order)
                    if self.by_id[bid].status != VALIDATED
                ),
                0,
            )
            bid = self.order.pop(victim_index)
            victim = self.by_id.pop(bid)
            self._live_value.pop((victim.subject, victim.key, victim.value), None)
            if self._active.get((victim.subject, victim.key)) == bid:
                self._active.pop((victim.subject, victim.key), None)

    def observe(
        self,
        key: str,
        value: str,
        weight: float,
        *,
        provenance: str = "input",
        subject: str = "user:speaker",
        frequency: float = 1.0,
    ) -> tuple[str, Belief]:
        if weight <= 0:
            raise ValueError("weight must be positive")
        if not 0.0 <= frequency <= 1.0:
            raise ValueError("frequency must be in [0, 1]")
        incoming = evidence_to_truth(weight * frequency, weight * (1.0 - frequency))
        active = self.active_for(key, subject)
        same = self.live_for_key_value(key, value, subject)
        if same is not None:
            same.truth = revise(same.truth, incoming)
            same.confirmations += 1
            if same.status == VALIDATED:
                return NO_WRITE, same
            if active is None or same.truth.expectation() > active.truth.expectation():
                if active is not None:
                    active.status = SUPERSEDED
                    active.superseded_by = same.bid
                    self._live_value.pop((active.subject, active.key, active.value), None)
                same.status = VALIDATED
                self._active[(subject, key)] = same.bid
                return RESOLVE_NEEDS_CHECK_TO_ACTIVE, same
            return REMAIN_NEEDS_CHECK, same
        if active is None:
            belief = self._new(key, value, subject, incoming, VALIDATED, provenance)
            return COMMIT_ACTIVE_NEW, belief
        if incoming.expectation() > active.truth.expectation():
            belief = self._new(key, value, subject, incoming, VALIDATED, provenance)
            active.status = SUPERSEDED
            active.superseded_by = belief.bid
            self._live_value.pop((active.subject, active.key, active.value), None)
            return SUPERSEDE_ACTIVE, belief
        belief = self._new(key, value, subject, incoming, PROVISIONAL, provenance)
        return CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, belief

    def retract(self, belief_id: str) -> list[str]:
        belief = self.by_id[belief_id]
        belief.status = REJECTED
        self._live_value.pop((belief.subject, belief.key, belief.value), None)
        if self._active.get((belief.subject, belief.key)) == belief_id:
            self._active.pop((belief.subject, belief.key), None)
        restored: list[str] = []
        for candidate in self.by_id.values():
            if candidate.status == SUPERSEDED and candidate.superseded_by == belief_id:
                candidate.status = PROVISIONAL
                candidate.superseded_by = None
                restored.append(candidate.bid)
                self._live_value[(candidate.subject, candidate.key, candidate.value)] = candidate.bid
        live = [
            candidate
            for candidate in self.by_id.values()
            if candidate.key == belief.key
            and candidate.subject == belief.subject
            and candidate.status in LIVE
        ]
        if live:
            winner = max(live, key=lambda candidate: candidate.truth.expectation())
            for candidate in live:
                candidate.status = VALIDATED if candidate is winner else PROVISIONAL
            self._active[(belief.subject, belief.key)] = winner.bid
        return restored

    def to_dict(self) -> dict[str, Any]:
        return {
            "capacity": self.capacity,
            "order": list(self.order),
            "beliefs": [
                {
                    **asdict(self.by_id[bid]),
                    "truth": asdict(self.by_id[bid].truth),
                }
                for bid in self.order
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BeliefStore:
        store = cls(capacity=data.get("capacity"))
        for row in data.get("beliefs", []):
            fields = dict(row)
            fields["truth"] = Truth(**fields["truth"])
            belief = Belief(**fields)
            store.by_id[belief.bid] = belief
            store.order.append(belief.bid)
            if belief.status in LIVE:
                store._live_value[(belief.subject, belief.key, belief.value)] = belief.bid
            if belief.status == VALIDATED:
                store._active[(belief.subject, belief.key)] = belief.bid
        return store


@dataclass
class BeliefLayer:
    store: BeliefStore
    about: str = "user:speaker"
    _last_belief_id: str | None = None

    @classmethod
    def genesis(
        cls, *, about: str = "user:speaker", capacity: int | None = None
    ) -> BeliefLayer:
        return cls(BeliefStore(capacity=capacity), about=about)

    def what_is(self, key: str, *, subject: str | None = None) -> str | None:
        belief = self.store.active_for(key, subject or self.about)
        return belief.value if belief else None

    def how_certain(self, key: str, *, subject: str | None = None) -> Truth | None:
        belief = self.store.active_for(key, subject or self.about)
        return belief.truth if belief else None

    def tell(
        self,
        key: str,
        value: str,
        *,
        subject: str | None = None,
        strength: str = "confirmed",
        provenance: str = "input",
        frequency: float = 1.0,
    ) -> dict:
        resolved_subject = subject or self.about
        weight = STRENGTH_WEIGHT.get(strength, STRENGTH_WEIGHT["confirmed"])
        if strength == "correction":
            active = self.store.active_for(key, resolved_subject)
            if active is not None and active.value != value:
                positive, negative = truth_to_evidence(active.truth)
                weight = max(weight, positive + negative + CORRECTION_MARGIN)
        transition, belief = self.store.observe(
            key,
            value,
            weight,
            provenance=provenance,
            subject=resolved_subject,
            frequency=frequency,
        )
        self._last_belief_id = belief.bid
        return {"transition": transition, "active": self.what_is(key, subject=resolved_subject)}

    def correct(self, key: str, value: str, *, subject: str | None = None) -> dict:
        resolved_subject = subject or self.about
        incumbent = self.store.active_for(key, resolved_subject)
        strength = (
            "correction"
            if incumbent is not None and incumbent.value != value
            else "confirmed"
        )
        return self.tell(key, value, subject=resolved_subject, strength=strength)

    def retract(self) -> dict | None:
        if self._last_belief_id is None:
            return None
        belief = self.store.by_id.get(self._last_belief_id)
        if belief is None:
            self._last_belief_id = None
            return None
        restored = self.store.retract(belief.bid)
        self._last_belief_id = None
        return {
            "key": belief.key,
            "value": belief.value,
            "subject": belief.subject,
            "restored": restored,
        }

    def replay(self, operations: list[dict]) -> list[dict]:
        """Replay frozen C5/C6-style tell/correct operation rows."""

        results = []
        for row in operations:
            operation = row["op"]
            if operation not in {"tell", "correct"}:
                raise ValueError(f"unsupported belief operation: {operation!r}")
            method = getattr(self, operation)
            results.append(
                method(row["key"], row["value"], subject=row.get("subject"))
            )
        return results

    def __len__(self) -> int:
        return sum(belief.is_live() for belief in self.store.by_id.values())


__all__ = [
    "Belief",
    "BeliefLayer",
    "BeliefStore",
    "CORRECTION_MARGIN",
    "STRENGTH_WEIGHT",
    "Truth",
]
