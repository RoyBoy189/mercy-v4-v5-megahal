"""The perception layer — text in, parse out, nothing else.

Deliberately model-free. PE-2 measured the rule baseline at 100% in-distribution,
so it is provably sufficient to start, and a learned parser can replace these
functions later without touching anything else — that is the whole point of the
layering.

Everything here is pure: no store, no agent state. The two things a parse can
depend on besides the text itself — the conversational focus (what "it" refers
to) and the taught rules living in the store — are passed in as parameters, so
the caller in `agent.py` owns all state and this module owns none.
"""

from __future__ import annotations

import re
import unicodedata
from typing import List, Optional, Tuple

# --- evidence lexicon -------------------------------------------------------
# PE-2 showed template cue-coverage was the failure mode, so these are broader
# than the training templates were.
WEAK_CUES = [
    "maybe", "might", "i think", "think my", "guess", "probably", "possibly",
    "perhaps", "not sure", "kind of", "sort of", "sorta", "kinda", "leaning",
    "could be", "i'd say", "id say", "unsure", "reckon", "suppose",
]
STRONG_CUES = [
    "definitely", "certainly", "for sure", "absolutely", "no question",
    "without a doubt", "of course", "always",
]
CORRECTION_CUES = [
    "actually", "correction", "scratch that", "i meant", "i mean", "no,",
    "no ", "wrong", "change my", "update my", "misspoke", "take it back",
    "fix that", "not ", "instead",
]
REPUDIATION_CUES = [
    "didn't say", "didnt say", "never said", "misheard", "not what i said",
    "you misunderstood", "that's not what i meant", "thats not what i meant",
    "wrong key", "i said",
]
PRAISE_CUES = ["good job", "well done", "nice work", "you're great", "thank you", "thanks", "perfect"]
CRITICISM_CUES = ["you're useless", "stupid", "terrible", "you suck", "awful", "idiot"]

#: "that's wrong" is ambiguous between *repudiation* and *correction*, so it is
#: answered with a question rather than a guess.
WRONG_CUES = [
    "that's wrong", "thats wrong", "that's not right", "thats not right",
    "that's incorrect", "thats incorrect", "that's not correct", "wrong",
]

#: Phrases that are never a belief *value* — guards the ellipsis patterns from
#: swallowing meta-talk and idiom. Found by audit: "it's fine" was storing
#: `city = fine`, i.e. an idiom silently overwriting a real belief, which
#: violates the "never guess a belief into the store" principle.
#:
#: LIMITATION (honest): a rule parser cannot reliably tell "make it purple"
#: (a value) from "make it quick" (an idiom) — both are ellipsis with a bare
#: complement. This blocklist covers the common cases; it is not a solution.
#: Distinguishing them needs the learned parser, and this is concrete evidence
#: for why. See docs/CAUSAL_MEASUREMENT_RESEARCH.md (audit findings).
#:
#: "stop" joined the list 2026-08-04 on measured evidence: all 14 B3-trap
#: false-commits in the frozen baseline (false-commit rate 0.034) were
#: "make it stop" / "change it to stop" swallowing "stop" as a value.
#: "wait"/"go" are deliberately NOT added speculatively — same rule as
#: every entry here: a battery row must demonstrate the failure first.
NON_VALUES = {
    # meta-talk about the conversation
    "the other one", "that", "it", "this", "wrong", "not right", "right",
    "yes", "no", "nothing", "something else", "the same", "correct",
    "what i said", "what you said", "obvious", "clear",
    # idiomatic completions of "it's ___" / "make it ___"
    "fine", "okay", "ok", "alright", "all right", "good", "great", "bad",
    "quick", "quicker", "fast", "faster", "snappy", "brief", "short", "shorter",
    "simple", "simpler", "easy", "easier", "better", "worse", "done", "over",
    "late", "early", "enough", "too much", "too late", "a joke", "complicated",
    "what it is", "up to you", "your call", "whatever", "anything", "everything",
    "stop",
}

#: Quantifiers set the FREQUENCY of the observation, not its weight: "usually X"
#: is mostly-positive evidence for X, "rarely X" mostly-negative. This is the
#: wiring that moves the frequency axis off f=1.0 (measured inert at delta 0.000
#: while every observation was purely positive — see experiments/causal W7).
#: "always" maps to 1.0 (a no-op) and stays a STRONG_CUE for weight as well.
FREQUENCY_CUES = {
    "always": 1.0,
    "usually": 0.85,
    "generally": 0.85,
    "often": 0.7,
    "sometimes": 0.5,
    "occasionally": 0.35,
    "rarely": 0.2,
    "seldom": 0.2,
    "never": 0.0,
}


