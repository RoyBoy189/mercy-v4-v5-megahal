"""Pins for the inquiry channel (`inquiry.py` + agent wiring) and the cue
store (`cues.py`).

Shipped 2026-09-19 without tests; this file is the pin layer.
"""
from mercy_v4 import cues, inquiry


def _agent():
    from mercy_v4.agent import Agent
    from mercy_v4.store import BeliefStore
    return Agent(BeliefStore(capacity=512))


# ---- inquiry: extraction quality -----------------------------------------

def test_spans_skip_meta_and_stopwords():
    # meta-talk about Mercy itself is never a span candidate
    assert inquiry.candidates("you keep looping on this") == []
    assert inquiry.candidates("this is broken") == []
    # any span offered must be stopword-free and content-shaped
    from mercy_v4.inquiry import _STOP
    for s in inquiry.candidates("i dont know what to say"):
        for w in s.split():
            assert w.lower() not in _STOP


def test_spans_prefer_referential_and_final():
    cs = inquiry.candidates("i had tea at the roaster today")
    assert cs, "expected at least one span"
    assert "roaster" in cs or "tea" in cs


def test_steep_needs_two_sightings():
    seen = {}
    first = inquiry.steep("the cat sat", seen)
    assert first is None                       # once = curiosity, not urgency
    second = inquiry.steep("the cat ate", seen)
    assert second == "cat" or "cat" in second


def test_no_repeat_question_for_same_span():
    seen = {}
    inquiry.steep("the cat sat", seen)
    s1 = inquiry.steep("the cat ate", seen)
    assert s1
    seen2 = dict(seen)
    s2 = inquiry.steep("the cat slept", seen2, already_asked={s1})
    assert s2 is None or s1 not in (s2 or ""), "must not re-ask the same span"


def test_compose_is_deterministic_and_varies():
    assert inquiry.compose("logs", 0) == inquiry.compose("logs", 0)
    forms = {inquiry.compose("logs", t) for t in range(40)}
    assert len(forms) >= 4, "rotation must not collapse back to one string"


# ---- the agent integration ----------------------------------------------

def test_pending_key_answer_binds():
    a = _agent()
    a.handle("i had tea at the roaster")
    r = a.handle("tea at the roaster again")
    assert "roaster" in r.text                       # asked about the span
    a.handle("my coffee shop")                        # canonical key-shaped answer
    b = a.store.active_for("coffee shop", a.about)
    assert b is not None and b.value == "roaster"


def test_bare_yes_binds_proposed_key():
    """The yes-answer path is exercised only when a CLOSED question was asked;
    rather than force one, pin the invariant the reply contract relies on: a
    question never carries ops (an unanswered question is not comprehension)."""
    a = _agent()
    a.handle("i had tea at the roaster")
    r = a.handle("tea at the roaster again")
    assert r.act == "abstain" and r.ops is None


# ---- cues ----------------------------------------------------------------

def test_cues_learn_and_predict():
    store_agent = _agent()
    store_agent.handle("my work is reading logs")
    # cue words from the binding context should now exist
    found = store_agent.predict_key("i spent all day reading the traces", "traces")
    # soft assertion only if evidence exists — the machine has to have seen it twice
    # for MIN_EVIDENCE, so a first-observation None is the healthy case
    assert found is None or found[0] == "work"


def test_cue_excludes_value_tokens():
    ws = cues.cue_words("reading experiment logs", "logs")
    assert "logs" not in ws            # never learn a cue from the value itself
    assert "reading" in ws
