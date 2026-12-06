"""Pins for what LP1 + LP-cloud measured, 2026-09-22.

- "stop doing that" / "stop saying that" is a REPEATING directive, not silence.
- First-person self-talk ("i need to stop repeating the phrase") is NOT a
  directive about Mercy.
- The `I couldn't resolve that.` fallback no longer repeats itself verbatim.
"""
from mercy_v4 import preferences


def _agent():
    from mercy_v4.agent import Agent
    from mercy_v4.store import BeliefStore
    return Agent(BeliefStore(capacity=512))


def test_stop_doing_that_scopes_to_repeating_not_silence():
    assert preferences.read("stop doing that") == ("repeating", "less")
    assert preferences.read("stop saying that") == ("repeating", "less")


def test_bare_stop_still_means_silence():
    assert preferences.read("just stop") == ("talking", "less")
    assert preferences.read("shut up") == ("talking", "less")


def test_first_person_directive_is_not_about_mercy():
    assert preferences.read("i need to stop repeating the phrase") is None
    assert preferences.read("i have to stop explaining myself") is None
    # but a genuine second-person directive still lands
    assert preferences.read("you keep saying the same thing") == ("repeating", "less")


def test_stale_question_suppression_names_the_pending_span():
    a = _agent()
    a.handle("reading the logs carefully")
    a.handle("reading the logs nightly")
    assert a.session.awaiting_key_for == "logs"
    seen = set()
    for i in range(4):
        r = a.handle("tell me something else")
        seen.add(r.text)
    assert not (len(seen) == 1 and "couldn't resolve" in next(iter(seen))), \
        "the suppressed path must not emit one frozen string forever"
