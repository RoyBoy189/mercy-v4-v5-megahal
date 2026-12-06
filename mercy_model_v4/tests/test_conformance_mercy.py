"""Stage 0c — conformance to Mercy's transition truth-table.

Two checks, both read the real Mercy/RSI files at test time (no runtime import):
  (1) VOCABULARY: v4's transition/status/edge names align with Mercy's
      `TransitionV3` and RSI's JSON-schema enums. Fails loudly if either drifts.
  (2) DELTA SHAPES: v4's evidence-driven controller reproduces the exact
      Mercy state-mutation delta shapes for commit / supersede / resolve
      (the shapes asserted in mercy_model_v3's test_replay_transitions.py).

v4 covers six of Mercy's seven transitions; the governance transition
SUPPRESS_SHARED_PROMOTION_NO_WRITE is intentionally out of scope (a later policy
layer), so it is asserted to exist in Mercy but excluded from v4's core.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from mercy_v4 import (
    BeliefStore, Source,
    COMMIT_ACTIVE_NEW, CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, NO_WRITE,
    REMAIN_NEEDS_CHECK, RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE,
)
from mercy_v4 import PROVISIONAL, VALIDATED, SUPERSEDED, STALE
from mercy_v4 import AUTHORITY_REQUIRED, DERIVED_FROM, REASONING_SUPPORT

REPO = Path(__file__).resolve().parents[2]
MERCY_CONTRACTS = REPO / "mercy_model_v3" / "src" / "mercy_model_v3" / "contracts.py"
RSI_SCHEMAS = REPO / "RSIResearch" / "codex_claim_authority_handoff_full" / "repository" / "schemas"

_available = MERCY_CONTRACTS.is_file() and RSI_SCHEMAS.is_dir()
needs_sources = pytest.mark.skipif(not _available, reason="Mercy/RSI source trees not present")


def _load_mercy_contracts():
    spec = importlib.util.spec_from_file_location("mercy_contracts_conformance", MERCY_CONTRACTS)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mercy_contracts_conformance"] = mod  # needed for dataclass(slots=True)
    spec.loader.exec_module(mod)
    return mod


@needs_sources
def test_transition_vocabulary_matches_mercy():
    contracts = _load_mercy_contracts()
    mercy_values = {t.value for t in contracts.TransitionV3}
    v4_core = {
        COMMIT_ACTIVE_NEW, NO_WRITE, CREATE_NEEDS_CHECK_PRESERVE_ACTIVE,
        SUPERSEDE_ACTIVE, REMAIN_NEEDS_CHECK, RESOLVE_NEEDS_CHECK_TO_ACTIVE,
    }
    # every v4 core transition is a real Mercy transition
    assert v4_core <= mercy_values, f"v4 transitions drifted from Mercy: {v4_core - mercy_values}"
    # the one Mercy transition v4 deliberately excludes is the governance one
    assert mercy_values - v4_core == {"suppress_shared_promotion_no_write"}


@needs_sources
def test_status_and_edge_vocabulary_matches_rsi():
    claim = json.loads((RSI_SCHEMAS / "claim.schema.json").read_text(encoding="utf-8"))
    edge = json.loads((RSI_SCHEMAS / "edge.schema.json").read_text(encoding="utf-8"))
    status_enum = set(claim["properties"]["status"]["enum"])
    edge_enum = set(edge["properties"]["edge_type"]["enum"])
    assert {PROVISIONAL, VALIDATED, SUPERSEDED, STALE} <= status_enum
    assert {AUTHORITY_REQUIRED, DERIVED_FROM, REASONING_SUPPORT} <= edge_enum


# --- delta-shape conformance (Mercy test_replay_transitions.py shapes) -------

def test_commit_delta_shape():
    s = BeliefStore()
    t, d = s.observe_source("pref_color", "blue", Source.USER_CONFIRMED)
    assert t == COMMIT_ACTIVE_NEW
    assert d == [("add", 0)]


def test_supersede_delta_shape():
    s = BeliefStore()
    s.observe_source("pref_color", "blue", Source.USER_CONFIRMED)          # active blue
    t, d = s.observe_source("pref_color", "green", Source.CORRECTION_CONFIRMED)  # stronger correction
    assert t == SUPERSEDE_ACTIVE
    assert d == [("replace", 0), ("add", 1)]


def test_resolve_delta_shape():
    s = BeliefStore()
    s.observe_source("pref_color", "blue", Source.USER_CONFIRMED)     # active blue
    t, d = s.observe_source("pref_color", "green", Source.WEAK_USER_CLAIM)  # weak pending green
    assert t == CREATE_NEEDS_CHECK_PRESERVE_ACTIVE
    assert d == [("add", 1)]
    t, d = s.observe_source("pref_color", "green", Source.CORRECTION_CONFIRMED)  # confirm pending
    assert t == RESOLVE_NEEDS_CHECK_TO_ACTIVE
    assert d == [("replace", 0), ("replace", 1)]


def test_no_write_and_remain_are_non_structural():
    s = BeliefStore()
    s.observe_source("pref_color", "blue", Source.USER_CONFIRMED)
    t, d = s.observe_source("pref_color", "blue", Source.USER_CONFIRMED)  # reinforce active
    assert t == NO_WRITE and d == []
    s.observe_source("pref_color", "green", Source.WEAK_USER_CLAIM)        # weak pending
    t, d = s.observe_source("pref_color", "green", Source.WEAK_USER_CLAIM) # still losing
    assert t == REMAIN_NEEDS_CHECK and d == []
