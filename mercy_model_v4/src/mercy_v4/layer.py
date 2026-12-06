"""The model's interface to v4's belief machinery — one object.

`BeliefLayer` bundles the store, constitution, session state (the retraction
handle), and persistence behind a clean API.  It is what a model imports, not
what replaces it — there is no parser, no policy dispatch, and no reply
templating here.  The model decides what an utterance means and calls the
layer; the layer stores, retrieves, protects, and tracks.

    # first boot
    layer = BeliefLayer.genesis()

    # or continue an existing being
    layer = BeliefLayer.load("being.state.json")

    # model perceives "my favorite color is teal" as an assertion
    result = layer.tell("favorite color", "teal")
    # result["transition"] -> "COMMIT_ACTIVE_NEW"

    # model perceives "actually my favorite color is amber" as a correction
    result = layer.correct("favorite color", "amber")

    # model answers "what is my favorite color?"
    value = layer.what_is("favorite color")   # -> "amber"

    # retraction
    layer.retract()   # undoes the last record

    # persistence — restart-safe
    layer.save("being.state.json")
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import persistence, regret, view
from .beliefs import LIVE, PROVISIONAL, VALIDATED
from .genesis import genesis as seed_genesis
from .store import BeliefStore
from .subject import SELF
from .transitions import CONSTITUTIONAL_HOLD
from .truth import truth_to_evidence

#: Evidence weight by assertion strength — mirrors the agent's policy
STRENGTH_WEIGHT = {"weak": 1.0, "confirmed": 3.0, "correction": 6.0}

#: How far a correction must clear the belief it is correcting (the
#: correction-relative policy — a correction is a speech act, not a fixed
#: quantity of evidence, and it is a property of the store, not the parser)
CORRECTION_MARGIN = 2.0


@dataclass
class BeliefLayer:
    """The model's interface to the belief machinery."""

    store: BeliefStore = field(default_factory=lambda: BeliefStore(capacity=512))
    about: str = "user:speaker"
    _last_belief_id: Optional[str] = None

    # -- factories -----------------------------------------------------------

    @classmethod
    def genesis(cls, *, about: str = "user:speaker",
                capacity: int = 512) -> "BeliefLayer":
        """A new being with its seed constitution already installed."""
        store = BeliefStore(capacity=capacity)
        seed_genesis(store)
        return cls(store=store, about=about)

    @classmethod
    def load(cls, path: str | Path, *,
             about: str = "user:speaker") -> "BeliefLayer":
        """Restore a being from a saved state file (atomic persistence)."""
        store = persistence.load(path)
        session = persistence.load_session(path)
        return cls(store=store, about=about,
                   _last_belief_id=session.get("last_belief_id"))

    # -- persistence ---------------------------------------------------------

    def save(self, path: str | Path) -> None:
        persistence.save(self.store, path,
                         session={"last_belief_id": self._last_belief_id})

    # -- session -------------------------------------------------------------

    @property
    def last_recorded(self) -> Optional[Tuple[str, str, str]]:
        """The (key, value, subject) of the belief last written, or None.
        The model uses this when the user says "no, I didn't say that"."""
        if self._last_belief_id is None:
            return None
        b = self.store.by_id.get(self._last_belief_id)
        return (b.key, b.value, b.subject) if b else None

    def _record(self, key: str, value: str, subject: str) -> None:
        b = self.store.live_for_key_value(key, value, subject)
        self._last_belief_id = b.bid if b else None

    def _resolve_subject(self, subject: Optional[str]) -> str:
        return subject if subject is not None else self.about

    # -- reads (pure queries over the store) ---------------------------------

    def what_is(self, key: str, *, subject: Optional[str] = None) -> Optional[str]:
        """The active value on a (subject, key), or None."""
        b = self.store.active_for(key, self._resolve_subject(subject))
        return b.value if b else None

    def what_is_about_me(self, key: str) -> Optional[str]:
        return self.what_is(key, subject=SELF)

    def what_is_about_them(self, key: str) -> Optional[str]:
        return self.what_is(key, subject=self.about)

    def how_certain(self, key: str, *,
                    subject: Optional[str] = None):
        """The Truth of the active belief (frequency, confidence, expectation)."""
        b = self.store.active_for(key, self._resolve_subject(subject))
        return b.truth if b else None

    def is_core(self, key: str, *, subject: Optional[str] = None) -> bool:
        return self.store.constitution.is_protected_pair(
            key, self._resolve_subject(subject))

    def core(self) -> List[Tuple[str, str]]:
        """Constitutional beliefs on SELF — the being's identity."""
        return [(b.key, b.value)
                for b in view.held_by_constitution(self.store, SELF)]

    def challenges(self, key: str) -> int:
        """How many times a constitutional belief on this key has been
        challenged on the being's own subject (total attempts, not distinct
        challengers). Always 0 for non-constitutional keys."""
        return self.store.constitution.attempts_for(key)

    def why(self, key: str, *, subject: Optional[str] = None) -> Dict:
        """A structured summary of what is held on a (subject, key)."""
        subj = self._resolve_subject(subject)
        b = self.store.active_for(key, subj)
        if b is None:
            return {"held": None, "key": key, "subject": subj}
        out: Dict = {
            "held": b.value, "status": b.status, "subject": b.subject,
            "confidence": round(b.truth.confidence, 4),
            "expectation": round(b.truth.expectation(), 4),
            "provenance": b.provenance,
            "confirmations": b.confirmations,
            "protected": self.is_core(key, subject=subj),
        }
        rivals = [{"value": o.value, "status": o.status,
                   "confidence": round(o.truth.confidence, 4)}
                  for o in view.beliefs_about(self.store, subj)
                  if o.key == key and o.bid != b.bid]
        if rivals:
            out["rivals"] = rivals
        return out

    def everything(self, *, live_only: bool = True) -> List[Dict]:
        """Every belief the store holds, for introspection / self-report."""
        out = []
        for subj in view.all_subjects(self.store):
            for b in view.beliefs_about(self.store, subj):
                if live_only and b.status not in LIVE:
                    continue
                out.append({"key": b.key, "value": b.value,
                            "subject": b.subject, "status": b.status,
                            "confidence": round(b.truth.confidence, 4),
                            "provenance": b.provenance,
                            "protected": self.is_core(b.key, subject=b.subject)})
        return out

    # -- writes --------------------------------------------------------------

    def tell(self, key: str, value: str, *,
             subject: Optional[str] = None,
             strength: str = "confirmed",
             provenance: str = "input",
             frequency: float = 1.0) -> Dict:
        """Record an observation. `strength` maps to evidence weight
        (weak=1, confirmed=3, correction=6, with the correction-relative
        policy applied to `correct` calls).

        Returns a result dict with transition, active value after the write,
        and (for corrections) a regret diagnosis."""
        subj = self._resolve_subject(subject)
        weight = STRENGTH_WEIGHT.get(strength, 3.0)

        # correction-relative: a correction is a speech act, not a fixed
        # quantity of evidence — its force is relative to the incumbent
        if strength == "correction":
            active = self.store.active_for(key, subj)
            if active is not None and active.value != value:
                w_pos, w_neg = truth_to_evidence(active.truth)
                weight = max(weight, w_pos + w_neg + CORRECTION_MARGIN)

        # diagnosis must precede the observe — it reads the counterfactual
        diagnosis = None
        if strength == "correction":
            diagnosis = regret.classify_correction(self.store, key, value, subj)

        transition, _ = self.store.observe(
            key, value, weight, provenance=provenance, subject=subj,
            frequency=frequency,
        )

        if transition != CONSTITUTIONAL_HOLD:
            self._record(key, value, subj)

        return {
            "transition": transition,
            "active": self.what_is(key, subject=subj),
            "diagnosis": diagnosis,
        }

    def correct(self, key: str, value: str, *,
                subject: Optional[str] = None) -> Dict:
        """Correct a belief. Correction margin applies only when there is a
        live incumbent saying something DIFFERENT — a correction is force
        relative to what it displaces (W5, measured load-bearing).

        Same-value "correction" and no-incumbent "correction" converge with
        the Agent surface (E3-x truth table: exactly 2/18 cells diverged,
        both here): re-asserting the held value is a *reinforcement*, and
        correcting into a vacuum is a *plain commit* — neither deserves
        margin weight."""
        subj = self._resolve_subject(subject)
        inc = self.store.active_for(key, subj)
        if inc is None or inc.value == value:
            return self.tell(key, value, subject=subj)
        return self.tell(key, value, subject=subj, strength="correction")

    def seed(self, key: str, value: str, *,
             subject: Optional[str] = None) -> str:
        """Install a constitutional (protected) belief. Returns the bid."""
        subj = subject if subject is not None else SELF
        b = self.store.seed(key, value, subject=subj)
        self._last_belief_id = b.bid
        return b.bid

    def amend(self, key: str, value: str, *,
              subject: Optional[str] = None) -> str:
        """Deliberately change the core. Only works on constitutional keys."""
        subj = subject if subject is not None else SELF
        transition = self.store.amend(key, value, subject=subj)
        b = self.store.active_for(key, subj)
        if b is not None:
            self._last_belief_id = b.bid
        return transition

    def retract(self) -> Optional[Dict]:
        """Retract the last-recorded belief (AGM contraction — it was never
        valid). Restores anything it wrongly superseded."""
        if self._last_belief_id is None:
            return None
        bid = self._last_belief_id
        b = self.store.by_id.get(bid)
        if b is None:
            self._last_belief_id = None
            return None
        try:
            restored = self.store.retract(bid, reason="retracted")
            self._last_belief_id = None
            return {"key": b.key, "value": b.value, "subject": b.subject,
                    "restored": restored}
        except ValueError:
            return None

    def retract_key(self, key: str, *,
                    subject: Optional[str] = None) -> Optional[Dict]:
        """Retract the active belief on a (subject, key)."""
        subj = self._resolve_subject(subject)
        b = self.store.active_for(key, subj)
        if b is None:
            return None
        try:
            restored = self.store.retract(b.bid, reason="retracted")
            if self._last_belief_id == b.bid:
                self._last_belief_id = None
            return {"key": b.key, "value": b.value, "subject": b.subject,
                    "restored": restored}
        except ValueError:
            return None

    def derive(self, key: str, value: str, premise_keys: List[str], *,
               subject: Optional[str] = None) -> Dict:
        """Create a derived belief from live premises (NAL deduction).

        Each `premise_keys` entry names a key whose active belief on
        `subject` provides one premise.  The conclusion carries half-trust
        (provenance="inference") and `DERIVED_FROM` support edges — if a
        premise dies, the conclusion goes stale (and revives if the premise
        returns).

        Returns `{"transition", "bid"}`; `bid` is None when nothing was
        written (e.g. the conclusion was held by the constitution).
        """
        subj = self._resolve_subject(subject)
        bids = []
        for pk in premise_keys:
            p = self.store.active_for(pk, subj)
            if p is None:
                raise ValueError(f"no active belief on {pk!r}")
            bids.append(p.bid)
        transition, bid = self.store.derive(key, value, bids, subject=subj)
        if bid is not None:
            self._last_belief_id = bid
        return {"transition": transition, "bid": bid}

    # -- introspection -------------------------------------------------------

    def __len__(self) -> int:
        return sum(1 for b in self.store.by_id.values() if b.is_live())


__all__ = ["BeliefLayer", "STRENGTH_WEIGHT", "CORRECTION_MARGIN"]
