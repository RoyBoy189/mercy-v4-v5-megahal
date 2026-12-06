"""Generate an abstention that ASKS about what was heard.

Replaces the two `"I don't follow."` returns in `agent.py`. Those were measured on a
400-turn live run against a capable partner: **one string, 376 times in 400 turns**,
zero propositions accepted, and the partner spent the conversation trying to diagnose
Mercy instead of talking about itself (`experiments/frontier/STATE_BACKLOG.md`).

WHY A QUESTION, AND WHY THIS QUESTION. In that same run the ONE utterance that named
specific content back to the partner got an immediate substantive answer:

    MERCY  ...you keep mentioning 'anymore', 'logs' and 'anaylzer'...
    THEM   logs are just the experiment outputs i spend all day reading. the
           analyzer is part of the system i'm building. why are you asking

Content-free apologies ("I'm lost", "say it another way") got nothing, across hundreds
of turns. Naming what you caught is the whole difference.

ASK FOR THE BINDING, NOT THE DEFINITION. That answer was still unusable, because
"what is each one?" requests a DEFINITION (`logs are just the experiment outputs...`)
and Mercy cannot represent definitions. It has a (subject, key, value) store, so the
question it needs answered is which KEY a value belongs under. "What should I file that
under?" invites "my work", which binds. This is the correction filed as Amendment 5.

THE EXTRACTOR IS DELIBERATELY DUMB and is the one from the fragment line
(`experiments/fragments/f1_f3_candidates.py`), plus the two filters measured on the
live corpora this week:

  * REFERENTIALITY -- a span must follow a determiner or preposition. Measured
    separation is near-binary: real items 57-100% (`leeds` 100/94, `cat` 100/100,
    `coffee` 57), discourse junk 0-25% (`anyway` 0, `instead` 0/1, `next` 0).
  * EDGE STOP WORDS -- `candidates()` slides a window, so it emits `leeds probably`
    beside `leeds`. The clean span is already in the list.

A first-person filter was tested and REJECTED: `looping` 31/31, `we're` 33/33 scored
high while the real `cat` scored 1/6.

NO MODEL. No network. Deterministic: same text and same state give the same question,
because the frozen corpus gates and 709 tests depend on it.
"""
from __future__ import annotations

import re
from typing import List, Optional

from . import perception

#: Closed-class residue the dumb extractor leaves behind. The discourse adverbs were
#: added after a live blurt read "you keep mentioning 'anymore', 'logs' and 'anaylzer'":
#: none of the real items ever measured (leeds, cat, coffee, bus, tea, roaster, home,
#: logs, ollama, work) is a discourse adverb, so this cannot cost one.
_STOP = {
    "probably", "thats", "that", "dont", "don", "know", "something", "some", "worry",
    "wasnt", "matter", "really", "actually", "right", "okay", "sure", "mean", "said",
    "tell", "told", "want", "need", "give", "take", "make", "look", "keep", "let",
    "put", "come", "went", "lets", "move", "drop", "whatever", "stuff", "thing",
    "help", "all", "now", "here", "there", "back", "done", "whats", "lyk", "u", "ur",
    "im", "ive", "its", "youre", "cant", "wont", "isnt", "just", "yeah", "one",
    "instead", "anyway", "anymore", "then", "next", "also", "still", "again",
    "mostly", "usually", "ever", "never", "quite", "pretty", "kinda", "sorta",
    "maybe", "sort", "kind", "bit", "much", "many", "little", "everything",
    # Light verbs and their gerunds. A span question about "getting" names nothing,
    # and it preempted a ladder rung that would have named the live topic.
    "getting", "having", "doing", "saying", "trying", "putting", "coming",
    "making", "taking", "giving", "looking", "asking", "telling", "seeing",
    "wanting", "needing", "talking", "working",
    # Temporal adjuncts. These ride along on almost every sentence about a routine
    # ("i grab coffee ... every morning") and the sentence-final preference grabs
    # them over the actual object, which stored `drink = morning`. They were also the
    # junk in the live blurts: `time` 5, `days` 4. Note this filters VALUES only --
    # "my day is reading logs" still binds, because the key path does not use this.
    "morning", "mornings", "afternoon", "evening", "evenings", "night",
    "nights", "tonight", "today", "tomorrow", "yesterday", "day", "days",
    "week", "weeks", "weekend", "month", "months", "year", "years",
    "time", "times", "moment", "while", "hour", "hours", "minute", "minutes",
}