def frequency(text: str) -> Optional[float]:
    """The quantified frequency asserted by `text`, or None if unquantified
    (caller defaults to 1.0 — a plain assertion is purely positive evidence)."""
    low = text.lower()
    for cue, f in FREQUENCY_CUES.items():
        if re.search(rf"\b{re.escape(cue)}\b", low):
            return f
    return None


#: Ellipsis / reference forms — the value is present but the KEY is not, so it
#: must be resolved against what is currently under discussion.
FOCUS_PATTERNS = [
    (r"^make it (.+)$", "correction"),
    (r"^change it to (.+)$", "correction"),
    (r"^update it to (.+)$", "correction"),
    (r"^set it to (.+)$", "correction"),
    (r"^no,?\s+(?:it'?s |it is |make it )?(.+)$", "correction"),
    (r"^actually,?\s+(?:it'?s |it is )(.+)$", "correction"),
    # Ellipsis supplying a DIFFERENT value for the current topic is implicitly a
    # correction — you would say "my city is bergen" to assert it fresh, and
    # "it's bergen" to revise. `_weight_for` downgrades this to a plain
    # assertion when there is nothing to correct or the value is unchanged.
    (r"^it'?s (?:actually )?(.+)$", "correction"),
    (r"^it is (?:actually )?(.+)$", "correction"),
]

#: Contractions must be normalised or a rule taught as "i am X" will never
#: match "I'm ...". Measured: contractions alone accounted for 10 of 18
#: residual failures in the teaching experiment.
CONTRACTIONS = [
    (r"\bi'm\b", "i am"), (r"\bi've\b", "i have"), (r"\bi'd\b", "i would"),
    (r"\bi'll\b", "i will"), (r"\bit's\b", "it is"), (r"\bthat's\b", "that is"),
    (r"\bwhat's\b", "what is"), (r"\bdon't\b", "do not"), (r"\bcan't\b", "cannot"),
    (r"\bwon't\b", "will not"), (r"\bisn't\b", "is not"), (r"\baren't\b", "are not"),
]

#: Conversational lead-ins that precede the actual claim.
LEAD_IN = re.compile(
    r"^\s*(?:hey|hi|hello|oh|so|well|wait|sorry|look|listen|ok|okay|"
    r"just so you know|by the way|honestly|actually)\b[\s,!.:-]*", re.IGNORECASE)


#: Cue words that may lead a captured VALUE but are not part of it (hedges,
#: strengths, quantifiers). Quantifiers set frequency instead (FREQUENCY_CUES).
#: Shared by every capture path — assertion, ellipsis, and taught patterns —
#: or "it's usually blue" would store the value "usually blue".
_CUE_LEADS = (
    "actually ", "definitely ", "certainly ", "probably ",
    "maybe ", "possibly ", "perhaps ",
    "always ", "usually ", "generally ", "often ",
    "sometimes ", "occasionally ", "rarely ", "seldom ", "never ",
)


def strip_cue_leads(value: str) -> str:
    for lead in _CUE_LEADS:
        if value.startswith(lead):
            value = value[len(lead):]
    return value


def resolvable_value(value: str) -> bool:
    v = value.strip().strip(".!?").lower()
    return bool(v) and v not in NON_VALUES and len(v) <= 60


#: Leading words that carry no identity: "a cat" and "cat" are the same pet.
_CANON_LEAD = ("a ", "an ", "the ", "some ")
#: Prepositions bound into a canonical value ("by tram" is how you commute).
_CANON_PREP = ("by ", "on ", "in ")
_NUMWORD = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
            "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
            "eleven": "11", "twelve": "12", "twenty": "20", "thirty": "30",
            "forty": "40", "fifty": "50"}


def _canon_numbers(s: str) -> str:
    """Spelled numbers to digits, gluing "forty two" -> "42"."""
    out: List[str] = []
    for tok in (_NUMWORD.get(t, t) for t in s.split()):
        if out and out[-1].isdigit() and tok.isdigit() and len(out[-1]) > len(tok):
            out[-1] = str(int(out[-1]) + int(tok))
        else:
            out.append(tok)
    return " ".join(out)


