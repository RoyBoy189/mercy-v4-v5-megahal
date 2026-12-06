"""Public, side-effect-free API for Mercy Model v5.

The no-facts runtime is eager.  Historical W0/E3 contracts are loaded lazily
only when old experiment code explicitly requests them.
"""

from __future__ import annotations

import importlib
from typing import Any

from .choice import (
    Candidate,
    CandidateResourceError,
    ChoiceReceipt,
    ConversationContext,
    ScoreBreakdown,
)
from .chooser import ChooserWeights, DeterministicChooser
from .events import SCHEMA_VERSION, Event, EventLog
from .process_memory import (
    IdleWorker,
    PreparedCandidate,
    ProcessMemory,
    ProcessState,
    ThreadState,
    WorkItem,
    WorkReceipt,
)
from .retrieval import PoolRow, WitnessedPoolSource, load_adjacency_pool
from .runtime import NoFactsRuntime, RuntimeReply
from .turns import HeardRecord, TurnRecord

__version__ = "0.2.0"

_LEGACY_EXPORTS = {
    "ALLOWED_ROUTES": ("mercy_v5.writer", "ALLOWED_ROUTES"),
    "Actor": ("mercy_v5.contracts", "Actor"),
    "AuthorizationRoute": ("mercy_v5.contracts", "AuthorizationRoute"),
    "Emission": ("mercy_v5.contracts", "Emission"),
    "Emitter": ("mercy_v5.emitter", "Emitter"),
    "EvidenceSpan": ("mercy_v5.contracts", "EvidenceSpan"),
    "MovePlan": ("mercy_v5.contracts", "MovePlan"),
    "OutputClass": ("mercy_v5.contracts", "OutputClass"),
    "ProjectionProposal": ("mercy_v5.contracts", "ProjectionProposal"),
    "ProjectionWriter": ("mercy_v5.writer", "ProjectionWriter"),
    "ReaderResult": ("mercy_v5.contracts", "ReaderResult"),
    "RetirementDecision": ("mercy_v5.contracts", "RetirementDecision"),
    "WriteDecision": ("mercy_v5.contracts", "WriteDecision"),
}


def __getattr__(name: str) -> Any:
    target = _LEGACY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(name)
    module_name, attribute = target
    value = getattr(importlib.import_module(module_name), attribute)
    globals()[name] = value
    return value


__all__ = [
    "SCHEMA_VERSION",
    "Candidate",
    "CandidateResourceError",
    "ChoiceReceipt",
    "ChooserWeights",
    "ConversationContext",
    "DeterministicChooser",
    "Event",
    "EventLog",
    "HeardRecord",
    "IdleWorker",
    "NoFactsRuntime",
    "PoolRow",
    "PreparedCandidate",
    "ProcessMemory",
    "ProcessState",
    "RuntimeReply",
    "ScoreBreakdown",
    "ThreadState",
    "TurnRecord",
    "WitnessedPoolSource",
    "WorkItem",
    "WorkReceipt",
    "load_adjacency_pool",
    *_LEGACY_EXPORTS,
    "__version__",
]

