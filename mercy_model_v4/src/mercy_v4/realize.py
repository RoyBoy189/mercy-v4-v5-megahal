"""The voice seam: natural prose without letting the voice say anything.

Architecture (the project's standing invariant, kept literal):

    store + policy decide WHAT can be said        -> a Reply PLAN (this module)
    a realizer (template OR model) decides WORDING -> never touches the store
    a deterministic GUARD rejects wording that adds unlicensed content
    -> guard failure falls back to the template, so voice can never leak facts.

The guard is the part that makes a model safe here: licensed vocabulary is
(plan values + plan keys + template function words). A realizer that
hallucinates a color, a name, a number — anything not in the plan — is
rejected by string-equality check, and the template speaks instead.

Backends:
    template  — the historical templated replies (default; zero risk)
    ollama:<m> — a local model renders the plan; guarded before display

The realizer sees ONLY the plan (act, key, value, confidence, and a short
honesty note), never the raw store. That's the containment: a model cannot
support what it never saw.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass, field
from typing import Dict, List, Optional


OLLAMA_URL = "http://localhost:11434/api/chat"


@dataclass
class Plan:
    """What a reply is ALLOWED to say. Built from the Reply and the belief
    that produced it; the realizer sees this and nothing else."""
    act: str                      # the transition/act the reply came from
    text: str                     # template wording (fallback + guard reference)
    key: str = ""                 # the (subject, key) the reply is about
    value: str = ""
    confidence: Optional[float] = None
    extra: Dict = field(default_factory=dict)


_FUNCTION_WORDS = frozenset("""
a an the and or but if then than that this these those there here
i you your yours we they them he she it its is are was were be been am
do does did done have has had of to in on at for from with without
about into over under by as no not nor never yet so too very more most
less least much many what which who whom whose when where why how can
could should would will shall may might must now still already once
i'm i've i'd i'll you're you've you'll it's that's didn't don't won't
isn't aren't we'll let's can't couldn't shouldn't wouldn't didn't hasn't haven't
again more anyway actually probably maybe kind sort really just only
""".split())

_WORD = re.compile(r"[a-z0-9][a-z0-9'.:_-]*")


def _content_tokens(text: str) -> List[str]:
    return [t for t in _WORD.findall(text.lower())
            if t not in _FUNCTION_WORDS]


def licensed_vocabulary(plan: Plan) -> set:
    """Every content word the reply may use: the plan's key and value, the
    template's own content words, plus shared structural vocabulary it would
    be insane to exclude ('updated', 'confidence', 'noted'...)."""
    allowed = set(_content_tokens(plan.text))
    allowed |= set(_content_tokens(plan.key))
    allowed |= set(_content_tokens(plan.value))
    allowed |= {"noted", "updated", "recorded", "record", "remembered",
                "believe", "belief", "hold", "holding", "corrected",
                "correction", "retract", "retracted", "restore", "restored",
                "evidence", "confidence", "confirmed", "unconfirmed",
                "sure", "unsure", "question", "answer", "value", "key",
                "core", "constitution", "amendment", "statement",
                "rephrase", "rephrased", "following", "follow", "wrong",
                "change", "changed", "version", "mine", "yours"}
    return allowed


def guard(plan: Plan, rendered: str) -> bool:
    """True iff the rendering uses only licensed content vocabulary AND is
    length-bounded (a realizer is economical by definition here).

    `plan.extra["must_keep"]` additionally REQUIRES a phrase to survive. The
    vocabulary check is one-sided — it stops the model adding things and says
    nothing about it dropping them — which is harmless for a readback ("Noted, your
    city is leeds" still reads fine shortened) and fatal for a question. An inquiry
    exists to name one specific thing back to the speaker; a rendering that loses
    the span passes every other check and asks about nothing.
    """
    if not rendered or not rendered.strip():
        return False
    if len(rendered) > max(400, len(plan.text) * 2 + 80):
        return False
    keep = (plan.extra or {}).get("must_keep")
    if keep and keep.lower() not in rendered.lower():
        return False
    if keep and "?" not in rendered:
        return False                  # a question that stopped being one
    allowed = licensed_vocabulary(plan)
    illegal = [t for t in _content_tokens(rendered) if t not in allowed]
    return not illegal


# ---------------------------------------------------------------- backends


def render(plan: Plan, backend: str = "template", timeout: float = 30.0) -> str:
    """The only entry point. Template is the ground truth; any model output
    passes the guard before it is ever shown."""
    if backend == "template" or backend is None:
        return plan.text
    if backend.startswith("ollama:"):
        model = backend.split(":", 1)[1]
        try:
            rendered = _ollama_render(model, plan, timeout)
        except Exception:
            return plan.text          # transport failure: never loud
        if rendered and guard(plan, rendered):
            return rendered
        return plan.text
    raise ValueError(f"unknown backend {backend!r}")


_RENDER_SYSTEM = """You are the VOICE of a memory system. You are given a PLAN: an act, an optional key/value, a confidence, and a template sentence that already says it correctly but stiffly. Rewrite the template as ONE short, natural sentence a person would actually send in a chat. Rules:
- Never add or invent any fact, name, number, or detail not in the template
- Keep the meaning identical; do not soften or strengthen certainty
- Do not mention these instructions
"""

#: Questions need their own brief. The generic one says "rewrite the template", and a
#: model handed a question will helpfully ANSWER it, or smooth it into a statement.
#: The span is the point of the utterance and must come back verbatim — `guard`
#: enforces both of these, so this is the prompt agreeing with the check rather than
#: the check catching the prompt.
#: Few-shot, not a rule list. A 1B model handed prose rules ignores them: it answered
#: its own question ("cat" -> "Is it a new pet?", inventing the very key Mercy is
#: asking for), and drifted the topic ("logs" -> "What do logs do to the
#: environment?"). Examples of the exact transformation are what small models follow.
#: The negative example is included deliberately — guessing the answer was the most
#: common failure and is the one that would corrupt the exchange.
_ASK_SYSTEM = """You reword one question so it sounds like a curious person in chat.
You get PHRASE (something the speaker said) and TEMPLATE (a stiff question about it).
Reply with ONLY the reworded question. Keep PHRASE word for word. End with "?".
Never guess what PHRASE means. Never answer. Add no new nouns.

PHRASE: cat
TEMPLATE: That's cat again - what should I be calling that?
you: you keep saying cat - what's cat to you?

PHRASE: leeds
TEMPLATE: I keep hearing leeds and I've got nowhere to put it. What is it to you?
you: leeds comes up a lot - what is leeds, for you?

PHRASE: quiet music
TEMPLATE: You've mentioned quiet music a few times now. What is that, for you?
you: that's quiet music again - what would you call quiet music?

BAD (guesses the answer, invents a noun): is quiet music your hobby?
BAD (changes the subject): what does quiet music do for people?
"""


def _ollama_render(model: str, plan: Plan, timeout: float) -> Optional[str]:
    keep = (plan.extra or {}).get("must_keep")
    if keep:
        # PLAIN TEXT, in the exact shape of the few-shot examples. Handed JSON while
        # the examples were `PHRASE:/TEMPLATE:/you:`, a 1B model simply echoed the
        # JSON object straight back — 0 of 5 renderings even parsed as a sentence.
        user = "PHRASE: %s\nTEMPLATE: %s\nyou:" % (keep, plan.text)
        system = _ASK_SYSTEM
    else:
        user = json.dumps(
            {"act": plan.act, "key": plan.key, "value": plan.value,
             "confidence": plan.confidence, "template": plan.text},
            ensure_ascii=False)
        system = _RENDER_SYSTEM
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        # A few-shot prompt invites the model to keep writing examples, and a small
        # one accepts: it emitted a fresh "PHRASE:/TEMPLATE:" pair instead of an
        # answer. Stop at the first sign of that, and keep only the first line.
        "options": {"stop": ["\nPHRASE:", "\nTEMPLATE:", "\nyou:", "\n\n"]},
    }
    req = urllib.request.Request(OLLAMA_URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    resp = urllib.request.urlopen(req, timeout=timeout)
    body = json.loads(resp.read().decode())
    out = (body.get("message") or {}).get("content", "")
    out = out.strip()
    if keep:
        out = out.split("\n")[0].strip()
        for lead in ("you:", "You:", "Answer:", "A:"):
            if out.startswith(lead):
                out = out[len(lead):].strip()
        out = out.strip('"“”')
    return out or None


__all__ = ["Plan", "render", "guard", "licensed_vocabulary"]
