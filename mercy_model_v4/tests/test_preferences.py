"""Pins for the preference channel (`preferences.py` + agent wiring).

Shipped 2026-09-19 without tests; this file is the pin layer. Behaviors
asserted are the ones the module's docstrings and the live 31B run measured.
"""
from mercy_v4 import preferences


def _agent():
    from mercy_v4.agent import Agent
    from mercy_v4.store import BeliefStore
    return Agent(BeliefStore(capacity=512))


def test_read_extracts_named_directives():
    assert preferences.read("stop explaining the manual") == ("explaining", "less")
    assert preferences.read("you keep saying the same thing") == ("repeating", "less")
    assert preferences.read("just stop") == ("talking", "less")
    assert preferences.read("we're just looping") == ("repeating", "less")


def test_read_ignores_world_content():
    assert preferences.read("my hobby is gardening") is None
    assert preferences.read("i live in leeds") is None
    assert preferences.read("the tea is good") is None


def test_preference_lands_as_self_belief():
    a = _agent()
    r = a.handle("stop explaining the manual")
    assert r.act == "preference"
    # ops record the WHO issued it; the policy state holds the directive itself
    assert r.ops and r.ops.get("value") == "less"
    assert a.prefers("explaining") == "less"


def test_reversal_retracts_rather_than_accummulating():
    """The LSE hysteresis defect: 12x stop then 'explain more' used to fail to
    flip. Retract-first means the latest instruction governs."""
    a = _agent()
    a.handle("stop explaining the manual")
    a.handle("explain more")
    assert a.prefers("explaining") == "more"


def test_preference_survives_as_belief_not_session():
    a = _agent()
    a.handle("stop explaining the manual")
    a2 = type(a)(a.store)          # a fresh session over the same store
    assert a2.prefers("explaining") == "less"
