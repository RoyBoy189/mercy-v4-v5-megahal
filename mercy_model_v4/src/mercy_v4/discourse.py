"""Discourse anchors — what a turn can honestly be answered *against*.

The read seam already answers "what do I hold?" (`view.py`). This module answers
the question a conversation needs: **given this turn, what in the record is it
about, or adjacent to?** An *anchor* is a handle on something real — the topic of
the previous turn, a belief that was revised, a gap where the user named
something unheld — that a reply can be grounded in.

Why this exists (measured, `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` E6):
the deterministic speaker engages on 35% of a frozen 60-turn corpus. Of the 39
turns it deflects, **8 fail for want of discourse state** — five `continuation`
turns ("yeah, exactly", "go on") and three `episodic` ones. Nothing in the reply
path reads conversational history, so those turns have nothing to attach to.

Design constraints, each deliberate:

* **Pure reads.** Like `view.py`, nothing here mutates the store. Composed from
  `view` functions that already exist rather than new state.
* **No session coupling.** `recent` is a plain sequence of prior turn records —
  whatever the caller already keeps. `mercy_speaker.Speaker` passes its own
  `self.trace`; `agent.py` could pass a `Session`. Neither has to change, so
  adoption is an import, not a migration. (The previous design put a focus-history
  ring inside `Session`, which the only real consumer does not use — it would have
  been dead code.)
* **An anchor is not a reply.** This module says *what* could be spoken to. Saying
  it needs a frame, and frames are the speaker line's. Reporting anchor
  availability as coverage would repeat the possibility-vs-actuality error G9 made
  and E6 caught.

ANCHOR KINDS split two ways, and the split is load-bearing for measurement:

  specific  last_turn, focus_history, revision, gap, key_match, conflict
            -- about THIS turn
  fallback  speaker, core
            -- always available while the store is non-empty

A turn "has an anchor" only when a **specific** one fires; otherwise every turn
scores a hit off the fallbacks and the measurement means nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, List, Mapping, Optional, Sequence

from . import view
from .beliefs import VALIDATED
from .store import BeliefStore
from .subject import SELF

#: How far back `focus_history` looks. Bounded for the same AIKR reason the rest
#: of the system is bounded: recency is what conversational context means.
HISTORY_DEPTH = 8

SPECIFIC = frozenset({"last_turn", "focus_history", "revision",
                      "gap", "key_match", "conflict"})
FALLBACK = frozenset({"speaker", "core"})

_TOKEN = re.compile(r"[a-z][a-z'-]{2,}")

#: Words that carry no topic. A gap or key-match on these is noise, not signal.
#:
#: Expanded 2026-09-07 after the E2 probe emitted "I don't have anything on
#: *remember*" and "...on *our*" — the filter admitted discourse verbs and
#: pronouns as topics. This is a known weak point: without part-of-speech
#: information a stop-list is a blunt instrument, and a topic-noun detector is
#: the principled fix. Recorded rather than hidden, because the residual noise
#: bounds what `gap` can be trusted for.
_STOP = frozenset("""
the and but for with that this these those you your yours are was were been
have has had did does not never really quite just very much many some any
about from into over under they them their there here what which who whom
whose when where why how can could should would will shall may might must
told tell said say says think thought know knew feel felt want wanted like
liked get got make made take took give gave day today yesterday tomorrow
our ours us we me my mine myself you're i'm it's that's
remember remembering mention mentioned mentioning recall forget forgot
conversation conversations talk talked talking chat chatted said
last first next then now still already again ever also too
thing things stuff bit lot kind sort way time times something anything
nothing everything someone anyone everyone rough good bad nice great
""".split())

#: A turn only produces a `gap` anchor when it ASKS. "remember when I mentioned
#: the deadline?" invites a gap report; "I had a rough day at work" does not —
#: answering a statement with "I have nothing on 'work'" is noise, and it would
#: also be misleading when the store holds `job`.
_ASKS = re.compile(
    r"\?\s*$|^\s*(?:what|which|who|whose|when|where|why|how|do|does|did|"
    r"have|has|had|are|is|was|were|can|could|would|will|remember|tell me)\b",
    re.I)


@dataclass(frozen=True, slots=True)
class Anchor:
    kind: str
    subject: str
    key: Optional[str] = None
    value: Optional[str] = None
    #: confidence / confirmation count where the anchor came from a belief, so a
    #: caller can rank without re-reading the store.
    evidence: Optional[float] = None
    #: where it came from, for tracing and for honest reply attribution.
    source: str = ""

    @property
    def is_specific(self) -> bool:
        return self.kind in SPECIFIC


def _words(text: str) -> List[str]:
    return [w for w in _TOKEN.findall((text or "").lower()) if w not in _STOP]


def asks(text: str) -> bool:
    """Is this turn a question or a request? Gates the `gap` anchor."""
    return bool(_ASKS.search((text or "").strip()))


# ---------------------------------------------------------------- the anchors

def _from_last_turn(recent: Sequence[Mapping[str, Any]], subject: str) -> List[Anchor]:
    """What the previous turn was about — the handle a continuation needs.

    "yeah, exactly" means nothing on its own; it means something relative to what
    was just established.
    """
    if not recent:
        return []
    last = recent[-1]
    out: List[Anchor] = []
    key = last.get("focus_key")
    if key:
        out.append(Anchor("last_turn", subject, key=key,
                          source=f"turn {last.get('turn')}"))
    for v in (last.get("cited") or []):
        if v not in (None, ""):
            out.append(Anchor("last_turn", subject, key=key, value=str(v),
                              source=f"turn {last.get('turn')} cited"))
    return out


def _from_focus_history(recent: Sequence[Mapping[str, Any]],
                        subject: str) -> List[Anchor]:
    """Topics under discussion, most recent first, deduped and bounded."""
    seen: List[str] = []
    for rec in reversed(recent[-HISTORY_DEPTH:]):
        k = rec.get("focus_key")
        if k and k not in seen:
            seen.append(k)
    return [Anchor("focus_history", subject, key=k, source="focus history")
            for k in seen[1:]]        # [0] is `last_turn`'s job


def _from_revisions(store: BeliefStore, subject: str) -> List[Anchor]:
    out = []
    for b in view.revisions(store, subject):
        out.append(Anchor("revision", subject, key=b.key, value=b.value,
                          evidence=round(b.truth.confidence, 4),
                          source="superseded"))
    return out


def _from_gap(store: BeliefStore, subject: str, text: str) -> List[Anchor]:
    """Content words the user named that the store holds nothing on.

    Only fires on asking turns — see `_ASKS`.
    """
    if not asks(text):
        return []
    known = set()
    for b in view.beliefs_about(store, subject):
        known.update(_words(b.key))
        known.update(_words(b.value))
    return [Anchor("gap", subject, key=w, source="named but unheld")
            for w in _words(text) if w not in known]


def _from_key_match(store: BeliefStore, subject: str, text: str) -> List[Anchor]:
    """NAIVE token overlap between the turn and stored keys/values.

    Deliberately not solved here. Four independent measurements — PE-2, perception
    v5, conformal D1, G8 — say paraphrase-robust association is its own problem,
    and the conformal responder is the other line's answer to it. This is the
    baseline those results are measured against, reported rather than beaten: it
    will not connect "work" to a stored key `job`.
    """
    toks = set(_words(text))
    if not toks:
        return []
    out = []
    for b in view.beliefs_about(store, subject, status=VALIDATED):
        if toks & (set(_words(b.key)) | set(_words(b.value))):
            out.append(Anchor("key_match", subject, key=b.key, value=b.value,
                              evidence=round(b.truth.confidence, 4),
                              source="token overlap"))
    return out


def _fallbacks(store: BeliefStore, subject: str) -> List[Anchor]:
    out = [Anchor("speaker", subject, key=b.key, value=b.value,
                  evidence=round(b.truth.confidence, 4), source="held")
           for b in view.beliefs_about(store, subject, status=VALIDATED)]
    out += [Anchor("core", SELF, key=b.key, value=b.value, source="constitution")
            for b in view.held_by_constitution(store, SELF)]
    return out


def _from_conflicts(store: BeliefStore, subject: str) -> List[Anchor]:
    return [Anchor("conflict", subject, key=c.key, value=c.incoming_value,
                   evidence=round(c.incoming_confidence, 4), source="held conflict")
            for c in view.conflicts(store, None, subject)]


# ------------------------------------------------------------------- the API

def anchors(store: BeliefStore, subject: str,
            recent: Sequence[Mapping[str, Any]] = (),
            text: str = "") -> List[Anchor]:
    """Everything this turn could honestly be answered against.

    Pure: reads the store and `recent`, mutates neither. `recent` may be empty —
    a first turn simply has no conversational anchors.
    """
    out: List[Anchor] = []
    out += _from_last_turn(recent, subject)
    out += _from_focus_history(recent, subject)
    out += _from_revisions(store, subject)
    out += _from_conflicts(store, subject)
    out += _from_gap(store, subject, text)
    out += _from_key_match(store, subject, text)
    out += _fallbacks(store, subject)
    return out


def specific(anchor_list: Sequence[Anchor]) -> List[Anchor]:
    """Only the anchors that are about THIS turn (see the module docstring)."""
    return [a for a in anchor_list if a.is_specific]


def kinds(anchor_list: Sequence[Anchor]) -> List[str]:
    seen: List[str] = []
    for a in anchor_list:
        if a.kind not in seen:
            seen.append(a.kind)
    return seen


__all__ = ["Anchor", "anchors", "specific", "kinds", "asks",
           "SPECIFIC", "FALLBACK", "HISTORY_DEPTH"]