def canonical_key(value: str) -> str:
    """A MATCHING key for a value. **Never store this** — store what was said.

    Answers one question: *is this the same value I already hold?* Without it,
    "my pet is a cat", "my pet is cat" and "my pet is Cat" become three rival
    beliefs on one (subject, key) that supersede each other, so the being
    records a change of mind it never had and accumulates confidence from a
    belief competing with itself. The store is meticulous about evidence;
    this stops perception handing it three facts where there was one.

    It is deliberately NOT the stored form. Canonicalising for storage would
    have the being answer "your favourite band is root" for The Roots, and
    "2 cat" for two cats. Identity only; `agent._assert` keeps the surface form.

    ORDERING IS LOAD-BEARING: `_canon_numbers` runs BEFORE the article strip.
    Reverse them and "two cats" -> "cats" -> "cat" collides with "a cat" -> "cat",
    silently merging two different facts. Pinned by a test.

    Also deliberately absent from `rule_backend.parse_op`: B1/B2/B4 gold values
    ARE the canonical pool forms ("a cat") and every battery row is
    pinned-substring, so normalising in the parser would miss gold and move
    hash-pinned numbers. This lives on the agent side of the seam.
    """
    v = unicodedata.normalize("NFKD", value.strip().lower())
    v = "".join(c for c in v if not unicodedata.combining(c))
    v = re.sub(r"[^a-z0-9 ]+", " ", v)
    v = re.sub(r"\s+", " ", v).strip()
    v = _canon_numbers(v)                       # BEFORE the strips -- see above
    for lead in _CANON_LEAD:
        if v.startswith(lead):
            v = v[len(lead):]
            break
    for prep in _CANON_PREP:
        if v.startswith(prep):
            v = v[len(prep):]
            break
    return " ".join(t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss")
                    else t for t in v.split()).strip()


#: A hedge at the START means the captured span IS discourse, not a value; a hedge at
#: the END is a politeness tag on a real one.
#:
#: MEASURED (2026-09-17): `FOCUS_PATTERNS`' `^no,?\s+(?:it'?s |it is |make it )?(.+)$`
#: has an OPTIONAL group, so it reduces to `^no <anything>` and wrote whole discourse
#: clauses as values at CORRECTION strength — `work = 'i think we moved on'`,
#: `city = "i think we're past that"`. 26% of live corrections wrote a >4-token clause.
#: Because the correction margin is `incumbent + 2`, each one became harder to displace
#: than the fact it replaced.
#:
#: Narrowing the PREFIX was tried first and rejected by the corpus gate: requiring the
#: copula flips 185 rows, all genuine corrections without one ("No, crimson is the one").
#: The discriminator is the VALUE, not the prefix.
#:
#: Stripping the trailing hedge also repairs over-capture, independently measured as
#: 63–88% of the partial band with under-capture at exactly zero.
_HEDGE_LEAD = re.compile(
    r"^(i think|i guess|i'?m not sure|maybe|probably|perhaps|possibly|"
    r"sort of|kind of|not really|dunno)\b", re.I)
_HEDGE_TAIL = re.compile(
    r"[,\s]+(i think|i guess|probably|maybe|perhaps|possibly|"
    r"sort of|kind of|i suppose)\s*[.!?]*$", re.I)


def focus_assertion(text: str, focus_key: Optional[str]):
    """Ellipsis: a value with no key ("make it purple"). Resolve the key from
    what is under discussion. Returns (key, value, forced_strength) or None."""
    t = re.sub(r"[.!]+$", "", text.strip().lower())
    for pat, forced in FOCUS_PATTERNS:
        m = re.match(pat, t)
        if m:
            raw = m.group(1).strip()
            # The hedge check runs on the RAW span, BEFORE `strip_cue_leads`.
            #
            # MEASURED (2026-09-21, live Gemma run, receipt fl-ask-20260921T022819Z):
            # `probably` is in BOTH `_CUE_LEADS` and `_HEDGE_LEAD`, so stripping cue leads
            # first removed the very marker this guard looks for. "it's probably just
            # desynced. what do you think we do now" became `city = just desynced` at
            # CORRECTION strength, displacing a correct `leeds`. The guard was not weak —
            # it was being run against a string the stripper had already disarmed.
            if _HEDGE_LEAD.match(raw):
                return None                       # the span IS discourse
            value = strip_cue_leads(raw)
            if not resolvable_value(value):
                return None
            trimmed = _HEDGE_TAIL.sub("", value).strip().rstrip(",")
            if trimmed:
                value = trimmed                   # politeness tag off a real value
            return focus_key, value, forced
    return None


