"""mercy_v4 — a small, own, continuously-learning belief-revision reasoner.

The learning lives in a symbolic, continuously-revised belief store: NARS
evidential truth `(frequency, confidence)`, Mercy-derived transition semantics,
and RSI-style selective invalidation. No frozen net weights; no runtime
dependency on the earlier projects.
"""

from __future__ import annotations

from .beliefs import Belief, LIVE, PROVISIONAL, REJECTED, SUPERSEDED, STALE, VALIDATED
from .graph import (
    AUTHORITY_REQUIRED, DERIVED_FROM, REASONING_SUPPORT, Edge,
    authority_parents, is_supported, relabel,
)
from .genesis import GENESIS, genesis
from .kernel import Conflict, Constitution
from .layer import BeliefLayer
from .persistence import from_dict, load, load_session, save, to_dict
from .regret import (
    FIRST_CONTACT, IGNORANCE, MISGROUNDING, REGRET_CANDIDATE, REINFORCE,
    classify_correction,
)
from .store import BeliefStore, Source
from .transitions import (
    COMMIT_ACTIVE_NEW, CONSTITUTIONAL_AMEND, CONSTITUTIONAL_HOLD,
    CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, NO_WRITE,
    REMAIN_NEEDS_CHECK, RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE,
    STATE_CHANGING, derive_delta,
)
from .truth import (
    Truth, deduction, evidence_to_truth, positive_evidence, revise, truth_to_evidence,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    # truth
    "Truth", "revise", "positive_evidence", "evidence_to_truth", "truth_to_evidence",
    "deduction",
    # beliefs
    "Belief", "PROVISIONAL", "VALIDATED", "SUPERSEDED", "STALE", "REJECTED", "LIVE",
    # graph
    "Edge", "AUTHORITY_REQUIRED", "DERIVED_FROM", "REASONING_SUPPORT",
    "authority_parents", "is_supported", "relabel",
    # transitions
    "COMMIT_ACTIVE_NEW", "SUPERSEDE_ACTIVE", "NO_WRITE",
    "CREATE_NEEDS_CHECK_PRESERVE_ACTIVE", "RESOLVE_NEEDS_CHECK_TO_ACTIVE",
    "REMAIN_NEEDS_CHECK", "CONSTITUTIONAL_HOLD", "CONSTITUTIONAL_AMEND",
    "STATE_CHANGING", "derive_delta",
    # store
    "BeliefStore", "Source",
    # regret instrumentation
    "classify_correction", "REINFORCE", "REGRET_CANDIDATE", "MISGROUNDING",
    "FIRST_CONTACT", "IGNORANCE",
    # kernel + persistence
    "Constitution", "Conflict", "to_dict", "from_dict", "save", "load", "load_session",
    # genesis
    "GENESIS", "genesis",
    # belief layer
    "BeliefLayer",
]
