"""Whose belief is a parsed op about? (audit finding F1, 2026-08-08)

The frozen battery `context` schema carries `focus_key` and
`awaiting_value_for` but no `focus_subject`/`awaiting_subject`, so
`rule_backend` hardcodes `subject="user"` on the ellipsis and awaiting paths
and `clarify` carries no subject at all. An op consumer that executed
`op["subject"]` verbatim would regress the bug `Session.focus_subject` was
added to fix.

**No gate can catch this**: B1–B4 cannot represent the distinguishing state, so
a parser scoring 1.000 on all four would still get it wrong. These tests are
the only thing standing in for that missing coverage.
"""

from __future__ import annotations

from mercy_v4.agent import Agent
from mercy_v4.parser import cascade, rule_backend
from mercy_v4.session import Session
from mercy_v4.store import BeliefStore
from mercy_v4.subject import SELF, user


def _row(text, **ctx):
    base = {"awaiting_value_for": None, "focus_key": None, "patterns": []}
    base.update(ctx)
    return {"text": text, "context": base}


# -- the gap itself ---------------------------------------------------------


def test_parser_alone_cannot_express_the_agents_subject():
    """Documents the limitation rather than asserting it away."""
    op = rule_backend.parse_op("actually it's Nemesis", focus_key="name")
    assert op["subject"] == "user", "parser has no way to know the focus was Mercy"


# -- Session.subject_for ----------------------------------------------------


def test_second_person_addresses_the_agent():
    s = Session(speaker="roy")
    assert s.subject_for("your name is Bob") == SELF
    assert s.subject_for("you're called Bob") == SELF


def test_first_person_addresses_the_speaker():
    s = Session(speaker="roy", focus_subject=SELF)
    # focus is on Mercy, but the text explicitly says "my" — the text wins
    assert s.subject_for("my name is Roy") == user("roy")
    assert s.subject_for("i live in oslo") == user("roy")


def test_ellipsis_inherits_the_focus_subject():
    s = Session(speaker="roy", focus_key="name", focus_subject=SELF)
    assert s.subject_for("actually it's Nemesis") == SELF
    assert s.subject_for("make it Nemesis") == SELF


def test_bare_value_inherits_the_awaiting_subject():
    s = Session(speaker="roy", awaiting_value_for="name", awaiting_subject=SELF)
    assert s.subject_for("Nemesis") == SELF


def test_awaiting_outranks_focus():
    s = Session(speaker="roy", focus_subject=user("roy"),
                awaiting_value_for="name", awaiting_subject=SELF)
    assert s.subject_for("Nemesis") == SELF


def test_no_session_context_falls_back_to_the_speaker():
    s = Session(speaker="roy")
    assert s.subject_for("Nemesis") == user("roy")


# -- the op-consumer contract -----------------------------------------------


def test_ground_subject_corrects_the_parsers_answer():
    s = Session(speaker="roy", focus_key="name", focus_subject=SELF)
    op = cascade.rule_predict(_row("actually it's Nemesis", focus_key="name"))
    assert op["subject"] == "user"                      # the parser's answer
    grounded = cascade.ground_subject(op, "actually it's Nemesis", s)
    assert grounded["store_subject"] == SELF            # the session's answer
    assert grounded["subject"] == "user"                # grammar field untouched


def test_ground_subject_leaves_the_op_encodable():
    from mercy_v4.parser.ops_grammar import encode_op
    s = Session(speaker="roy", focus_key="name", focus_subject=SELF)
    op = cascade.rule_predict(_row("actually it's Nemesis", focus_key="name"))
    encode_op(cascade.ground_subject(op, "actually it's Nemesis", s))


def test_ground_subject_ignores_ops_with_no_subject():
    s = Session(speaker="roy")
    for op in ({"op": "abstain"}, {"op": "retract_last"},
               {"op": "valence", "polarity": "praise"}):
        assert "store_subject" not in cascade.ground_subject(op, "whatever", s)


# -- consistency: the contract must agree with the agent --------------------


def test_grounding_agrees_with_the_agent_on_the_repro():
    """The agent already routes this correctly. Pin the contract to it, so the
    op-consuming path cannot drift from the behaviour that is known good."""
    a = Agent(BeliefStore(capacity=64), speaker="roy")
    a.handle("your name is Bob")
    assert a.session.focus_subject == SELF

    text = "actually it's Nemesis"
    grounded = cascade.ground_subject(
        cascade.rule_predict(_row(text, focus_key=a.focus_key)), text, a.session)

    a.handle(text)                       # what the agent actually did
    a.handle("yes")  # CONFIRM-GATE re-pin: implicit correction, confirmed (experiments/confirm_gate)
    assert a.store.active_for("name", SELF).value == "nemesis"
    assert a.store.active_for("name", user("roy")) is None
    assert grounded["store_subject"] == SELF     # ...and the contract agrees


def test_grounding_agrees_with_the_agent_on_a_first_person_turn():
    a = Agent(BeliefStore(capacity=64), speaker="roy")
    text = "my favorite color is blue"
    grounded = cascade.ground_subject(
        cascade.rule_predict(_row(text)), text, a.session)
    a.handle(text)
    assert a.store.active_for("favorite color", user("roy")).value == "blue"
    assert grounded["store_subject"] == user("roy")


# --- battery-representable subject context (2026-08-11) ----------------------
#
# `ground_subject` fixes the RUNTIME case by re-grounding from the live Session.
# These parameters fix the MEASURABLE case: without them a battery row cannot
# state "the focused key belongs to the agent", so no surface can test whether
# the parser gets it right. Absent -> "user" -> B1-B4 parse identically.


def test_subject_context_absent_is_todays_behaviour():
    from mercy_v4.parser import cascade
    ctx = {"focus_key": "name", "awaiting_value_for": None, "patterns": []}
    op = cascade.rule_predict({"text": "actually it's Nemesis", "context": ctx})
    assert op["subject"] == "user"


def test_focus_subject_routes_the_ellipsis_path():
    from mercy_v4.parser import cascade
    ctx = {"focus_key": "name", "awaiting_value_for": None, "patterns": [],
           "focus_subject": "agent"}
    op = cascade.rule_predict({"text": "actually it's Nemesis", "context": ctx})
    assert op["subject"] == "agent"
    assert op["value"] == "nemesis"


def test_awaiting_subject_routes_the_bare_value_path():
    from mercy_v4.parser import cascade
    ctx = {"focus_key": None, "awaiting_value_for": "name", "patterns": [],
           "awaiting_subject": "agent"}
    assert cascade.rule_predict({"text": "Nemesis", "context": ctx})["subject"] == "agent"


def test_subject_context_keeps_the_op_encodable():
    from mercy_v4.parser import cascade
    from mercy_v4.parser.ops_grammar import encode_op
    ctx = {"focus_key": "name", "awaiting_value_for": None, "patterns": [],
           "focus_subject": "agent"}
    encode_op(cascade.rule_predict({"text": "make it Nemesis", "context": ctx}))


def test_self_assertion_strips_cue_leads_like_the_user_route():
    """The agent route stored 'actually roy' where the user route stored 'roy'."""
    from mercy_v4 import perception
    assert perception.self_assertion("your name is actually roy") == ("name", "roy")
    assert perception.assertion("my name is actually roy") == ("name", "roy")
    assert perception.self_assertion("your city was actually oslo") == ("city", "oslo")
