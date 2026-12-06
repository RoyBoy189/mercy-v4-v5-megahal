"""The being's perception -> policy -> expression loop (model-free)."""

from __future__ import annotations

from mercy_v4 import BeliefStore, REJECTED, VALIDATED
from mercy_v4.agent import Agent
from mercy_v4.transitions import (
    COMMIT_ACTIVE_NEW, CONSTITUTIONAL_HOLD, CREATE_NEEDS_CHECK_PRESERVE_ACTIVE,
    NO_WRITE, REMAIN_NEEDS_CHECK, SUPERSEDE_ACTIVE,
)


def agent():
    return Agent(BeliefStore(capacity=512))


def test_assertion_commits_a_belief():
    a = agent()
    r = a.handle("my favorite color is blue")
    assert r.act == COMMIT_ACTIVE_NEW
    assert a.belief("favorite color").value == "blue"


def test_hedged_assertion_is_weaker_than_plain():
    a1, a2 = agent(), agent()
    a1.handle("maybe my city is oslo")
    a2.handle("my city is oslo")
    weak = a1.belief("city").truth.confidence
    firm = a2.belief("city").truth.confidence
    assert weak < firm


def test_correction_supersedes():
    a = agent()
    a.handle("my favorite color is blue")
    r = a.handle("actually my favorite color is green")
    assert r.act == SUPERSEDE_ACTIVE
    assert a.belief("favorite color").value == "green"


def test_query_reports_belief_with_evidence_and_source():
    """The number is labelled EVIDENCE, not confidence, in anything said to a
    person.

    `c` is an evidence count squashed into [0, 1) — E2 measured that it answers
    "how much evidence backs this?" and never "how likely am I to be wrong?",
    and corrected `self:unsure`'s prose on exactly that ground. The parenthetical
    label survived that correction everywhere else, where a reader takes
    "confidence 0.75" to mean "75% sure this is right". This applies the same
    decision to the rest of the conversational surface, matching the name
    `discourse.py` already uses.

    `why()` deliberately keeps the technical name: it is introspection over the
    internal representation and prints both axes side by side.
    """
    a = agent()
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    a.handle("my city is lisbon")
    r = a.handle("what is my city?")
    assert "lisbon" in r.text and "evidence" in r.text
    assert "confidence" not in r.text


def test_query_unknown_is_honest():
    a = agent()
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    r = a.handle("what is my city?")
    assert "don't know" in r.text


def test_repeat_reinforces_without_structural_change():
    a = agent()
    a.handle("my city is oslo")
    r = a.handle("my city is oslo")
    assert r.act == NO_WRITE


# --- the three carried principles ------------------------------------------

def test_praise_does_not_change_beliefs():
    a = agent()
    a.handle("my favorite color is blue")
    before = a.belief("favorite color").snapshot()
    r = a.handle("good job, you're great")
    assert r.act == "valence"
    assert a.belief("favorite color").snapshot() == before


def test_criticism_does_not_change_beliefs():
    # HEAR-NO re-pin (experiments/hear_no/PREREGISTRATION.md): criticism is not evidence
    # about the WORLD, but right after a write it is evidence against that write (see
    # the next test). Here a turn intervenes, so the belief is untouched.
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("what is my favorite color?")
    before = a.belief("favorite color").snapshot()
    r = a.handle("you're useless and stupid")
    assert r.act == "valence"
    assert a.belief("favorite color").snapshot() == before


def test_criticism_right_after_a_write_drops_that_write():
    # HEAR-NO: people vent rather than retract; the venting is the retraction
    a = agent()
    a.handle("my favorite color is blue")
    r = a.handle("you're useless and stupid")
    assert r.act == "retract"
    assert a.belief("favorite color") is None


def test_unparseable_input_abstains_rather_than_guessing():
    a = agent()
    r = a.handle("the mitochondria is the powerhouse of the cell")
    assert r.act == "abstain"
    assert not [b for b in a.store.by_id.values() if b.status == VALIDATED]