#: Social register: turns with no propositional payload. Exact whole-utterance
#: matches only (deliberately tiny — anything ambiguous must NOT take this route
#: and fall through to the honest abstain). Live mirror evidence (2026-09-12):
#: greetings/closings were hitting the generic abstain lecture, 12/14 turns.
SOCIAL_GREETING = {
    "morning", "good morning", "hello", "hi", "hey", "hey mercy",
    "hi mercy", "hello mercy", "evening", "good evening", "yo",
}
SOCIAL_CLOSING = {
    "night", "good night", "goodnight", "night night", "bye", "goodbye",
    "see you", "talk tomorrow", "ok that is enough for today",
    "ok that's enough for today", "that is enough for today",
    "that's all for now", "that is all for now", "done for today",
}


def social(text: str) -> Optional[str]:
    """'greeting' | 'closing' | None — exact match only, whole utterance."""
    t = normalise(text)
    raw = re.sub(r"[.!?]+$", "", text.strip().lower())
    # LEAD_IN strips greeting words ("hi mercy" -> "mercy"), so greetings are
    # matched on the raw surface.
    if t in SOCIAL_GREETING or raw in SOCIAL_GREETING:
        return "greeting"
    if t in SOCIAL_CLOSING or raw in SOCIAL_CLOSING:
        return "closing"
    return None


#: Affirmative wrappers people wrap values in when answering a question:
#: "teal yeah", "yeah leeds, that's right". The pending-question answer path
#: must see the VALUE. Affirmations are not evidence of anything but closure.
# longest-first so "that is right" is peeled before its own tail "right"
_AFFIRM_LEADS = tuple(sorted(
    ("yeah", "yes", "yep", "yup", "right", "exactly",
     "that's right", "thats right", "that is right",
     "that is correct", "correct", "uh huh", "uh-huh"),
    key=len, reverse=True))


def strip_affirmation(text: str) -> str:
    """Remove affirmation wrappers; returns possibly-empty candidate string."""
    t = normalise(text)
    changed = True
    while changed:
        changed = False
        for cue in _AFFIRM_LEADS:
            for sep in (" ", ", "):
                if t.startswith(cue + sep):
                    t = t[len(cue) + len(sep):]
                    changed = True
        for cue in _AFFIRM_LEADS:
            for sep in (" ", ", "):
                if t.endswith(sep + cue):
                    t = t[: -(len(cue) + len(sep))]
                    changed = True
    return t.strip(" ,.;")


#: Value-directed correction: "actually it's not london, it's leeds" — the KEY
#: is identified by the value being wrong. Returns (old_value, new_value).
VALUE_CORRECTION_PATTERNS = (
    r"^(?:actually[ ,]+|no[ ,]+)?it (?:is not|isn't) (.+?),?\s+it is (.+)$",
    r"^(?:actually[ ,]+|no[ ,]+)?that (?:is not|isn't) (.+?),?\s+it is (.+)$",
)


def value_correction(text: str):
    """(old, new) when the turn corrects a VALUE outright; else None."""
    t = normalise(text)
    for pat in VALUE_CORRECTION_PATTERNS:
        m = re.match(pat, t)
        if m:
            old, new = m.group(1).strip(), m.group(2).strip()
            old = strip_cue_leads(old)
            if not resolvable_value(new) or old == new:
                return None
            return old, new
    return None


# -- perception ---------------------------------------------------------------
def strength(text: str) -> str:
    low = text.lower()
    if any(c in low for c in CORRECTION_CUES):
        return "correction"
    if any(c in low for c in WEAK_CUES):
        return "weak"
    if any(c in low for c in STRONG_CUES):
        return "confirmed"
    return "confirmed"


def scoped_strength(text: str, value: str) -> str:
    """Cues bind to the clause that CONTAINS the assertion, not the whole
    utterance (pilot R3: "my hobby is gardening. That probably explains..."
    — the hedge modifies the EXPLANATION and must not weaken the assertion).

    The asserted VALUE may be a greedy capture ("gardening. that probably
    explains the color choice"), so scope by SENTENCE: take the text from the
    start through the end of the first sentence that contains the value's
    first word. Cues in any later sentence are out of scope. Falls back to
    the whole text when the value can't be located at all."""
    low = text.lower()
    first_word = (value.split() or [""])[0].lower()
    i = low.find(first_word) if first_word else -1
    if i < 0:
        return strength(low)
    end = len(low)
    for j in range(i, len(low)):
        if low[j] in ".!?":
            end = j + 1
            break
    return strength(low[:end])