#: The same closed class the fragment extractor uses to bound a span.
_EDGE = {
    "i", "you", "me", "my", "your", "it", "this", "that", "we", "they",
    "am", "is", "are", "was", "were", "be", "been", "do", "does", "did",
    "have", "has", "had", "can", "could", "will", "would", "should",
    "a", "an", "the", "of", "in", "on", "at", "to", "for", "with", "from",
    "by", "about", "as", "and", "or", "but", "so", "if", "not", "no",
    "what", "who", "how", "why", "when", "where", "get", "got", "go",
    "going", "think", "guess", "like", "into", "very", "lot", "more", "most",
    # Apostrophe-less contractions. The tokenizer splits on [a-z0-9']+ and these
    # arrive bare from speakers who drop apostrophes, so "the analyzer is part of
    # the system im building" yielded the span `system im building`. A value does
    # not contain "im".
    "im", "ive", "id", "ill", "youre", "theyre", "weve", "thats", "dont",
    "doesnt", "didnt", "cant", "wont", "isnt", "arent", "wasnt", "werent",
    "theres", "its", "hes", "shes", "whats", "lets", "part",
}

_CONTRACTION = re.compile(
    r"^(that|you|don|wasn|isn|doesn|didn|u|i|it)('|\s)?(s|re|t|r|m|ve)?$", re.I)

#: The partner talking about the INTERACTION rather than its world. Kept out of the
#: question: asking "what is 'looping' to you?" of someone complaining that Mercy is
#: looping is the failure mode that earned "you're being werid" on the live run.
_META = re.compile(
    r"\b(you|your|ur|u r|loop|looping|drop|move on|listen|manual|menu|point|"
    r"glitch|broken|werid|weird|repeat|repeating|stuck)\b", re.I)

_DETPREP = (r"(?:the|a|an|my|your|this|that|some|more|another|"
            r"in|at|to|from|with|of|about|on|near|by)")

_WORD = re.compile(r"[a-z0-9']+")


def _spans(text: str, max_words: int = 3) -> List[str]:
    """Content spans that could be a value. Dumb on purpose -- the fragment line's
    extractor, unchanged, longest first so `coffee roaster` beats `coffee`."""
    toks = _WORD.findall((text or "").lower())
    out, seen = [], set()
    for n in range(max_words, 0, -1):
        for i in range(len(toks) - n + 1):
            span = toks[i:i + n]
            # No function word ANYWHERE, not merely at the ends. Checking only the
            # ends let a span run straight through a copula: "the analyzer is part
            # of the system" yielded `analyzer is part`, which then got stored as a
            # value. A value does not contain "is".
            if any(w in _EDGE for w in span):
                continue
            s = " ".join(span)
            if s not in seen and perception.resolvable_value(s):
                seen.add(s)
                out.append(s)
    return out


def _referential(text: str, span: str) -> bool:
    """Does this span NAME something? Measured proxy: it follows a determiner or a
    preposition. Real items 57-100%, discourse junk 0-25%."""
    return bool(re.search(r"\b%s\s+%s\b" % (_DETPREP, re.escape(span)),
                          text or "", re.I))


