"""Beliefs and their status lifecycle.

Status names are v4's own, chosen to align with RSI's `claim.schema.json` status
enum (validated at test time, not imported):

    PROVISIONAL  low-confidence belief          (RSI PROVISIONAL / Mercy NEEDS_CHECK)
    VALIDATED    confident, active belief       (RSI VALIDATED   / Mercy ACTIVE)
    SUPERSEDED   replaced by a winning belief    (RSI SUPERSEDED)
    STALE        lost all authority support      (RSI STALE)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from .subject import SELF
from .truth import Truth

PROVISIONAL = "PROVISIONAL"
VALIDATED = "VALIDATED"
SUPERSEDED = "SUPERSEDED"
STALE = "STALE"
#: repudiated — the belief was NEVER valid (a misparse/misunderstanding), as
#: opposed to SUPERSEDED (was valid, the world changed). AGM *contraction*.
REJECTED = "REJECTED"

#: statuses that count as "live" (a belief still in force)
LIVE = frozenset({PROVISIONAL, VALIDATED})


@dataclass(slots=True)
class Belief:
    bid: str
    key: str
    value: str
    truth: Truth
    status: str
    # WHOSE belief this is: `self` (Mercy), `user:roy`, or `rel:mercy+roy`.
    # Unlike every other field added since Stage 0, this one is IDENTITY-BEARING and
    # so is part of snapshot(): two beliefs with the same key and different subjects
    # are genuinely different beliefs, and must not compete for one active slot.
    subject: str = SELF
    # Stage-2 attention budget (control metadata; deliberately NOT part of
    # snapshot() so belief identity — and every Stage 0/1 test — is unaffected).
    priority: float = 0.0
    durability: float = 0.9
    # Stage-3 provenance: where this belief came from (input / self / constitution
    # / tool / inference). Metadata; also excluded from snapshot().
    provenance: str = "input"
    # supersession lineage: which belief displaced this one. Lets `retract` undo a
    # wrongful supersession — if the displacer was never valid, this one was never
    # actually superseded. Metadata; excluded from snapshot().
    superseded_by: Optional[str] = None
    # how many times this exact value has been asserted. v4 folds a re-confirmation
    # into CONFIDENCE (NARS revision) where Mercy writes a duplicate binding — E2
    # showed that single divergence accounts for all 273 PE-0 "errors". Counting
    # confirmations keeps what Mercy's duplicate bindings were actually recording
    # ("you have told me this four times") without giving up accumulation.
    # Metadata; excluded from snapshot().
    confirmations: int = 1
    # WHEN. Until now a Belief carried no time of any kind, so every belief was
    # equally "now" and Mercy could not tell what it was told a moment ago from what
    # was in the store at boot. Measured consequence, live on a seeded 31B run:
    #
    #   MERCY  ...you've said your city is york 11 times, and now leeds.
    #   THEM   i never said york. i keep saying leeds. you're making things up
    #
    # The 11 was real — and from another conversation entirely. Nothing was invented;
    # the being simply preserves everything with no past tense, and so asserts an old
    # record as though the person in front of it had just said it.
    #
    # `store._step` already exists and already timestamps the constitution's conflict
    # rows (`kernel.Conflict.at_step` / `last_step`); this is the same treatment for
    # ordinary belief. Metadata; excluded from snapshot() like the fields above, so
    # belief IDENTITY and every Stage 0/1 test are unaffected.
    first_step: int = 0
    last_step: int = 0

    def snapshot(self) -> Tuple:
        return (self.bid, self.subject, self.key, self.value,
                round(self.truth.frequency, 9), round(self.truth.confidence, 9), self.status)

    def is_live(self) -> bool:
        return self.status in LIVE


__all__ = ["PROVISIONAL", "VALIDATED", "SUPERSEDED", "STALE", "REJECTED", "LIVE", "Belief"]
