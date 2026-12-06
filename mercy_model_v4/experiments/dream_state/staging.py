"""Staged state: per-slot candidate masses accumulated during a stream.

A candidate is one distinct value on one (subject, key) slot. Contributions
are kept per-ref so a retraction removes exactly its own evidence. Mass is
the frozen formula from prereg Amendment 2:

    contribution = weight * provenance_scale * frequency

Values are merged under perception.canonical_key identity (one fact told
three ways is one candidate); the canonical string is also what gets
committed, which is what scoring compares against.
"""
from __future__ import annotations

from collections import defaultdict

PROVENANCE_SCALE = {"input": 1.0, "taught": 0.5, "inference": 0.5}
RATIO_MIN = 1.25


class Candidate:
    __slots__ = ("value", "contributions")

    def __init__(self, value: str) -> None:
        self.value = value
        # each contribution: dict(ref, weight, provenance, frequency, stamp, order)
        self.contributions: list[dict] = []

    def mass(self) -> float:
        return sum(c["weight"] * PROVENANCE_SCALE.get(c["provenance"], 1.0)
                   * c["frequency"] for c in self.contributions)

    def last_order(self) -> int:
        return max((c["order"] for c in self.contributions), default=-1)


class StagedState:
    """All staged candidates, keyed by ((subject, key), value_canon)."""

    def __init__(self) -> None:
        self.slots: dict[tuple, dict[str, Candidate]] = defaultdict(dict)
        self.refs: dict[str, list[tuple]] = {}   # ref -> [(slot_key, value_canon)]
        self.holds: list[dict] = []              # observable hold records
        self._order = 0
        self._leak_checks = 0

    def next_order(self) -> int:
        self._order += 1
        return self._order

    def apply_observe(self, *, ref: str, subject: str, key: str, value: str,
                      weight: float, provenance: str = "input",
                      frequency: float = 1.0, stamp: str,
                      value_canon: str | None = None) -> None:
        vc = value_canon if value_canon is not None else value
        slot = self.slots[(subject, key)]
        cand = slot.get(vc)
        if cand is None:
            cand = slot[vc] = Candidate(vc)
        cand.contributions.append({
            "ref": ref, "weight": float(weight),
            "provenance": provenance, "frequency": float(frequency),
            "stamp": stamp, "order": self.next_order(),
        })
        self.refs.setdefault(ref, []).append(((subject, key), vc))

    def apply_retract(self, target_ref: str) -> int:
        """Remove every contribution made under `target_ref`. Returns count."""
        removed = 0
        for slot_key, vc in self.refs.pop(target_ref, []):
            slot = self.slots.get(slot_key)
            if slot is None or vc not in slot:
                continue
            before = len(slot[vc].contributions)
            slot[vc].contributions = [c for c in slot[vc].contributions
                                      if c["ref"] != target_ref]
            removed += len(slot[vc].contributions) - before
            if not slot[vc].contributions:
                del slot[vc]
        return removed

    def masses(self, subject: str, key: str) -> dict[str, float]:
        slot = self.slots.get((subject, key))
        if not slot:
            return {}
        return {vc: c.mass() for vc, c in slot.items()}

    def record_hold(self, subject: str, key: str, reason: str) -> None:
        self.holds.append({"subject": subject, "key": key,
                           "reason": reason, "t": self._order})

    def leak_guard(self, staged_value: str, text: str, gold_key: str) -> None:
        """Registry leakage guard: a gold key string may not enter staged
        state unless the stream text itself carried it."""
        self._leak_checks += 1
        if gold_key and gold_key.lower() in staged_value.lower():
            assert gold_key.lower() in text.lower(), (
                f"LEAK: gold key {gold_key!r} entered staging without "
                f"appearing in the stream text")
