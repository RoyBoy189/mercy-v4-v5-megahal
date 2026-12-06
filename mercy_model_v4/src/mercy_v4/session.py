"""Session state — the conversational context that is not belief.

Everything the agent needs to remember about the *current conversation* and
only the current conversation: who is speaking, what "it" refers to, and what
the being is waiting on. Almost none of this survives a restart — focus is
short-term context, not life history. The single exception is
`last_belief_id`: the retraction handle is a memory property ("what did I just
record?"), so it IS persisted (see persistence.py) — otherwise repudiation
silently stops working across a restart.
"""

from __future__ import annotations

import re
from dataclasses import MISSING, dataclass, field, fields
from typing import Optional

from .subject import SELF, user

#: The utterance names MERCY as the subject ("your name is X", "you're called X").
_SECOND_PERSON = re.compile(
    r"\byour\b|\byou(?:'re| are) (?:actually |really )?(?:called|named)\b")
#: The utterance names the SPEAKER ("my name is X", "i live in X", "call me X").
_FIRST_PERSON = re.compile(
    r"\bmy\b|\bi am\b|\bi'm\b|\bcall me\b|\bi live in\b|\bi'?m from\b")


@dataclass
class PendingInteraction:
    kind: str
    speaker: str
    subject: Optional[str] = None
    key: Optional[str] = None
    value: Optional[str] = None
    source_text: Optional[str] = None
    source_span: Optional[tuple[int, int]] = None
    source_event_id: str = ""
    question_id: str = ""
    proposed_key: Optional[str] = None
    question_class: str = "reactive"
    trigger_event_id: str = ""
    #: Armed only by the "that's wrong" clarify: the speaker has already declared the
    #: held value wrong, so the answer is a correction, not a bare slot answer
    #: (CONFIRM-GATE prereg, Amendment A1).
    correcting: bool = False
    #: LEARNING-LOOP v4: the keys Mercy offered (closed: 1, choice: 2), so the answer is
    #: read against the question's own key vector.
    loop_keys: tuple = ()


