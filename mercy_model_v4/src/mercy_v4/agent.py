"""The being: perception -> policy -> expression, over the v4 belief core.

Deliberately model-free. Perception is a rule parser (PE-2 measured the rule
baseline at 100% in-distribution, so it is provably sufficient to start), and
expression is template rendering from belief state. A learned parser can replace
`perceive()` later without touching anything else — that is the whole point of
the layering.

Three principles carried from the research:
  * **abstain honestly** — if the parser doesn't understand, say so; never guess
    a belief into the store (a wrong belief costs more than a refusal);
  * **valence is not evidence** — praise and criticism are recognised and
    explicitly do nothing to any belief;
  * **repudiation != contradiction** — "you misheard me" retracts (contraction);
    "it changed" supersedes (revision).

The parser itself now lives in `perception.py` — pure functions over the raw
text, with agent state passed in. This file keeps the policy (`handle` dispatch
ordering, evidence weighting, assertion) and the expression (Reply templates,
self-report, introspection), plus the conversational session state.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import List, Optional

from . import extent, inquiry, language, perception, preferences, regret, view
from .episodes import key_feats, move_feats
from .keyprob import shape as key_shape
from .beliefs import PROVISIONAL, REJECTED, STALE, SUPERSEDED, VALIDATED
from .graph import DERIVED_FROM
from .session import PendingInteraction, Session
from .learning import SourceContext, identity, normal, source_span
from .store import BeliefStore
from .subject import SELF
from .truth import positive_evidence, truth_to_evidence
from .transitions import (
    COMMIT_ACTIVE_NEW, CONSTITUTIONAL_AMEND, CONSTITUTIONAL_HOLD,
    CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, NO_WRITE, REMAIN_NEEDS_CHECK,
    RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE,
)

WEIGHT = {"weak": 1.0, "confirmed": 3.0, "correction": 6.0}

#: How far a correction must clear the belief it is correcting.
#: A **correction is a speech act, not a quantity of evidence** — "actually it's
#: X" asserts dominance over whatever is currently held, so its force is
#: *relative* to the incumbent rather than fixed. With a fixed weight, a second
#: correction ties the first and silently loses, making a belief established by
#: correction uncorrectable. (Mercy v3 kept these axes separate — event type vs.
#: verification strength — and this restores that distinction at the policy
#: layer, leaving the core a pure evidence engine.)
CORRECTION_MARGIN = 2.0

#: Answers to "what should it be?" that are NOT values. Every one of these passes
#: `perception.resolvable_value` today, so without this guard "I don't know" is
#: stored as the answer — and the awaiting path forces `strength="correction"`,
#: so it lands at weight 6 as a deliberate correction. The being would record a
#: confident belief that the user's city is "i don't know".
#:
#: Kept here rather than in `perception.py`: this is dispatch policy about one
#: conversational slot, not a fact about language, and `perception` is the
#: parser's contract surface.
DECLINE_CUES = (
    "i don't know", "i dont know", "don't know", "dont know", "no idea",
    "not sure", "unsure", "dunno", "no clue", "can't remember",
    "cant remember", "i forget",
    # measured live (AL3): a soft no to a pending question previously wrote
    # "i guess not" AS the value because these stand-alone negations were not
    # decline cues.
    "i guess not", "not really", "probably not", "i don't think so",
    "i dont think so", "nope", "nah",
)

#: Confirming a CLOSED question from `inquiry` ("is 'quiet music' your hobby?").
#: A bare affirmation carries no key, so it needs the key Mercy proposed.
_AFFIRM_CUES = (
    "yes", "yeah", "yep", "yup", "aye", "sure", "correct", "right", "true",
    "that's right", "thats right", "exactly", "it is", "that's it", "thats it",
    "spot on", "indeed", "uh huh", "mhm", "ok", "okay",
)

#: Withdrawing the question rather than declining to answer it. Same effect on
#: the slot; a different thing to say back.
CANCEL_CUES = (
    "never mind", "nevermind", "forget it", "skip", "skip it", "cancel",
    "drop it", "leave it",
)

#: Refusing a proposed CHANGE ("so your city is bradford now, not york?" -> "no").
#: DECLINE_CUES is about not knowing the answer; a yes/no question also invites a
#: bare negation, which must keep the held value rather than become one.
_REJECT_CUES = DECLINE_CUES + (
    "no", "no no", "wrong", "not that", "keep it", "no keep it",
)

#: HEAR-NO (experiments/hear_no/PREREGISTRATION.md). People vent; they rarely retract:
#: in 4,424 live partner turns explicit take-backs were 1.2%, frustration ~15.8%.
#: Frustration is therefore evidence against Mercy's OWN last move. Word-bounded
#: phrases, matched with `_has_cue`, never substrings.
#:
#: Pure frustration: aimed at Mercy whatever it just did.
_FRUSTRATION_CUES = (
    "stupid", "useless", "idiot", "dumb", "ugh", "wtf", "not listening",
    "makes no sense", "you're wrong", "youre wrong", "you're broken", "youre broken",
    "this is broken", "you suck", "what are you talking about", "are you even listening",
)
#: "That was wrong" class: only evidence against a write that JUST happened. With no
#: recent write they fall through to the existing WRONG_CUES clarify route.
_WRONG_LAST_CUES = (
    "that's not it", "thats not it", "not what i meant", "not what i said",
    "that's wrong", "thats wrong", "that's not right", "thats not right", "no that's not",
)
#: Asking Mercy to drop something by description ("forget the 'thinking about it' thing").
_FORGET_CUES = ("forget", "drop", "scrap", "get rid of", "delete", "remove",
                "that was a mistake", "ignore that", "ignore the")
#: Words that carry no content when matching a description against held values.
_FORGET_STOP = frozenset({
    "forget", "drop", "scrap", "get", "rid", "of", "delete", "remove", "ignore", "can", "could",
    "you", "please", "the", "that", "this", "thing", "bit", "part", "one", "about", "it",
    "was", "a", "an", "mistake", "i", "said", "what", "just", "and", "my", "your", "is", "to",
    "stuff", "whole", "earlier", "before", "'", "s",
})


#: A-F1: the n>=3 miss rung, rotated. None of them is a request to rephrase.
_MISSED_ROTATION = (
    "Sorry, I'm only catching bits of this — keep going.",
    "Mm, go on.",
    "I'm with you, even if I'm not getting all of it.",
    "Okay. What else is going on?",
)

#: A-F1: words that open a "yes" ("yup, def.", "yeah totally").
_YES_WORDS = frozenset({"yes", "yeah", "yep", "yup", "ya", "yea", "sure", "right", "correct",
                        "exactly", "definitely", "def", "totally", "absolutely", "indeed", "mhm"})


def _loose_yes(low: str) -> bool:
    """An affirmation word plus at most two more words, none of them a negation:
    "yup, def." counts, "yeah no" does not."""
    toks = _tokens(low)
    return (bool(toks) and toks[0] in _YES_WORDS and len(toks) <= 3
            and not ({"no", "not", "nope", "nah", "never"} & set(toks[1:])))


#: PHASE-A: "put that back" right after Mercy dropped something.
_KEEP_CUES = ("keep that", "keep it", "put it back", "put that back", "that was right",
              "that's right", "thats right", "it was right", "is right", "don't delete",
              "dont delete", "why did you delete", "undo that")

#: A value made of these, said ABOUT Mercy, is critique rather than a fact about it.
_CRITIQUE_WORDS = frozenset({
    "broken", "bugged", "buggy", "stupid", "useless", "dumb", "wrong", "failing",
    "glitching", "glitchy", "busted", "trash", "garbage", "terrible", "awful",
})


_KEY_PRIOR = None


def _key_prior() -> dict:
    """Load src/mercy_v4/data/key_prior.json once (read-only). Missing file = empty."""
    global _KEY_PRIOR
    if _KEY_PRIOR is None:
        import json
        from pathlib import Path
        p = Path(__file__).resolve().parent / "data" / "key_prior.json"
        try:
            _KEY_PRIOR = json.loads(p.read_text(encoding="utf-8")).get("table", {})
        except (OSError, ValueError):
            _KEY_PRIOR = {}
    return _KEY_PRIOR


def _cue_skip():
    from .cues import _SKIP
    return _SKIP


#: PLAIN_VOICE: evidence numbers stay in `/why`, out of conversation. Applied to the
#: finished reply text only -- nothing Mercy believes changes.
_PLAIN_SUBS = (
    (re.compile(r"\s*\(evidence now [0-9.]+, (you've told me \d+x)\)"), r" (\1)"),
    (re.compile(r"\s*\(evidence (?:now )?[0-9.]+[^)]*\)"), ""),
    (re.compile(r"\s*\(e [0-9.]+\)"), ""),
    (re.compile(r" — evidence [0-9.]+(?:, confirmed (\d+)x)?, from \w+\."),
     lambda m: f" (confirmed {m.group(1)}x)." if m.group(1) else "."),
    (re.compile(r" \(core\)"), ""),
)


def _plain(text: str) -> str:
    for pat, rep in _PLAIN_SUBS:
        text = pat.sub(rep, text)
    return text


#: FIRST-TURNS: an honest answer to a question about Mercy it has no record for,
#: turned back to the person. Rotated (never one fixed string).
_TURN_BACK = (
    "Honestly, I don't know — I only know what people tell me. What about you?",
    "I can't really answer that one. How about you?",
    "Hard to say from my end. What about you?",
    "I don't have an answer for that — what's yours?",
)

#: When the partner INVITES Mercy to ask ("can you ask me something?"), Mercy asks a
#: real starter question about a key it does not hold yet, with the answer slot armed.
_INVITE = re.compile(r"\b(?:ask me|asking (?:me )?(?:a |some )?questions?|"
                     r"what (?:would|do) you (?:like|want) to know)\b", re.I)
_STARTERS = (
    ("work", "What do you do for work?"),
    ("city", "Where are you based?"),
    ("hobby", "What do you do for fun?"),
    ("pet", "Any pets?"),
    ("favorite food", "What's your favorite food?"),
)

#: Small talk that is itself a greeting ("hey, what's up?").
_PHATIC = re.compile(r"(?:what'?s up|whats up|sup|how are you(?: doing)?|how'?s it going|"
                     r"how are things|how'?s your day(?: going)?)[?!. ]*")

#: A greeting that opens a longer turn ("hi mercy, i'm claude..."): greet, handle the rest.
_GREETING_LEAD = re.compile(
    r"^\s*(?:hi|hey|hello|hiya|yo|good (?:morning|afternoon|evening))\b[\s,.!]*"
    r"(?:mercy\b)?[\s,.!—-]*(?P<rest>.+)$", re.I)


def _has_cue(low: str, cues) -> bool:
    return any(re.search(rf"(?<![\w']){re.escape(c)}(?![\w'])", low) for c in cues)

#: Negation tokens for the token-level "names the held value" test. Token sets,
#: never substrings: `not ` inside `cannot` is exactly the defect that made the
#: correction label fire on "I cannot complain" (STRENGTH, 2026-09-20).
_NEGATION_TOKENS = frozenset({"not", "no", "isn't", "isnt", "wasn't", "wasnt", "never"})
_ARTICLE_TOKENS = frozenset({"a", "an", "the", "my", "your", "our"})


def _tokens(text: str) -> List[str]:
    # apostrophes only INSIDE a word ("it's", "don't"); a quote mark around a word
    # ("the 'thinking about it' thing") is not part of it
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*", str(text).lower())


#: Words that may trail a control act without making it something else, so
#: "never mind, sorry" still cancels.
_CUE_FILLER = frozenset({
    "sorry", "please", "ok", "okay", "um", "uh", "hmm", "really", "just",
    "still", "then", "now", "though", "thanks",
})


def _standalone_cue(low: str, cues) -> bool:
    """Is the WHOLE utterance this control act, or merely a fact containing it?

    Substring matching was a correctness defect (independent review R1): `skip`
    inside "My city is Skiptown" and `never mind` inside a song title consumed
    the entire turn and discarded the fact. A control act is the whole thing
    someone says, optionally with filler; it is never a fragment of a sentence
    that is doing other work.
    """
    def norm(s: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", s)).strip()

    t = norm(low)
    for cue in cues:
        c = norm(cue)
        if t == c:
            return True
        if t.startswith(c + " "):
            rest = t[len(c) + 1:].split()
            if rest and all(w in _CUE_FILLER for w in rest):
                return True
    return False


@dataclass
class Reply:
    text: str
    act: str
    detail: Optional[str] = None
    #: the structured operation this utterance was understood as (None if not
    #: understood). This is exactly the (text -> ops) pair a future learned
    #: parser would train on, so it is captured on every turn.
    ops: Optional[dict] = None
    diagnostics: list[dict] = field(default_factory=list)
    event_id: Optional[str] = None


def is_comprehension(ops: Optional[dict]) -> bool:
    """Did this turn understand something? ONE predicate, so consumers cannot drift.

    Nine sites across seven experiment directories currently spell this inline as
    `reply.ops is not None`, or index `ops.get("key")` without checking the op. That was
    correct until `Agent._refuse` gave a REFUSED write an ops payload — a refusal is a
    decline, not a comprehension, and an inline check now counts it as one. Same lesson
    `perception.repudiation` records for its own cue list: *"ONE predicate... they
    previously inlined it separately, and nothing asserted they agreed."*
    `experiments/mirror/analyze.py:20` documents someone hitting this and fixing it in a
    single place.

    **Takes ops, not a `Reply`.** Consumers split between live objects (`reply.ops`) and
    saved receipt records (`turn.get("ops")`); a method on `Reply` would serve only half.

    **`committing` defaults to True, and that is load-bearing.** Every existing op —
    `observe`, `clarify`, `query`, `valence`, `dispute` — keeps exactly the truth value
    `ops is not None` gave it, and only `refuse` (which sets it False explicitly) changes.
    This is a drop-in for the old idiom, not a redefinition of comprehension; whether a
    `clarify` ought to count is a separate question and is deliberately left alone.
    """
    return ops is not None and bool(ops.get("committing", True))


class Agent:
    """A being you can talk to: rule perception over the v4 belief core."""

    def __init__(self, store: Optional[BeliefStore] = None, *, hint: bool = True,
                 speaker: str = "you", voice: Optional[str] = None,
                 cue_suggestions: bool = True) -> None:
        self.store = store if store is not None else BeliefStore(capacity=512)
        self.session = Session(speaker=speaker)
        # Where the store stood when this conversation began. Everything already in it
        # is inheritance, not testimony from the person about to speak.
        self.session.opened_at_step = self.store._step
        #: Optional voice backend ("ollama:<model>") for reply wording.
        #: The voice NEVER affects contents: a Reply is computed by handles as
        #: today; `respond()` below passes only the plan (act/key/value/
        #: template text) through `realize.render`, whose guard rejects any
        #: wording that adds unlicensed content. With voice=None the behaviour
        #: is byte-identical to before. (Stage 4 / generator line.)
        self.voice = voice
        # Cue evidence is owned by the store's separate learning section.
        self.cue_suggestions = cue_suggestions
        self._event_id = ""
        self._turn_text = ""
        self._question_issued = False
        self._binding_context = None
        self._diagnostics = []
        #: whether the abstention message reveals the accepted format. Measuring
        #: comprehension REQUIRES hint=False: otherwise the error message teaches
        #: the tester the template and the score measures compliance, not
        #: understanding (found by audit -- every earlier number was inflated).
        self.hint = hint
        self._loop_turn = 0
        if self.LEARNING_LOOP:
            self._loop_begin()

    # -- conversational state: held by the session, exposed for compat ------
    @property
    def speaker(self) -> str:
        return self.session.speaker

    @property
    def about(self) -> str:
        return self.session.about

    @property
    def focus_key(self) -> Optional[str]:
        return self.session.focus_key

    @focus_key.setter
    def focus_key(self, value: Optional[str]) -> None:
        # bare-key assignment (external callers/tests): no subject recorded,
        # reference resolution falls back to the speaker as before
        self.session.focus_key = value
        self.session.focus_subject = None

    def _set_focus(self, key: Optional[str], subject: Optional[str]) -> None:
        """Focus is a (subject, key) pair: 'it' refers to a belief, and a key
        alone does not identify one (the speaker's name and Mercy's name are
        different beliefs on the same key)."""
        self.session.focus_key = key
        self.session.focus_subject = subject

    @property
    def awaiting_value_for(self) -> Optional[str]:
        return self.session.awaiting_value_for

    @awaiting_value_for.setter
    def awaiting_value_for(self, value: Optional[str]) -> None:
        self.session.awaiting_value_for = value
        self.session.awaiting_subject = None

    @property
    def last_belief_id(self) -> Optional[str]:
        return self.session.last_belief_id

    @last_belief_id.setter
    def last_belief_id(self, value: Optional[str]) -> None:
        self.session.last_belief_id = value

    def belief(self, key: str):
        """What the being currently holds about the SPEAKER on `key`.

        The public read for callers and tests: reaching into `store.active_for_key`
        silently means "about Mercy", which is the wrong subject for anything the
        person said about themselves.
        """
        return self.store.active_for(key, self.about)

    def self_belief(self, key: str):
        """What the being holds about ITSELF on `key` (its own identity)."""
        return self.store.active_for(key, SELF)

    #: Second-person assertions address MERCY, not the speaker. Without these the
    #: constitution is unreachable through the interface: once "my X is Y" correctly
    #: became a fact about the user, nothing could contradict the being's own core,
    #: and `is_protected` would never fire in conversation again. These restore the
    #: path the adversarial dialogue experiment actually exercises.
    # "your name is X" parsing lives in perception.self_assertion (the split's
    # contract: ALL parsing in one replaceable module).

    # -- learned language: patterns stored AS BELIEFS ------------------------
    # A taught rule is an ordinary belief under the `pattern:` namespace, so it
    # is revisable, retractable, provenance-tracked and forgettable like any
    # other. Language competence lives in the store, not in this file.
    #
    #   belief(key="pattern:i love X", value="preference")
    #   => "i love jazz"  ->  observe(key="preference", value="jazz")

    PATTERN_PREFIX = "pattern:"
    # Retained for legacy record inspection; never read by the new predictor.
    CUE_PREFIX = "cue:"

    def learn_cues(self, text: str, key: str, value: str) -> int:
        """Compatibility shim: unattributed mentions cannot supply learning evidence."""
        return 0

    def observe_cues(self, text: str) -> int:
        """Compatibility shim: mere mention and repeated firing earn no cue evidence."""
        return 0

    def suggest_key(self, text: str, span: str = ""):
        if not self.cue_suggestions:
            return None
        return self.store.learning.suggest(self.about, self.about, text, span)

    def predict_key(self, text: str, span: str = ""):
        """Legacy tuple accessor. Second element is a ranking score, NOT probability."""
        suggestion = self.suggest_key(text, span)
        return (suggestion.key, suggestion.ranking_score) if suggestion else None

    PREFERS_PREFIX = "prefers:"  # legacy inspection only

    def learn_preference(self, behaviour: str, direction: str) -> None:
        if behaviour == preferences.TALKING:
            self.session.silent_run = 0
        self.store.policy.set(self.about, behaviour, direction, self._turn_text,
                              self._event_id or identity(self.about, behaviour, direction))
        if (behaviour == preferences.ASKING and direction == "less"
                and self.session.pending is not None
                and self.session.pending.question_class == "proactive"):
            self.session.pending = None

    def prefers(self, behaviour: str) -> Optional[str]:
        return self.store.policy.get(self.about, behaviour)

    def _permit_question(self, question_class: str, route: str) -> bool:
        if question_class not in ("proactive", "reactive"):
            raise ValueError("invalid question class")
        reason = None
        if self._question_issued:
            reason = "one_question_per_turn"
        elif question_class == "proactive":
            if self.prefers(preferences.ASKING) == "less":
                reason = "asking_disabled"
            elif self.prefers(preferences.TALKING) == "less":
                reason = "unsolicited_talking_disabled"
            elif self.GUESS_ASK and self.session.ignored_asks >= 2:
                reason = "paced_after_ignored"        # skip ONE turn, then ask again
                self.session.ignored_asks = 0
            elif not self.GUESS_ASK and self.session.ask_count >= self.ASK_BUDGET:
                reason = "budget_exhausted"
        if reason:
            self._diagnostics.append({"event": "question_suppressed", "question_class": question_class,
                                      "route": route, "reason": reason})
            return False
        self._question_issued = True
        if question_class == "proactive":
            self.session.ask_count += 1
        self._diagnostics.append({"event": "question_permitted", "question_class": question_class,
                                  "route": route})
        return True

    def _question_reply(self, text, act, *, question_class="reactive", ops=None):
        if not self._permit_question(question_class, act):
            # LP.cloud (2026-09-22): the fallback was the same four words every
            # time, and the partner said so. It rotates, and when there is a
            # question pending it says WHICH one is stuck rather than nothing
            # specific.
            span = self.session.awaiting_key_for
            if self.PLAIN_VOICE and not span:
                # PHASE-A: a paced/suppressed question used to say "That query didn't
                # land on anything I have" to a statement. Acknowledge what was heard.
                heard = inquiry.askable(getattr(self, "_turn_text", "") or "")
                return Reply(f"Got it — {heard}." if heard else "Got it.", "abstain")
            if span:
                text0 = ("Still haven't placed %s — what is it to you?"
                         % span)
            else:
                _UNRESOLVED = ("I couldn't resolve that.",
                               "I've lost the thread on that one.",
                               "That query didn't land on anything I have.")
                text0 = _UNRESOLVED[self.session.abstain_count
                                    % len(_UNRESOLVED)]
            return Reply(text0, "abstain")
        qid = identity(self._event_id, act, question_class)
        self._diagnostics.append({"event": "question", "question_id": qid,
                                  "question_class": question_class, "kind": "unbound_clarification"})
        return Reply(text, act, ops=ops)

    def _collect_observations(self, text: str) -> None:
        # Agent input is speaker input. Quoted/generated echoes and control/query
        # turns cannot become source contexts. Collection never creates examples.
        if self.GUESS_ASK and text.rstrip().endswith("?"):
            # A ramble that ENDS in a question still carries statements before it
            # ("i drink too much coffee, there's a roaster near me. what do you think?").
            # Keep only its non-question sentences; a pure question still yields nothing.
            stated = [s for s in re.split(r"(?<=[.!?])\s+", text.strip())
                      if s and not s.rstrip().endswith("?")]
            text = " ".join(stated)
        if (self._wish or not text.strip() or text.rstrip().endswith("?") or
                perception.query(text) or perception.self_query(text) or
                _standalone_cue(text.lower(), CANCEL_CUES + DECLINE_CUES + _AFFIRM_CUES) or
                perception.repudiation(text.lower()) or
                re.match(r"\s*(?:mercy|assistant|model)\s*:", text, re.I) or
                normal(text) in {normal(t) for t in self.session.recent_replies}):
            return
        quoted = [m.span() for m in re.finditer(r'"[^"\n]*"|`[^`]*`|“[^”]*”', text)]
        known = [str(part) for b in self.store.by_id.values()
                 if b.subject == self.about and b.is_live() for part in (b.key, b.value)]
        for value in inquiry.candidates(text, self.session.asked_spans):
            span = source_span(text, value)
            if span is None or any(lo < span[1] and hi > span[0] for lo, hi in quoted):
                continue
            if any(source_span(v, value) is not None for v in known):
                continue
            self.store.learning.remember(self.about, self.about, text, value, self._event_id)
            if self.LEARNING_LOOP:
                self.loop.saw(self.about, value)
        self.session.span_seen = self.store.learning.seen(self.about, self.about)

    def _heap_candidate(self):
        known = {normal(str(part)) for b in self.store.by_id.values()
                 if b.subject == self.about and b.is_live() for part in (b.key, b.value)}
        items = [x for x in self.store.learning.unresolved
                 if x.speaker == self.about and x.subject == self.about and
                 normal(x.value) not in known and x.value.lower() not in self.session.asked_spans and
                 len({normal(c.text) for c in self._question_contexts(x)}) >= inquiry.STEEP_AT]
        items.sort(key=lambda x: (-len({normal(c.text) for c in self._question_contexts(x)}), normal(x.value)))
        return items[0] if items else None

    @staticmethod
    def _question_contexts(item):
        return [c for c in item.contexts
                if source_span(c.text, item.value) == c.span
                and inquiry.question_target(c.text, item.value)]

    def _unrepeated(self, fn, turn: int, tries: int = 6) -> str:
        text = fn(turn)
        if self.prefers(preferences.REPEATING) == "less":
            for offset in range(tries):
                if text not in self.session.recent_replies:
                    break
                text = fn(turn + offset + 1)
        return text

    def learn_pattern(self, surface: str, key: str, provenance: str = "taught") -> str:
        """Store a taught rule as an ordinary belief. Returns the belief id.

        Goes through the public `observe` rather than the store's private
        constructor, so a taught rule is revisable on exactly the same terms as any
        other belief — re-teaching the same surface reinforces it, teaching a
        different target for it is a contradiction the core resolves. The subject is
        SELF: a phrasing Mercy has learned is its OWN competence, not a fact about
        the person who taught it.
        """
        pattern_key = self.PATTERN_PREFIX + surface
        self.store.observe(pattern_key, key, WEIGHT["confirmed"],
                           provenance=provenance, subject=SELF)
        b = view.active(self.store, pattern_key, SELF)
        return b.bid if b else ""

    #: A rule stops being applied once its frequency falls below ½.
    #: Parameter-free: `e = c(f-½)+½`, so `e < ½ ⟺ f < ½`.
    #:
    #: WHAT THAT MEANS IN PRACTICE: one correction retires a rule. A rule's
    #: evidence moves on exactly two events — taught (`w = 1.5`, once) and blamed
    #: for a belief that was corrected (`_blame_premise_rules`, correction weight
    #: ≥ 6). A SUCCESSFUL FIRING ACCRUES NOTHING: `derive` reads the rule's truth
    #: to grade its conclusion and never writes back. So twenty correct parses
    #: leave `f = 1.0`, and the twenty-first turn's correction takes it to
    #: `1.5/(1.5+6) = 0.2`. Measured, I3 (`experiments/induction/RESULTS.md`).
    #:
    #: An earlier version of this comment said "corrected more often than
    #: accepted" and cited M1's `e → 1 − q(1−p)`. BOTH WERE WRONG: there is no
    #: accepted channel, and M1's model assumed firings accrue evidence. The
    #: threshold survives the correction; the story about why did not.
    #:
    #: Not accruing on success is the FEATURE, not an oversight. Silence is never
    #: treated as confirmation — which is exactly why M1b's drift (at `q = 0`
    #: every rule converges to `e → 1` because uncorrected errors register as
    #: support) cannot reach rules here. The cost is that a rule can never build
    #: a track record, so it is maximally brittle and maximally honest at once.
    #: Whether that trade is right is open; see RESULTS.md.
    #:
    #: M1's `(1−q)(1−p)` gap still explains why an UNCORRECTED bad rule survives:
    #: an error nobody flags never becomes evidence, so it stays above the line.
    #:
    #: E2's caveat — confidence answers "how much evidence backs this?", never
    #: "how likely am I to be wrong?" — holds everywhere else and is not waived
    #: by oversight. It does not bite here because `f` is the rule's own record;
    #: that record is CORRECTIONS ONLY, not an accept/correct ratio. The
    #: exemption is specific to beliefs whose evidence is their own outcomes.
    RETIREMENT_FREQUENCY = 0.5

    def learned_patterns(self):
        """Live taught rules still worth applying, longest surface first.

        Before the retirement predicate, a rule discredited six times over — at
        expectation 0.0976 by its own evidence — was still returned here and
        still applied to every utterance, because VALIDATED only means "nothing
        outranks it" and nothing outranks a lone bad rule (M2 route A).
        """
        out = [(b.key[len(self.PATTERN_PREFIX):], b.value)
               for b in view.beliefs_about(self.store, SELF, status=VALIDATED)
               if b.key.startswith(self.PATTERN_PREFIX)
               and b.truth.frequency >= self.RETIREMENT_FREQUENCY]
        return sorted(out, key=lambda p: -len(p[0]))

    def retired_patterns(self):
        """Rules still held but no longer trusted enough to fire — the being
        remembers being taught them, and remembers they did not work out."""
        return sorted(
            (b.key[len(self.PATTERN_PREFIX):], b.value,
             round(b.truth.frequency, 4))
            for b in view.beliefs_about(self.store, SELF, status=VALIDATED)
            if b.key.startswith(self.PATTERN_PREFIX)
            and b.truth.frequency < self.RETIREMENT_FREQUENCY)

    def rule_belief(self, surface: str):
        """The belief that IS the rule for `surface`, or None."""
        return self.store.active_for(self.PATTERN_PREFIX + surface, SELF)

    def _query_subject(self, text: str) -> str:
        """"what is YOUR name" asks about Mercy; "my name" asks about the speaker.
        Queries must follow the same person as assertions, or the being could be
        told something it can never be asked about."""
        if re.search(r"\byour\b", text.lower()):
            return SELF
        # "what did I call you" asks about the being without a possessive
        if re.search(r"\bcall you\b", text.lower()):
            return SELF
        return self.about

    # -- policy + expression ------------------------------------------------

    #: Which acts may pass through the voice realizer. Deliberately narrow:
    #: high-stakes readbacks (self-reports, retractions, core) always print
    #: their canonical text — reading the record back is exactly where
    #: wording must not drift.
    _VOICEABLE = {"commit_active_new", "no_write", "supersede_active",
                  "create_needs_check_preserve_active", "remain_needs_check",
                  "resolve_needs_check_to_active", "answer", "query",
                  "clarify", "social", "valence", "abstain"}

    def respond(self, text: str, *, event_id: Optional[str] = None) -> Reply:
        """handle() + optional voice. Production/console path uses this;
        tests use handle() directly so wording experiments can never move
        the measured behavior."""
        reply = self.handle(text, event_id=event_id)
        if not self.voice or reply is None:
            return reply
        if reply.act not in self._VOICEABLE:
            return reply
        from . import realize
        ops = reply.ops or {}
        extra = {}
        key = str(ops.get("key") or "")
        value = str(ops.get("value") or "")
        # An inquiry carries NO ops on purpose — `understood` is derived from that
        # field, and a question is not a comprehension. So the span it is asking
        # about is taken from the pending slot instead, and marked `must_keep` so a
        # rendering cannot quietly drop the one word the question exists to say.
        asking = self.session.awaiting_key_for
        if reply.act == "abstain" and asking:
            value = asking
            key = self.session.proposed_key or ""
            extra["must_keep"] = asking
        plan = realize.Plan(act=reply.act, text=reply.text, key=key,
                            value=value, extra=extra)
        reply.text = realize.render(plan, backend=self.voice)
        return reply

    def handle(self, text: str, *, event_id: Optional[str] = None) -> Reply:
        greeted = False
        if self.PLAIN_VOICE:
            m = _GREETING_LEAD.match(text or "")
            rest = m.group("rest") if m else (text or "")
            if _PHATIC.fullmatch(rest.strip().lower()):
                text = "hi"                       # small talk: just greet back
            elif m and len(_tokens(rest)) >= 2:
                text, greeted = rest, True
        return self._handle(text, event_id=event_id, greeted=greeted)

    def _handle(self, text: str, *, event_id: Optional[str] = None,
                greeted: bool = False) -> Reply:
        # Default identity is content-addressed; callers may supply stable replay IDs.
        self._event_id = event_id if event_id is not None else identity(self.about, normal(text))
        self._binding_context = None
        self._diagnostics = []
        self._turn_text = text
        self._question_issued = False
        self._answered_question = None
        explicit = (perception.assertion(text) or perception.self_assertion(text) or
                    self._plural_assertion(text) or perception.query(text) or perception.self_query(text))
        self._wish = None if explicit else preferences.read(text)
        valid_before = {e.example_id for e in self.store.learning.examples if e.valid}
        beliefs_before = set(self.store.by_id)
        previous_binding = self.last_belief_id
        # HEAR-NO: what the PREVIOUS turn wrote, for "ugh, no" right after it
        self._prev_write_bid = self.session.last_write_bid
        self.session.last_write_bid = None
        self._prev_retracted = self.session.last_retracted       # PHASE-A undo-an-undo
        self.session.last_retracted = None
        if self.LEARNING_LOOP:
            loop_prev, self.session.loop_asked = self.session.loop_asked, None
            loop_before = self._loop_signature()
        reply = self._handle_inner(text)
        self._collect_observations(text)
        if reply.act != "abstain":
            self.session.abstain_count = 0
            self.session.focus_misses = 0
        ops = reply.ops or {}
        if ops.get("op") == "observe":
            observed = self.store.live_for_key_value(ops["key"], ops["value"], ops["subject"])
            if observed is not None and reply.act != "no_write":
                self.session.last_write_bid = observed.bid
            self._diagnostics.append({"event": "fact_observed", "subject": ops["subject"],
                                      "key": ops["key"], "value": ops["value"],
                                      "binding_id": observed.bid if observed else None,
                                      "new_admission": bool(observed and observed.bid not in beliefs_before),
                                      "transition": reply.act})
            if self._answered_question and observed:
                self._diagnostics.append({"event": "binding", "question_id": self._answered_question.question_id,
                                          "binding_id": observed.bid, "subject": observed.subject,
                                          "key": observed.key, "value": observed.value,
                                          "source_event_id": self._answered_question.source_event_id})
        previous = self.store.by_id.get(previous_binding)
        targeted_previous = previous is not None and (
            (previous.key == ops.get("key") and previous.subject == ops.get("subject")) or
            (previous.subject == ops.get("subject") and normal(str(previous.value)) == normal(str(ops.get("value", "")))))
        if (targeted_previous and ops.get("op") == "observe" and
                ops.get("provenance") == "input" and
                re.search(r"\b(?:misheard|misunderstood|misinterpreted|i meant)\b", text, re.I)):
            self.store.learning.invalidate_binding(previous_binding, self._event_id)
        pending = self._binding_context
        if pending and ops.get("op") == "observe":
            key, value = ops["key"], ops["value"]
            belief = self.store.live_for_key_value(key, value, pending.subject)
            if belief is not None and pending.source_span is not None:
                source = SourceContext(pending.source_event_id, self.about, pending.subject,
                                       pending.source_text, pending.source_span)
                example = self.store.learning.resolve(source, key, value, self._event_id,
                                                       belief.bid, pending.question_id)
                self._diagnostics.append({"event": "binding", "question_id": pending.question_id,
                                          "binding_id": belief.bid, "source_event_id": source.event_id,
                                          "key": key, "value": value, "subject": pending.subject})
                self._diagnostics.append({"event": "learning", "disposition": "added" if example else "duplicate_or_disabled",
                                          "example_id": example.example_id if example else None})
        for e in self.store.learning.examples:
            if e.example_id in valid_before and not e.valid:
                self._diagnostics.append({"event": "learning", "disposition": "invalidated",
                                          "example_id": e.example_id, "reference": e.retraction_ref,
                                          "binding_id": e.binding_id})
        # Legacy forward-slot callers still create through compatibility setters.
        p = self.session.pending
        if p and not p.question_id:
            p.speaker = self.speaker
            p.subject = p.subject or self.about
            p.source_text = text
            p.source_span = (0, len(text)) if text else None
            p.source_event_id = self._event_id
            p.question_id = identity(self._event_id, p.kind, p.key or p.value or "")
            self._diagnostics.append({"event": "question", "question_id": p.question_id,
                                      "kind": p.kind, "subject": p.subject,
                                      "question_class": p.question_class})
        reply.diagnostics.extend({"event_id": self._event_id, **d} for d in self._diagnostics)
        reply.event_id = self._event_id
        self._binding_context = None
        self._event_id = ""
        if self.PLAIN_VOICE:
            reply.text = _plain(reply.text)
            if greeted:
                reply.text = "Hi! " + reply.text
        self.session.recent_replies.append(reply.text)
        del self.session.recent_replies[:-self.session.RECENT_REPLIES]
        if self.LEARNING_LOOP:
            self._loop_after(text, reply, loop_prev, loop_before)
        return reply

    def _handle_inner(self, text: str) -> Reply:
        low = text.strip().lower()
        if not low:
            self.session.take_pending()
            self.session.last_unparsed = None
            return Reply("(say something)", "noop")

        # The awaiting slot lives for exactly ONE turn: take it now and clear it,
        # so each route below either consumes it deliberately or drops it. It
        # used to persist until some later short utterance happened to satisfy
        # the bare-value guard, which let an abandoned question capture an
        # unrelated reply many turns afterwards -- and capture it as a forced
        # `correction`, the strongest write the being has. Asking a second
        # question just overwrites the field, so "newest question wins" holds.
        # Same single-turn discipline as the awaiting slot below, and for the
        # same reason: a remembered failure that outlives its turn gets consumed
        # by an unrelated later sentence. This field reintroduced that staleness
        # bug in a new place; a test caught it.
        self._unparsed = self.session.last_unparsed
        self.session.last_unparsed = None
        # The REVERSE pending slot: `inquiry` asked which key an unplaced VALUE
        # belongs under, and this turn should be the key. Consumed before the
        # forward slot and cleared unconditionally, on the same one-turn discipline
        # as `awaiting_value_for` — a question left hanging goes stale and starts
        # answering itself from unrelated later sentences.
        pending = self.session.take_pending()
        if self._wish:
            behaviour, direction = self._wish
            self.learn_preference(behaviour, direction)
            self.session.last_unparsed = None
            self._diagnostics.append({"event": "policy", "speaker": self.about,
                                      "behavior": behaviour, "direction": direction})
            return Reply(preferences.acknowledge(behaviour, direction), "preference",
                         ops={"op": "prefer", "key": behaviour, "value": direction,
                              "subject": self.about})
        if pending:
            self._diagnostics.append({"event": "question_consumed", "question_id": pending.question_id})
        if pending and (pending.speaker != self.speaker or pending.subject not in (self.about, SELF)):
            pending = None
        if pending and pending.kind == "confirm_change":
            settled = self._settle_change(text, low, pending)
            if settled is not None:
                return settled
            pending = None                       # unanswered: dropped, one-turn discipline
        if pending and pending.kind == "confirm_drop":
            b = self.store.by_id.get(pending.value)
            if b is not None and self._retractable(b):
                if _standalone_cue(low, _AFFIRM_CUES) or _has_cue(low, _FRUSTRATION_CUES):
                    return self._drop(b, "confirmed_drop", "Done")
                if (_standalone_cue(low, _REJECT_CUES) or _has_cue(low, _KEEP_CUES)
                        or {"no", "nope", "nah"} & set(_tokens(low)[:3])):
                    # "what? no, keep that" must keep it (claude_2, turn 6)
                    whose = "my" if b.subject == SELF else "your"
                    return Reply(f"Okay — keeping {whose} {b.key} as {b.value}.", "clarify_declined",
                                 ops={"op": "clarify", "key": b.key, "disposition": "kept"})
            pending = None
        if self.HEAR_NO and getattr(self, "_prev_retracted", None) and _has_cue(low, _KEEP_CUES):
            # PHASE-A undo-an-undo: "keep that / put it back" right after a retraction
            subj, key, value = self._prev_retracted
            self.store.observe(key, value, WEIGHT["confirmed"], subject=subj)
            b = self.store.active_for(key, subj)
            whose = "my" if subj == SELF else "your"
            return Reply(f"Sorry — put it back: {whose} {key} is {value}.", "commit_active_new",
                         ops={"op": "observe", "key": key, "value": value, "subject": subj,
                              "strength": "confirmed", "provenance": "input",
                              "gate": "undo_retraction"})
        if pending and pending.kind == "focus_check":
            settled = self._settle_focus_check(low, pending)
            if settled is not None:
                return settled
            pending = None
        if self.HEAR_NO:
            rejected = self._hear_no(text, low)
            if rejected is not None:
                return rejected
        if pending and pending.kind == "need_key":
            placed = self._place_pending(text, pending)
            if placed is not None:
                self.session.ignored_asks = 0
                return placed
            if pending.question_class == "proactive":
                self.session.ignored_asks += 1       # answered with something else
        pending_key = pending.key if pending and pending.kind == "need_value" else None
        pending_subject = pending.subject if pending_key else None
        pending_source = pending.source_text if pending_key else None
        if pending_key is not None:
            whose = "my" if pending_subject == SELF else "your"
            # An explicit assertion is a FACT, however many cue words it happens
            # to contain -- the same guard the valence and repudiation routes
            # below already apply. Without it, "My city is Skiptown" cancels the
            # question and the fact is lost (review R1).
            explicit = (perception.assertion(text) is not None
                        or perception.self_assertion(text) is not None)
            # "I don't know" is not a value. Every phrase in DECLINE_CUES passes
            # `resolvable_value`, so without this the being records the user's
            # city as "i don't know" -- at correction strength.
            if not explicit and _standalone_cue(low, DECLINE_CUES):
                return Reply(f"No problem — I'll leave {whose} {pending_key} "
                             f"as it is.", "clarify_declined",
                             ops={"op": "clarify", "key": pending_key,
                                  "disposition": "declined"})
            if not explicit and _standalone_cue(low, CANCEL_CUES):
                return Reply(f"Dropped — I won't ask about {whose} "
                             f"{pending_key} again.", "clarify_declined",
                             ops={"op": "clarify", "key": pending_key,
                                  "disposition": "cancelled"})

        # being taught a new way of saying something
        taught = perception.teaching(text)
        if taught is not None:
            surface, key = taught
            self.learn_pattern(surface, key)
            return Reply(f"Learned: \"{surface}\" tells you my {key}.", "learn",
                         ops={"op": "learn_pattern", "surface": surface, "key": key})

        # valence is explicitly NOT evidence. A conversational prefix carries
        # no force: "Thank you. What is my coffee?" must still answer the query
        # (pilot R1): the valence routes yield when the turn also CONTAINS a
        # question or instruction, not just when it contains an assertion.
        # Questions can appear in a LATER segment, so check segments too.
        _has_question = (perception.query(text) is not None
                         or perception.self_query(text) is not None
                         or any(perception.query(seg.strip()) is not None
                                for seg in re.split(r"[.!?]\s+", text)
                                if seg.strip()))
        if (any(c in low for c in perception.PRAISE_CUES)
                and perception.assertion(text) is None
                and not _has_question):
            return Reply("Thanks!" if self.PLAIN_VOICE else
                         "Thanks — though that doesn't change what I believe.", "valence",
                         ops={"op": "valence", "polarity": "praise"})
        if (any(c in low for c in perception.CRITICISM_CUES)
                and perception.assertion(text) is None
                and not _has_question):
            return Reply("Noted. That doesn't change what I believe either — "
                         "only evidence does.", "valence",
                         ops={"op": "valence", "polarity": "criticism"})

        # repudiation: the last thing I recorded was never valid
        if perception.repudiation(low) and perception.assertion(text) is None:
            b = view.get(self.store, self.last_belief_id) if self.last_belief_id else None
            if (b is not None and self.HEAR_NO
                    and b.bid != getattr(self, "_prev_write_bid", None)):
                # PHASE-A: the belief was NOT written on the previous turn, so this is a
                # blind delete of something older -- ask first. Live: "it wasn't a query.
                # i said i live near the coast" deleted a true `animal behavior` here.
                if self._permit_question("reactive", "confirm_drop"):
                    self.session.pending = PendingInteraction(
                        "confirm_drop", self.speaker, b.subject, key=b.key, value=b.bid)
                    whose = "my" if b.subject == SELF else "your"
                    return Reply(f"Want me to drop {whose} {b.key} = {b.value}?", "clarify",
                                 ops={"op": "clarify", "key": b.key, "gate": "rejection",
                                      "disposition": "confirm_drop"})
                return Reply("I'll leave what I have as it is for now.", "clarify_declined",
                             ops={"op": "clarify", "key": b.key, "gate": "rejection"})
            if b is not None:
                if self.HEAR_NO:
                    self.session.last_retracted = (b.subject, b.key, b.value)
                try:
                    restored = self.store.retract(self.last_belief_id, reason="misheard")
                except ValueError as exc:
                    return Reply(f"I can't retract that — {exc}", "refuse",
                                 ops={"op": "retract", "target": "last"})
                self.last_belief_id = None
                msg = f"Retracted: I should never have recorded {b.key} = {b.value}."
                if restored:
                    r = view.get(self.store, restored[0])
                    msg += f" Restored what it displaced: {r.key} = {r.value}."
                return Reply(msg, "retract", ops={"op": "retract", "target": b.bid})
            return Reply("I don't have a recent belief to retract.", "refuse",
                         ops={"op": "retract", "target": "last"})

        sq = perception.self_query(text)
        if (sq is None and self.GUESS_ASK
                and re.match(r"\s*what (?:do|else do) you know about me\b", low)):
            sq = "known"          # "...so far?" / "...by now?" break the perception pattern
        if sq is not None:
            # Introspection is neither an answer nor a topic change, so it is
            # the one route that PRESERVES a pending question instead of
            # dropping it (review R2). Assertions, queries and ellipsis still
            # drop it -- that is what closed the staleness bug and it stays
            # closed.
            r = self._self_report(sq, pending=(pending_key, pending_subject))
            r.ops = {"op": "self_query", "kind": sq}
            return r

        q = perception.query(text)
        if q is None:
            # a question in a trailing segment still answers (pilot R1)
            for seg in reversed([s.strip() for s in re.split(r"[.!?]\s+", text)
                                 if s.strip()]):
                q = perception.query(seg)
                if q is not None:
                    break
        if q is not None:
            q_subject = self._query_subject(text)
            r = self._answer(q, q_subject)
            r.ops = {"op": "query", "key": q}
            self._set_focus(q, q_subject)            # a query sets the topic too
            return r

        # social register: greetings/closings carry no belief and must not hit
        # the abstain lecture. The reply claims nothing about the world.
        _soc = perception.social(text)
        if _soc is not None:
            if _soc == "greeting":
                return self._question_reply("Hi! What's going on with you?" if self.PLAIN_VOICE else
                             "Morning. What would you like to tell me — or "
                             "should I say back what I've been holding?",
                             "social", question_class="proactive", ops={"op": "social", "kind": "greeting"})
            return Reply("Goodnight. Everything you told me today is kept.",
                         "social", ops={"op": "social", "kind": "closing"})

        # "your name is X" addresses MERCY — checked first, because "your" is more
        # specific than the first-person forms and this is the path that reaches the
        # constitution
        mine = perception.self_assertion(text)
        if mine is not None:
            if pending_key == mine[0] and pending_subject == SELF:
                self._answered_question = pending
            return self._assert(text, *mine, subject=SELF, keyed=True)

        pair = self._plural_assertion(text) or perception.assertion(text)
        if pair is None:
            # Tier-1 inverted/interposed shapes ('austin is my city',
            # 'my pet is, like, often a cat'). Deliberately NOT inside
            # perception.assertion: that surface feeds parser/rule_backend
            # and its behaviour is hash-pinned by the frozen corpus gate.
            # Gate receipt: experiments/frontier/out/fl-tier1-20260918T142717Z
            pair = perception.tier1_assertion(text)
        if pair is not None:
            if pending_key == pair[0] and pending_subject == self.about:
                self._answered_question = pending
            return self._assert(text, *pair, keyed=True)

        # value-directed correction: "actually it's not london, it's leeds" —
        # names the VALUE, not the key. Find the key that holds the wrong value
        # and correct it. (Live mirror evidence 2026-09-12: previously reached
        # the ambiguous-clarify route and the correction was lost.)
        vc = perception.value_correction(text)
        if vc is not None:
            old, new = vc
            about = pending_subject or self.about
            # find slots whose ACTIVE value is `old`
            cands = []
            for b in self.store.by_id.values():
                if b.subject != about or not b.is_live():
                    continue
                act = self.store.active_for(b.key, about)
                if act is not None and act.value.lower() == old:
                    cands.append(b.key)
            cands = sorted(set(cands))
            if len(cands) == 1:
                return self._assert(text, cands[0], new,
                                    forced_strength="correction",
                                    subject=about,
                                    authoritative=self.CONFIRM_GATE)  # names the old value
            if len(cands) > 1:
                return self._question_reply(f"{old.capitalize()} is recorded under several "
                             f"things ({', '.join(cands)}) — which one?",
                             "clarify",
                             ops={"op": "clarify", "key": None})
            return Reply(f"I don't have {old} recorded as anything — nothing "
                         f"to correct.", "answer")

        # "that's wrong" is ambiguous (misheard? or changed?) — ask, don't guess
        if any(c == low.strip(".!") or c in low for c in perception.WRONG_CUES):
            if self.focus_key:
                if not self._permit_question("reactive", "correction"):
                    return Reply("Please state the correction explicitly.", "abstain")
                # capture the SUBJECT with the key: the correction must land on
                # the belief under discussion, not default back to the speaker
                self.session.awaiting_value_for = self.focus_key
                self.session.awaiting_subject = self.session.focus_subject
                if self.CONFIRM_GATE and self.session.pending is not None:
                    self.session.pending.correcting = True   # prereg Amendment A1
                whose = "my" if self.session.focus_subject == SELF else "your"
                return Reply(f"Sorry — what should {whose} {self.focus_key} be?", "clarify",
                             ops={"op": "clarify", "key": self.focus_key})
            return self._question_reply("Which thing is wrong? Name it and I'll fix it.", "clarify",
                         ops={"op": "clarify", "key": None})

        # a bare value answering my clarification question ("purple").
        # Reads the slot taken at the top of the turn, not the live field: by
        # here the field is already cleared, so an unanswered question is dropped
        # rather than left armed for a later unrelated utterance.
        # answers to a pending question, wrapped in agreement: "teal yeah",
        # "yeah leeds, that's right" — strip the affirmation, then the same
        # resolvable-value guard applies to what remains.
        if pending_key:
            cand = perception.strip_affirmation(low)
            if cand != low:
                low_eff = cand
            else:
                low_eff = low
            # An echo of the asked-about utterance is not an answer: the text
            # failed to parse once already; writing it now would record e.g.
            # "work = still working late" at correction strength, and believing
            # it. pending_source came out of the field at the top of the turn.
            if pending_source and (perception.normalise(low_eff)
                                   == perception.normalise(pending_source)):
                # the question was already asked; re-prompting the same turn
                # must not re-spend budget, or ask/echo pairs re-arm forever.
                return Reply(f"That's the same phrasing — if that's the real "
                             f"answer, say it as \"my {pending_key} is ...\"",
                             "clarify",
                             ops={"op": "clarify", "key": pending_key})
            if perception.resolvable_value(low_eff) and len(low_eff.split()) <= 4:
                # A2 (TR5, measured 2026-09-16): a slot answer is NOT a
                # correction. Forcing correction strength handed a bare word
                # the whole accumulated weight of what it displaced
                # (`_weight_for` margin rule), which is the correction
                # ratchet's live arming path: 6x "my drink is tea" then one
                # word "coffee" lands more confident than what it replaced.
                # A plain strength read (usually "confirmed") fixed precision
                # 0.125 -> 0.192 on llama with both stubbornness gates held.
                self._answered_question = pending
                if self.CONFIRM_GATE and getattr(pending, "correcting", False):
                    # answering "what should it be?" after "that's wrong": a proposed
                    # correction, confirmed like any other (A4 withdrew A1's one-turn
                    # force: on the replay it forced `city = just tea` / `anyone's` and
                    # retired a good rule). Labelled `correction` so the gate sees it.
                    return self._assert(text, pending_key, low_eff.strip(".!?"),
                                        forced_strength="correction",
                                        subject=pending_subject)
                return self._assert(text, pending_key, low_eff.strip(".!?"),
                                    subject=pending_subject)

        # ellipsis: value with no key ("make it purple") -> resolve from focus
        focus = perception.focus_assertion(text, self.focus_key)
        if focus is not None:
            key, value, forced = focus
            if key is None:                          # nothing under discussion
                return self._question_reply("I'm not sure what you're referring to — "
                             "which thing do you mean?", "clarify",
                             ops={"op": "clarify", "key": None})
            return self._assert(text, key, value, forced_strength=forced,
                                subject=self.session.focus_subject)

        # a rule someone taught me — language competence read from the store.
        # Secondhand by construction: it weighs half of a direct statement
        # (provenance governs trust; store._PROVENANCE_WEIGHT).
        # Offered ONE RULE AT A TIME so the agent knows which one fired, which is
        # what lets the resulting belief carry a DERIVED_FROM edge back to it.
        # `learned_patterns()` is already sorted longest-surface-first and
        # `try_learned` returns its first match, so match order is unchanged —
        # this is the same selection, asked one question at a time. (Returning
        # the surface from `try_learned` would be tidier, but `perception.py` is
        # the parser's contract surface and stays untouched.)
        for surface, target in self.learned_patterns():
            learned = perception.try_learned(text, [(surface, target)])
            if learned is not None:
                rule = self.rule_belief(surface)
                return self._assert(
                    text, *learned, provenance="taught",
                    premise_bid=rule.bid if rule is not None and rule.is_live()
                    else None)

        # honest abstention — never guess a belief into the store.
        # Remember the sentence, though: it is a labelled example of language
        # this being cannot handle, in the speaker's own words, and if the next
        # turn rephrases it the pair becomes a rule (see `_induce_from_unparsed`).
        # Ask instead of just abstaining (Q0: 86% of failures carry a key the
        # parser can carry; Q1: a small ask budget cuts wrong writes 42→10).
        # One question per failure at most, a budget per conversation.
        # Note what was heard BEFORE `_maybe_ask` can end the turn. Curiosity has to
        # accumulate across every miss, not only the ones that fall through: while
        # this ran afterwards, any turn `_maybe_ask` claimed was invisible to
        # steeping, and spans the speaker raised repeatedly never reached the
        # threshold.
        self._collect_observations(text)
        ranked = inquiry.candidates(text, self.session.asked_spans)
        question_seen = {item.value: {normal(c.text) for c in self._question_contexts(item)}
                         for item in self.store.learning.unresolved
                         if item.speaker == self.about and item.subject == self.about}
        steeped = next((span for span in ranked if len(question_seen.get(span, ()))
                        >= inquiry.STEEP_AT and inquiry.question_target(text, span)), None)

        # A STEEPED span outranks `_maybe_ask`. Both are asking questions, and their
        # records are not comparable: `_maybe_ask` needs the KEY to appear in the
        # text, so it is blind to the ~75% of utterances carrying only a value, fires
        # on 1.8% of failures, and AL5 measured 42 asks -> 6 writes -> 0 correct. It
        # also grabs the answer slot with the worse question — live, it asked about
        # "coffee" because the word appeared, and the speaker's "my pet" (meant for
        # the cat) was stored as `favorite coffee = my pet`.
        if steeped is None and not self.GUESS_ASK:
            # Under GUESS_ASK the first-hearing inquiry replaces this: live, its "I'm not
            # sure I follow — what should I put down as your X?" fired on any key word
            # inside a ramble and was the most frequent form-like line (the partner:
            # "um, not coffee? you mean, a roaster?"). experiments/first_turns/RESULT.md
            asked = self._maybe_ask(text)
            if asked is not None:
                return asked

        self.session.last_unparsed = text
        self.session.abstain_count += 1
        self.session.focus_misses += 1

        # ASK ABOUT WHAT WAS HEARD. Both `"I don't follow."` returns that used to
        # stand here are gone. Measured reason: on a 400-turn live run against a
        # capable partner that string was emitted 376 times, Mercy accepted ZERO
        # propositions, and the partner spent the conversation diagnosing Mercy
        # instead of talking about itself. The one utterance in that run that named
        # specific content back — "you keep mentioning 'logs'..." — was answered
        # immediately and substantively. Content-free apologies never were.
        # See experiments/frontier/STATE_BACKLOG.md.
        #
        # ORDERING. With `hint=False` the question is the WHOLE repertoire: that mode
        # had exactly one string and is what this replaces. With `hint=True` the
        # existing ladder still runs first — it teaches the format once and can name
        # the live topic, both of which are pinned contracts and both of which say
        # something a bare span question cannot — and inquiry becomes its fallback,
        # replacing the two content-free generics at the bottom.
        if self.prefers(preferences.TALKING) == "less":
            if self.session.silent_run < self.SILENCE_TURNS:
                self.session.silent_run += 1
                return Reply("", "silent")
            self.session.silent_run = 0
            self.store.policy.clear(self.about, preferences.TALKING)
            self._diagnostics.append({"event": "policy_expired", "behavior": "talking",
                                      "subject": self.about, "reason": "silence_served"})
        if not self.hint or self.prefers(preferences.EXPLAINING) == "less":
            return self._inquire(text, steeped) or Reply(
                self._unrepeated(inquiry.empty, self.session.abstain_count), "abstain")
        return self._abstain_ladder(text, steeped)

    def _inquire(self, text: str, span: Optional[str]) -> Optional[Reply]:
        trigger_id = self._event_id or identity(self.about, normal(text))
        if span is not None and not inquiry.question_target(text, span):
            self._diagnostics.append({"event": "question_target_skipped", "value": span,
                                      "reason": "source_has_referential_alternative"})
            span = None
        first = False
        if span is None:
            if self.LEARNING_LOOP and self.GUESS_ASK:
                queued = self._loop_agenda(trigger_id)
                if queued is not None:
                    return queued
            item = self._heap_candidate()
            if item is None:
                if not self.GUESS_ASK:
                    return None
                # FIRST HEARING: nothing has steeped, so ask about THIS turn's best span
                # rather than wait for a repeat that an impatient person never gives
                # GUESS FIRST: prefer a span Mercy can guess a key for ("leeds" in "a trip
                # to leeds" -> city) over the top-ranked one ("trip")
                # Only spans `_collect_observations` ACCEPTED from this very turn -- it
                # already refuses quotes, questions, directives and Mercy's own echoes;
                # remembering spans directly here bypassed that (a quoted "reading
                # logs" became a source context; test_learning_integration caught it).
                fresh = {}
                for x in self.store.learning.unresolved:
                    ctx = next((c for c in x.contexts if c.event_id == self._event_id), None)
                    if (ctx is not None and x.speaker == self.about and x.subject == self.about
                            and x.value.lower() not in self.session.asked_spans
                            and x.value.lower() not in self.session.first_asked):
                        fresh[x.value] = ctx
                cands = [c for c in inquiry.candidates(text, self.session.asked_spans)
                         if c in fresh and inquiry.question_target(text, c)][:5]
                # a fragment never beats the phrase it sits inside: "old" in "old maps"
                # must not be guessed at on its own (the prior indexes bare words)
                # LEARNING-LOOP: unless THIS speaker has taught Mercy that fragment before
                # ("mocha" inside "mocha after lunch") -- their own evidence, never the prior
                taught = (lambda c: self.LEARNING_LOOP and any(
                    (self.about, f) in self.loop.kp.pos for f in key_feats(c)))
                ranked = [c for c in cands if taught(c) or not any(
                    c != d and set(_tokens(c)) < set(_tokens(d)) for d in cands)]
                if self.LEARNING_LOOP:
                    span = self._loop_pick(ranked)
                else:
                    span = next((c for c in ranked if self._guess_key(text, c)[0]),
                                ranked[0] if ranked else None)
                if span is None:
                    return None
                source = fresh[span]
                first = True
            else:
                span = item.value
                source = next(reversed(self._question_contexts(item)), None)
        else:
            source = self.store.learning.remember(self.about, self.about, text, span, trigger_id)
        if source is None or not self._permit_question("proactive", "inquiry"):
            return None
        if first:
            # a first-hearing ask does not spend the span: if it is ignored and later
            # repeats, the steeped path may still ask it once
            self.session.first_asked.add(span.lower())
        else:
            self.session.asked_spans.add(span.lower())
        loop_shape, loop_keys = None, ()
        if self.LEARNING_LOOP and self.GUESS_ASK:
            # the question's KIND comes from the key vector's shape (prereg §4.3)
            loop_shape, offered = self._loop_shape(span)
            loop_keys = tuple(offered)
            guess = offered[0] if loop_shape == "closed" else None
            guess_source, suggestion = "vector", None
        elif self.GUESS_ASK:
            guess, guess_source, suggestion = self._guess_key(source.text, span)
        else:
            suggestion = self.suggest_key(source.text, span)
            guess = suggestion.key if suggestion else inquiry.rank_key(span, self._recent_keys())
            guess_source = None
        p = PendingInteraction("need_key", self.speaker, self.about, value=span,
                               source_text=source.text, source_span=source.span, source_event_id=source.event_id,
                               question_id=identity(trigger_id, "need_key", span, str(self.session.ask_count)),
                               proposed_key=guess, question_class="proactive", trigger_event_id=trigger_id,
                               loop_keys=loop_keys)
        self.session.pending = p
        self._diagnostics.append({"event": "question", "question_id": p.question_id, "kind": p.kind,
                      "source_event_id": source.event_id, "trigger_event_id": trigger_id,
                      "source_span": list(source.span), "source_text": source.text, "value": span,
                      "subject": self.about, "question_class": "proactive",
                      "suggestion": asdict(suggestion) if suggestion else None,
                      **({"guess": guess, "guess_source": guess_source, "first_hearing": first}
                         if self.GUESS_ASK else {})})
        turn = self.session.abstain_count
        if loop_shape is not None:
            self.session.loop_asked = {"value": span, "move": loop_shape, "key": guess,
                                       "feats": move_feats(span, self._prior_key(span) is not None)}
            self._diagnostics[-1]["loop_move"] = loop_shape
        if loop_shape == "choice":
            message = inquiry.compose_choice(span, loop_keys[0], loop_keys[1], turn)
        elif loop_shape == "name":
            message = inquiry.compose_name(span, turn)
        elif first:
            message = (inquiry.compose_first_closed(span, guess, turn) if guess else
                       inquiry.compose_first(span, turn))
        else:
            message = (inquiry.compose_closed(span, guess, turn) if guess else
                       inquiry.compose(span, turn))
        return Reply(message, "abstain")

    def _abstain_ladder(self, text: str, steeped: Optional[str]) -> Reply:
        """The `hint=True` repertoire. Its first two rungs say things a span question
        cannot — the accepted format, and the name of the live topic — and both are
        pinned by tests. `_inquire` is the fallback BELOW them, replacing the two
        content-free generics this ladder used to end on."""
        # First failure in the conversation: say the shape ONCE. After that the
        # lecture is noise — a short honest miss, optionally anchored to what we
        # were talking about (the focus is conversational context, not belief).
        if (self.session.abstain_count == 1 and not self.session.taught_format
                and not self.GUESS_ASK):
            # FIRST-TURNS: the format lecture was Mercy's first words to every new
            # partner ("Try: my <thing> is <value>"); an impatient person quits on it.
            self.session.taught_format = True
            return Reply("I didn't catch that. Try: \"my <thing> is <value>\", "
                         "\"what is my <thing>?\", or /help", "abstain")
        # A QUESTION ABOUT CONTENT OUTRANKS EVERY GENERIC BELOW. This is the fix for
        # the absorbing ladder: measured on a 400-turn live run, "Moving on from
        # that" was 137 of 192 abstentions (71%) and every rung under it became
        # unreachable — the CB5 bug ("after ~6 misses every later miss read 'I'm
        # lost' — 77.4% of all turns") reappearing, because CB5's fix resets only on
        # a NON-abstain and a conversation Mercy never parses has none.
        #
        # Tightening `>=` to `==` was tried and is WRONG: `n >= 6` absorbs exactly as
        # hard, so it only changed which string repeated. What actually breaks the
        # absorption is having something specific to say. `asked_spans` stops this
        # from absorbing in turn — a repeated utterance yields no NEW span, so
        # genuinely contentless input still falls through to the ladder, which is
        # what the rungs below are for.
        asked_now = self._inquire(text, steeped)
        if asked_now is not None:
            return asked_now
        if self.GUESS_ASK:
            toks = _tokens(text)
            if _INVITE.search(text):
                for key, question in _STARTERS:
                    if self.store.active_for(key, self.about) is None:
                        self.session.awaiting_value_for = key
                        self.session.awaiting_subject = self.about
                        return Reply(question, "abstain")
            if text.rstrip().endswith("?") and ({"you", "your", "you're", "youre"} & set(toks)):
                # A question ABOUT Mercy it can't answer from records: say so plainly and
                # turn it back, instead of "were you still talking about X?" -- the line
                # right before 2 of the 3 baseline quits.
                held = sorted((b for b in self.store.by_id.values()
                               if b.subject == self.about and b.status == VALIDATED
                               and self._retractable(b)), key=lambda b: b.last_step)
                if held:
                    # PHASE-A: turn back to what they actually told us, not "how about you?"
                    # right after they said it (claude_2, turn 3)
                    b = held[-1]
                    return Reply(f"I'm more of a listener — you said your {b.key} is {b.value}. "
                                 f"Tell me more about that?", "abstain")
                return Reply(self._unrepeated(lambda i: _TURN_BACK[i % len(_TURN_BACK)],
                                              self.session.abstain_count), "abstain")
        # MA1: a dead topic goes quiet BEFORE any amount of running has passed.
        # Measured on the mirror run: p90 of a key's re-mention gap is 10
        # turns; after ten unanswered misses the topic is gone (CB5's central
        # failure was that "I'm lost" never let go of it).
        if self.session.focus_misses >= self.session.QUIET_THRESHOLD:
            return Reply("Moving on from that — I wasn't keeping up. "
                         "Let's talk about something else.", "abstain")
        # CB: a being that has missed several in a row must say so. Not the
        # same sentence — a different posture: a being that knows it is not
        # keeping up.
        n = self.session.abstain_count
        if n >= 6 and not self.GUESS_ASK:
            return Reply("I'm lost — we've been here a while and I'm not "
                         "taking any of it down. If you state it plainly "
                         "(\"my <thing> is <value>\") I'll get it.",
                         "abstain")
        if n >= 3 and self.GUESS_ASK:
            # A-F1: this rung repeated VERBATIM three times before a live quit. Rotate
            # plain lines, name what was heard, never repeat the previous reply.
            heard = inquiry.askable(text) if text else None
            options = ([f"Got it — {heard}. Keep going, I'm listening."] if heard else []) + \
                list(_MISSED_ROTATION)
            last = self.session.recent_replies[-1] if self.session.recent_replies else None
            pick = next((o for o in options[n % len(options):] + options[:n % len(options)]
                         if o != last), options[0])
            return Reply(pick, "abstain")
        if n >= 3:
            return self._question_reply("I've missed several in a row now — sorry. Say it "
                         "another way?", "abstain", question_class="proactive")
        if self.focus_key:
            whose = "my" if self.session.focus_subject == SELF else "your"
            asked = self._question_reply(f"I'm not following — were you still talking about "
                         f"{whose} {self.focus_key}?", "abstain", question_class="proactive")
            if self.HEAR_NO and asked.text.endswith("?"):
                # arm the answer, or "yes" falls back into this same line forever
                self.session.pending = PendingInteraction(
                    "focus_check", self.speaker, self.session.focus_subject or self.about,
                    key=self.focus_key)
            return asked
        # The ladder used to end on a second content-free generic. `_inquire` already
        # ran above and found nothing askable, so this is the honest bottom: say the
        # miss plainly, rotated, and never as one fixed string.
        return Reply(self._unrepeated(inquiry.empty, self.session.abstain_count), "abstain")

    #: At most this many clarifying questions per conversation. Asking is the
    #: measured lever (Q1: even a 5% budget cuts wrong writes 42→10); the cap
    #: keeps a confused stream from becoming an interrogation.
    ASK_BUDGET = 5

    def _maybe_ask(self, text: str) -> Optional[Reply]:
        """Turn a failed parse into ONE targeted question when the turn names
        something we already carry. A question that lands in askable space
        (Q0: slot-named tokens) converts silent loss into evidence; one that
        misses costs nothing but a turn of goodwill, so the budget stays small.
        """
        tokens = set(re.findall(r"[a-z][a-z'-]{2,}", text.lower()))
        # Askable keys: what the user has told us (ordinary user-subject slots)
        # plus the canonical conversational vocabulary. Constitutional keys
        # and pattern: rules are EXCLUDED — they are not facts about the person,
        # and AL measured the nonsense questions they generate ("asks about
        # identity:creator").
        known = {b.key for b in self.store.by_id.values()
                 if b.subject == self.about
                 and not b.key.startswith(("pattern:", "identity:",
                                           "value:", "bound:"))}
        known |= {"name", "city", "hobby", "favorite color", "favorite coffee",
                  "job", "work", "pet", "birthday"}

        def _match(k: str) -> bool:
            head = k.split()[-1]
            if k in tokens or head in tokens:
                return True
            # forward morphological slop only: "working" may reach "work",
            # but "identity" must NOT reach "identity:creator" (colon keys
            # are excluded above anyway, and a value token should never
            # prefix-match INTO a key).
            return any(len(t) >= 4 and t.startswith(head) for t in tokens)

        # Live speech names the VALUE, not the key: "i have a cat" carries
        # "cat". Match from stored (user-subject) values back to their keys.
        for b in self.store.by_id.values():
            if b.subject != self.about or not b.is_live():
                continue
            for vt in b.value.lower().split():
                if len(vt) >= 4 and vt in tokens:
                    known.add(b.key)

        # never ask the same key twice in one conversation: re-asking is
        # nagging, not learning.
        asked = getattr(self.session, "asked_keys", None) or set()
        candidates = sorted(k for k in known if _match(k) and k not in asked)
        hit = candidates[0] if candidates else None
        if hit is None:
            return None
        if not self._permit_question("proactive", "forward_slot"):
            return None
        asked.add(hit)
        self.session.asked_keys = asked
        self.session.awaiting_value_for = hit
        self.session.awaiting_subject = self.about
        self.session.awaiting_source = text
        self.session.pending.question_class = "proactive"
        return Reply(f"I'm not sure I follow — what should I put down as "
                     f"your {hit}?", "clarify",
                     ops={"op": "clarify", "key": hit, "asked": True})

    def _weight_for(self, strength: str, key: str, value: str,
                    subject: Optional[str] = None) -> float:
        """Evidence weight for this utterance. Corrections are weighed *relative
        to the incumbent* (see CORRECTION_MARGIN); everything else is absolute."""
        base = WEIGHT[strength]
        if strength != "correction":
            return base
        active = self.store.active_for(key, subject or self.about)
        if active is None or active.value == value:
            # nothing to correct, or merely repeated — this is a plain assertion
            return WEIGHT["confirmed"]
        w_pos, w_neg = truth_to_evidence(active.truth)
        return max(base, w_pos + w_neg + CORRECTION_MARGIN)

    def _same_value_already_held(self, key: str, value: str, about: str) -> str:
        """The stored form of an equivalent value on `(about, key)`, else `value`.

        Compares `perception.canonical_key`, so casing, articles, spelled
        numbers and plurals do not spawn a rival belief. Only LIVE beliefs are
        considered: a SUPERSEDED or REJECTED value was retired by a decision,
        and silently reviving its surface form would undo that decision.
        """
        incoming = perception.canonical_key(value)
        if not incoming:
            return value
        for b in view.live(self.store, key, about):
            if perception.canonical_key(b.value) == incoming:
                return b.value
        return value

    def _blame_premise_rules(self, prior, weight: float) -> List[str]:
        """A corrected belief gives negative evidence to the rule that made it.

        The `DERIVED_FROM` edge is the ONLY link from a belief back to the rule
        that parsed it. Without it a correction lands on the fact and the rule
        that caused the error is never touched — which is why a demonstrably
        wrong rule could not be discredited at all (M2 route A: no credit
        assignment, so route A was unexercisable rather than merely weak).

        Blame lands at the FIXED `WEIGHT["correction"]`, deliberately not at the
        belief-relative weight that `_weight_for` computed. Those answer
        different questions. The relative margin exists so a correction can
        DISPLACE AN INCUMBENT — it scales with how entrenched the belief became,
        which is mostly a function of how often the speaker repeated it. The
        rule's culpability is a different and constant-size event: it produced
        one wrong parse. Scaling blame by the belief's entrenchment meant a rule
        with a long track record was punished hardest exactly where it had been
        most useful (measured: 7 uses reached w+ 8.5 and a correction arrived at
        9.5, retiring it).
        """
        blamed: List[str] = []
        for rule in self._premise_rules(prior):
            self.store.observe(rule.key, rule.value, WEIGHT["correction"],
                               subject=SELF, frequency=0.0)
            blamed.append(rule.key)
        return blamed

    def _induce_from_unparsed(self, key: str, value: str) -> Optional[str]:
        """Turn the last sentence the parser failed on into a rule.

        The natural repair shape, and the one that needs no new prompting: the
        being abstains on "I've lived in Porto", the speaker rephrases as "my
        city is Porto", and that pair is a labelled example of language this
        being could not handle — in the speaker's own words, with no synthetic
        corpus and therefore none of the circularity that killed the copy-parser
        (`PERCEPTION_RESEARCH_2026-08` §1).

        `language.frame_from_turn` is the generalisation and already exists: it
        blanks the value out of the failed sentence to produce exactly the
        surface `learn_pattern` consumes, and returns None when the value is not
        literally present — which is the guard. A rephrasing that shares no
        surface with the failure teaches nothing and is refused rather than
        guessed at.

        The induced rule is an ordinary belief: taught-provenance, revisable,
        blameable, retirable, forgettable. Being wrong is cheap, which is what
        makes inducing from one example defensible at all.
        """
        text = getattr(self, "_unparsed", None)
        self._unparsed = None
        if not text or not value:
            return None
        surface = language.frame_from_turn(text, key, value)
        if not surface:
            return None
        # The two halves were built independently and do not share slot syntax:
        # `frame_from_turn` emits `{value}`/`{key}` for the SPEAKING side, while
        # `perception.try_learned` splits on a bare `x`. Translating is the whole
        # bridge.
        #
        # A surface carrying `{key}` is rejected rather than translated:
        # `try_learned` has one slot, and a sentence that NAMES its key is one
        # the keyed-assertion path would already have parsed — so there was
        # nothing to learn from it.
        if language.KEY_SLOT in surface:
            return None
        surface = surface.replace(language.VALUE_SLOT, "x").lower().strip()
        # Trailing sentence punctuation rides along with the slot, so the frame
        # comes back as "i specialize in x." and the token is `x.`, not `x`.
        # `try_learned` splits on a bare `x` and falls back to its clause-boundary
        # stop when nothing follows the slot — which is what we want — so strip
        # the tail punctuation rather than baking a literal period into the rule.
        surface = re.sub(r"[\s.!?,;:]+$", "", surface)
        if "x" not in surface.split() or len(surface.split()) < 2:
            return None
        if surface in dict(self.learned_patterns()):
            return None                            # already known
        self.learn_pattern(surface, key, provenance="taught")
        return surface

    def _premise_rules(self, belief):
        """The `pattern:` rules a belief was derived from, via DERIVED_FROM."""
        if belief is None:
            return []
        out = []
        for edge in self.store.edges:
            if edge.source != belief.bid or edge.edge_type != DERIVED_FROM:
                continue
            rule = self.store.by_id.get(edge.target)
            if rule is not None and rule.key.startswith(self.PATTERN_PREFIX):
                out.append(rule)
        return out

    def _credit_premise_rules(self, belief) -> List[str]:
        """A rule earns evidence when a belief it produced is USED, never merely
        for firing.

        Without this a rule cannot accumulate anything: evidence moved only on
        teaching and on blame, so twenty correct parses left it untouched and the
        twenty-first turn's correction retired it (measured, I3). Nothing could be
        learned — only told and untold.

        USE, not silence, deliberately. M1b showed that counting an unchallenged
        firing as support is precisely the drift mechanism: at a low correction
        rate every rule climbs toward expectation 1.0 however wrong it is.
        Requiring the belief to have actually been ASKED FOR and returned is a
        strictly weaker signal, so most of that leak stays closed — a rule that
        fires into a slot nobody ever queries earns nothing.

        The increment is `WEIGHT["weak"]`, the system's existing weak-evidence
        tier, rather than a new constant: a successful use is weak evidence for
        the rule. Every free parameter chosen by judgment in this line has turned
        out to be where a bug lived.
        """
        credited = []
        for rule in self._premise_rules(belief):
            self.store.observe(rule.key, rule.value, WEIGHT["weak"],
                               subject=SELF, frequency=1.0)
            credited.append(rule.key)
        return credited

    def _recent_keys(self) -> List[str]:
        """This speaker's live keys. Insertion order, and deliberately NOT sorted:
        `Belief` carries no timestamp, so an earlier attempt to sort by `last_seen`
        silently did nothing at all. `inquiry.rank_key` no longer uses order anyway —
        it proposes only on a head-word match, because recency is not evidence that
        the right key is even in the set."""
        out = []
        for b in self.store.by_id.values():
            if (b.subject == self.about
                    and b.status in (VALIDATED, PROVISIONAL)
                    and b.key not in out):
                out.append(b.key)
        return out

    @staticmethod
    def _plural_assertion(text):
        if text.rstrip().endswith("?"):
            return None
        low = text.strip().lower().strip(".!?")
        m = re.fullmatch(r"my ([a-z][a-z ]{0,40}?) are (.+)", low)
        if m and not re.search(r"\b(?:or|and|not|means)\b", m[1]):
            return perception.canonical_key(m[1]), m[2]
        m = re.fullmatch(r"(.+?) are my ([a-z][a-z ]{0,40})", low)
        if (m and perception.resolvable_value(m[1]) and
                not re.search(r"\b(?:or|and|not|means)\b", m[2])):
            return perception.canonical_key(m[2]), m[1]
        return None

    def _place_pending(self, text: str, pending: PendingInteraction) -> Optional[Reply]:
        low = text.strip().lower().strip(".!?")
        value = pending.value
        if _standalone_cue(low, DECLINE_CUES) or _standalone_cue(low, CANCEL_CUES):
            self._diagnostics.append({"event": "binding_unresolved", "reason": "declined",
                                      "question_id": pending.question_id})
            return Reply(f"Fine — I'll let ‘{value}’ go.", "clarify_declined")
        if (self.GUESS_ASK and pending.proposed_key and _standalone_cue(low, _REJECT_CUES)
                and self._permit_question(pending.question_class, "guess_rejected")):
            # the guess did not survive: drop the key, keep the curiosity, ask openly
            reopened = PendingInteraction(
                "need_key", pending.speaker, pending.subject, value=value,
                source_text=pending.source_text, source_span=pending.source_span,
                source_event_id=pending.source_event_id,
                question_id=identity(pending.question_id, "guess_rejected"),
                proposed_key=None, question_class=pending.question_class,
                trigger_event_id=pending.trigger_event_id)
            self.session.pending = reopened
            return Reply(f"Got it, not your {pending.proposed_key}. What is {value} to you, then?",
                         "clarify", ops={"op": "clarify", "key": None,
                                         "disposition": "guess_rejected"})
        if (self.GUESS_ASK and pending.proposed_key and (_standalone_cue(low, _AFFIRM_CUES)
                                                         or _loose_yes(low))
                and pending.subject == self.about and pending.speaker == self.speaker):
            # FIRST-TURNS (Roy, 2026-09-24): truth is what survives the conversation, so a
            # "yes" to Mercy's spoken guess COUNTS: the belief is stored and the pair
            # teaches this speaker's key-probs. Per-speaker, so a yes-sayer skews only
            # their own table; "no"/annoyance kills a guess (HEAR-NO). This lifts the
            # rule below for guesses only.
            self._binding_context = pending
            return self._assert(text, pending.proposed_key, value, subject=pending.subject,
                                provenance="input", forced_strength="confirmed")
        if _standalone_cue(low, _AFFIRM_CUES):
            # An affirmation of our own proposal is not an independent label.
            if self._permit_question(pending.question_class, "explicit_relation_required"):
                self.session.pending = pending
                self._diagnostics.append({"event": "question", "question_id": pending.question_id,
                                          "kind": "explicit_relation_required",
                                          "question_class": pending.question_class})
                if self.GUESS_ASK:
                    return Reply(f"Okay — what is {value} to you?", "abstain")
                return Reply("Please name the relation explicitly, for example ‘my work’.", "abstain")
            return Reply("That doesn't establish a relation.", "abstain")
        # Accept only an explicit speaker binding, including the inverted plural.
        key = None
        m = re.fullmatch(r"(?:(?:it is|it's|its|that is|that's|thats"
                         + (r"|she is|she's|shes|he is|he's|hes|they are|they're|theyre"
                            if self.GUESS_ASK else "")
                         + r") )?my ([a-z][a-z ]{0,40})", low)
        if m:
            key = perception.canonical_key(m[1])
        pair = self._plural_assertion(text) or perception.assertion(text) or perception.tier1_assertion(text)
        if pair and normal(pair[1]) == normal(value) and re.search(r"\bmy\b", low):
            key = pair[0]
        adapted = False
        if key is None and self.LEARNING_LOOP:
            key = self._loop_read_answer(low, pending)
            adapted = key is not None and key in pending.loop_keys
        if key is None:
            from .clarification import named_relation
            known = set(self._recent_keys()) | {
                "name", "city", "hobby", "favorite color", "favorite coffee",
                "job", "work", "pet", "birthday",
            }
            key = named_relation(text, value, known)
            adapted = key is not None
        if (not key or len(key.split()) > 3 or key == perception.canonical_key(value)
                or any(w in normal(key).split() for w in ("not", "is", "are", "was", "were", "used", "maybe", "or", "and", "means", "mean", "refers", "defined"))
                or text.rstrip().endswith("?")
                or re.search(r"\b(?:not|never|no longer|used to|yesterday|formerly|tomorrow)\b", low)):
            return None
        if pending.subject != self.about or pending.speaker != self.speaker:
            return None
        # A source about somebody else, a negated value, or an old state needs
        # a fresh full assertion; a relation-only reply cannot repair its scope.
        if re.search(r"\b(?:not|never|no longer|used to|formerly|last year|his|her|their)\b|\b\w+'s\b",
                     pending.source_text or "", re.I):
            return Reply("Please state the complete binding, including whose and when.", "abstain")
        # Only this explicitly resolved source-to-binding pair may teach cues.
        self._binding_context = pending
        if adapted:
            self._diagnostics.append({"event": "answer_normalized", "question_id": pending.question_id,
                                      "original_answer": text, "key": key, "value": value})
        return self._assert(text, key, value, subject=pending.subject, provenance="input",
                            forced_strength="confirmed" if adapted else None)

    #: How many times the speaker must have said a thing before Mercy will argue about
    #: it being changed. Two, because one telling is not a position — it is a mention,
    #: and a being that argues from a single data point is not disagreeing, it is
    #: guessing. Measured basis: on the 600-turn ASK run the partner corrected 71 of 81
    #: revisited bindings, so a threshold of 1 would turn nearly every turn into an
    #: argument.
    #: How many consecutive turns Mercy stays quiet after being told to stop.
    #: Eight: long enough that the request was plainly honoured, short enough
    #: that one sentence cannot switch the being off for a whole session.
    SILENCE_TURNS = 8

    DISPUTE_AT = 2

    #: CONFIRM-GATE (experiments/confirm_gate/PREREGISTRATION.md). An IMPLICIT
    #: correction -- the `it's X` / `no, X` ellipsis, or a cue-labelled correction
    #: that never names the held value -- no longer displaces in one turn at the
    #: incumbent's weight + margin. It is written at plain weight, and if it parks,
    #: Mercy asks. One-turn correction force is kept for an AUTHORITATIVE correction:
    #: one that names the held value it negates, or that answers Mercy's own
    #: confirm / dispute / "what should it be?" question. Only those blame rules.
    #:
    #: Measured reason (docs/HANDOFF_MECHANICS_WALKTHROUGH_20260923.md): on a
    #: 5,390-turn replay the correction label forced 97 of 99 displacements, was
    #: judged true 1 time in 4, and its blame retired the one correct induced rule.
    #: False restores the pre-gate behaviour exactly (the negative control).
    CONFIRM_GATE = True

    #: HEAR-NO (experiments/hear_no/PREREGISTRATION.md). A conversation kills a belief
    #: the way people actually do it: by denying it ("i never said X" used to REINFORCE
    #: X, because the sentence contains X), by describing it ("forget the X thing"), or
    #: by getting annoyed right after Mercy wrote it. Critique is never stored as a
    #: belief. False restores the pre-HEAR-NO behaviour exactly (the negative control).
    HEAR_NO = True

    #: FIRST-TURNS (experiments/first_turns/PREREGISTRATION.md). An impatient person
    #: quits within ~5 turns (baseline 6/5/4), before anything repeats -- so on a miss,
    #: GUESS about what was just heard, else ASK, and only then abstain; and a "yes" to
    #: Mercy's own guess counts (Roy, 2026-09-24): it stores the belief and teaches this
    #: speaker's key-probs. False restores the pre-FIRST-TURNS behaviour exactly.
    GUESS_ASK = True
    #: Spoken self-keys that the core already answers.
    _CORE_ALIAS = {"name": "identity:name", "creator": "identity:creator",
                   "maker": "identity:creator", "kind": "identity:kind"}
    #: Reply wording only: no evidence numbers in replies (they stay in /why), plain
    #: praise, a plain "who are you", greeting + content handled. False = old wording.
    PLAIN_VOICE = True

    #: LEARNING-LOOP v4 (experiments/learning_loop_v4/PREREGISTRATION.md, increment 1).
    #: Every partner turn is an episode; candidates carry a KEY VECTOR (keyprob.py); the
    #: question's kind comes from the vector's shape; the answer is read against it; which
    #: span to ask about is chosen from move -> outcome counts with epsilon exploration; a
    #: Dream between sessions queues questions (never beliefs). Only the partner's answer
    #: writes. False = the pre-loop agent exactly (the L2 negative control).
    LEARNING_LOOP = False
    LOOP_EPSILON = 0.1
    _LOOP_SHAPE_ORDER = {"closed": 0, "choice": 1, "name": 2, "open": 3}

    @property
    def loop(self):
        return getattr(self.store, "loop", None)

    def _loop_begin(self) -> None:
        from .episodes import LoopState
        if self.loop is None:
            self.store.loop = LoopState()
        self.loop.load_prior(_key_prior(), _cue_skip())
        if self.loop.session_no > self.loop.dreamed_through:
            self.dream()                  # the last session ended without one
        self.loop.begin_session()

    def dream(self) -> Optional[dict]:
        """End-of-session Dream (dream.py). A question still open when the partner left
        is scored `left` first."""
        if not self.LEARNING_LOOP or self.loop is None:
            return None
        from . import dream
        asked, self.session.loop_asked = self.session.loop_asked, None
        if asked:
            self.loop.moves.record(self.about, asked["move"], asked["feats"], "left")
            if self.loop.episodes:
                self.loop.episodes[-1]["out"] = "left"
        live = {(b.subject, normal(str(b.value))) for b in self.store.by_id.values() if b.is_live()}
        return dream.run(self.loop, self.store.learning, live)

    def _loop_signature(self) -> tuple:
        cands = sum(len(x.contexts) + 1 for x in self.store.learning.unresolved)
        beliefs = hash(tuple(sorted((b.bid, b.status, b.confirmations)
                                    for b in self.store.by_id.values())))
        return (cands,) + self.loop.signature() + (beliefs,)

    def _loop_shape(self, span: str):
        return key_shape(self.loop.kp.posterior(self.about, key_feats(span)))

    def _loop_pick(self, ranked):
        """Which span to ask about: the highest expected usefulness under this speaker's
        move -> outcome counts; ties by the vector's shape (guess first), then rank.
        Epsilon-greedy, seeded by the event id (replays are deterministic)."""
        if not ranked:
            return None
        import hashlib
        import random
        rng = random.Random(int(hashlib.sha256(("loop|" + self._event_id).encode()).hexdigest()[:12], 16))
        if rng.random() < self.LOOP_EPSILON:
            return ranked[rng.randrange(len(ranked))]

        def score(item):
            i, c = item
            move, _ = self._loop_shape(c)
            u = self.loop.moves.usefulness(self.about, move,
                                           move_feats(c, self._prior_key(c) is not None))
            return (-round(u, 9), self._LOOP_SHAPE_ORDER[move], i)
        return min(enumerate(ranked), key=score)[1]

    def _loop_agenda(self, trigger_id: str) -> Optional[Reply]:
        """Ask what Dream queued between sessions (prereg A1): a candidate heard in >= 2
        sessions whose vector peaked. Asked as a guess; the answer writes, or not."""
        known = {normal(str(b.value)) for b in self.store.by_id.values()
                 if b.subject == self.about and b.is_live()}
        for a in list(self.loop.agenda):
            if a["speaker"] != self.about:
                continue
            item = next((x for x in self.store.learning.unresolved if x.speaker == self.about
                         and normal(x.value) == normal(a["value"]) and x.contexts), None)
            if item is None or normal(a["value"]) in known:
                self.loop.agenda.remove(a)
                continue
            if not self._permit_question("proactive", "dream_agenda"):
                return None
            self.loop.agenda.remove(a)
            source = item.contexts[-1]
            self.session.asked_spans.add(a["value"].lower())
            p = PendingInteraction("need_key", self.speaker, self.about, value=a["value"],
                                   source_text=source.text, source_span=source.span,
                                   source_event_id=source.event_id,
                                   question_id=identity(trigger_id, "agenda", a["value"]),
                                   proposed_key=a["key"], question_class="proactive",
                                   trigger_event_id=trigger_id, loop_keys=(a["key"],))
            self.session.pending = p
            self._diagnostics.append({"event": "question", "question_id": p.question_id,
                                      "kind": p.kind, "value": a["value"], "guess": a["key"],
                                      "question_class": "proactive", "loop_move": "agenda",
                                      "queued_session": a["queued"]})
            self.session.loop_asked = {"value": a["value"], "move": "agenda", "key": a["key"],
                                       "feats": move_feats(a["value"], self._prior_key(a["value"]) is not None)}
            return Reply(inquiry.compose_agenda(a["value"], a["key"], self.session.abstain_count),
                         "abstain")
        return None

    def _loop_read_answer(self, low: str, pending) -> Optional[str]:
        """Read the reply against the asked candidate's key vector (prereg §4.4): the keys
        the reply names, weighed by the vector; bind only when one holds >= 2/3."""
        value = pending.value or ""
        offered = list(pending.loop_keys)
        if len(offered) == 2:
            if re.search(r"\b(?:first|former)\b", low):
                return offered[0]
            if re.search(r"\b(?:second|latter)\b", low):
                return offered[1]
        toks, vtoks = set(_tokens(low)), set(_tokens(value))
        named = [k for k in set(self.loop.kp.keys) | set(offered)
                 if _tokens(k) and set(_tokens(k)) <= toks and not set(_tokens(k)) <= vtoks]
        named = [k for k in named if not any(
            k != j and set(_tokens(k)) < set(_tokens(j)) for j in named)]
        if not named:
            return None
        post = self.loop.kp.posterior(self.about, key_feats(value))
        z = sum(post.get(k, 0.0) for k in named)
        best = max(sorted(named), key=lambda k: post.get(k, 0.0))
        share = post.get(best, 0.0) / z if z > 0 else 0.0
        self._diagnostics.append({"event": "answer_read_by_vector", "value": value,
                                  "named": sorted(named), "key": best, "share": round(share, 4)})
        return best if share >= 2.0 / 3.0 else None

    def _loop_after(self, text: str, reply: Reply, prev: Optional[dict], before: tuple) -> None:
        """Learn from this turn: the partner's own facts teach the key vector, a retraction
        teaches against it, last turn's question gets its outcome; then log the episode."""
        lp, ops, low = self.loop, reply.ops or {}, text.lower()
        if (ops.get("op") == "observe" and ops.get("subject") == self.about
                and reply.act != "no_write" and len(_tokens(str(ops.get("value", "")))) <= 4
                and not str(ops.get("key", "")).startswith(("pattern:", "identity:", "value:", "bound:"))
                and self.store.live_for_key_value(ops["key"], ops["value"], ops["subject"]) is not None):
            lp.kp.learn(self.about, key_feats(str(ops["value"])), ops["key"])
        if ops.get("op") == "retract":
            b = self.store.by_id.get(ops.get("target"))
            if b is not None and b.subject == self.about:
                lp.kp.learn_neg(self.about, key_feats(str(b.value)), b.key)
        if prev:
            if (ops.get("op") == "observe" and ops.get("subject") == self.about
                    and normal(str(ops.get("value", ""))) == normal(prev["value"])
                    and self.store.live_for_key_value(ops["key"], ops["value"], ops["subject"]) is not None):
                outcome = "bound"
            elif (ops.get("disposition") == "guess_rejected" or reply.act in ("clarify_declined", "retract")
                  or _standalone_cue(low.strip(" .!?"), _REJECT_CUES) or _has_cue(low, _FRUSTRATION_CUES)):
                outcome = "rejected"
                if prev.get("key"):
                    lp.kp.learn_neg(self.about, key_feats(prev["value"]), prev["key"])
            elif len(_tokens(text)) <= 6:
                outcome = "answered"
            else:
                outcome = "ignored"
            lp.moves.record(self.about, prev["move"], prev["feats"], outcome)
            if lp.episodes and lp.episodes[-1].get("s") == lp.session_no:
                lp.episodes[-1]["out"] = outcome
        after = self._loop_signature()
        eid = reply.event_id or ""
        asked = self.session.loop_asked
        self._loop_turn += 1
        lp.log({"s": lp.session_no, "t": self._loop_turn, "spk": self.about, "eid": eid,
                "text": text[:300], "reply": reply.text[:200], "act": reply.act,
                "cands": sorted(x.value for x in self.store.learning.unresolved
                                if any(c.event_id == eid for c in x.contexts)),
                "move": asked["move"] if asked else None, "asked": asked["value"] if asked else None,
                "out": None,
                "learned": {"cand": after[0] != before[0], "kp": after[1] != before[1],
                            "moves": after[2] != before[2], "agenda": after[3] != before[3],
                            "beliefs": after[4] != before[4]}})

    def _prior_key(self, span: str) -> Optional[str]:
        """The frozen cold-start prior (SUPPLIED KNOWLEDGE, not learning). Whole spans
        only, never per word, and never a closed-class word: the table indexes every
        word of every value, so `and -> shoe size` exists in it and must never be read."""
        s = normal(span).strip()
        s = re.sub(r"^(?:a|an|the|my|your)\s+", "", s)
        if not s or s in _cue_skip():
            return None
        hit = _key_prior().get(s)
        return hit["key"] if hit else None

    def _guess_key(self, source_text: str, span: str):
        """(key, source) by the prereg's order: own learned > frozen prior > head-word."""
        suggestion = self.suggest_key(source_text, span)
        if suggestion:
            return suggestion.key, "own", suggestion
        prior = self._prior_key(span)
        if prior:
            return prior, "prior", None
        ranked = inquiry.rank_key(span, self._recent_keys())
        return (ranked, "head_word", None) if ranked else (None, None, None)

    def _retractable(self, b) -> bool:
        return (b is not None and b.is_live()
                and b.subject in (self.about, SELF)
                and not self.constitution_protects(b)
                and not b.key.startswith((self.CUE_PREFIX, self.PATTERN_PREFIX,
                                          self.PREFERS_PREFIX)))

    def constitution_protects(self, b) -> bool:
        return self.store.constitution.is_protected(b)

    def _drop(self, b, reason: str, lead: str) -> Reply:
        """Retract one belief (restoring whatever it displaced) and say so plainly."""
        try:
            restored = self.store.retract(b.bid, reason=reason)
        except ValueError as exc:
            return Reply(f"I can't drop that — {exc}", "refuse",
                         ops={"op": "retract", "target": b.bid, "gate": "rejection"})
        if self.last_belief_id == b.bid:
            self.last_belief_id = None
        whose = "my" if b.subject == SELF else "your"
        self.session.last_retracted = (b.subject, b.key, b.value)   # PHASE-A undo-an-undo
        msg = f"{lead} — dropping {whose} {b.key} = {b.value}."
        if restored:
            r = view.get(self.store, restored[0])
            if r is not None:
                msg += f" Back to {r.key} = {r.value}."
        return Reply(msg, "retract", ops={"op": "retract", "target": b.bid,
                                          "gate": "rejection", "reason": reason})

    def _live_matching(self, value: str, subject: str):
        want = perception.canonical_key(value)
        return [b for b in self.store.by_id.values()
                if b.subject == subject and self._retractable(b)
                and perception.canonical_key(b.value) == want]

    def _hear_no(self, text: str, low: str) -> Optional[Reply]:
        """Rejection in the forms people actually use it. None = not a rejection."""
        # 1. a denial that CONTAINS the claim it denies
        if perception.repudiation(low):
            mine = perception.self_assertion(text)
            pair, subj = (mine, SELF) if mine is not None else (perception.assertion(text), self.about)
            if pair is not None:
                key, value = pair[0], pair[1]
                hit = self.store.live_for_key_value(key, value, subj)
                hits = [hit] if self._retractable(hit) else self._live_matching(value, subj)
                if len(hits) == 1:
                    return self._drop(hits[0], "denied", "My mistake")
                if perception.repudiation(self._own_sentence(text, value)):
                    # the denial governs the very sentence carrying the claim ("i never
                    # said my favorite is X"): X must never be written, held or not
                    return Reply("Got it — I don't have that, and I won't record it.",
                                 "clarify_declined", ops={"op": "retract", "target": None,
                                                          "gate": "rejection"})
                # The claim is NOT held and the denial is in ANOTHER sentence: "no, that's not what i meant. my favorite city is
                # porto" is a correction carrying a new value, not a denial of one. Fall
                # through so the ordinary routes record it (swallowing it was a measured
                # regression on the transcript replay, turn 22).
        # 2. "forget the X thing": find X among what is held, by content tokens
        # only the clause that carries the cue describes what to drop, and "forget it" /
        # "never mind" is an idiom for giving up, not a request (A2: on the replay,
        # "forget it. the cat just jumped on my keyboard" dropped `cat`)
        clause = next((c for c in re.split(r"[.!?;]+", low) if _has_cue(c, _FORGET_CUES)), "")
        idiom = re.fullmatch(r"\s*(?:ok(?:ay)?,?\s*)?(?:just\s+)?forget (?:it|about it|that)\s*",
                             clause or "")
        if clause and not idiom:
            content = {t for t in _tokens(clause) if t not in _FORGET_STOP}
            if content:
                held = [b for b in self.store.by_id.values()
                        if self._retractable(b) and b.status in (VALIDATED, PROVISIONAL)]
                def core(s):             # the same stripping on both sides of the match
                    return set(_tokens(s)) - _FORGET_STOP - _ARTICLE_TOKENS
                hits = [b for b in held if core(b.value) and core(b.value) <= content]
                if not hits:
                    hits = [b for b in held if core(b.key) and core(b.key) <= content]
                if len(hits) == 1:
                    return self._drop(hits[0], "asked_to_forget", "Done")
                if len(hits) > 1:
                    names = ", ".join(sorted({f"{b.key} = {b.value}" for b in hits}))
                    return self._question_reply(f"Which one should I drop: {names}?", "clarify",
                                                ops={"op": "clarify", "key": None,
                                                     "gate": "rejection"})
        # 3. annoyance right after a write is evidence against that write
        # A bare "that's wrong" keeps its own, older contract: ambiguous between misheard
        # and changed, so the WRONG_CUES route ASKS and keeps the belief until answered.
        # This branch takes only the phrasings that route never catches ("that's not
        # it", "not what i meant"), which used to fall into a stock deflection.
        wrong_last = (_has_cue(low, _WRONG_LAST_CUES)
                      and not any(c == low.strip(".!") or _has_cue(low, (c,))
                                  for c in perception.WRONG_CUES))
        frustrated = _has_cue(low, _FRUSTRATION_CUES)
        if (frustrated or wrong_last) and perception.assertion(text) is None:
            pbid = getattr(self, "_prev_write_bid", None)
            prev = self.store.by_id.get(pbid) if pbid else None
            if self._retractable(prev):
                reply = self._drop(prev, "frustration", "Sounds like I got that wrong")
                if reply.act == "retract":
                    whose = "my" if prev.subject == SELF else "your"
                    reply.text += f" What should {whose} {prev.key} be?"
                    # arm the answer slot exactly as the "that's wrong" clarify route
                    # does, or the user's answer to this question is lost
                    self.session.awaiting_value_for = prev.key
                    self.session.awaiting_subject = prev.subject
                    if self.CONFIRM_GATE and self.session.pending is not None:
                        self.session.pending.correcting = True
                return reply
            if frustrated:
                # critique of Mercy is heard, and never stored as a belief about it
                return Reply("Sorry — I'm not getting this right. What did you mean?",
                             "valence", ops={"op": "valence", "polarity": "criticism",
                                             "gate": "rejection"})
        return None

    def _settle_focus_check(self, low: str, pending) -> Optional[Reply]:
        """Answer to "were you still talking about X?" -- used to loop forever."""
        key, subj = pending.key, pending.subject or self.about
        if _standalone_cue(low, _AFFIRM_CUES):
            return self._answer(key, subj)
        first = (_tokens(low) or [""])[0]          # token, not prefix: "nothing" is not "no"
        if _standalone_cue(low, _REJECT_CUES) or first in ("no", "nope", "nah"):
            self._set_focus(None, None)
            return Reply("Okay — what's on your mind?", "clarify_declined",
                         ops={"op": "clarify", "key": key, "disposition": "topic_dropped"})
        return None

    @staticmethod
    def _names_held_value(text: str, held_value: str) -> bool:
        """Does the utterance negate the HELD value by name ("not york, it's leeds")?

        Token-level: every content token of the held value appears after a negation
        token. A correction that says what it is replacing can be checked against the
        store; one that does not is the ambiguity this gate exists for."""
        held = [t for t in _tokens(held_value) if t not in _ARTICLE_TOKENS]
        if not held:
            return False
        toks = _tokens(text)
        for i, t in enumerate(toks):
            if t in _NEGATION_TOKENS and all(h in toks[i + 1:] for h in held):
                return True
        return False

    #: Correction words that only ever mean "replace what you hold" (prereg A3). The
    #: ambiguous ones -- `not`, `no`, `wrong`, `instead` -- are left out on purpose:
    #: "not sure", "no worries" and "cannot" are where the label misfired.
    CLEAR_CORRECTION_CUES = ("actually", "correction", "i meant", "scratch that",
                             "change my", "update my")

    @staticmethod
    def _value_sentence(text: str, value: str) -> str:
        """The sentence carrying the value -- the same scoping `scoped_strength` uses."""
        low = text.lower()
        first = (value.split() or [""])[0].lower()
        i = low.find(first) if first else -1
        if i < 0:
            return low
        end = next((j + 1 for j in range(i, len(low)) if low[j] in ".!?"), len(low))
        return low[:end]

    @staticmethod
    def _own_sentence(text: str, value: str) -> str:
        """ONLY the sentence that carries the value -- unlike `_value_sentence`, which
        (like `scoped_strength`) runs from the start of the text. "no, that's not what i
        meant. my favorite city is porto." must not count the first sentence's denial
        against the second sentence's claim."""
        low = text.lower()
        first = (value.split() or [""])[0].lower()
        i = low.find(first) if first else -1
        if i < 0:
            return low
        start = max(low.rfind(c, 0, i) for c in ".!?") + 1
        end = next((j + 1 for j in range(i, len(low)) if low[j] in ".!?"), len(low))
        return low[start:end]

    @classmethod
    def _hedged(cls, text: str, value: str) -> bool:
        """A hedge cue in the sentence that carries the value, matched on word
        boundaries. `perception.strength` checks correction cues FIRST, so "probably
        bradford, not sure" came back `correction` and the hedge never counted."""
        scope = cls._value_sentence(text, value)
        return any(re.search(rf"\b{re.escape(c)}\b", scope) for c in perception.WEAK_CUES)

    @classmethod
    def _clear_correction(cls, text: str, value: str) -> bool:
        """A KEYED correction that says so unambiguously and does not hedge (A3):
        "actually my city is bergen" displaces in one turn; "my city is probably
        bradford, not sure" does not."""
        scope = cls._value_sentence(text, value)
        return (any(re.search(rf"\b{re.escape(c)}\b", scope) for c in cls.CLEAR_CORRECTION_CUES)
                and not cls._hedged(text, value))

    def _arm_confirm(self, key: str, value: str, about: str, text: str,
                     question_id: str = "") -> None:
        self.session.pending = PendingInteraction(
            "confirm_change", self.speaker, about, key=key, value=value,
            source_text=text, question_id=question_id)

    def _settle_change(self, text: str, low: str, pending) -> Optional[Reply]:
        """The turn after Mercy asked "so it's X now, not Y?" (or disputed).

        yes / a restatement of X -> an authoritative correction; no -> keep Y and say
        so; anything else -> None, and the turn is handled as if nothing were pending
        (the same one-turn discipline as every other pending slot)."""
        key, value = pending.key, pending.value
        about = pending.subject or self.about
        held = self.store.active_for(key, about)
        if held is None or held.value == value:
            return None                       # settled some other way meanwhile
        whose = "my" if about == SELF else "your"
        if _standalone_cue(low, _REJECT_CUES):
            return Reply(f"Okay — keeping {whose} {key} as {held.value}.",
                         "clarify_declined",
                         ops={"op": "clarify", "key": key, "disposition": "kept"})
        # A restatement is the BARE value (A4): "leeds", "yeah leeds", "it's leeds".
        # Containing the value's words is not enough -- "i've gotten my ollama and
        # garden mixed up" confirmed `= my garden` on the replay -- and a hedge
        # ("probably leeds") is not a yes.
        bare = [t for t in _tokens(perception.strip_affirmation(low))
                if t not in _ARTICLE_TOKENS and t not in ("it's", "its", "it", "is")]
        want = [t for t in _tokens(value) if t not in _ARTICLE_TOKENS]
        restated = (bool(want) and bare == want and len(bare) <= 4
                    and not self._hedged(text, value))
        if _standalone_cue(low, _AFFIRM_CUES) or restated:
            return self._assert(text, key, value, forced_strength="correction",
                                subject=about, authoritative=True)
        return None

    def _maybe_dispute(self, text, key, value, about, prior, strength):
        """Say "that isn't what you told me" — once per key — instead of just writing.

        Returns a Reply to send INSTEAD of the write, or None to proceed normally.
        """
        if prior is None or prior.value == value:
            return None
        if key.startswith((self.CUE_PREFIX, self.PATTERN_PREFIX,
                           self.PREFERS_PREFIX)):
            return None                       # Mercy's own competence, not the speaker's
        # SELF is where disagreement matters MOST, not least. This read
        # `if about == SELF: return None` on the reasoning that Mercy should not be
        # stubborn about its own identity — and the seeded 31B probe showed the cost:
        #
        #   THEM   i think your logic is just broken. what should we do now
        #   MERCY  Noted — my logic is just broken. (evidence 0.50)
        #
        # ending the run believing `logic = the roaster`, `memory = past midnight`,
        # `purpose = here`. `your X is Y` routes to SELF, so an insult becomes
        # self-knowledge and PERSISTS. A model forgets; this writes it down.
        #
        # The constitution defends itself already — `store.retract` raises on
        # constitutional keys — but an arbitrary NEW self-key has no protection at all.
        # So Mercy argues about itself on exactly the same terms as anything else: it
        # needs grounds (DISPUTE_AT confirmations), it says them, and it yields if the
        # speaker means it.
        # Spent per (key, value) under the gate: spending it per KEY meant one dispute
        # over `leeds` let a later, unrelated `bradford` through unargued (walkthrough F2).
        dispute_id = (key, value) if self.CONFIRM_GATE else key
        if dispute_id in self.session.disputed:
            return None                       # said once; the speaker meant it
        if prior.confirmations < self.DISPUTE_AT:
            return None                       # one telling is a mention, not a position
        if strength == "weak":
            # "maybe my city is bergen" is not a claim to argue with — the speaker is
            # already unsure, and the honest response to a hedge is to park it as a
            # challenger, which the store does anyway. Disagreeing with someone who
            # said "maybe" is picking a fight with a question.
            return None
        if self.store.live_for_key_value(key, value, about) is not None:
            # This value is ALREADY a parked challenger — the speaker has raised it
            # before and is now settling on it. That is not a reversal out of nowhere,
            # it is a decision, and Mercy has been watching them make it. Disputing
            # here would argue against something it already holds as live.
            return None
        if not self._permit_question("reactive", "dispute"):
            return Reply("I still hold the earlier value; please state the correction again.", "dispute")
        dispute_qid = identity(self._event_id, about, key, "dispute")
        self._diagnostics.append({"event": "question", "question_class": "reactive",
                                  "kind": "dispute", "subject": about,
                                  "question_id": dispute_qid})
        self.session.disputed.add(dispute_id)
        if self.CONFIRM_GATE:
            # the answer to a dispute is an answer to Mercy's own question: "yes" or a
            # restatement lands as an authoritative correction next turn
            self._arm_confirm(key, value, about, text, question_id=dispute_qid)
        # Name the HELD VALUE, not just the count. The grounds are the point: a model
        # cannot say this at all, because it has no record of what you said before.
        # "You've said your city 3 times" is a tally; "you've told me your city is
        # leeds 3 times" is a reason.
        if about == SELF:
            return Reply(
                "That isn't what I am — I've held my %s as %s, %d times over. "
                "You're saying %s. Which is right?"
                % (key, prior.value, prior.confirmations, value),
                "dispute",
                ops={"op": "dispute", "key": key, "held": str(prior.value),
                     "incoming": value, "confirmations": prior.confirmations,
                     "about": "self"})
        if prior.last_step < self.session.opened_at_step:
            # HELD, not HEARD. This belief predates the conversation, so "you told me"
            # is false — and saying it anyway is what drew "i never said york. i keep
            # saying leeds. you're just making things up now" from a partner who was
            # entirely right. The evidence is real; the attribution was not.
            return Reply(
                "I have your %s on record as %s, though not from this conversation. "
                "You're saying %s. Should I replace it?"
                % (key, prior.value, value),
                "dispute",
                ops={"op": "dispute", "key": key, "held": str(prior.value),
                     "incoming": value, "confirmations": prior.confirmations,
                     "held_since": prior.first_step, "stale": True})
        if self.CONFIRM_GATE:
            # Promise only what the code does: the next turn's "yes" or "leeds" lands;
            # later, only a correction that names the held value lands in one turn.
            return Reply(
                "That's not what you told me — you've said your %s is %s %d times, and "
                # the suggested form must be one `perception.value_correction` parses:
                # "not york, it's leeds" abstains outright (checked 2026-09-23)
                "now %s. I'm keeping %s for now. If %s is right, say yes — or say it "
                "outright: \"it's not %s, it's %s\"."
                % (key, prior.value, prior.confirmations, value, prior.value, value,
                   prior.value, value),
                "dispute",
                ops={"op": "dispute", "key": key, "held": str(prior.value),
                     "incoming": value, "confirmations": prior.confirmations})
        return Reply(
            "That's not what you told me — you've said your %s is %s %d times, and "
            "now %s. I'm keeping %s unless you mean to correct it; if you do, say "
            "it plainly (\"actually, it's %s\") — repeating it as a note won't "
            "displace what's here."
            % (key, prior.value, prior.confirmations, value, prior.value, value),
            "dispute",
            ops={"op": "dispute", "key": key, "held": str(prior.value),
                 "incoming": value, "confirmations": prior.confirmations})

    def _refuse(self, reason: str, key: str, value: str) -> Reply:
        """A write the agent DECLINED, as distinct from a sentence it could not parse.

        Both look like an abstention to the speaker; they are different failures and
        must be different rows in a receipt. Measured 2026-09-21: the live Gemma
        receipt carries `ops = None` on all 531 abstentions, so a refusal that carries
        ops is unambiguous — and `detail` is invisible, because the runner logs
        `{turn, them, act, ops, mercy, frustrated}` and nothing else.

        `act` stays "abstain" deliberately. It is what the speaker experiences, it
        keeps `_handle_inner`'s realizer branch (`reply.act == "abstain" and asking`)
        unchanged, and it avoids a new act string that 14 test files would have to
        learn. The distinction lives in `ops`, which is where analysis reads.

        `committing: False` is load-bearing. `experiments/dialogue/converse.py` derives
        `"understood": reply.ops is not None`, so an unmarked refusal would be counted
        as a comprehension — the exact miscount this method exists to prevent. Any
        consumer treating ops-presence as understanding must consult this flag.

        `reason` is the point: each admission check names itself, so when several are
        live their effects can be told apart in the same receipt.
        """
        return Reply(inquiry.empty(self.session.abstain_count), "abstain",
                     detail="refused:%s:%s" % (reason, key),
                     ops={"op": "refuse", "reason": reason, "key": key,
                          "value": value, "committing": False})

    def _assert(self, text: str, key: str, value: str,
                forced_strength: Optional[str] = None,
                subject: Optional[str] = None,
                provenance: str = "input",
                premise_bid: Optional[str] = None,
                authoritative: bool = False,
                keyed: bool = False) -> Reply:
        strength = forced_strength or perception.scoped_strength(text, value)
        # default: a statement is about the speaker. `subject=SELF` is passed when
        # the utterance addressed Mercy ("your name is X").
        about = subject or self.about
        if (self.HEAR_NO and about == SELF and provenance == "input"
                and set(_tokens(value)) & _CRITIQUE_WORDS):
            # A complaint about Mercy is heard, never filed as self-knowledge -- whatever
            # route produced it ("your logic is just broken" via self-assertion, "it's
            # definitely broken" via the ellipsis with focus on Mercy; both measured).
            return Reply("Sorry — I'm not getting this right. What did you mean?",
                         "valence", ops={"op": "valence", "polarity": "criticism",
                                         "gate": "rejection"})
        # Resolve the incoming value to one already held that means the same
        # thing. "my pet is a cat" / "is cat" / "is Cat" used to become three
        # RIVAL beliefs on one (subject, key): they superseded each other, so the
        # being recorded a change of mind it never had and accumulated
        # confidence from a belief competing with itself. Reusing the stored
        # surface makes the second and third statements REINFORCE the first.
        #
        # Identity only -- the stored string is whatever was said first, never
        # the canonical key. Canonicalising for storage would answer "your
        # favourite band is root" for The Roots (perception.canonical_key).
        #
        # Extent repair runs BEFORE dedup: the stored candidate must be the
        # repaired span, or dedup reinforces the overlong capture and repair
        # never sees the real value. Measured gate-neutral (0 battery values
        # change); `cascade.rule_predict` still returns the overlong op by
        # design — this is the write path, not the parse path.
        repaired = extent.repair(text, value)
        # RE-VALIDATE WHAT WILL ACTUALLY BE STORED.
        #
        # Every capture path validates its span with `perception.resolvable_value`, and
        # then `extent.repair` REWRITES that span. Until now nothing re-checked the
        # result, so a value could pass validation only because it was long and then be
        # trimmed back into one the same check rejects.
        #
        # MEASURED (2026-09-21, live Gemma run, receipt fl-ask-20260921T022819Z):
        #
        #   "it's fine. what else you want to know then"
        #      focus_assertion value  "fine. what else you want to know then"  -> passes
        #      extent.repair          "fine"                                   -> NON_VALUES
        #      stored                 city = fine   at CORRECTION strength, over `leeds`
        #
        # This is not a new rule. `perception.py`'s own note on the 2026-09-17 instance of
        # this defect family concluded "the discriminator is the VALUE, not the prefix" —
        # this applies that discriminator to the value that is actually written. Only a
        # value the repair CHANGED is re-checked, so an untouched span behaves exactly as
        # before and the 185-row prefix-narrowing precedent is not reopened.
        if repaired != value and not perception.resolvable_value(repaired):
            # Return BEFORE dedup, the prior lookup, dispute and the regret/decision
            # instruments: no bookkeeping may run for a write that does not happen.
            # Not routed through the unparsed/induction path either — the sentence
            # parsed fine; it was the captured value that did not survive repair.
            return self._refuse("repair_invalidated_value", key, repaired)
        value = repaired
        value = self._same_value_already_held(key, value, about)
        prior = self.store.active_for(key, about)

        # DISAGREE, before writing rather than after. A being that has been told the
        # same thing four times and is now told the opposite has grounds to say so,
        # and grounds are the thing a language model does not have: it has no record
        # of what you said before, so it can only agree.
        #
        # This withholds the write and hands the burden back ONCE per key. It is not
        # stubbornness: if the speaker repeats the correction, the key is already in
        # `disputed` and the write goes through normally. Disagreement that never
        # yields is a different defect.
        #
        # 2026-09-22 operator decision on the semantics under that: the write goes
        # through but does NOT force a displacement — a repeated note is a note, not
        # a correction, and the ratchet still holds the incumbent. The dispute reply
        # above now tells the partner exactly that, rather than promising a yield the
        # evidence math won't deliver.
        #
        # `Belief.confirmations` is incremented on every observe and, until now, read
        # by NO decision in the system — only printed ("you've told me 4x"). This is
        # its first reader.
        # CONFIRM-GATE: an implicit correction proposes, it does not displace. It is
        # demoted to the strength its hedges earn and goes through the ordinary
        # evidence contest; if it parks, Mercy asks (below, after the write).
        implicit = (self.CONFIRM_GATE and strength == "correction" and not authoritative
                    and prior is not None and prior.value != value
                    and not self._names_held_value(text, prior.value)
                    and not (keyed and self._clear_correction(text, value)))   # A3
        if implicit:
            strength = "weak" if self._hedged(text, value) else "confirmed"
        if not authoritative:
            # an answer to Mercy's own question is not argued with again
            challenge = self._maybe_dispute(text, key, value, about, prior, strength)
            if challenge is not None:
                return challenge
        prior_value = prior.value if prior else None
        freq = perception.frequency(text)
        weight = self._weight_for(strength, key, value, about)

        # -- regret instrument: BOTH reads must precede the observe, because the
        # observation destroys the counterfactual state they ask about --------
        # (1) a correction reveals the right value; classify where it had been
        # (regret.py — the live signal docs/REGRET_RESEARCH.md §4 calls for)
        diagnosis = (regret.classify_correction(self.store, key, value, about)
                     if strength == "correction" else None)
        # (2) any turn that ranks a challenger against an incumbent is a decision;
        # log the evidence it was made on (CRM: decision context cannot be
        # reconstructed from the logs afterwards)
        decision = None
        if prior is not None and prior.value != value:
            w_pos, w_neg = truth_to_evidence(prior.truth)
            decision = {"incumbent_value": prior.value,
                        "incumbent_expectation": round(prior.truth.expectation(), 6),
                        "incumbent_weight": round(w_pos + w_neg, 6),
                        "incoming_weight": round(weight, 6)}
            rival = self.store.live_for_key_value(key, value, about)
            if rival is not None:      # a parked challenger about to be revised
                r_pos, r_neg = truth_to_evidence(rival.truth)
                decision["challenger_expectation"] = round(rival.truth.expectation(), 6)
                decision["challenger_weight"] = round(r_pos + r_neg, 6)

        # A parse produced BY A LEARNED RULE is a derivation FROM that rule, not
        # a free-standing observation. Routed through `derive`, the belief
        # inherits the rule's own truth (an unreliable rule makes weak beliefs,
        # with no extra threshold needed) and carries a DERIVED_FROM edge back to
        # it, which is what makes a later correction attributable. `derive` takes
        # its WEIGHT from the premise, and its FREQUENCY from both: NAL
        # deduction's `f = f1 * f2`, where f1 is how reliable the rule has
        # proved and f2 is how often the speaker said the fact holds.
        #
        # It has to be frequency and not confidence. Confidence measures AMOUNT
        # of evidence, and contradicting a rule ADDS evidence — so grading a
        # rule's output by confidence makes a discredited rule produce MORE
        # confident beliefs, which is backwards (caught by test_induction).
        if premise_bid is not None:
            rule_f = self.store.by_id[premise_bid].truth.frequency
            transition, _ = self.store.derive(
                key, value, [premise_bid], subject=about,
                provenance=provenance, discount_provenance=False,
                frequency=rule_f * (1.0 if freq is None else freq))
        else:
            transition, _ = self.store.observe(key, value, weight,
                                               provenance=provenance,
                                               subject=about,
                                               frequency=1.0 if freq is None else freq)
        # The correction that revised this slot also discredits whatever rule put
        # the wrong value there.
        if strength == "correction" and prior is not None and prior.value != value:
            self._blame_premise_rules(prior, weight)
        if prior is not None and re.search(r"\b(?:misheard|misunderstood|misinterpreted|i meant)\b", text, re.I):
            self.store.learning.invalidate_binding(prior.bid, self._event_id)
        # A DIRECT statement that resolves what the being just failed to parse is
        # the moment a rule can be induced. Only from a direct statement: a value
        # a rule itself produced would let the being teach itself from its own
        # output, which is the bootstrap loop the literature documents as
        # drifting. `induced` rides in `ops` so a trace shows when language was
        # acquired and from what.
        induced = None
        if premise_bid is None and provenance == "input":
            induced = self._induce_from_unparsed(key, value)
        ops = {"op": "observe", "key": key, "value": value, "strength": strength,
               "subject": about, "provenance": provenance}
        if induced:
            ops["induced"] = induced
        if implicit:
            ops["gate"] = "implicit_correction"
        elif self.CONFIRM_GATE and strength == "correction" and prior_value not in (None, value):
            ops["gate"] = "authoritative_correction"   # named the held value, or answered Mercy
        if freq is not None:
            ops["frequency"] = freq
        if diagnosis is not None:
            ops["failure_mode"] = diagnosis["mode"]
            ops["failure_context"] = diagnosis["context"]
        if decision is not None and transition in (
                CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, REMAIN_NEEDS_CHECK,
                RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE):
            ops["decision"] = decision
        self._set_focus(key, about)                   # this is now the topic

        b = self.store.active_for(key, about)
        if transition != CONSTITUTIONAL_HOLD:
            same = [x for x in view.live(self.store, key, about) if x.value == value]
            self.last_belief_id = same[0].bid if same else None

        c = b.truth.confidence if b else 0.0
        whose = "my" if about == SELF else "your"
        if (implicit and transition in (CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, REMAIN_NEEDS_CHECK)
                and self._permit_question("reactive", "confirm_change")):
            self._arm_confirm(key, value, about, text)
            ops["parked"] = "awaiting_confirmation"
            return Reply(f"So {whose} {key} is {value} now, not {prior_value}? "
                         f"I'm holding {prior_value} until you say.", transition, ops=ops)
        if transition == COMMIT_ACTIVE_NEW:
            return Reply(f"Noted — {whose} {key} is {value}. (evidence {c:.2f})", transition, ops=ops)
        if transition == SUPERSEDE_ACTIVE:
            return Reply(f"Updated — {whose} {key} was {prior_value}, now {value}. "
                         f"(evidence {c:.2f})", transition, ops=ops)
        if transition == CREATE_NEEDS_CHECK_PRESERVE_ACTIVE:
            return Reply(f"I've noted {value} as unconfirmed. I still hold "
                         f"{key} = {prior_value} more strongly.", transition, ops=ops)
        if transition == RESOLVE_NEEDS_CHECK_TO_ACTIVE:
            return Reply(f"Confirmed — {whose} {key} is {value}. (evidence {c:.2f})",
                         transition, ops=ops)
        if transition == REMAIN_NEEDS_CHECK:
            return Reply(f"Still not enough to override {key} = {prior_value}. "
                         f"Holding {value} as unconfirmed.", transition, ops=ops)
        if transition == NO_WRITE:
            # a re-confirmation: v4 folds it into confidence rather than writing a
            # duplicate binding, but still records that you said it again (see E2)
            times = f", you've told me {b.confirmations}x" if b and b.confirmations > 1 else ""
            return Reply(f"I already believe {whose} {key} is {value}. "
                         f"(evidence now {c:.2f}{times})", transition, ops=ops)
        if transition == CONSTITUTIONAL_HOLD:
            held = self.store.active_for(key, about)
            return Reply(f"That conflicts with something I hold as core: "
                         f"{key} = {held.value}. I've recorded the tension, but I won't "
                         f"change it on evidence alone.", transition, ops=ops)
        return Reply(f"({transition})", transition, ops=ops)

    def _answer(self, key: str, subject: Optional[str] = None) -> Reply:
        about = subject or self.about
        whose = "my" if about == SELF else "your"
        b = self.store.active_for(key, about)
        if b is None and self.GUESS_ASK and about == SELF:
            # "what is your name?" answered "I don't know my name" while the core held
            # identity:name = Mercy (the transcript's turn 2). The core answers.
            core = self.store.active_for(self._CORE_ALIAS.get(key, ""), SELF)
            if core is not None:
                return Reply(f"My {key} is {core.value}.", "answer")
        if b is None:
            pend = [x for x in view.live(self.store, key, about)
                    if x.status == PROVISIONAL]
            if pend:
                p = pend[0]
                return Reply(f"Nothing confirmed, but I'm holding {key} = {p.value} "
                             f"as unconfirmed (evidence {p.truth.confidence:.2f}).", "answer")
            if self.GUESS_ASK:
                # nothing held: say so, and turn the question into one about THEM, with
                # the answer slot armed ("I don't have a hobby — what's yours?")
                self.session.awaiting_value_for = key
                self.session.awaiting_subject = self.about
                if about == SELF:
                    return Reply(f"I don't really have a {key} — what's yours?", "answer")
                return Reply(f"You haven't told me your {key} yet — what is it?", "answer")
            return Reply(f"I don't know {whose} {key}.", "answer")
        core = " (core)" if view.is_core(self.store, key, about) else ""
        extra = ""
        n_challengers, attempts = view.pressure(self.store, key, about)
        if n_challengers:
            # distinct challengers and total attempts are different numbers now that
            # the ledger aggregates repeats — both are worth saying
            times = f" over {attempts} attempt(s)" if attempts > n_challengers else ""
            extra = (f" I'm also holding {n_challengers} unresolved challenge(s) "
                     f"to it{times}.")
        # Answering FROM a belief is the moment its rule earned something. Credit
        # rides the same DERIVED_FROM edge as blame, so it inherits that path's
        # zero-wrong-target property (E8).
        self._credit_premise_rules(b)
        # the whole history for this (subject, key, value), not just this object
        n_told = view.confirmations(self.store, key, b.value, about)
        told = f", confirmed {n_told}x" if n_told > 1 else ""
        divergence = self._divergence_note(key, about, b)
        # Residue read (2026-09-15 line): if a parked challenger exists on this
        # key, the answer MUST name it. An answer that buries the parked rival
        # is the exact "log vs instrument" defect WP measured: holding the
        # residue without reading it. The rival is probably wrong, and the
        # user can retract it — but they can only do that if they know.
        rivals = [b2 for b2 in view.live(self.store, key, about)
                  if b2 is not b and b2.status == PROVISIONAL]
        if rivals:
            top = rivals[0]
            short = (f" (earlier: had {top.value} under this, unconfirmed"
                     f" — {top.truth.confidence:.2f} confidence)")
            extra += short
        return Reply(f"{whose.capitalize()} {key} is {b.value}{core} — evidence "
                     f"{b.truth.confidence:.2f}{told}, from {b.provenance}.{extra}{divergence}", "answer")

    def _divergence_note(self, key: str, about: str, b) -> str:
        """C-plus read reconciliation: address vs identity (E10-a/b measured the
        silent split). When something held about ME on a plain key disagrees
        with the constitution's colon-namespaced counterpart, say so — the two
        slots are different facts: what I'm CALLED vs what I AM. A divergence
        is noticed, never auto-resolved; only an operator `/amend` moves the
        core (E10-c audit).

        Which plain keys map to which core keys is a per-kind table — starting
        with `name`. Deliberately additive, never shadowing."""
        _ADDRESS_VS_CORE = {"name": "identity:name"}
        if about != SELF:
            return ""
        core_key = _ADDRESS_VS_CORE.get(key)
        if core_key is None:
            return ""
        core_b = self.store.active_for(core_key, SELF)
        if core_b is None or core_b.value.lower() == b.value.lower():
            return ""
        return (f" Note: that's what you've been calling me — my core "
                f"{core_key} is {core_b.value}, and changing that takes a "
                f"deliberate amendment, not a statement.")

    # -- self-report: answering from records, not from generation -----------
    def _self_report(self, kind: str,
                     pending: tuple = (None, None)) -> Reply:
        """`pending` is the (key, subject) question outstanding when this turn
        began, already cleared from the session by `handle`. Only the `unsure`
        branch uses it, to preserve rather than replace it."""
        if kind == "known":
            live = [b for b in view.by_status(self.store, VALIDATED, self.about)
                    if not b.key.startswith(self.PATTERN_PREFIX)]
            if not live:
                return Reply("Nothing yet — you haven't told me anything.", "self:known")
            lines = []
            for b in live:
                core = ", core" if self.store.constitution.is_protected_pair(b.key, b.subject) else ""
                lines.append(f"  · your {b.key} is {b.value} "
                             f"(evidence {b.truth.confidence:.2f}{core})")
            pend = [b for b in view.by_status(self.store, PROVISIONAL, self.about)
                    if not b.key.startswith(self.PATTERN_PREFIX)]
            tail = (f"\nI'm also holding {len(pend)} thing(s) unconfirmed." if pend else "")
            return Reply(f"Here's what I hold:\n" + "\n".join(lines) + tail, "self:known")

        if kind == "changed":
            # SUPERSEDED = I changed my mind. REJECTED = I was wrong to record it.
            sup = view.revisions(self.store)
            rej = view.by_status(self.store, REJECTED)
            if not sup and not rej:
                return Reply("Nothing — I haven't had to revise anything yet.", "self:changed")
            lines = []
            for b in sup:
                now = self.store.active_for(b.key, b.subject)
                nowv = now.value if now else "nothing"
                lines.append(f"  · your {b.key}: I held {b.value}, now {nowv}")
            for b in rej:
                lines.append(f"  · your {b.key}: I recorded {b.value} and retracted it — "
                             f"I should never have held it")
            return Reply("I've revised these:\n" + "\n".join(lines), "self:changed")

        if kind == "unsure":
            # HONESTY CAVEAT (E2, docs/CORE_PROBES.md): the `confidence < 0.7` rule
            # below is NOT a validated self-assessment. Measured against transition
            # correctness on PE-0's 3,756 gold turns, confidence separates right from
            # wrong at AUROC 0.178 — *worse* than chance — and 0.000 within a single
            # evidence-weight stratum. Confidence is a deterministic function of the
            # SITUATION TYPE, not of how likely the being is to be wrong. So this
            # answers "which beliefs rest on little evidence", which is true and
            # useful, and NOT "which beliefs am I likely to be wrong about", which
            # this signal cannot support. Building a real decision-confidence signal
            # is deliberately a separate piece of work.
            pend = [b for b in view.by_status(self.store, PROVISIONAL, self.about)
                    if not b.key.startswith(self.PATTERN_PREFIX)]
            weak = [b for b in view.by_status(self.store, VALIDATED, self.about)
                    if b.truth.confidence < 0.7
                    and not view.is_core(self.store, b.key, b.subject)]
            if not pend and not weak:
                return Reply("Nothing much — everything I hold, I hold firmly.", "self:unsure")
            lines = []
            for b in weak:
                lines.append(f"  · your {b.key} is {b.value}, but on little evidence "
                             f"(evidence {b.truth.confidence:.2f})")
            for b in pend:
                act = self.store.active_for(b.key, b.subject)
                against = f" (I hold {act.value} more strongly)" if act else ""
                lines.append(f"  · {b.value} for your {b.key} — unconfirmed{against}")

            # End by asking about ONE contested key, arming the same slot the
            # `clarify` route uses. Deliberately one, and only when asked: 65% of
            # extractions on the measured corpus are dubious, so volunteering
            # every one of these would fire on most turns and become noise.
            # Bottling them up and reporting on request is the point.
            ask = ""
            pending_key, pending_subject = pending
            if pending_key is not None and self._permit_question("reactive", "introspection"):
                # PRESERVE, don't replace (review R2). A question already asked
                # is not discarded because a doubt report happened to run; it is
                # restored and restated. One slot, no queue -- a queue would
                # need to route a bare answer to one of several open questions,
                # which is the staleness failure mode all over again.
                self.awaiting_value_for = pending_key
                self.session.awaiting_subject = pending_subject
                whose = "my" if pending_subject == SELF else "your"
                ask = (f"\n\nI'm still waiting on: what should {whose} "
                       f"{pending_key} be?")
            else:
                rivals = [(k, bs) for k, bs in view.contested(self.store, self.about)
                          if not k.startswith(self.PATTERN_PREFIX)]
                if rivals and self._permit_question("reactive", "introspection"):
                    k, bs = rivals[0]
                    self.awaiting_value_for = k
                    self.session.awaiting_subject = self.about
                    choices = " or ".join(b.value for b in bs[:3])
                    ask = f"\n\nWhich is right for your {k} — {choices}?"
            return Reply("I'm unsure about:\n" + "\n".join(lines) + ask,
                         "self:unsure")

        if kind == "conflicts":
            # TWO kinds of tension, reported separately because they mean
            # opposite things. A constitutional conflict is "I won't change this
            # on evidence alone"; an ordinary contested key is "I don't know
            # which of these is right". Only the first was reported before, so
            # the being answered "None" while the store held a two-rival `city`
            # -- the constitutional ledger is written from one place
            # (`store._hold_conflict`) and only when `is_protected` passes, so
            # ordinary rivalry never reaches it.
            sections = []

            cs = self.store.constitution.conflicts
            if cs:
                # group by (subject, key): grouping on the key alone merged
                # conflicts about different subjects into one line whose
                # `held_value` came from whichever arrived first.
                bykey = {}
                for c in cs:
                    bykey.setdefault((c.subject, c.key), []).append(c)
                lines = []
                for (subj, k), v in bykey.items():
                    whose = "my" if subj == SELF else "your"
                    # `len(v)` is DISTINCT challengers; the ledger aggregates
                    # repeats in `count`. The old line called the first "times".
                    attempts = sum(c.count for c in v)
                    lines.append(f"  · {whose} {k}: I hold {v[0].held_value}, "
                                 f"challenged by {len(v)} value(s) over "
                                 f"{attempts} attempt(s) "
                                 f"(latest: {v[-1].incoming_value})")
                sections.append("Against my core:\n" + "\n".join(lines)
                                + "\nI won't change these on evidence alone.")

            rivals = [(k, bs) for k, bs in view.contested(self.store, self.about)
                      if not k.startswith(self.PATTERN_PREFIX)]
            if rivals:
                lines = []
                for k, bs in rivals:
                    held, others = bs[0], bs[1:]
                    against = ", ".join(b.value for b in others)
                    lines.append(f"  · your {k}: I hold {held.value}, but "
                                 f"{against} is still standing against it")
                sections.append("Unsettled:\n" + "\n".join(lines)
                                + "\nI don't know which of these is right.")

            if not sections:
                return Reply("None — nothing is pushing against my core, and "
                             "nothing I hold has a rival.", "self:conflicts")
            return Reply("I'm holding these tensions:\n" + "\n\n".join(sections),
                         "self:conflicts")

        # kind == "self"
        core = view.held_by_constitution(self.store, SELF)
        if not core:
            return Reply("I don't hold anything as core yet — nothing has been "
                         "seeded as constitutional.", "self:self")
        lines = []
        for b in core:
            # CB: core assertions previously carried no marker at all — after a
            # YIELD-style experiment a belief at e=0.08 was printed flat, as
            # certain as identity:name at 0.9. The number is the record; print it.
            lines.append(f"  · {b.key} is {b.value} (e {b.truth.expectation():.2f})")
        # Petition channel (E10-c design note): pressure already held in the
        # conflict ledger becomes VISIBLE here. The being never amends itself;
        # it reports the pressure and names the operator door.
        pet = []
        for c in view.conflicts(self.store):
            pet.append(f"  · {c.key}: holding {c.held_value} against "
                       f"'{c.incoming_value}' (raised {c.count}x)")
        petition = ("\nUnder pressure (held, not changed):\n" + "\n".join(pet)
                    if pet else "")
        if self.PLAIN_VOICE:
            # Same content as the list below -- every core value, read from the
            # constitution, plus any pressure on it -- said as sentences instead of
            # `key is value (e 0.95)`. Honesty about the core is kept; only the form changes.
            core = {b.key: b.value for b in view.beliefs_about(self.store, SELF, status=VALIDATED)
                    if view.is_core(self.store, b.key, SELF)}
            name = core.pop("identity:name", None) or "Mercy"
            kind = core.pop("identity:kind", None)
            maker = core.pop("identity:creator", None)
            first = f"I'm {name}" + (f", {kind}" if kind else "") + (f" that {maker} made" if maker else "") + "."
            bound = "" if "bound:core" in core else \
                " None of that changes on evidence — only by deliberate amendment."
            rest = " ".join(v.rstrip(".")[:1].upper() + v.rstrip(".")[1:] + "."
                            for k, v in sorted(core.items()) if k != "name" or v != name)
            return Reply((first + (" " + rest if rest else "") + bound + petition
                          + " What about you?").strip(), "self:self")
        return Reply("At my core:\n" + "\n".join(lines)
                     + "\nThese don't change on evidence — only by deliberate amendment."
                     + petition, "self:self")

    # -- introspection ------------------------------------------------------
    def beliefs(self) -> List[str]:
        out = []
        for subject in view.all_subjects(self.store):
            for b in view.beliefs_about(self.store, subject):
                if (b.status not in (VALIDATED, PROVISIONAL)
                        or b.key.startswith(self.PATTERN_PREFIX)):
                    continue
                mark = "*" if b.status == VALIDATED else " "
                core = " (core)" if view.is_core_belief(self.store, b) else ""
                # only annotate when it is NOT the being's own belief, so the
                # unmarked case stays the familiar one
                whose = "" if subject == SELF else f" <{subject}>"
                out.append(f" {mark} {b.key} = {b.value}{core}{whose}  "
                           f"[c={b.truth.confidence:.2f}, {b.provenance}]")
        return out or ["  (nothing yet)"]

    def why(self, key: str) -> str:
        b = self.store.active_for(key, self.about)
        if b is None:
            return f"I hold no active belief about {key}."
        lines = [f"{key} = {b.value}",
                 f"  confidence : {b.truth.confidence:.3f} (expectation {b.truth.expectation():.3f})",
                 f"  source     : {b.provenance}",
                 f"  status     : {b.status}"
                 + ("  [constitutional]"
                    if self.store.constitution.is_protected_pair(key, b.subject) else "")]
        others = [x for x in view.beliefs_about(self.store, b.subject)
                  if x.key == key and x.bid != b.bid]
        for o in others:
            lines.append(f"  also       : {o.value} [{o.status}, c={o.truth.confidence:.2f}]")
        for c in self.store.constitution.conflicts_for(key):
            lines.append(f"  unresolved : challenged by {c.incoming_value!r} (held)")
        return "\n".join(lines)

    def conflicts(self) -> List[str]:
        cs = self.store.constitution.conflicts
        if not cs:
            return ["  (none)"]
        return [f"  {c.key}: holding {c.held_value!r} against {c.incoming_value!r} "
                f"(step {c.at_step})" for c in cs]


__all__ = ["Agent", "Reply", "is_comprehension"]