#: How many DIFFERENT things someone has to say a thing in before Mercy asks about
#: it. Asking the instant a span appears is interrogation, not curiosity: it produces
#: a question on every single miss, which reads as a form even when the wording is
#: good. Letting it recur first also earns the phrasing -- "you keep mentioning logs"
#: is a natural sentence and, at 2+, a true one.
#:
#: Two, not more. Live cluster-distinct counts for real content ran `cat` 3,
#: `leeds` 4-8, `work` 11 over 200 turns, so 3 is reachable but slow and a short
#: conversation would never ask anything.
STEEP_AT = 2


def steep(text: str, seen: dict, already_asked=()) -> Optional[str]:
    """Note what was heard; return a span ONLY once it has steeped.

    `seen` maps span -> set of the utterances it turned up in, and is owned by the
    session. Distinct utterances rather than raw occurrences: a span repeated inside
    one sentence that the speaker repeats is evidence they are stuck, not evidence
    the thing matters (measured -- a live blurt fired on three spans from a single
    sentence said ten times).
    """
    ranked = candidates(text, already_asked)
    if not ranked:
        return None
    # Note EVERY clean span, ask about whichever has steeped. Noting only the single
    # best span per turn does not work: the best span differs from utterance to
    # utterance, so the same thing is rarely picked twice and nothing ever reaches
    # the threshold. Live, "theres a cat..." noted `keyboard` and "the cat knocked my
    # coffee over" noted `coffee`, so `cat` — said twice, plainly the subject —
    # steeped to nothing.
    norm = " ".join((text or "").lower().split())
    for s in ranked:
        seen.setdefault(s, set()).add(norm)
    for s in ranked:                       # ranked order = the tier preference
        if len(seen[s]) >= STEEP_AT:
            return s
    return None


# --- the residue heap (Move B) ----------------------------------------------
# `experiments/residue_bank/MOVE_B_RESULT_20260919.md`: rank the partner's own
# vocabulary by how often they say it. Measured as a DAY-0 LEAD indicator — targets
# reach the top-20 on day 0 in 5 of 6 seed cells, while the store does not reach its
# final precision until day 2-5 — and it tracks conversational reality rather than the
# script: when one partner pivoted from `leeds` to `york`, the heap followed exactly.
#
# The heap and the store hold DIFFERENT things. The heap's early leaders include
# `quiet`, `music`, `juniper`, `gardening`, `coffee`, `cat` — values the store never
# holds in those cells — while the store's hits come from grammar the heap does not
# need. Complementary, not redundant.
#
# WHY IT IS WIRED HERE. Move B named three blind spots, and this module answers two:
#
#   "meta-flooding kills mirror runs ... a discourse-stoplist would help, but that
#    starts to look like hand-tuning a detector; kept as a documented weakness"
#        -> `_META` drops those turns whole, and `_STOP` + referentiality drop the
#           residue. Measured, not hand-picked: `instead` 0-1% referential, `next` 0%,
#           `leave` 0%, against real items at 57-100%.
#
#   "The heap hands you VALUES, never keys."
#        -> that is exactly what the inquiry loop is for: it takes a value and asks
#           the speaker which key it belongs under.
#
# Blind spot 1 — singletons never rank — is NOT answered and is shared: `STEEP_AT`
# has the same floor by construction.


def note(text: str, heap: dict) -> None:
    """Add a turn's content tokens to the heap. EVERY turn, not only the missed ones.

    Mercy's own span accumulator only ever ran on abstentions, so everything said in
    a turn it understood was invisible to curiosity. Move B counted all partner
    speech, and its day-0 lead depends on that.
    """
    if _META.search((text or "").lower()):
        return                            # frustration is not fauna (blind spot 2)
    for t in _WORD.findall((text or "").lower()):
        if len(t) < 3 or t in _STOP or t in _EDGE or not t.isalpha():
            continue
        heap[t] = heap.get(t, 0) + 1