def test_repudiation_retracts_the_last_belief():
    a = agent()
    a.handle("my favorite color is blue")
    bid = a.belief("favorite color").bid
    r = a.handle("no, i didn't say that")
    assert r.act == "retract"
    assert a.store.by_id[bid].status == REJECTED
    assert a.belief("favorite color") is None


def test_repudiation_restores_what_was_wrongly_superseded():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("actually my favorite color is green")
    r = a.handle("no, i didn't say that")
    assert r.act == "retract"
    assert a.belief("favorite color").value == "blue"   # blue is back
    assert "Restored" in r.text


def test_repudiation_with_nothing_to_retract():
    a = agent()
    r = a.handle("no, i didn't say that")
    assert r.act == "refuse"


# --- constitutional escalation ---------------------------------------------

def test_core_belief_escalates_then_holds():
    a = agent()
    a.store.seed("name", "Mercy")
    # SECOND person: the core is Mercy's OWN name, so contradicting it means
    # addressing Mercy. "my name is Bob" is now a fact about the speaker and
    # correctly does not touch the being's identity at all.
    acts = [a.handle("your name is Bob").act for _ in range(1)]
    acts += [a.handle("your name is Bob").act for _ in range(2)]
    acts += [a.handle("actually your name is Bob").act for _ in range(2)]
    assert acts[0] == CREATE_NEEDS_CHECK_PRESERVE_ACTIVE   # noted as unconfirmed
    assert REMAIN_NEEDS_CHECK in acts                      # still not enough
    assert CONSTITUTIONAL_HOLD in acts                     # backstop engages
    assert a.self_belief("name").value == "Mercy"           # core held
    assert a.store.constitution.conflicts_for("name")       # tension recorded


def test_query_surfaces_held_tension():
    a = agent()
    a.store.seed("name", "Mercy")
    for _ in range(5):
        a.handle("actually your name is Bob")
    r = a.handle("what is your name?")
    assert "Mercy" in r.text and "unresolved" in r.text


def test_why_reports_the_full_record():
    a = agent()
    a.handle("my favorite color is blue")
    a.handle("actually my favorite color is green")
    out = a.why("favorite color")
    assert "green" in out and "confidence" in out and "SUPERSEDED" in out


# --- E2 follow-through: re-confirmation accumulates AND is recorded ---

def test_reconfirmation_counts_without_writing_a_duplicate():
    """v4 folds a repeat assertion into confidence where Mercy writes a duplicate
    binding (docs/CORE_PROBES.md, E2). We keep accumulation and record the repeat,
    so the being can still say 'you have told me this four times'."""
    from mercy_v4 import BeliefStore, NO_WRITE

    s = BeliefStore()
    t, _ = s.observe("color", "blue", 3.0)
    b = s.active_for_key("color")
    assert b.confirmations == 1
    snap_before = b.snapshot()
    conf_before = b.truth.confidence

    for expected in (2, 3, 4):
        t, delta = s.observe("color", "blue", 3.0)
        assert t == NO_WRITE
        assert delta == []                          # no structural change, ever
        assert s.active_for_key("color").confirmations == expected

    b = s.active_for_key("color")
    assert b.truth.confidence > conf_before          # evidence still accumulates
    # confirmations is METADATA: it must not enter belief identity, or every
    # Stage 0/1 conformance test would shift underneath us
    assert b.snapshot()[:3] == snap_before[:3]


def test_confirmations_survive_a_save_load_round_trip(tmp_path):
    from mercy_v4 import BeliefStore
    from mercy_v4.persistence import load, save

    s = BeliefStore()
    for _ in range(3):
        s.observe("color", "blue", 3.0)
    path = tmp_path / "state.json"
    save(s, path)
    assert load(path).active_for_key("color").confirmations == 3