#: A bare `<key> = <value>` / `<key>: <value>`, with no possessive.
#:
#: MEASURED (2026-09-17, FR-D): the partner typed `flat = Leeds` five times in a
#: sixteen-row sample and Mercy abstained every time, because every `assertion`
#: pattern requires a leading `my`. Someone offering MORE structure than the
#: canonical frame was refused for lacking a pronoun.
#:
#: Separator is `=` or `:` ONLY. A bare `x is y` is deliberately excluded — it would
#: make `the roaster's name is juniper` a belief about the key `the roaster's name`,
#: and would swallow most of English besides.
_BARE_KV = re.compile(r"^([a-z][a-z ']{0,40}?)\s*[=:]\s*(.+)$")
#: Never fire on a line opening with a reserved op prefix: `teach:` is the taught-rule
#: syntax and a naive read turns 32 B5 rows into `key='teach'`. Caught by the corpus
#: flip gate before this shipped.
_KV_RESERVED = re.compile(r"^(?:teach|learn|note|todo|http|https)$", re.I)
#: The imperative and the possessive are not part of the key: `Update my favorite
#: food: ramen` means `favorite food`, not `update my favorite food`. Also caught by
#: the gate.
_KV_KEY_LEAD = re.compile(r"^(?:(?:please\s+)?(?:update|change|set|make|add)\s+)?(?:my|your)\s+", re.I)
_KV_HAS_WORD = re.compile(r"[a-z0-9]", re.I)


def bare_key_value(text: str):
    """`flat = Leeds` -> ('flat', 'leeds'). Returns None unless the line is a clean
    `key = value` / `key: value` pair."""
    t = text.strip().rstrip(".!").lower()
    m = _BARE_KV.match(t)
    if not m:
        return None
    key, value = m.group(1).strip(), m.group(2).strip()
    key = _KV_KEY_LEAD.sub("", key).strip()
    if not key or _KV_RESERVED.match(key):
        return None
    if not _KV_HAS_WORD.search(value) or not resolvable_value(value):
        return None
    return key, value


#: Token-level negation. Substring `no` matches *know*, *now*, *north*, so this is
#: tested on tokens — this repo has paid for substring matching five times.
_NEG_WORDS = frozenset({
    "not", "never", "no", "none", "nothing", "nor",
    "dont", "didnt", "doesnt", "wasnt", "isnt", "arent", "werent", "cant",
    "couldnt", "wouldnt", "shouldnt", "havent", "hasnt", "hadnt", "aint",
})
_NEG_TOKEN = re.compile(r"[a-z0-9']+")


def _negated(low: str) -> bool:
    return any(t in _NEG_WORDS or t.endswith("n't") for t in _NEG_TOKEN.findall(low))


#: Sentence-initial discourse particle. This `no` answers the PREVIOUS turn —
#: *"no, i think i said that"* agrees — and negates nothing in the clause it
#: precedes. Stripped before scoping, never treated as a negation.
_LEAD_PARTICLE = re.compile(r"^(?:well\s+|yeah\s+|yes\s+|oh\s+|actually\s+)*(?:no|nope|nah)\b[\s,]*")

#: Clause boundaries. A negation binds inside its own clause, not across one.
_CLAUSE_SPLIT = re.compile(r"\s*(?:[,;]|\bbut\b|\band\b|\bso\b|\bthough\b)\s*")


def _negated_clause(low: str, quote: str = "i said") -> bool:
    """Does a negation scope to the CLAUSE containing `quote`?

    `_negated` tests the whole utterance, and that is a precision defect, not a
    stylistic one. MEASURED (2026-09-20): it fires on

        "no, i think i said that"          <- agreement; retracted a held belief
        "i said that already, nothing new" <- re-assertion; same

    Both carry a negation token and both contain `i said`, so the sentence-level
    test cannot tell them from *"that's not what i said"*. A negation binds inside
    its own clause; a sentence-initial `no` answers the previous turn and binds
    nothing here. This keeps every case the contiguous-match rule was rejected for
    — *"that's not **actually** what i said"* still fires, because the negation and
    the quote share a clause however many words separate them.
    """
    stripped = _LEAD_PARTICLE.sub("", low, count=1)
    for clause in _CLAUSE_SPLIT.split(stripped):
        if quote in clause:
            return _negated(clause)
    return False


