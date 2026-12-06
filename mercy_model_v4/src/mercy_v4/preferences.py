"""What this partner wants Mercy to STOP doing — heard, kept, and acted on.

THE CHANNEL v4 LOST. `Mercyv3/components/identity.py` (the LSE line) carried
`update_pi_self(action, amount)`, documented as *"used when human says 'you should do
more X'"*, and `update_capability` for its own competence. v4 kept `preference` only as
a KEY FOR FACTS ABOUT THE SPEAKER — "i love jazz" -> `preference = jazz` — and has no
way at all to hold a preference about its OWN behaviour.

MEASURED, on the 400-turn live 31B run:

    400  turns
    199  (50%) discarded as "meta"
     78  (20%) are behavioural directives aimed at Mercy
     43  of those 78 fall inside the discard

        "you're being werid. you just want me to tell you stuff then"
        "you're seriously just going to keep doing that"
        "maybe you're just not lerning. what do you think"

A fifth of everything this partner said was instruction about how to behave, and the
filter threw away more than half of it. That is the sparse feedback LSE's core claim
rested on, arriving unprompted, and being deleted.

WHY THE BELIEF STORE IS A BETTER HOME THAN LSE'S GRADIENT. Stored as `prefers:<act> =
less`, subject SELF, a preference gets the whole core: saying it twice REINFORCES
(`(f, c)` is the strength of the wish, with no learning rate to tune), the opposite
instruction CONTRADICTS and is resolved rather than averaged, it PERSISTS, and it
decays if never repeated. NAL revision is the gradient.

NOT A FACT ABOUT THE SPEAKER. `prefers:explaining = less` is subject SELF, like
`pattern:` and `cue:`: it describes how Mercy should conduct itself, which is Mercy's
business, not a claim about the person.
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

#: The behaviours Mercy can actually change. Deliberately short: a preference that
#: nothing reads is theatre, so nothing is listed here that the agent cannot act on.
EXPLAINING = "explaining"     # the format hint / manual ladder
ASKING = "asking"             # inquiry questions
REPEATING = "repeating"       # emitting the same reply again
TALKING = "talking"           # saying anything at all

BEHAVIOURS = (EXPLAINING, ASKING, REPEATING, TALKING)

# THE RULES BELOW WERE REWRITTEN AFTER MEASURING. The first version was written
# against sentences the author invented and fired on 1 of 400 real live turns: it
# required "stop" to be followed by an object ("stop explaining"), and this partner
# almost never supplies one. What it actually says:
#
#     "just stop. seriously."        "stop it. just stop."      bare, no object
#     "you're doing it again"        "still doing it"           no verb at all
#     "i think you're stuck in a loop"
#     "i'm literally just gonna stop talking to you"            disengagement
#
# NOT COVERED, deliberately: capability complaints — "you're broken", "you're a
# brick", "maybe you're just not lerning". They are assessments, not instructions,
# and there is no behaviour to toggle in response. The LSE line held these in
# `update_capability`; nothing here reads them, so recording them would be theatre.

#: Each entry: (behaviour, direction, pattern). Ordered — the first match wins, so the
#: specific complaints precede the general ones.
_RULES: List[Tuple[str, str, "re.Pattern"]] = [
    (EXPLAINING, "less", re.compile(
        r"\b(stop|don'?t|quit|no more|enough (of|with))\b[^.!?]{0,24}"
        r"\b(explain|explaining|lectur|manual|menu|help ?menu|instructions?)\b", re.I)),
    (EXPLAINING, "less", re.compile(
        r"\b(don'?t|stop)\b[^.!?]{0,20}\btell(ing)? me how\b", re.I)),
    (ASKING, "less", re.compile(
        r"\b(stop|don'?t|quit|no more|enough (of|with))\b[^.!?]{0,24}"
        r"\b(ask|asking|question|questions|interrogat)\b", re.I)),
    (REPEATING, "less", re.compile(
        r"\b(you|u)\b[^.!?]{0,16}\b(keep|keeps|just kept|always)\b[^.!?]{0,20}"
        r"\b(say|saying|repeat|repeating|doing that|do that)\b", re.I)),
    (REPEATING, "less", re.compile(
        r"\b(stop|don'?t|quit)\b[^.!?]{0,20}\brepeat(ing)?\b"
        r"|\bwe'?re (just )?(looping|going in circles)\b"
        r"|\b(you|u) said that already\b|\byou already (said|told)\b", re.I)),
    # No verb, no object — the commonest real shape.
    (REPEATING, "less", re.compile(
        r"\b(you'?re|u r|your)\b[^.!?]{0,20}\b(doing it again|stuck in a loop|"
        r"in a loop|looping)\b"
        r"|\bstill doing it\b|\bdoing it again\b|\bsame (thing|answer) again\b"
        r"|\b(you|u)\b[^.!?]{0,20}\bkeep (doing|saying) that\b", re.I)),
    # BARE stop. "just stop. seriously." names nothing, so it cannot be read as a
    # wish about one behaviour — it is a request for silence, and the honest
    # response is to stop producing turns rather than to guess which habit is meant.
    #
    # 2026-09-22 LP.cloud correction: an explicit ACTION-object ("stop doing that",
    # "stop saying that") is not a request for silence — on the live pilot it was
    # aimed at the template and Mercy went quiet for turns, then could not finish
    # the binding it was owed. Only silence-shaped phrasings route to TALKING.
    (REPEATING, "less", re.compile(
        r"\bstop (doing|saying)( that| with that| it)?\b"
        r"|\bstop with the [a-z ]+\b", re.I)),
    (TALKING, "less", re.compile(
        r"^\W*(just |seriously[,. ]+|please )*stop( it| talking)?\W*$"
        r"|\bstop talking\b|\bshut up\b"
        r"|\b(gonna|going to|will) stop talking to you\b"
        r"|\bi'?m done (talking|with this)\b", re.I)),
    (EXPLAINING, "more", re.compile(
        r"\b(explain|tell me) (it |that )?(again|more|properly)\b"
        r"|\bhow (do|should) i (say|phrase|put) (it|that)\b", re.I)),
    (ASKING, "more", re.compile(
        r"\b(ask|ask me) (me )?(more|something|anything)\b", re.I)),
]


def read(text: str) -> Optional[Tuple[str, str]]:
    """(behaviour, "less"|"more") this utterance instructs, or None.

    One per turn, first match wins. Returning a single instruction rather than a list
    keeps a long frustrated sentence from registering as three separate wishes and
    tripling the evidence for what the speaker said once.

    LP1 correction (2026-09-22): an instruction with a first-person subject and no
    second-person anchor ("i need to stop repeating the phrase") is the speaker
    talking about THEMSELVES.

    2026-09-23 narrowing after the register pushback: the broad first-person-only
    guard blocked 39 of 164 live directive hits (23.8%), nearly all of them
    legitimate mixed-person complaints ("i think we're just looping"). The ONLY
    measured defect shape was self-planning ("i need to stop", "i'm going to stop"),
    so the guard now matches ONLY that shape.
    """
    t = " ".join((text or "").split())
    if not t:
        return None
    low = t.lower()
    self_directed = bool(re.search(
        r"\bi (?:need|have|want|meant|am going to|i'm going to|'m gonna|gonna)"
        r" to (?:stop|quit|start|change)\b", low))
    for behaviour, direction, pat in _RULES:
        if pat.search(t):
            if (self_directed and direction == "less"
                    and behaviour in (EXPLAINING, ASKING, REPEATING)):
                continue
            return (behaviour, direction)
    return None


#: Said back when an instruction lands, so the speaker can see it was taken. The live
#: partner asked twice ("don't explain the manual", "stop with the help menu") and got
#: the manual again both times, which is the whole reason this module exists.
_ACK = {
    (EXPLAINING, "less"): "Alright — I'll stop explaining the format.",
    (ASKING, "less"): "Understood — I'll stop asking and just listen.",
    (REPEATING, "less"): "Fair — I'll stop repeating myself.",
    (TALKING, "less"): "Okay. I'll be quiet.",
    (EXPLAINING, "more"): "Alright — I'll say more about how I take things in.",
    (ASKING, "more"): "Alright — I'll ask more often.",
}


def acknowledge(behaviour: str, direction: str) -> str:
    return _ACK.get((behaviour, direction),
                    "Noted — I'll change how I'm doing that.")


__all__ = ["read", "acknowledge", "BEHAVIOURS",
           "EXPLAINING", "ASKING", "REPEATING"]