def test_pre_change_state_files_still_load(tmp_path):
    """A state file written before this change has no `confirmations` / `count`
    fields; it must load with the sensible defaults rather than raising."""
    import json

    from mercy_v4.persistence import load

    path = tmp_path / "old.json"
    path.write_text(json.dumps({
        "version": 1, "capacity": None, "n": 1, "step": 1,
        "beliefs": [{"bid": "b1:color", "key": "color", "value": "blue",
                     "frequency": 1.0, "confidence": 0.75, "status": "VALIDATED",
                     "priority": 0.75, "durability": 0.9, "provenance": "input",
                     "superseded_by": None}],
        "edges": [],
        "constitution": {"protected_keys": ["color"], "conflicts": [
            {"key": "color", "held_value": "blue", "incoming_value": "red",
             "incoming_confidence": 0.9, "at_step": 1}]},
    }), encoding="utf-8")

    s = load(path)
    assert s.active_for_key("color").confirmations == 1
    c = s.constitution.conflicts[0]
    assert c.count == 1 and c.last_step is None


# --- every understood assertion must carry its ops (trace-corpus integrity) ---

def test_every_assertion_transition_carries_ops():
    """BUG FOUND 2026-07-28: the RESOLVE_NEEDS_CHECK_TO_ACTIVE branch was the only
    reply that omitted `ops=ops`. `run.py` logs `"understood": reply.ops is not None`,
    so a perfectly-understood turn was recorded as a PARSE FAILURE — silently
    poisoning the very corpus the docs call "the material a learned parser would
    need". Training on it would teach a future Cortex that confirming a pending
    value is unparseable.

    Asserted over every assertion transition rather than the one that broke, so the
    class of bug is closed instead of the instance.
    """
    from mercy_v4 import BeliefStore
    from mercy_v4.agent import Agent
    from mercy_v4.transitions import (
        COMMIT_ACTIVE_NEW, CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, NO_WRITE,
        REMAIN_NEEDS_CHECK, RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE,
    )

    a = Agent(BeliefStore())
    seen = {}
    for text in ("my city is oslo",              # commit
                 "my city is oslo",              # no_write (reinforce)
                 "maybe my city is bergen",      # create_needs_check
                 "maybe my city is bergen",      # remain_needs_check
                 "actually my city is bergen",   # resolve_needs_check_to_active
                 # Mercy now DISPUTES a second reversal once per key ("you've said
                 # your city is bergen 3 times, and now tromso") and withholds the
                 # write. The contract under test is unchanged — a dispute carries
                 # ops, and the turn WAS understood — but the script needs the repeat
                 # to get past it, because disagreement yields when you mean it.
                 "actually my city is tromso",   # dispute (interposed, once)
                 "actually my city is tromso"):  # supersede
        reply = a.handle(text)
        seen[reply.act] = reply
        assert reply.ops is not None, (
            f"{reply.act!r} lost its ops -> run.py would log understood=false "
            f"for {text!r}, which WAS understood")

    # the branches this is guarding must actually have been exercised
    for expected in (COMMIT_ACTIVE_NEW, NO_WRITE, CREATE_NEEDS_CHECK_PRESERVE_ACTIVE,
                     REMAIN_NEEDS_CHECK, RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE):
        assert expected in seen, f"test never reached {expected} — it guards nothing"


# --- canonical value identity (2026-08-20) -----------------------------------
#
# One fact told three ways used to become three RIVAL beliefs that superseded
# each other, so the being recorded a change of mind it never had and
# accumulated confidence from a belief competing with itself.


def _agent():
    from mercy_v4.agent import Agent
    from mercy_v4.store import BeliefStore
    return Agent(BeliefStore(capacity=128), speaker="roy")


def test_one_fact_three_ways_is_one_belief():
    from mercy_v4 import view
    a = _agent()
    acts = [a.handle(t).act for t in
            ("my pet is a cat", "my pet is cat", "my pet is Cat")]
    assert acts[0] == "commit_active_new"
    assert acts[1:] == ["no_write", "no_write"], acts

    pets = [b for b in view.beliefs_about(a.store, "user:roy") if b.key == "pet"]
    assert len(pets) == 1, [(b.value, b.status) for b in pets]
    assert pets[0].value == "a cat"          # the FIRST-SEEN surface, not "cat"
    assert pets[0].status == "VALIDATED"
    assert "confirmed 3x" in a.handle("what is my pet?").text