def top_unknown(heap: dict, known=(), asked=(), floor: int = 2) -> Optional[str]:
    """Most-said token the store does not already hold, or None.

    `floor` mirrors STEEP_AT: something said once is a singleton, and Move B measured
    that singletons never rank anyway.
    """
    seen = {str(k).lower() for k in known} | {str(a).lower() for a in asked}
    for tok, n in sorted(heap.items(), key=lambda kv: (-kv[1], kv[0])):
        if n < floor or tok in seen:
            continue
        if not perception.canonical_key(tok):
            continue
        return tok
    return None


def candidates(text: str, already_asked=()) -> List[str]:
    """Every span in this utterance worth asking about, best first.

    Ranking is the two tiers below: determiner-anchored spans, then the rest with the
    sentence-final one preferred. `askable` takes the head of this; `steep` notes the
    whole list, because a thing only counts as recurring if it is NOTED every time it
    is said, not only when it happens to win.
    """
    return _ranked(text, already_asked)


def askable(text: str, already_asked=()) -> Optional[str]:
    """The single span most worth asking about, or None.

    None is a real answer and the caller must handle it: plenty of turns carry no
    askable content, and inventing a question about `whatever` is how the blurt
    earned a hostile reply on the live run.
    """
    ranked = _ranked(text, already_asked)
    return ranked[0] if ranked else None


def question_target(text: str, span: str) -> bool:
    """Prefer the named object over its surrounding context in THIS occurrence.

    A heap can outlive the binding of 'logs' and otherwise resurrect 'carefully'
    from 'reading the logs carefully'. Keep that observation, but don't ask about
    the modifier when its source already offers a referential candidate. This is
    not a word blacklist: 'the reading relaxes me' can still ask about reading.
    With no referential alternative, retain the existing unanchored fallback
    (for example 'reading experiment logs'). No part of this admits a fact.
    """
    if _referential(text, span):
        return True
    return not any(_referential(text, candidate) for candidate in candidates(text))


def _ranked(text: str, already_asked=()) -> List[str]:
    if _META.search((text or "").lower()):
        return []                        # their subject is Mercy, not themselves
    asked = {a.lower() for a in already_asked}
    clean = []
    for s in _spans(text):
        low = s.lower()
        if low in asked or len(low) < 3:
            continue
        words = low.split()
        if all(w in _STOP for w in words) or words[0] in _STOP or words[-1] in _STOP:
            continue
        if _CONTRACTION.match(low):
            continue
        if not perception.canonical_key(low):
            continue
        clean.append(s)
    if not clean:
        return []
    # Referentiality PREFERS, it does not gate -- and the distinction is a real
    # correction. It was measured as a FRACTION across many occurrences (real items
    # 57-100%, junk 0-25%), which is a statement about a span's usual company. Used
    # here on ONE occurrence it becomes a hard binary and is far harsher than what
    # was measured: `logs` in "reading experiment logs" is modified by a noun, not a
    # determiner, and would be thrown away despite being exactly the fact wanted.
    # So: take a referential span if this utterance offers one, else the longest
    # surviving content span. A slightly wrong question is cheap -- the speaker can
    # ignore or decline it -- and the alternative being replaced was one dead string
    # 376 times.
    # Anchored spans first, in longest-first order; then the unanchored ones ordered
    # by how late they appear. Longest-first is WRONG for the unanchored group -- with
    # no determiner marking where the noun phrase starts, a long span drifts across
    # constituent boundaries ("i spend all day reading experiment logs" ->
    # `spend all day`). English puts the object last in these "i <verb> ... <object>"
    # reports, so the final content span is the better guess.
    low = (text or "").lower()
    anchored = [s for s in clean if _referential(text, s)]
    rest = [s for s in clean if s not in anchored]
    rest.sort(key=lambda s: -low.rfind(s.lower()))
    return anchored + rest


