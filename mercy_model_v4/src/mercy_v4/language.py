"""The language loop — acquiring phrasings, and choosing one to speak with.

The store already knows how to *hold* language: a taught phrasing is an ordinary
belief, so it is revised on reuse, restored when a bad one that displaced it is
retracted, forgotten when unused, and (since v3) budgeted separately so it can
never evict knowledge. What was missing is the loop that feeds it — where new
phrasings come from, and which one gets used.

    acquire   frame_from_turn(text, key, value)   an utterance -> a reusable frame
    hold      learn(store, surface, key)          written as a `pattern:` belief
    select    choose_frame(store, key)            which phrasing to speak with

**Acquisition is inversion.** A turn the parser understood is already a
(surface, key, value) triple; blanking the value — and the key where it appears —
turns it into a frame that generates:

    "i'm really into injera"  +  observe(favorite food, injera)
        -> "i'm really into {value}"        [key: favorite food]
        -> for (favorite food = ramen): "i'm really into ramen"

That is `experiments/generator/frames.py`'s corpus harvest applied live, which is
why the same slot vocabulary is used: a frame learned in conversation and one
harvested from the corpus are the same object.

**Selection samples; it does not maximise.** Frames for one target are separate
beliefs under distinct `pattern:<surface>` keys, so the single-active invariant
never forces a winner — variety is possible. But *reinforcement* still pushes
toward monoculture: speaking with a frame revises it upward, which raises its
expectation, which makes it likelier to be chosen again. Sampling proportional to
expectation keeps the tail alive where `argmax` would collapse to one phrasing per
target on the first turn. `mode="argmax"` exists to be the control that collapses.
"""

from __future__ import annotations

import random
import re
from typing import List, Optional, Sequence, Tuple

from . import view
from .beliefs import Belief
from .store import BeliefStore
from .subject import SELF

FRAME_PREFIX = "pattern:"
VALUE_SLOT = "{value}"
KEY_SLOT = "{key}"

#: The prefixes a caller passes to `BeliefStore(language_prefixes=...)` so these
#: beliefs are budgeted apart from knowledge. Exported so callers do not have to
#: rediscover the convention.
LANGUAGE_PREFIXES: Tuple[str, ...] = ("pattern:", "say:")

#: Imitated phrasings enter at `taught` trust (weight x0.5), not `input`. A frame
#: picked up by watching is the being's own competence, held more loosely than a
#: fact it was told — the same discount `agent.learn_pattern` uses. Deliberately
#: NOT a new provenance class: adding one without a measurement to justify its
#: weight would be inventing a number.
PROVENANCE = "taught"
DEFAULT_WEIGHT = 3.0


def _blank(text: str, needle: str, slot: str) -> Optional[str]:
    """Replace `needle` with `slot` on a word boundary, once."""
    if not needle:
        return None
    m = re.search(rf"(?<![a-z0-9]){re.escape(needle.lower())}(?![a-z0-9])",
                  text.lower())
    if not m:
        return None
    return text[:m.start()] + slot + text[m.end():]


def frame_from_turn(text: str, key: str, value: str) -> Optional[str]:
    """Invert an understood turn into a frame, or None if it does not invert.

    Returns None when the value does not appear literally in the surface — an
    ellipsis ("make it teal" with the key in focus) carries no reusable phrasing
    for that key, and inventing one would put words in the speaker's mouth.
    """
    text = (text or "").strip().lower()
    if not text or not value:
        return None
    framed = _blank(text, str(value).lower(), VALUE_SLOT)
    if framed is None:
        return None
    if key:                      # generalise over the key too, where it is named
        wider = _blank(framed, str(key).lower(), KEY_SLOT)
        if wider is not None:
            return wider
    return framed


def learn(store: BeliefStore, surface: str, key: str, *,
          subject: str = SELF, weight: float = DEFAULT_WEIGHT) -> str:
    """Hold a frame as a belief. Re-learning the same one reinforces it."""
    transition, _delta = store.observe(FRAME_PREFIX + surface, key, weight,
                                       provenance=PROVENANCE, subject=subject)
    return transition


def frames_for(store: BeliefStore, key: str,
               subject: str = SELF) -> List[Belief]:
    """Every live frame that generates this target key."""
    return [b for b in view.beliefs_about(store, subject)
            if b.key.startswith(FRAME_PREFIX) and b.value == key
            and b.is_live()]


