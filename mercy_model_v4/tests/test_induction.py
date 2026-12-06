"""A learned rule is a belief that can be discredited, retired, and cascaded.

The thesis this file pins: a parsing rule carries evidence like any other
belief, so being WRONG has consequences. `experiments/induction` measured that
it did not — a rule at expectation 0.0976, contradicted six times, was still
returned by `learned_patterns()` and still applied to every utterance, because
two links were missing:

  * no CREDIT ASSIGNMENT — `Belief` records provenance but not WHICH rule
    produced it, so a correction landed on the fact and left the rule untouched;
  * no RETIREMENT — `learned_patterns()` read `status == VALIDATED`, which only
    means "nothing outranks this", and nothing outranks a lone bad rule.

Both are closed by routing a taught parse through `store.derive`, which leaves a
`DERIVED_FROM` edge back to the rule, and by retiring a rule whose frequency
falls below 0.5 (corrected more often than accepted).
"""

from __future__ import annotations

import pytest

from mercy_v4 import BeliefStore
from mercy_v4.agent import Agent
from mercy_v4.graph import DERIVED_FROM
from mercy_v4.subject import SELF


@pytest.fixture
def taught() -> Agent:
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle('teach: "i love X" -> preference')
    return a


# -- the credit link -------------------------------------------------------


def test_a_taught_parse_leaves_an_edge_back_to_its_rule(taught):
    """The edge IS the credit link; without it nothing can attribute an error."""
    assert taught.store.edges == []
    taught.handle("i love blues")
    edges = [e for e in taught.store.edges if e.edge_type == DERIVED_FROM]
    assert len(edges) == 1
    belief = taught.store.by_id[edges[0].source]
    rule = taught.store.by_id[edges[0].target]
    assert (belief.key, belief.value) == ("preference", "blues")
    assert rule.key == "pattern:i love x"


def test_a_direct_assertion_leaves_no_edge():
    """Only rule-produced beliefs are derivations; a plain statement is grounded."""
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle("my preference is jazz")
    assert a.store.edges == []


def test_correcting_a_rule_produced_belief_discredits_the_rule(taught):
    taught.handle("i love blues")
    assert taught.rule_belief("i love x").truth.frequency == pytest.approx(1.0)
    taught.handle("actually my preference is jazz")
    assert taught.rule_belief("i love x").truth.frequency < 0.5


def test_correcting_a_directly_stated_belief_blames_no_rule(taught):
    """A correction must only discredit a rule that actually produced the value."""
    taught.handle("my preference is blues")          # direct, not via the rule
    taught.handle("actually my preference is jazz")
    assert taught.rule_belief("i love x").truth.frequency == pytest.approx(1.0)


# -- retirement ------------------------------------------------------------


def test_a_discredited_rule_stops_firing(taught):
    taught.handle("i love blues")
    taught.handle("actually my preference is jazz")
    assert taught.learned_patterns() == []
    assert [s for s, _k, _f in taught.retired_patterns()] == ["i love x"]


def test_a_retired_rule_no_longer_parses(taught):
    taught.handle("i love blues")
    taught.handle("actually my preference is jazz")
    r = taught.handle("i love reggae")
    assert r.act == "abstain"


def test_retirement_is_at_frequency_one_half_and_recoverable(taught):
    """The threshold is `f < 0.5` -- corrected MORE OFTEN than accepted -- so a
    rule sitting exactly at parity still fires, and evidence can revive it."""
    b = taught.rule_belief("i love x")
    taught.store.observe(b.key, b.value, 1.5, subject=SELF, frequency=0.0)
    assert taught.rule_belief("i love x").truth.frequency == pytest.approx(0.5)
    assert dict(taught.learned_patterns()) == {"i love x": "preference"}

    taught.store.observe(b.key, b.value, 1.5, subject=SELF, frequency=0.0)
    assert taught.learned_patterns() == []                      # now below
    taught.store.observe(b.key, b.value, 9.0, subject=SELF, frequency=1.0)
    assert dict(taught.learned_patterns()) == {"i love x": "preference"}


# -- what the rule's reliability does to what it produces ------------------


def test_a_belief_is_graded_by_how_reliable_its_rule_has_proved(taught):
    """A doubted rule produces a weaker belief than a fresh one.

    Asserted on EXPECTATION, not confidence, and that distinction is the point:
    confidence measures amount of evidence, and contradicting a rule *adds*
    evidence, so grading on confidence makes a discredited rule produce a MORE
    confident belief. The reliability has to land on frequency (NAL deduction's
    `f = f1 * f2`), and expectation is where the two combine.
    """
    taught.handle("i love blues")
    strong = taught.belief("preference").truth

    other = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    other.handle('teach: "i love X" -> preference')
    rb = other.rule_belief("i love x")
    other.store.observe(rb.key, rb.value, 1.4, subject=SELF, frequency=0.0)
    other.handle("i love blues")
    weak = other.belief("preference").truth

    assert weak.expectation() < strong.expectation()
    assert weak.frequency < strong.frequency
    # the trap this test exists to catch:
    assert weak.confidence > strong.confidence