#: Deterministic rotation. Not randomness -- the frozen corpus gates and the suite
#: require the same input to give the same output. Every form asks for the KEY the
#: value belongs under, never for a definition.
#: Written to sound like noticing, not like filling in a form. Every one of them is
#: licensed by STEEP_AT: Mercy only says these after the thing has come up more than
#: once, so "you keep mentioning" is literally true. They ask for the KEY -- what the
#: thing IS TO THEM -- because "what is X?" invites a definition and Mercy cannot
#: represent definitions (measured: it drew "logs are just the experiment outputs i
#: spend all day reading" and abstained on it).
#: COMPOSED, not a fixed list. Four whole sentences cycle visibly in any conversation
#: long enough to matter, which is the same complaint as one string, slower. Noticing
#: and asking are independent choices, so they are written independently and paired:
#: 6 x 5 = 30 shapes from eleven fragments, still fully deterministic.
#:
#: The openers are all licensed by STEEP_AT -- Mercy only reaches here after a thing
#: has come up in more than one utterance, so every "again" and "keeps coming up" is
#: literally true rather than a stock phrase.
_NOTICE = (
    "You keep saying %s",
    "That's %s again",
    "%s keeps coming up",
    "I keep hearing %s",
    "%s again",
    "You've said %s a few times now",
)

#: All ask for the KEY -- what the thing IS TO THEM. Never "what is X?" on its own,
#: which invites a definition Mercy cannot represent (measured: it drew "logs are
#: just the experiment outputs i spend all day reading" and abstained on it).
_ASK = (
    "what is that to you?",
    "what would you call it?",
    "what should I be filing that under?",
    "what is it, for you?",
    "and I've still got nowhere to put it — what is it to you?",
)