def choose_frame(store: BeliefStore, key: str, *, subject: str = SELF,
                 rng: Optional[random.Random] = None,
                 mode: str = "sample") -> Optional[Belief]:
    """Pick a frame to speak this target with.

    `sample` draws proportional to expectation, so a well-worn phrasing is
    likelier but a rarely-used one still surfaces. `argmax` always takes the
    strongest — the control arm, which should collapse to a single phrasing.
    """
    candidates = frames_for(store, key, subject)
    if not candidates:
        return None
    if mode == "argmax":
        return max(candidates, key=lambda b: b.truth.expectation())
    rng = rng or random.Random()
    if mode == "priority":
        # Weight by priority rather than expectation. MEASURED, and it does NOT
        # solve the collapse — recorded here because the failure is informative.
        #
        # The reasoning was: expectation is monotonic (a used frame rises forever,
        # an unused rival never falls), whereas priority decays, floors, and snaps
        # back on reuse — the dynamics GGA's scar system had to build on purpose.
        # Over 6 rounds it looked like a fix: drift -0.202 vs -0.330.
        #
        # Over 18 rounds both arms converge to the same floor (3.782 vs 3.773) and
        # priority's total drift is marginally WORSE. The reason is that
        # `evidence_floor = confidence * EVIDENCE_FLOOR_K` is ITSELF monotonic, so
        # a used frame's floor keeps rising and decay cannot win against a rising
        # floor. The monotonic quantity leaks into priority through the floor.
        #
        # The transferable GGA mechanism is therefore not the decay (mercy has
        # decay) but the CAP: `ScarState.max_intensity = 0.8` bounds how strong a
        # habit can get. Nothing here bounds the attractor. Retained as a
        # measured-inferior arm, not a recommendation.
        weights = [max(b.priority, 1e-6) for b in candidates]
    else:
        weights = [b.truth.expectation() for b in candidates]
    total = sum(weights)
    if total <= 0:
        return rng.choice(candidates)
    r = rng.random() * total
    upto = 0.0
    for b, w in zip(candidates, weights):
        upto += w
        if upto >= r:
            return b
    return candidates[-1]


#: The comprehension side's slot marker. `agent._induce_from_unparsed` rewrites
#: `{value}` to a bare `x` because `perception.try_learned` splits on that token,
#: and nothing ever translated back — so every rule the being induced from a real
#: conversational failure was stored under this module's own `pattern:` prefix
#: and was then unspeakable, because `realize` only knew `{value}`. Measured
#: 2026-09-12: 0 of 39 induced rules could be realized (`experiments/
#: bidirectional`, B1 BEFORE control). This is the reverse half of the bridge
#: `agent.py` documents as one-way.
BARE_SLOT = re.compile(r"(?<![\w'])x(?![\w'])")


def realize(frame_surface: str, key: str, value: str) -> str:
    """Fill a frame. Only the slots are substituted — nothing else can enter,
    which is what makes a frame-realized reply faithful by construction.

    Both slot conventions are accepted, because both halves of this being write
    frames into the same `pattern:` namespace:

        `i have lived in {value}`   this module's, via `frame_from_turn`
        `i have lived in x`         the parser's, via `agent.learn_pattern`

    A frame is in ONE convention or the other, never both, so `{value}` present
    is the disambiguator: it marks a speaking-side frame, and a bare `x` in it is
    content (`i take vitamin x daily`) rather than a slot. Substitution is
    token-level for the same reason — replacing the character would corrupt every
    frame containing an x.
    """
    if VALUE_SLOT in frame_surface or KEY_SLOT in frame_surface:
        return (frame_surface.replace(VALUE_SLOT, str(value))
                             .replace(KEY_SLOT, str(key)))
    # `re.sub` does not rescan what it inserts, so a value that itself contains a
    # bare `x` is substituted once and left alone.
    return BARE_SLOT.sub(lambda _m: str(value), frame_surface)


def speak(store: BeliefStore, key: str, value: str, *, subject: str = SELF,
          rng: Optional[random.Random] = None,
          mode: str = "sample", reinforce: bool = True) -> Optional[str]:
    """Choose a frame, realize it, and (by default) reinforce what was used.

    The reinforcement is the loop: speaking with a phrasing is evidence for it,
    which raises its priority floor and so protects it from forgetting. That is
    what makes retention track USE rather than recency (prereg L5).
    """
    b = choose_frame(store, key, subject=subject, rng=rng, mode=mode)
    if b is None:
        return None
    surface = b.key[len(FRAME_PREFIX):]
    if reinforce:
        learn(store, surface, key, subject=subject)
    return realize(surface, key, value)


__all__ = ["FRAME_PREFIX", "VALUE_SLOT", "KEY_SLOT", "LANGUAGE_PREFIXES",
           "frame_from_turn", "learn", "frames_for", "choose_frame",
           "realize", "speak"]