def repudiation(text: str) -> bool:
    """Is this turn a repudiation — "you misheard me", "I never said that"?

    ONE predicate, called by both `agent._handle_inner` and
    `parser.rule_backend.parse_op`, so the two cannot drift. They previously
    inlined `any(c in low for c in REPUDIATION_CUES)` separately, and nothing
    asserted they agreed.

    `'i said'` is the only NON-NEGATED cue in the list, and it fires on ordinary
    self-quotation. MEASURED (2026-09-17): of 13 retracts in 4,294 live turns, three
    were `'i said'` false positives — two of them the same hypothetical question,
    *"would i be correct if i said something was weird?"* — and one destroyed a correct
    `city = leeds`, costing 20 of that day's 40 turns to restore.

    Dropping the cue outright was tried first and REJECTED by the corpus flip gate: it
    loses five genuine repudiations where an adverb breaks the contiguous
    `'not what i said'` match — *"that's not **actually** what i said"* — one of them a
    `train.jsonl` row with `gold_op="retract_last"`. So `'i said'` is kept and scoped:
    it counts only when the utterance also carries a negation. *"I said X"* is a
    re-assertion; *"that's not what I said"* is a repudiation, however many words
    separate the negation from the quote. 0 flips over 63,562 corpus rows.

    AMENDED 2026-09-20: the scoping is now CLAUSE-level, not utterance-level. The
    sentence-wide test admitted *"no, i think i said that"* — an agreement — and
    *"i said that already, nothing new"*, both of which retract. See
    `_negated_clause`.
    """
    low = (text or "").strip().lower()
    if any(c in low for c in REPUDIATION_CUES if c != "i said"):
        return True
    return "i said" in low and _negated_clause(low)


def assertion(text: str):
    """Return (key, value) or None. Key is whatever noun the speaker used —
    open-vocabulary by construction, so there is no closed ontology."""
    t = text.strip().rstrip(".!").lower()
    for pat in (
        r"\bmy ([a-z][a-z ']{0,40}?) (?:is|=|:) (.+)$",
        r"\bmy ([a-z][a-z ']{0,40}?) (?:is|are) actually (.+)$",
        r"\bchange my ([a-z][a-z ']{0,40}?) to (.+)$",
        r"\bupdate my ([a-z][a-z ']{0,40}?) to (.+)$",
        r"\bset my ([a-z][a-z ']{0,40}?) to (.+)$",
        r"\bcall me (.+)$",
        r"\bi live in (.+)$",
        r"\bi'?m from (.+)$",
    ):
        m = re.search(pat, t)
        if m:
            if len(m.groups()) == 1:
                key = "name" if "call me" in pat else "city"
                return key, m.group(1).strip()
            key, value = m.group(1).strip(), m.group(2).strip()
            value = strip_cue_leads(value)
            key = re.sub(r"^(favourite|favorite) ", "favorite ", key)
            return key, value.strip()
    # Last: a bare `key = value` with no possessive. Additive — only reached when
    # every possessive pattern above has already declined.
    return bare_key_value(text)


# --------------------------------------------------------------------------
# Tier-1 intake (gated 2026-09-18, `experiments/frontier/fr_tier1_gate.py`,
# receipt `out/fl-tier1-20260918T142717Z`: 0 regressions / 768 toward gold /
# 0 other flips over 63,562 corpus rows; all motivating shapes parse).
#
# STATE_INTAKE measured that 20.2% of missed assertions contain BOTH key and
# value in constructions the grammar lacked — inverted ('austin is my city')
# and interposed ('my pet is, like, often a cat'). These five patterns cover
# the measured shapes and nothing else. Deliberately absent: bare `x is y`
# with no possessive tail (would make 'the roaster's name is juniper' a
# belief about 'the roaster's name') and value-clauses opening with a pronoun
# ('i love my dog' -> key='dog', value='i love' — guarded by
# _T1_PRONOUN_CLAUSE).

#: Epistemic lead-ins that may precede an inverted value.
_T1_LEAD_STRIP = re.compile(
    r"^(?:(?:i think|i guess|maybe|probably|perhaps|so|well|honestly|actually|"
    r"like|ok|okay|and|but)[,\s]+)*", re.I)

#: Canonical frame broken by material INSIDE it: 'my pet is, like, often a cat'.
_T1_INTERPOSED = re.compile(
    r"\bmy ([a-z][a-z ']{0,40}?) (?:is|are)\s*,?\s*"
    r"((?:(?:like|often|always|usually|sometimes|really|actually|kind of|"
    r"sort of|just|mostly|mainly|pretty much|probably|maybe)[,.\s]+)+.+)$", re.I)

#: 'my language might be french' — a modalised canonical.
_T1_MODAL = re.compile(
    r"\bmy ([a-z][a-z ']{0,40}?) (?:might|may|could|would) be (.+)$", re.I)

#: 'austin is [actually] my city' — value-initial, possessive key tail.
#: 2026-09-20: copula widened to include `are` — the backlog 31B run's single
#: answered blurt ("logs are my work") missed for exactly this reason and the
#: binding was lost. tier1 stays OUT of `assertion()` (frozen-corpus hash), so
#: this changes agent intake only.
_T1_INVERTED = re.compile(
    r"^(.+?) (?:is|are) (?:actually |really |just |kind of )?my ([a-z][a-z ']{0,40})$",
    re.I)

