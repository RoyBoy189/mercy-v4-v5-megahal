"""CONFIRM-GATE paired fixtures (experiments/confirm_gate/PREREGISTRATION.md, K2).

An implicit correction (`it's X` / `no, X`, or a cue-labelled correction that never names
the held value) proposes; it no longer displaces in one turn. One-turn force and rule
blame are kept for authoritative corrections: naming the held value, or answering
Mercy's own confirm / dispute / "what should it be?" question.

These are regression fixtures built from KNOWN failures (prereg §2): they show the
mechanism exists, not that it generalises.
"""
from mercy_v4.agent import Agent


def _run(script, gate=True):
    a = Agent()
    a.CONFIRM_GATE = gate
    replies = [a.handle(u) for u in script]
    return a, replies


def _city(a):
    b = a.store.active_for("city", a.about)
    return b.value if b else None


def test_hedged_cue_correction_no_longer_displaces_and_the_explicit_answer_wins():
    # walkthrough Phase 2: "not sure" labelled the hedge a correction, it displaced york,
    # and the speaker's own answer to "what should your city be?" was only parked
    a, r = _run(["my city is york", "my city is york", "it's leeds",
                 "my city is probably bradford, not sure"])
    assert _city(a) == "york"
    assert r[-1].ops["gate"] == "implicit_correction"
    assert r[-1].ops["strength"] == "weak"               # the hedge now counts
    assert "not york?" in r[-1].text
    for u in ["thanks, that's great", "that's wrong", "leeds"]:
        last = a.handle(u)
    # A4: the answer to "what should it be?" is a proposal too -- it asks, then lands
    assert _city(a) == "york"
    assert last.ops.get("parked") == "awaiting_confirmation"
    last = a.handle("yes")
    assert _city(a) == "leeds"
    assert last.ops["gate"] == "authoritative_correction"


def test_answer_to_thats_wrong_does_not_force_a_hedge_or_junk():
    # A4: on the replay this path forced `city = probably london` and `city = anyone's`
    for answer in ["probably london", "anyone's"]:
        a, _ = _run(["my city is york", "my city is york", "that's wrong", answer])
        assert _city(a) == "york", answer


def test_a_sentence_containing_the_value_is_not_a_yes():
    # A4: "...gotten my ollama and garden mixed up" confirmed `= my garden`
    a, _ = _run(["my city is york", "it's leeds",
                 "i think i've gotten leeds and york mixed up, roy"])
    assert _city(a) == "york"


def test_a_hedged_restatement_is_not_a_yes():
    a, _ = _run(["my city is york", "it's leeds", "probably leeds"])
    assert _city(a) == "york"


def test_conversational_ellipsis_does_not_displace():
    for utterance in ["it's getting late", "no worries. what should we do then"]:
        a, _ = _run(["my city is york", utterance])
        assert _city(a) == "york", utterance


def test_contrast_that_names_the_held_value_displaces_in_one_turn():
    for utterance in ["it's not york, it's leeds", "it's leeds, not york",
                      "my city is leeds, not york"]:
        a, r = _run(["my city is york", utterance])
        assert _city(a) == "leeds", utterance
        assert r[-1].act == "supersede_active", utterance


def test_implicit_then_yes_lands_as_an_authoritative_correction():
    a, r = _run(["my city is york", "it's leeds"])
    assert _city(a) == "york"
    assert r[-1].ops.get("parked") == "awaiting_confirmation"
    last = a.handle("yes")
    assert _city(a) == "leeds"
    assert last.ops["gate"] == "authoritative_correction"


def test_implicit_then_restatement_lands():
    a, _ = _run(["my city is york", "it's leeds", "yeah leeds"])
    assert _city(a) == "leeds"


def test_implicit_then_no_keeps_the_incumbent():
    a, r = _run(["my city is york", "it's leeds", "no"])
    assert _city(a) == "york"
    assert r[-1].act == "clarify_declined"


def test_negated_restatement_is_not_a_yes():
    a, _ = _run(["my city is york", "it's leeds", "not leeds"])
    assert _city(a) == "york"


def test_unanswered_confirmation_goes_stale_after_one_turn():
    a, _ = _run(["my city is york", "it's leeds", "I love hiking on weekends", "yes"])
    assert _city(a) == "york"
    assert a.session.pending is None or a.session.pending.kind != "confirm_change"


def test_dispute_is_spent_per_value_not_per_key():
    a, r = _run(["my city is york"] * 3 + ["it's leeds", "I love hiking on weekends",
                                           "it's bradford"])
    assert r[3].act == "dispute"
    assert r[5].act == "dispute"          # a NEW value gets its own dispute
    assert _city(a) == "york"


def test_answering_a_dispute_with_yes_lands():
    a, r = _run(["my city is york"] * 3 + ["it's leeds", "yes"])
    assert r[3].act == "dispute"
    assert _city(a) == "leeds"


def _learned_rule_on_active_belief(gate):
    # "i'm in x" is induced from the abstention, then re-derives the HELD value, which
    # attaches the DERIVED_FROM edge blame follows (walkthrough F6's shape)
    return _run(["i'm in leeds", "my city is leeds", "i'm in leeds"], gate=gate)


def test_implicit_correction_does_not_blame_the_rule():
    # F6: "it's both, probably" retired the one correct induced rule
    a, _ = _learned_rule_on_active_belief(True)
    a.handle("it's both, probably")
    assert ("i'm in x", "city") in a.learned_patterns()
    assert a.retired_patterns() == []


def test_confirmed_correction_still_blames_the_rule():
    a, _ = _learned_rule_on_active_belief(True)
    a.handle("it's both, probably")
    a.handle("yes")
    assert [r[0] for r in a.retired_patterns()] == ["i'm in x"]


def test_named_contrast_still_blames_the_rule():
    a, _ = _learned_rule_on_active_belief(True)
    a.handle("it's not leeds, it's york")
    assert _city(a) == "york"
    assert [r[0] for r in a.retired_patterns()] == ["i'm in x"]


def test_gate_off_restores_the_old_contract():
    # negative control: one-turn ellipsis force, per-key dispute, blame on the label
    a, r = _run(["my city is york", "my city is york", "it's leeds",
                 "my city is probably bradford, not sure"], gate=False)
    assert _city(a) == "bradford"
    assert "gate" not in (r[-1].ops or {})
    a, _ = _learned_rule_on_active_belief(False)
    a.handle("it's both, probably")        # disputed once (the rule's re-derivation confirmed)
    a.handle("it's both, probably")        # per-key dispute spent: displaces and blames
    assert [r[0] for r in a.retired_patterns()] == ["i'm in x"]