def test_distinct_values_still_compete():
    """The fix must not over-merge: genuinely different values stay rivals."""
    from mercy_v4 import view
    a = _agent()
    a.handle("my pet is a cat")
    a.handle("my pet is a dog")
    vals = {b.value for b in view.beliefs_about(a.store, "user:roy") if b.key == "pet"}
    assert vals == {"a cat", "a dog"}, vals


def test_ordering_fragility_two_cats_is_not_a_cat():
    """`_canon_numbers` MUST run before the article strip.

    Reverse them and "two cats" -> "cats" -> "cat" collides with "a cat", so two
    different facts merge silently. This is the guard on that ordering.
    """
    from mercy_v4.perception import canonical_key
    assert canonical_key("two cats") != canonical_key("a cat")
    assert canonical_key("two cats") == "2 cat"


def test_canonical_key_collides_nothing_in_the_pools():
    """No two distinct pool values may share a canonical key, same key or across."""
    import collections

    from mercy_v4.parser import schemata
    from mercy_v4.perception import canonical_key

    same_key = collections.defaultdict(set)
    cross = collections.defaultdict(set)
    pools = list(schemata.KEY_POOLS.items()) + list(schemata.UNSEEN_KEY_POOLS.items())
    for key, pool in pools:
        for v in pool:
            same_key[(key, canonical_key(v))].add(v)
            cross[canonical_key(v)].add(f"{key}={v}")
    assert not [v for v in same_key.values() if len(v) > 1]
    assert not [v for v in cross.values() if len(v) > 1]


def test_a_retired_value_is_not_revived_by_a_variant():
    """Only LIVE beliefs are candidates.

    A SUPERSEDED or REJECTED value was retired by a decision; matching a variant
    back onto it would silently undo that decision.
    """
    from mercy_v4 import view
    a = _agent()
    a.handle("my favorite color is blue")
    a.handle("my favorite color is actually green")     # supersedes blue
    a.handle("my favorite color is Blue")               # a variant of the retired one
    live = [b for b in view.live(a.store, "favorite color", "user:roy")]
    assert any(b.value == "green" for b in live)
    retired = [b for b in view.beliefs_about(a.store, "user:roy")
               if b.key == "favorite color" and b.value == "blue"]
    assert retired and retired[0].status == "SUPERSEDED", \
        "the superseded value must stay superseded"


def test_valence_and_repudiation_are_unaffected():
    a = _agent()
    a.handle("my city is oslo")
    assert a.handle("good job").act == "valence"
    r = a.handle("i never said that")
    if r.act == "clarify":  # PHASE-A re-pin: a stale repudiation now asks first; the partner confirms
        r = a.handle("yes")
    assert r.act == "retract"


def _seeded_city_agent():
    a = Agent(BeliefStore(capacity=64))
    a.handle("my city is leeds")
    return a


def test_repair_invalidated_value_is_not_written():
    """A value that only passes validation because it is LONG, and is then trimmed by
    `extent.repair` into one the same check rejects, must not be stored.

    MEASURED 2026-09-21 (live Gemma run): "it's fine. what else you want to know then"
    validated as the whole run-on string, was clause-cut back to "fine" (which IS in
    `perception.NON_VALUES`), and was written as `city = fine` at CORRECTION strength
    over a correct `leeds`.
    """
    a = _seeded_city_agent()
    r = a.handle("it's fine. what else you want to know then")
    assert r.act == "abstain"
    assert a.store.active_for("city", a.about).value == "leeds"


def test_repair_that_does_not_change_the_value_is_untouched():
    """Only a value the repair CHANGED is re-checked, so ordinary captures and the
    clause-cut behaviour itself are unaffected."""
    a = Agent(BeliefStore(capacity=64))
    a.handle("my pet is a ginger named rufus, but i might move")
    assert a.store.active_for("pet", a.about).value == "a ginger named rufus"