@dataclass(init=False)
class Session:
    """Conversational state for one conversation."""

    speaker: str = "you"
    focus_key: Optional[str] = None
    focus_subject: Optional[str] = None
    asked_spans: set = field(default_factory=set)
    # New shared behavior retained: belief age, bounded quiet, once-per-key dispute.
    opened_at_step: int = 0
    silent_run: int = 0
    disputed: set = field(default_factory=set)
    # Compatibility projection of bounded unresolved observations.
    span_seen: dict = field(default_factory=dict)
    # The retraction handle survives restart; conversational fields do not.
    last_belief_id: Optional[str] = None
    abstain_count: int = 0
    ask_count: int = 0
    focus_misses: int = 0
    QUIET_THRESHOLD: int = 13
    # Existing one-turn pattern-induction context remains separate from cues.
    last_unparsed: Optional[str] = None
    about: str = ""
    pending: Optional[PendingInteraction] = None
    taught_format: bool = False
    recent_replies: list = field(default_factory=list)
    RECENT_REPLIES: int = 4
    #: The belief the PREVIOUS turn wrote, if any (HEAR-NO): frustration on the very
    #: next turn is evidence against that write. Reset every turn; never persisted.
    last_write_bid: Optional[str] = None
    #: FIRST-TURNS pacing: Mercy's proactive questions the partner answered with
    #: something else, in a row. Two -> skip asking for one turn. Replaces the old
    #: fixed budget of 5 per conversation, which a 600-turn talk exhausts by turn 10.
    ignored_asks: int = 0
    #: Spans asked about on FIRST hearing. Kept apart from `asked_spans` so an ignored
    #: first ask does not spend the span: once it repeats, the steeped path may ask it.
    first_asked: set = field(default_factory=set)
    #: PHASE-A: (subject, key, value) Mercy retracted THIS turn, so "keep that" / "put
    #: it back" on the very next turn can undo the undo. Reset every turn; never persisted.
    last_retracted: Optional[tuple] = None
    #: LEARNING-LOOP v4: the question Mercy asked LAST turn ({value, move, feats, key}),
    #: scored against this turn's reply into the move-outcome counts. Never persisted.
    loop_asked: Optional[dict] = None

    def __init__(self, speaker="you", **kwargs):
        legacy_names = ("awaiting_value_for", "awaiting_key_for", "awaiting_subject",
                        "awaiting_source", "proposed_key")
        legacy = {k: kwargs.pop(k) for k in legacy_names if k in kwargs}
        names = {f.name for f in fields(self)}
        if kwargs.keys() - names:
            raise TypeError(f"unknown session fields: {kwargs.keys() - names}")
        for f in fields(self):
            default = f.default_factory() if f.default_factory is not MISSING else f.default
            setattr(self, f.name, kwargs.get(f.name, default))
        self.speaker = speaker
        self.__post_init__()
        for k in ("awaiting_value_for", "awaiting_key_for", "awaiting_subject", "awaiting_source", "proposed_key"):
            if k in legacy:
                setattr(self, k, legacy[k])

    def take_pending(self):
        pending, self.pending = self.pending, None
        return pending

    def _get_slot(self, kind, attr):
        return getattr(self.pending, attr) if self.pending and self.pending.kind == kind else None

    def _set_slot(self, kind, attr, value):
        if value is None:
            if self.pending and self.pending.kind == kind:
                self.pending = None
        elif self.pending and self.pending.kind == kind:
            setattr(self.pending, attr, value)
        else:
            self.pending = PendingInteraction(kind, self.speaker, self.about, **{attr: value})

    awaiting_value_for = property(lambda s: s._get_slot("need_value", "key"),
                                 lambda s, v: s._set_slot("need_value", "key", v))
    awaiting_key_for = property(lambda s: s._get_slot("need_key", "value"),
                               lambda s, v: s._set_slot("need_key", "value", v))

    def _set_meta(self, attr, value):
        if self.pending:
            setattr(self.pending, attr, value)

    awaiting_subject = property(lambda s: s.pending.subject if s.pending else None,
                                lambda s, v: s._set_meta("subject", v))
    awaiting_source = property(lambda s: s.pending.source_text if s.pending else None,
                               lambda s, v: s._set_meta("source_text", v))
    proposed_key = property(lambda s: s.pending.proposed_key if s.pending else None,
                            lambda s, v: s._set_meta("proposed_key", v))

    def __post_init__(self) -> None:
        if not self.about:
            self.about = user(self.speaker)

    def subject_for(self, text: str) -> str:
        """Whose belief this utterance is about — the session's answer, and the
        authoritative one.

        **Why this exists (audit 2026-08-08).** The parser's `subject` field is
        only trustworthy when the TEXT names the subject. The frozen battery
        `context` schema carries `focus_key` and `awaiting_value_for` but **no**
        `focus_subject`/`awaiting_subject`, so `rule_backend` hardcodes
        `subject="user"` on the ellipsis and awaiting paths, and the `clarify`
        op has no subject field at all. An op consumer that trusted
        `op["subject"]` would re-introduce exactly the bug `focus_subject` was
        added to fix: "your name is Bob" → "actually it's Nemesis" would correct
        the *speaker's* name while Mercy's kept the wrong value.

        The rule, mirroring `agent.py`'s own branch structure:

          * explicit second person  → `self` (the utterance addressed Mercy);
          * explicit first person   → the speaker;
          * neither (ellipsis, or a bare value answering a clarification) → the
            session's subject, because **the key came from the session, so the
            subject must come from there too**.
        """
        low = text.lower()
        if _SECOND_PERSON.search(low):
            return SELF
        if _FIRST_PERSON.search(low):
            return self.about
        return self.awaiting_subject or self.focus_subject or self.about


__all__ = ["Session"]
