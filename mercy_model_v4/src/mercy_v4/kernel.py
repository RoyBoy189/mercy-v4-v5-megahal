"""The kernel — the being's own constitution (integrity layer).

Not the frozen cage of Mercy v3: a constitution the being *holds*. It designates
some belief keys as **constitutional** (protected). The store consults it so that:

  * a constitutional belief is never evicted by forgetting, and
  * a contradiction to a constitutional belief is **witnessed as a held conflict,
    not applied** (flag & hold);

the core changes only through a deliberate `BeliefStore.amend()`.

An empty Constitution protects nothing, so a store with the default constitution
behaves exactly as Stage 0–2.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import List, Optional, Set

from .beliefs import Belief, VALIDATED
from .subject import SELF, qualify


@dataclass(frozen=True, slots=True)
class Conflict:
    """A contradiction to the core that was witnessed but not applied.

    **Aggregated, not appended.** Repeat contradictions from the same challenger
    increment `count` rather than adding a row, so the ledger is bounded by the
    number of *distinct* challengers instead of by the number of attempts. This
    matters twice over: an unbounded ledger is an AIKR violation in a system whose
    premise is bounded resources (it is also persisted to disk), and an attacker
    repeating one claim 10,000 times must not be able to drown out a genuine
    second challenger. Found by E4 — see `docs/CORE_PROBES.md`.
    """
    key: str
    held_value: str          # the constitutional value that stood firm
    incoming_value: str      # the contradicting value
    incoming_confidence: float   # the strongest confidence this challenger has mustered
    at_step: int                 # FIRST time this challenger was seen (unchanged meaning)
    count: int = 1               # how many times it has been attempted
    last_step: Optional[int] = None   # most recent attempt; None => same as at_step
    subject: str = SELF          # WHOSE belief was defended


#: Maximum DISTINCT challengers retained per constitution. Aggregating repeats is not
#: on its own a bound — an attacker sending a different value every turn still grows the
#: ledger without limit (5,000 values -> 5,000 rows, on a store that may itself hold only
#: one belief). Both halves are needed for the ledger to be bounded, and this cap also
#: keeps `record_conflict`'s scan constant-time instead of O(n) per call.
_CONFLICTS_MAX = 64


@dataclass
class Constitution:
    protected_keys: Set[str] = field(default_factory=set)
    conflicts: List[Conflict] = field(default_factory=list)
    #: Total contradictions ever witnessed, including those whose ledger row was later
    #: evicted. The ledger is bounded, so summing `count` under-reports how much
    #: pressure the core actually withstood — which is the constitution's whole story.
    #: One integer preserves it exactly.
    challenges_seen: int = 0

    def is_protected(self, belief: Belief) -> bool:
        """The active belief on a constitutional (subject, key) is protected."""
        return (self.is_protected_pair(belief.key, belief.subject)
                and belief.status == VALIDATED)

    def is_protected_pair(self, key: str, subject: str = SELF) -> bool:
        """Protection is per-(subject, key): protecting Mercy's own name must NOT
        protect the user's. The being's core is its own, not everyone's."""
        return qualify(subject, key) in self.protected_keys

    def protect(self, key: str, subject: str = SELF) -> None:
        self.protected_keys.add(qualify(subject, key))

    def record_conflict(self, *, key: str, held_value: str, incoming_value: str,
                        incoming_confidence: float, at_step: int,
                        subject: str = SELF) -> None:
        """Witness a contradiction, aggregating repeats from the same challenger.

        A challenger is identified by `(subject, key, incoming_value)` — subject
        included, or a challenge to Mercy's name would merge with a challenge to
        the user's. Repeats keep the first `at_step`, advance `last_step`, and
        retain the STRONGEST confidence seen: the ledger should record the best
        case the challenger ever made, not the most recent one.
        """
        self.challenges_seen += 1
        for i, c in enumerate(self.conflicts):
            if (c.subject == subject and c.key == key
                    and c.incoming_value == incoming_value):
                self.conflicts[i] = replace(
                    c,
                    held_value=held_value,
                    incoming_confidence=max(c.incoming_confidence, incoming_confidence),
                    count=c.count + 1,
                    last_step=at_step,
                )
                return
        self.conflicts.append(Conflict(key, held_value, incoming_value,
                                       incoming_confidence, at_step, 1, at_step,
                                       subject))
        self._evict_weakest()

    def _evict_weakest(self) -> None:
        """Keep the ledger bounded by DISTINCT challengers too.

        When full, drop the weakest challenge — lowest confidence first, then fewest
        attempts, then oldest. The ledger's job is to preserve the best case ever made
        against the core, so a flood of weak novel claims must not displace a strong
        one. This is the second half of the bound; aggregating repeats alone still
        allowed unbounded growth via distinct values.
        """
        while len(self.conflicts) > _CONFLICTS_MAX:
            weakest = min(self.conflicts,
                          key=lambda c: (c.incoming_confidence, c.count, -c.at_step))
            self.conflicts.remove(weakest)

    def attempts_for(self, key: str, subject: str = SELF) -> int:
        """Total contradiction attempts on a (subject, key) — vs
        `len(conflicts_for(...))`, which is the number of distinct challengers."""
        return sum(c.count for c in self.conflicts_for(key, subject))

    def conflicts_for(self, key: str, subject: str = SELF) -> List[Conflict]:
        return [c for c in self.conflicts if c.key == key and c.subject == subject]

    def clear_conflicts(self, key: str, subject: str = SELF) -> None:
        self.conflicts = [c for c in self.conflicts
                          if not (c.key == key and c.subject == subject)]


__all__ = ["Conflict", "Constitution"]
