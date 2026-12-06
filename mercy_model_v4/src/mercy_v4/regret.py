"""Live regret instrumentation: WHERE was the corrected-to value beforehand?

When a correction arrives, the being is about to change its mind, and for one
moment a counterfactual question has a definite answer: *was the right value
already in the store?* Answering it splits "it failed" into failure modes —
which is actionable where a confidence number is not (E2 showed predictive
confidence is anti-informative; this signal is retrospective and needs no
foresight, only recognition).

The design is constrained by the three artifacts that voided the offline
measurement (docs/REGRET_RESEARCH.md, section 1a):

  * FIRST_CONTACT is its own class, never merged into ignorance. With nothing
    on the key there was no decision, hence no counterfactual branch, hence
    nothing to regret (Artifact 1).
  * The classifier records EVIDENCE STATE, never verdicts. A parked challenger
    that a correction vindicates was only mis-ranked if it had lost on
    equal-or-stronger evidence — that split belongs to offline analysis of the
    logged weights (experiments/regret/report.py), not to a counter written at
    classification time (Artifact 2).
  * The signal is longitudinal and on-policy: classified against the live
    store at the moment the correction arrives, not on fresh-store replays
    (Artifact 3 — no existing offline asset can produce this number).

Everything here is a pure read; nothing mutates the store.
"""

from __future__ import annotations

from typing import Optional

from .beliefs import Belief, LIVE
from .store import BeliefStore
from .subject import SELF
from .truth import truth_to_evidence

#: The corrected-to value is already the active belief — the "correction"
#: corrects nothing (it reinforces).
REINFORCE = "reinforce"
#: The value was already in the store on this (subject, key), but not active:
#: a parked, stale, superseded or rejected rival. The counterfactual branch
#: existed and lost a ranking. CANDIDATE deliberately: whether the ranking was
#: *wrong* is decided offline from the recorded evidence, never here.
REGRET_CANDIDATE = "regret_candidate"
#: The value is live in the store under a DIFFERENT key for this subject —
#: perception delivered it, but filed it wrong.
MISGROUNDING = "misgrounding"
#: Nothing on this (subject, key) at all. First-time information is not a
#: failure: there was no decision to have gotten wrong.
FIRST_CONTACT = "first_contact"
#: The key is populated but this value was never seen: perception (or the
#: world) never delivered it. No policy could have chosen it.
IGNORANCE = "ignorance"


def _weight(b: Belief) -> float:
    w_pos, w_neg = truth_to_evidence(b.truth)
    return w_pos + w_neg


def _belief_context(b: Belief) -> dict:
    return {
        "status": b.status,
        "value": b.value,
        "expectation": round(b.truth.expectation(), 6),
        "weight": round(_weight(b), 6),
        "confirmations": b.confirmations,
    }


def classify_correction(store: BeliefStore, key: str, value: str,
                        subject: str = SELF) -> dict:
    """Classify an incoming correction `(subject, key) = value` against the
    store AS IT STANDS — call this *before* the observe applies, because the
    observation itself destroys the counterfactual it asks about.

    Returns ``{"mode": <failure mode>, "context": {...}}`` where the context
    carries the evidence state needed to judge the ranking offline: the
    incumbent's and (for regret candidates) the rival's expectation, evidence
    weight and confirmation count. No verdict is included by design.
    """
    incumbent: Optional[Belief] = store.active_for(key, subject)
    context: dict = {}
    if incumbent is not None:
        context["incumbent"] = _belief_context(incumbent)

    if incumbent is not None and incumbent.value == value:
        return {"mode": REINFORCE, "context": context}

    on_key = [b for b in store.by_id.values()
              if b.subject == subject and b.key == key]
    rivals = [b for b in on_key if b.value == value]
    if rivals:
        # usually one belief per (subject, key, value); if history left several,
        # report the strongest and note every status the value has held
        best = max(rivals, key=lambda b: b.truth.expectation())
        context["candidate"] = _belief_context(best)
        context["candidate_statuses"] = sorted({b.status for b in rivals})
        return {"mode": REGRET_CANDIDATE, "context": context}

    elsewhere = sorted({b.key for b in store.by_id.values()
                        if b.subject == subject and b.key != key
                        and b.value == value and b.status in LIVE})
    if elsewhere:
        context["found_under_keys"] = elsewhere
        return {"mode": MISGROUNDING, "context": context}

    if not on_key:
        return {"mode": FIRST_CONTACT, "context": context}
    return {"mode": IGNORANCE, "context": context}


__all__ = [
    "REINFORCE", "REGRET_CANDIDATE", "MISGROUNDING", "FIRST_CONTACT",
    "IGNORANCE", "classify_correction",
]