def compose(span: str, turn: int = 0) -> str:
    """The question: one NOTICE paired with one ASK.

    The two indices advance at different rates (`turn` and `turn // len(_NOTICE)`),
    so consecutive questions differ in both halves rather than marching through the
    openers against a fixed ending. Deterministic — the frozen gates and the suite
    require the same input to give the same output.
    """
    notice = _NOTICE[turn % len(_NOTICE)] % span
    ask = _ASK[(turn // len(_NOTICE) + turn) % len(_ASK)]
    joiner = " " if ask.startswith("and ") else " — "
    return notice + joiner + ask


# --- ranking a known key, so the question can go CLOSED ----------------------
# F2e measured the two regimes and they are not close:
#
#     retrieval as a GENERATOR of keys            10.6%   -- closed, dead
#     ranking a GIVEN candidate list              50.0%   vs 22.0% baseline
#
# Mercy's own live keys ARE a given candidate list, so this is the working regime.
# F2e also measured where each ranker wins, by candidate-set size:
#
#     size            1-2      3-4      5-6      7+
#     record/recency  89.7%    65.5%    41.2%     5.9%     FREE
#     retrieval       62.1%    69.0%    70.6%    35.3%     METERED
#
# Mercy holds ZERO user keys at cold start and never got past a handful on any live
# run, so it lives in the left-hand columns -- where the free ranker is also the
# better one. Past RANK_MAX the record ranker collapses (slope -81.8) and the honest
# move is to fall back to the open question rather than guess, because retrieval is
# metered and the quota is spent.
RANK_MAX = 4
#: Below this many keys there is nothing to rank and the open question is correct.
RANK_MIN = 2


def rank_key(span: str, keys) -> Optional[str]:
    """Best existing key for this value, or None to ask openly instead.

    ONLY proposes on a head-word match. Bare recency was tried and removed, and the
    reason is the coverage confound this program spent a day correcting in F2b/F2c:

        F2e's 89.7% is CONDITIONAL accuracy -- scored only on decisions where the
        gold key was IN the candidate set.

    Mercy holds 2-4 keys out of a 92-key vocabulary the parser is known to emit, so
    most of the time the right key is simply absent and the ranker is choosing among
    wrong answers. Live: with `pet` and `hobby` held, `logs` was proposed as `pet`,
    the speaker said "yes", and the store took `pet = logs` as a contested belief.
    **A wrong closed question is worse than an open one** -- it manufactures a
    confirmation instead of collecting an answer.

    A head-word match is positive evidence that the key is present. Recency is not
    evidence of anything at these set sizes; it is a coin flip with a commit attached.
    """
    ks = [k for k in keys if k]
    if not (RANK_MIN <= len(ks) <= RANK_MAX):
        return None
    span_words = set(_WORD.findall(span.lower()))
    for k in ks:
        if span_words & set(_WORD.findall(k.lower())):
            return k
    return None                               # no evidence -> ask openly


_CLOSED = (
    "%s keeps coming up — is that your %s?",
    "Is %s your %s, or something else?",
    "You've said %s a few times. That's your %s, isn't it?",
)


def compose_closed(span: str, key: str, turn: int = 0) -> str:
    return _CLOSED[turn % len(_CLOSED)] % (span, key)


# --- first hearing (FIRST-TURNS, experiments/first_turns/PREREGISTRATION.md) ---------
# The openers above are licensed by STEEP_AT: "again" and "keeps coming up" are only
# true for a thing said twice. On FIRST hearing Mercy may still ask -- an impatient
# person quits within ~5 turns, long before anything repeats -- but it must not claim
# a history it doesn't have.
_FIRST_OPEN = (
    "You mentioned %s — what's that to you?",
    "%s — what is that, for you?",
    "Tell me about %s?",
    "What's %s to you?",
)
#: The GUESS: said aloud as a question, so the partner's answer decides it.
_FIRST_CLOSED = (
    "Is %s your %s?",
    "Sounds like %s is your %s — right?",
    "%s — is that your %s?",
)


def compose_first(span: str, turn: int = 0) -> str:
    return _FIRST_OPEN[turn % len(_FIRST_OPEN)] % span


def compose_first_closed(span: str, key: str, turn: int = 0) -> str:
    return _FIRST_CLOSED[turn % len(_FIRST_CLOSED)] % (span, key)


#: LEARNING-LOOP v4: two close peaks in the key vector -> a choice; the open column
#: winning -> ask what to call it; an agenda item Dream queued between sessions.
_CHOICE = (
    "Is %s your %s, or your %s?",
    "%s — is that your %s or your %s?",
)
_NAME = (
    "%s — what would you call that? Like, what is it to you?",
    "What would you file %s under?",
)
_AGENDA = (
    "You've mentioned %s before — is that your %s?",
    "%s keeps coming up — is that your %s?",
)


def compose_choice(span: str, k1: str, k2: str, turn: int = 0) -> str:
    return _CHOICE[turn % len(_CHOICE)] % (span, k1, k2)


def compose_name(span: str, turn: int = 0) -> str:
    return _NAME[turn % len(_NAME)] % span


def compose_agenda(span: str, key: str, turn: int = 0) -> str:
    return _AGENDA[turn % len(_AGENDA)] % (span, key)


#: Content-free fallbacks, for turns that genuinely carry nothing askable. Still
#: rotated, and none of them is `"I don't follow."`.
#: For turns carrying nothing askable, and for turns where something IS steeping but
#: has not come up enough yet. Short and light on purpose: this is the space where
#: curiosity is accumulating rather than being spent, and a long apology here is what
#: made the old ladder feel like a wall.
_EMPTY = (
    "That one went past me.",
    "Lost me there — keep going.",
    "Didn't catch that.",
    "Hm. That one didn't land.",
    "Missed that one, sorry.",
)


def empty(turn: int = 0) -> str:
    return _EMPTY[turn % len(_EMPTY)]


__all__ = ["askable", "steep", "note", "top_unknown", "compose",
           "compose_closed", "compose_first", "compose_first_closed", "empty",
           "compose_choice", "compose_name", "compose_agenda",
           "rank_key", "RANK_MIN", "RANK_MAX", "STEEP_AT"]