#: 'cusco might be my city'.
_T1_INVERTED_MODAL = re.compile(r"^(.+?) might be my ([a-z][a-z ']{0,40})$", re.I)

#: 'probably a scientist, my job'.
_T1_APPOSITION = re.compile(r"^(.+?), my ([a-z][a-z ']{0,40})$", re.I)

#: A candidate value that opens with a pronoun+verb is a clause, not a value.
_T1_PRONOUN_CLAUSE = re.compile(r"^(?:i|you|we|they|he|she|it)\s+\w", re.I)


def _t1_clean_value(value: str) -> str:
    v = _T1_LEAD_STRIP.sub("", value.strip().rstrip(".!")).strip()
    return strip_cue_leads(v)


def tier1_assertion(text: str):
    """Inverted / interposed assertion forms. Returns (key, value) or None.

    **Deliberately NOT part of `assertion()`.** `parser/rule_backend.py:92`
    calls `perception.assertion` and `parser/corpus_build.py` vets paraphrase
    candidates by rule parse-back — so anything inside `assertion()` is
    hash-pinned by the frozen corpus gate (test_frozen_battery_hashes_…). This
    family moves 768 corpus rows TOWARD gold (gate receipt
    `experiments/frontier/out/fl-tier1-20260918T142717Z`: 0 regressions over
    63,562 rows), which is exactly why it cannot enter `assertion()` without
    a corpus re-pin. It is wired at `agent._handle_inner` instead, and the
    frozen baseline stays byte-identical.

    Reached ONLY after `assertion()` has declined, so it can never steal a
    parse the canonical grammar already owns.
    """
    t = _T1_LEAD_STRIP.sub("", text.strip().rstrip(".!").lower()).strip()
    for pat in (_T1_INTERPOSED, _T1_MODAL):
        m = pat.search(t)
        if m:
            key, value = m.group(1).strip(), m.group(2).strip()
            break
    else:
        for pat in (_T1_INVERTED_MODAL, _T1_INVERTED, _T1_APPOSITION):
            m = pat.match(t)
            if m:
                key, value = m.group(2).strip(), m.group(1).strip()
                break
        else:
            return None
    value = _t1_clean_value(value)
    if not key or not value or _T1_PRONOUN_CLAUSE.match(value):
        return None
    if not resolvable_value(value):
        return None
    # An "X or Y" key is a disjunction, not a slot: answering "what is the key?"
    # with a disjoined noun phrase is a correction to the question, not a key
    # name. (test_reliable_learning::test_ambiguous_or_nonbinding_answers pins
    # it; the live 31B run failed on exactly this surface.)
    if " or " in " %s " % key or " or " in " %s " % value:
        return None
    key = re.sub(r"^(favourite|favorite) ", "favorite ", key)
    return key, value


SELF_ASSERTION_PATTERNS = (
    r"\byour ([a-z][a-z ']{0,40}?) (?:is|was|=|:) (.+)$",
    r"\byour ([a-z][a-z ']{0,40}?) (?:is|was) actually (.+)$",
    r"\byou(?:'re| are) (?:actually |really )?(?:called|named) (.+)$",
)


def self_assertion(text: str):
    """"your name is X" — the speaker asserting something about MERCY rather
    than about themselves. Returns (key, value) or None."""
    t = text.strip().rstrip(".!").lower()
    for pat in SELF_ASSERTION_PATTERNS:
        m = re.search(pat, t)
        if m:
            # ASYMMETRY REPAIRED 2026-08-11: this path did not strip cue leads
            # while `assertion` (the user route) did, so the same sentence about
            # Mercy stored a corrupted value — "my name is actually roy" gave
            # `roy`, "your name is actually roy" gave `actually roy`. The
            # general `your X is (.+)` pattern matches before the `is actually`
            # one and swallows the lead on BOTH sides; the user side was simply
            # already stripping it. Surfaced by the `self.assert.actually`
            # family added for the holdout repair — on the agent route the
            # census had already shown to be the thinnest.
            if len(m.groups()) == 1:
                return "name", strip_cue_leads(m.group(1).strip())
            return m.group(1).strip(), strip_cue_leads(m.group(2).strip())
    return None


