"""FIRST-TURNS fixtures (experiments/first_turns/PREREGISTRATION.md, P5).

Impatient people quit within ~5 turns (baseline 6/5/4). On a miss Mercy now guesses about
what it just heard, else asks, else abstains plainly; a "yes" to its guess counts (Roy,
2026-09-24); and it speaks without evidence numbers. Built from known cases (the 26-turn
transcript and the baseline cells' quitting lines): regression fixtures, not evidence
of generalisation.
"""
import re

from mercy_v4 import BeliefStore, genesis
from mercy_v4.agent import Agent


def _agent(speaker="roy", gate=True):
    s = BeliefStore(capacity=512)
    genesis(s)
    a = Agent(s, speaker=speaker)
    a.GUESS_ASK = a.PLAIN_VOICE = gate
    return a


def _held(a, key):
    b = a.store.active_for(key, a.about)
    return b.value if b else None


_NUMBER = re.compile(r"\b0\.\d\d\b")


def test_no_format_lecture_on_first_miss():
    r = _agent().handle("the cat's still on the keyboard")
    assert "my <thing>" not in r.text and "Try:" not in r.text


def test_first_hearing_guess_then_yes_stores_and_teaches():
    a = _agent()
    q = a.handle("i got into maps because of a trip to leeds")
    assert "leeds" in q.text and "city" in q.text and q.text.endswith("?")
    r = a.handle("yes")
    assert _held(a, "city") == "leeds"
    assert r.act == "commit_active_new"
    assert len(a.store.learning.examples) == 1       # the yes taught this speaker


def test_no_to_a_guess_asks_openly_and_stores_nothing():
    a = _agent()
    a.handle("i got into maps because of a trip to leeds")
    r = a.handle("no")
    assert _held(a, "city") is None
    assert "not your city" in r.text and r.text.endswith("?")


def test_first_hearing_open_question_then_answer_lands():
    a = _agent()
    q = a.handle("i spent the weekend with juniper")
    assert "juniper" in q.text and q.text.endswith("?")
    a.handle("she's my dog")
    assert _held(a, "dog") == "juniper"


def test_a_fragment_is_not_guessed_over_its_phrase():
    q = _agent().handle("it had old maps")
    assert "old maps" in q.text


def test_quoted_text_is_never_asked_about():
    q = _agent().handle('someone wrote "reading logs" on the board')
    assert "reading logs" not in q.text


def test_what_is_your_name_reads_the_core():
    # transcript turn 2: "I don't know my name."
    assert _agent().handle("what is your name?").text == "My name is Mercy."


def test_question_about_mercy_is_turned_back_not_looped():
    a = _agent()
    a.handle("my favorite city is porto")
    r = a.handle("have you ever been anywhere?")
    assert "still talking about" not in r.text
    assert r.text.endswith("?")


def test_asking_mercy_about_a_missing_thing_turns_it_into_a_question():
    a = _agent()
    r = a.handle("what is your hobby?")
    assert r.text == "I don't really have a hobby — what's yours?"
    a.handle("old maps")
    assert _held(a, "hobby") == "old maps"


def test_an_invitation_to_ask_gets_a_real_question():
    # baseline cell 0: "can you try asking a question?" -> "were you still talking about..."
    a = _agent()
    r = a.handle("can you try asking a question?")
    assert r.text == "What do you do for work?"
    a.handle("researcher")
    assert _held(a, "work") == "researcher"


def test_small_talk_gets_a_greeting_not_a_deflection():
    for t in ("hey, whats up?", "hi mercy, how are you?"):
        assert _agent().handle(t).text == "Hi! What's going on with you?"


def test_greeting_then_content_is_greeted_and_handled():
    a = _agent()
    r = a.handle("hello mercy. i'm roy and i live in leeds")
    assert r.text.startswith("Hi! ")


def test_plain_voice_has_no_numbers():
    a = _agent()
    for t in ("my city is leeds", "my city is leeds", "what is my city?",
              "what do you know about me?", "who are you?"):
        assert not _NUMBER.search(a.handle(t).text), t


def test_who_are_you_is_plain_and_still_reads_the_whole_core():
    r = _agent().handle("who are you?")
    for phrase in ("Mercy", "Roy", "deliberate amendment", "valence does not"):
        assert phrase in r.text
    assert "identity:" not in r.text and "(e " not in r.text


def test_pacing_skips_after_two_ignored_questions():
    a = _agent()
    a.handle("i spent the weekend with juniper")        # asks
    a.handle("the weather was nice")                    # ignored 1 (and asks)
    r = a.handle("we went to a gallery")                # ignored 2 -> paced
    assert "gallery" not in r.text


def test_gates_off_restore_the_old_first_turn():
    r = _agent(gate=False).handle("the cat's still on the keyboard")
    assert "my <thing> is <value>" in r.text