def test_an_explicit_frequency_cue_survives_a_rule_parse(taught):
    """The speaker's own quantifier is not lost to the grading."""
    taught.handle("i love usually jazz")
    assert taught.belief("preference").truth.frequency == pytest.approx(0.85)


# -- competence has to be earnable -----------------------------------------
# I3 found that a rule's evidence moved only on teaching and on blame, so twenty
# correct parses left it untouched and the twenty-first turn's correction retired
# it: nothing could be learned, only told and untold. A rule now earns evidence
# when a belief it produced is USED — asked for and returned — never merely for
# firing, because counting an unchallenged firing as support is exactly M1b's
# drift mechanism.


def test_a_rule_earns_evidence_when_its_belief_is_used(taught):
    taught.handle("i love blues")
    before = taught.rule_belief("i love x").truth
    taught.handle("what is my preference?")
    after = taught.rule_belief("i love x").truth
    assert after.confidence > before.confidence


def test_firing_alone_earns_a_rule_nothing(taught):
    """The property that separates this from drift: silence is not support."""
    before = taught.rule_belief("i love x").truth.confidence
    for v in ("blues", "jazz", "reggae", "soul", "funk"):
        taught.handle(f"i love {v}")
    assert taught.rule_belief("i love x").truth.confidence == pytest.approx(before)


def test_a_used_rule_survives_a_correction_that_would_retire_a_fresh_one():
    """Competence earned is competence that buys a second chance."""
    fresh = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    fresh.handle('teach: "i love X" -> preference')
    fresh.handle("i love blues")
    fresh.handle("actually my preference is jazz")
    assert fresh.learned_patterns() == []                 # fresh rule dies

    proven = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    proven.handle('teach: "i love X" -> preference')
    for v in ("blues", "jazz", "reggae", "soul", "funk", "techno", "dub"):
        proven.handle(f"i love {v}")
        proven.handle("what is my preference?")           # each use earns
    proven.handle("actually my preference is opera")
    assert dict(proven.learned_patterns()) == {"i love x": "preference"}


# -- induction: one rephrasing teaches a construction ----------------------


def test_a_rephrasing_induces_a_rule_from_the_sentence_that_failed():
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    assert a.handle("I've lived in Porto").act == "abstain"
    r = a.handle("my city is Porto")
    assert (r.ops or {}).get("induced") == "i've lived in x"
    assert dict(a.learned_patterns()) == {"i've lived in x": "city"}


def test_the_induced_rule_generalises_to_unseen_members():
    """The trajectory property: competence at turn 3 that did not exist at turn 1."""
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle("I've lived in Porto")
    a.handle("my city is Porto")
    r = a.handle("I've lived in Reykjavik")
    assert (r.ops or {}).get("op") == "observe"
    assert (r.ops or {}).get("key") == "city"
    assert (r.ops or {}).get("value") == "reykjavik"


def test_nothing_is_induced_when_the_rephrasing_shares_no_surface():
    """`frame_from_turn` refuses when the value is not literally in the failed
    sentence — a rephrasing that shares nothing teaches nothing."""
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle("I've lived in Porto")
    r = a.handle("my city is Lisbon")
    assert (r.ops or {}).get("induced") is None
    assert a.learned_patterns() == []


def test_a_rule_cannot_teach_itself_from_its_own_output():
    """The bootstrap loop the literature documents as drifting: a value a rule
    produced must never become the evidence for inducing another rule."""
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle("I've lived in Porto")
    a.handle("my city is Porto")
    before = dict(a.learned_patterns())
    a.handle("I have resided in Oslo")      # abstains, remembered
    a.handle("I've lived in Oslo")          # parsed BY THE RULE, not directly
    assert dict(a.learned_patterns()) == before


def test_the_unparsed_sentence_is_remembered_for_only_one_turn():
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle("I've lived in Porto")
    a.handle("what is my city?")            # an unrelated turn intervenes
    r = a.handle("my city is Porto")
    assert (r.ops or {}).get("induced") is None


# -- credit must be explicit-ID, never trace-like --------------------------
# E8 (`experiments/credit_routing`) closed trace-routed credit: routing feedback
# by recency/topic similarity mutated the wrong memory in 2 of 9 scenarios, and
# in a real store "those mutations aren't scores — they're observations that
# enter expectation ranking and can supersede correct beliefs". Credit here is
# routed along the DERIVED_FROM edge, which is a recorded justification rather
# than a guess over recent history, so it should sit in E8's `explicit` arm at
# zero wrong-target. These are E8's own failure shapes, asserted against it.


def _two_rules() -> Agent:
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle('teach: "i love X" -> preference')
    a.handle('teach: "i drive a X" -> car')
    return a


