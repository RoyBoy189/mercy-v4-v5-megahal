"""The live regret instrument: where was the corrected-to value beforehand?

Every correction turn is classified at the moment it arrives — against the
live store, before the observe destroys the counterfactual — into failure
modes. The design lessons come from the retracted offline measurement
(docs/REGRET_RESEARCH.md §1a): first contact is not ignorance, evidence state
is recorded instead of verdicts, and ranking decisions log the context they
were made on (which cannot be reconstructed from the trace afterwards).
"""

from __future__ import annotations

from mercy_v4 import BeliefStore
from mercy_v4.agent import Agent
from mercy_v4.regret import (
    FIRST_CONTACT, IGNORANCE, MISGROUNDING, REGRET_CANDIDATE, REINFORCE,
    classify_correction,
)
from mercy_v4.subject import SELF
from mercy_v4.transitions import (
    COMMIT_ACTIVE_NEW, CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, NO_WRITE,
    RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE,
)


def agent():
    return Agent(BeliefStore(capacity=512))


# -- one dialogue per failure mode -------------------------------------------

def test_regret_candidate_the_right_value_was_parked():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("i think my favorite color is green")     # parked: weak vs confirmed
    r = a.handle("actually my favorite color is green")
    assert r.act == RESOLVE_NEEDS_CHECK_TO_ACTIVE
    assert r.ops is not None                            # this branch used to drop ops
    assert r.ops["failure_mode"] == REGRET_CANDIDATE
    ctx = r.ops["failure_context"]
    assert ctx["candidate"]["status"] == "PROVISIONAL"
    # evidence state, not a verdict: the rival lost on weaker evidence, and the
    # numbers to establish that are in the record (Artifact 2's lesson)
    assert ctx["candidate"]["weight"] < ctx["incumbent"]["weight"]


def test_ignorance_the_value_was_never_seen():
    a = agent()
    a.handle("my favorite color is blue")
    r = a.handle("actually my favorite color is purple")
    assert r.act == SUPERSEDE_ACTIVE
    assert r.ops["failure_mode"] == IGNORANCE
    assert r.ops["failure_context"]["incumbent"]["value"] == "blue"


def test_first_contact_is_not_ignorance():
    a = agent()
    r = a.handle("actually my favorite color is red")   # nothing on the key at all
    assert r.act == COMMIT_ACTIVE_NEW
    assert r.ops["failure_mode"] == FIRST_CONTACT       # Artifact 1: no decision existed


def test_misgrounding_the_value_lives_under_another_key():
    a = agent()
    a.handle("my car is blue")
    r = a.handle("actually my favorite color is blue")
    assert r.ops["failure_mode"] == MISGROUNDING
    assert r.ops["failure_context"]["found_under_keys"] == ["car"]


def test_reinforce_correcting_to_what_is_already_held():
    a = agent()
    a.handle("my favorite color is blue")
    r = a.handle("actually my favorite color is blue")
    assert r.act == NO_WRITE
    assert r.ops["failure_mode"] == REINFORCE


def test_plain_assertions_are_not_classified():
    a = agent()
    r = a.handle("my favorite color is blue")           # not a correction
    assert "failure_mode" not in r.ops


# -- decision context: logged when the ranking happens ------------------------

def test_parking_a_challenger_logs_the_decision_context():
    a = agent()
    a.handle("my favorite color is blue")
    r = a.handle("i think my favorite color is green")
    assert r.act == CREATE_NEEDS_CHECK_PRESERVE_ACTIVE
    d = r.ops["decision"]
    assert d["incumbent_value"] == "blue"
    assert d["incoming_weight"] < d["incumbent_weight"]  # why green lost

def test_resolving_logs_the_revised_challengers_prior_state():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("i think my favorite color is green")
    r = a.handle("actually my favorite color is green")
    d = r.ops["decision"]
    assert d["incumbent_value"] == "blue"
    assert "challenger_weight" in d                      # the parked rival pre-revision
    assert d["challenger_weight"] < d["incumbent_weight"]


def test_first_commit_has_no_decision_context():
    a = agent()
    r = a.handle("my favorite color is blue")
    assert "decision" not in r.ops                       # no incumbent, no ranking


# -- the classifier at store level --------------------------------------------

def test_superseded_and_rejected_values_are_regret_candidates():
    s = BeliefStore()
    s.observe("city", "oslo", 3.0)
    s.observe("city", "bergen", 6.0)                     # oslo -> SUPERSEDED
    d = classify_correction(s, "city", "oslo", SELF)
    assert d["mode"] == REGRET_CANDIDATE
    assert d["context"]["candidate"]["status"] == "SUPERSEDED"

    bad = next(b for b in s.by_id.values() if b.value == "bergen")
    s.retract(bad.bid)                                   # bergen -> REJECTED, oslo restored
    d = classify_correction(s, "city", "bergen", SELF)
    assert d["mode"] == REGRET_CANDIDATE
    assert d["context"]["candidate"]["status"] == "REJECTED"


def test_classification_is_a_pure_read():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("i think my favorite color is green")
    s = a.store

    def snapshot():
        return (
            [(b.bid, b.status, b.truth.frequency, b.truth.confidence,
              b.priority, b.confirmations) for b in s.by_id.values()],
            len(s.edges), len(s.trace), len(s.order),
        )

    before = snapshot()
    for value in ("green", "blue", "purple", "red"):
        classify_correction(s, "favorite color", value, a.about)
    classify_correction(s, "never seen key", "blue", a.about)
    assert snapshot() == before