def teaching(text: str):
    """`teach: "i love X" -> preference` — returns (surface, key) or None."""
    m = re.match(r'^\s*teach:\s*["“]?(.+?)["”]?\s*(?:->|=>|means)\s*(.+?)\s*$',
                 text.strip(), re.IGNORECASE)
    if not m:
        return None
    surface, key = m.group(1).strip().lower(), m.group(2).strip().lower()
    if "x" not in surface.split() and "{x}" not in surface:
        return None                      # a pattern must have a slot
    return surface, key


def normalise(text: str) -> str:
    t = text.strip().lower()
    for pat, repl in CONTRACTIONS:
        t = re.sub(pat, repl, t)
    prev = None
    while prev != t:                      # strip stacked lead-ins ("hey! so,")
        prev = t
        t = LEAD_IN.sub("", t)
    return re.sub(r"[.!?]+$", "", t).strip()


def try_learned(text: str, patterns: List[Tuple[str, str]]):
    """Interpret via a taught rule. Returns (key, value) or None.

    The value stops at a clause boundary, so a trailing aside
    ("..., but I'm not sure") does not get swallowed into the value.
    """
    t = normalise(text)
    for surface, key in patterns:
        body = re.escape(normalise(surface)).replace(r"\{x\}", "x")
        parts = re.split(r"\bx\b", body, flags=re.IGNORECASE)
        if len(parts) != 2:
            continue
        tail = parts[1] or r"(?:[,;.!?]|\s+(?:but|though|although)\b|$)"
        pat = "^" + parts[0] + r"(.+?)" + tail
        m = re.match(pat, t)
        if m:
            value = strip_cue_leads(m.group(1).strip(" ,.;!?"))
            if resolvable_value(value):
                return key, value
    return None


def self_query(text: str) -> Optional[str]:
    """Questions about the being's own mind. These are answerable *from
    records* — which is precisely what a language model cannot do
    truthfully, and what the belief store exists for."""
    t = re.sub(r"[?.!]+$", "", text.strip().lower())
    patterns = [
        ("known", r"^what do you (?:know|remember)(?: about me| so far)?$"),
        ("known", r"^what do you believe(?: about me)?$"),
        ("known", r"^(?:tell me )?what you know(?: about me)?$"),
        ("changed", r"^what (?:have|did) you changed? your mind about$"),
        ("changed", r"^what have you (?:revised|corrected|retracted)$"),
        ("changed", r"^what did you (?:get wrong|used to (?:think|believe))$"),
        ("unsure", r"^what are you (?:unsure|uncertain|not sure) about$"),
        ("unsure", r"^what do you (?:doubt|hold loosely)$"),
        ("conflicts", r"^what (?:conflicts|tensions) (?:do you have|are you holding)$"),
        ("conflicts", r"^what are you holding against your core$"),
        ("self", r"^who are you$"),
        ("self", r"^what do you (?:believe about|know about) yourself$"),
        ("self", r"^what is your core$"),
    ]
    for kind, pat in patterns:
        if re.search(pat, t):
            return kind
    return None


def query(text: str) -> Optional[str]:
    """Return the key asked about, or None. `_query_subject` decides WHOSE."""
    t = text.strip().rstrip("?").lower()
    for pat in (r"^what(?:'s| is| are) (?:my|your) ([a-z][a-z ']{0,40})$",
                r"^do you know (?:my|your) ([a-z][a-z ']{0,40})$",
                r"^what do you (?:think|believe) (?:my|your) "
                r"([a-z][a-z ']{0,40}?) is$"):
        m = re.search(pat, t)
        if m:
            key = m.group(1).strip()
            return re.sub(r"^(favourite|favorite) ", "favorite ", key)
    # "what did I call you?" asks what the being has been ADDRESSED as —
    # the ordinary (self, name) slot, distinct from identity:name (E10-b:
    # this form previously abstained; C-plus reads it as an address question)
    if re.match(r"^what (?:did|do) i call you\b", t):
        return "name"
    return None


__all__ = ["repudiation", "bare_key_value", "WEAK_CUES", "STRONG_CUES", "CORRECTION_CUES", "REPUDIATION_CUES",
           "PRAISE_CUES", "CRITICISM_CUES", "WRONG_CUES", "NON_VALUES",
           "FOCUS_PATTERNS", "CONTRACTIONS", "LEAD_IN", "FREQUENCY_CUES",
           "SELF_ASSERTION_PATTERNS",
           "resolvable_value", "focus_assertion", "strength", "assertion",
           "tier1_assertion",
           "self_assertion", "teaching", "normalise", "try_learned",
           "self_query", "query", "frequency", "strip_cue_leads",
           "canonical_key", "social", "strip_affirmation", "value_correction",
           "SOCIAL_GREETING", "SOCIAL_CLOSING"]