def test_credit_reaches_only_the_rule_that_fired():
    """E8 `ambiguous_same_topic`: two live rules, one corrected belief."""
    a = _two_rules()
    a.handle("i love blues")
    a.handle("i drive a saab")
    a.handle("actually my preference is jazz")
    assert a.rule_belief("i love x").truth.frequency < 0.5
    assert a.rule_belief("i drive a x").truth.frequency == pytest.approx(1.0)


def test_credit_survives_intervening_turns():
    """E8 `delayed_unnamed`: the edge is a justification, so delay is irrelevant
    — which is exactly what recency-based routing could not do."""
    a = _two_rules()
    a.handle("i love blues")
    a.handle("i drive a saab")
    a.handle("my city is leeds")
    a.handle("what is my car?")
    a.handle("actually my preference is jazz")
    assert a.rule_belief("i love x").truth.frequency < 0.5
    assert a.rule_belief("i drive a x").truth.frequency == pytest.approx(1.0)


def test_correcting_a_slot_no_rule_produced_blames_nothing():
    a = _two_rules()
    a.handle("i love blues")
    a.handle("i drive a saab")
    a.handle("my city is leeds")
    a.handle("actually my city is porto")
    assert a.rule_belief("i love x").truth.frequency == pytest.approx(1.0)
    assert a.rule_belief("i drive a x").truth.frequency == pytest.approx(1.0)


# -- monotonicity under composition ----------------------------------------
# Direction assertions, not value assertions. A test that pins 0.634 records
# whatever the code does; only a direction can catch a bug in which AXIS a
# decision reads. That is what caught the inverted grading above, where a
# discredited rule produced a MORE confident belief because contradiction adds
# evidence. Single-mechanism monotonicity follows from the algebra; these
# compose revision, the provenance discount, derive and reinforcement, where it
# does not follow from any one part.


def _rule_at(frequency: float) -> Agent:
    """An agent whose rule has been driven to roughly `frequency`."""
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle('teach: "i love X" -> preference')
    b = a.rule_belief("i love x")
    w_pos, w_neg = 1.5, 1.5 * (1 - frequency) / max(frequency, 1e-9)
    if w_neg > 0:
        a.store.observe(b.key, b.value, w_neg, subject=SELF, frequency=0.0)
    return a


def test_contradiction_never_raises_a_rule_s_expectation():
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle('teach: "i love X" -> preference')
    b = a.rule_belief("i love x")
    seen = [a.rule_belief("i love x").truth.expectation()]
    for _ in range(8):
        a.store.observe(b.key, b.value, 1.5, subject=SELF, frequency=0.0)
        seen.append(a.rule_belief("i love x").truth.expectation())
    assert all(y <= x + 1e-12 for x, y in zip(seen, seen[1:])), seen


def test_reinforcement_never_lowers_a_rule_s_expectation():
    a = Agent(BeliefStore(capacity=256), hint=False, speaker="roy")
    a.handle('teach: "i love X" -> preference')
    b = a.rule_belief("i love x")
    seen = [a.rule_belief("i love x").truth.expectation()]
    for _ in range(8):
        a.store.observe(b.key, b.value, 1.5, subject=SELF, frequency=1.0)
        seen.append(a.rule_belief("i love x").truth.expectation())
    assert all(y >= x - 1e-12 for x, y in zip(seen, seen[1:])), seen


@pytest.mark.parametrize("freqs", [(1.0, 0.9, 0.8, 0.7, 0.6)])
def test_a_worse_rule_never_yields_a_stronger_belief(freqs):
    """Ordering must hold across the whole derive path, not just at two points."""
    out = []
    for f in freqs:
        a = _rule_at(f)
        a.handle("i love blues")
        out.append(a.belief("preference").truth.expectation())
    assert all(y <= x + 1e-12 for x, y in zip(out, out[1:])), list(zip(freqs, out))


def test_rule_ordering_survives_later_reinforcement():
    """COMPOSITION: two rules of different reliability produce two beliefs, and
    each belief is then reinforced by the speaker saying it directly. Revision
    must not reorder them — a worse rule's belief may catch up, never overtake.
    """
    better, worse = _rule_at(1.0), _rule_at(0.6)
    for a in (better, worse):
        a.handle("i love blues")
        a.handle("my preference is blues")       # direct reinforcement
    assert (worse.belief("preference").truth.expectation()
            <= better.belief("preference").truth.expectation() + 1e-12)


def test_retracting_a_rule_stales_everything_it_produced(taught):
    """JTMS cascade: the beliefs lose their only justification."""
    taught.handle("i love blues")
    taught.handle("i love jazz")
    taught.store.retract(taught.rule_belief("i love x").bid, reason="bad rule")
    produced = [b for b in taught.store.by_id.values() if b.key == "preference"]
    assert produced
    assert all(b.status == "STALE" for b in produced)