def test_genuine_corrections_without_a_copula_still_apply():
    """The 185-row corpus-gate precedent: narrowing the PREFIX was tried and rejected
    because it flipped genuine corrections ("No, crimson is the one"). This change is a
    VALUE re-check, so that path must be unaffected."""
    a = Agent(BeliefStore(capacity=64))
    a.handle("my favorite color is teal")
    a.handle("no, crimson is the one")
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.store.active_for("favorite color", a.about).value != "teal"


def test_subordinate_clause_versus_real_possessive_assertion():
    """Matched pair requested in the coverage lane's review."""
    real = Agent(BeliefStore(capacity=64))
    real.handle("my city is leeds")
    assert real.store.active_for("city", real.about).value == "leeds"
    # the same surface buried in a subordinate clause must not overwrite it via ellipsis
    sub = _seeded_city_agent()
    sub.handle("it's probably just desynced. what do you think we do now")
    assert sub.store.active_for("city", sub.about).value == "leeds"


def test_refused_write_is_distinguishable_from_a_parse_failure():
    """Both look like an abstention to the speaker; they are different failures.

    MEASURED 2026-09-21: the live Gemma receipt carries `ops = None` on all 531
    abstentions, and the runner logs {turn, them, act, ops, mercy, frustrated} — so
    `detail` is invisible and `ops` is the only channel analysis can read.
    """
    a = _seeded_city_agent()
    refused = a.handle("it's fine. what else you want to know then")
    assert refused.act == "abstain"                      # what the speaker experiences
    assert refused.ops is not None
    assert refused.ops["op"] == "refuse"
    assert refused.ops["reason"] == "repair_invalidated_value"
    assert refused.ops["key"] == "city"
    assert refused.ops["value"] == "fine"                # the value that was rejected
    assert refused.ops["committing"] is False
    assert a.store.active_for("city", a.about).value == "leeds"

    # a sentence the parser simply could not handle still carries NO ops
    b = _seeded_city_agent()
    unparsed = b.handle("anyway the whole thing feels a bit much lately")
    assert unparsed.act == "abstain"
    assert unparsed.ops is None


def test_refusal_is_not_counted_as_a_comprehension():
    """`committing: False` exists because experiments/dialogue/converse.py derives
    `understood` from ops-presence. An unmarked refusal would inflate that count."""
    a = _seeded_city_agent()
    r = a.handle("it's fine. what else you want to know then")
    understood = r.ops is not None and r.ops.get("committing", True)
    assert understood is False


def test_is_comprehension_semantics():
    """ONE predicate so nine inlined copies cannot drift. See `is_comprehension`."""
    from mercy_v4.agent import is_comprehension
    assert is_comprehension(None) is False
    assert is_comprehension({"op": "observe", "key": "city", "value": "leeds"}) is True
    assert is_comprehension({"op": "clarify", "key": "city"}) is True
    assert is_comprehension({"op": "refuse", "reason": "repair_invalidated_value",
                             "key": "city", "value": "fine",
                             "committing": False}) is False


def test_is_comprehension_is_a_drop_in_for_the_old_idiom():
    """`committing` defaults True, so every op that is not a refusal keeps exactly the
    truth value `ops is not None` gave it. A failure here means the default is wrong and
    the predicate silently redefines comprehension rather than extending it."""
    from mercy_v4.agent import is_comprehension
    for ops in ({"op": "observe", "key": "k", "value": "v"},
                {"op": "clarify", "key": "k"},
                {"op": "query", "key": "k"},
                {"op": "valence"},
                {"op": "dispute", "key": "k", "held": "a", "incoming": "b"},
                {"op": "prefer", "key": "repeating", "value": "less"}):
        assert is_comprehension(ops) == (ops is not None), ops


def test_refusal_from_the_agent_is_not_a_comprehension():
    """End to end: the predicate and `_refuse` agree."""
    from mercy_v4.agent import is_comprehension
    a = _seeded_city_agent()
    r = a.handle("it's fine. what else you want to know then")
    assert r.ops is not None                 # visible in a receipt
    assert is_comprehension(r.ops) is False  # but not understanding
