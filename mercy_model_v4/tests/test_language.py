"""`language.realize` — both slot conventions, and the traps in accepting both.

This module had no test coverage at all when B1 found that the two halves of the
being write incompatible slot syntax into the same `pattern:` namespace. These
pin the bridge in both directions so it cannot silently go one-way again.
"""

import pytest

from mercy_v4 import language
from mercy_v4.agent import Agent
from mercy_v4.store import BeliefStore
from mercy_v4.subject import SELF


def test_speaking_side_frame_realizes():
    """The `{value}` convention `frame_from_turn` emits. Unchanged behaviour."""
    assert language.realize("i have lived in {value}", "city", "porto") == \
        "i have lived in porto"


def test_key_slot_still_realizes():
    assert language.realize("my {key} is {value}", "city", "porto") == \
        "my city is porto"


def test_comprehension_side_frame_realizes():
    """The bare-`x` convention `agent.learn_pattern` stores.

    Before the bridge was made two-way this returned the frame verbatim, so every
    rule induced from a conversational failure was unspeakable.
    """
    assert language.realize("i've lived in x", "city", "porto") == \
        "i've lived in porto"


def test_bare_x_substitution_is_token_level_not_character_level():
    """`x` inside a word is content, not a slot.

    Replacing the character would turn `i fix things in x` into
    `i fiporto things in porto`.
    """
    assert language.realize("i fix things in x", "place", "porto") == \
        "i fix things in porto"


def test_value_slot_present_means_bare_x_is_content():
    """A frame is in ONE convention. `{value}` present marks a speaking-side
    frame, so a bare `x` in it must survive as the word it is."""
    assert language.realize("i take vitamin x in {value}", "month", "may") == \
        "i take vitamin x in may"


def test_a_value_containing_x_is_substituted_once():
    """`re.sub` does not rescan its own replacement."""
    assert language.realize("i live in x", "city", "x city") == "i live in x city"


def test_frame_without_any_slot_is_returned_unchanged():
    assert language.realize("i am tired", "mood", "tired") == "i am tired"


def test_a_rule_induced_from_a_failure_can_be_spoken():
    """End to end, and the reason this module exists.

    The being fails on a sentence, the speaker rephrases, a rule is induced --
    and that rule is then usable to SAY something, which is the whole
    bidirectional claim.
    """
    a = Agent(BeliefStore(capacity=512), hint=False, speaker="roy")
    a.handle("i've lived in porto")
    induced = (a.handle("my city is porto").ops or {}).get("induced")
    assert induced == "i've lived in x"

    said = language.speak(a.store, "city", "lisbon", subject=SELF,
                          reinforce=False)
    assert said == "i've lived in lisbon"
    assert "x" not in said.split()


def test_what_mercy_says_it_can_hear_back():
    """Roundtrip: a construction used to speak parses back to the same pair.

    A frame that says something the being cannot re-understand is not a
    construction, it is noise -- and this is the check that separates them
    without a model, a judge or an annotator.
    """
    a = Agent(BeliefStore(capacity=512), hint=False, speaker="roy")
    a.handle("i've lived in porto")
    a.handle("my city is porto")

    said = language.speak(a.store, "city", "lisbon", subject=SELF,
                          reinforce=False)

    listener = Agent(BeliefStore(capacity=512), hint=False, speaker="roy")
    listener.learn_pattern("i've lived in x", "city", provenance="taught")
    ops = listener.handle(said).ops or {}
    assert ops.get("key") == "city"
    assert ops.get("value") == "lisbon"
