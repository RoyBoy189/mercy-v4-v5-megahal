"""Conversation-surface exclusions, independent of ranking and candidate IDs.

This is a literal surface rule, not a semantic novelty or relevance model.
Conversation records remain context; they are not a supply of replies to replay.
The explicitly requested evidence-quotation route does not use this policy.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .choice import Candidate, ConversationContext
from .text import content_tokens

#: 2026-11-08, Roy: "I want to get rid of all parroting and echoing period".
#: His answers: make echo a hard rule ("Hard rule"), and echo means "Any partner
#: word, ever": no content word and no two-word phrase from any partner turn of
#: this session.  Logged as a receipt on every Mercy turn.
ECHO_RULE_VERSION = "no-partner-words-or-phrases-session-v1"

_WORDS = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)
_ECHO_FORM = re.compile(
    r'^(?:you mentioned|what happened with|how do you feel about|'
    r"what would you like to do about)\s+[\"'“‘«].+[\"'”’»][.!?]*\s*$",
    re.IGNORECASE | re.DOTALL,
)


def surface_words(text: str) -> tuple[str, ...]:
    value = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    return tuple(_WORDS.findall(value))


_SUFFIXES = ("ing", "es", "ed", "s")


def word_stem(token: str) -> str:
    """Crude literal suffix strip so "work"/"working" or "book"/"books" count as one word.

    A surface rule only; it is not a morphological or semantic model.
    """
    for suffix in _SUFFIXES:
        if len(token) > len(suffix) + 2 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def surface_bigrams(text: str) -> frozenset[tuple[str, str]]:
    words = surface_words(text)
    return frozenset(zip(words, words[1:]))


def surface_key(text: str) -> str:
    words = surface_words(text)
    return " ".join(words) if words else unicodedata.normalize("NFKC", text).casefold().strip()


@dataclass(frozen=True, slots=True)
class ConversationSurfaces:
    partner: tuple[str, ...]
    mercy: tuple[str, ...]
    #: Mercy's own lines said to the same explicit partner in other sessions
    #: (2026-11-08).  Empty when the partner is unknown.
    partner_mercy: tuple[str, ...] = ()
    #: Derived from ``partner``: the stem of every content word and every
    #: two-word phrase the partner said this session (ECHO_RULE_VERSION).
    partner_words: frozenset = field(default=frozenset(), init=False, repr=False, compare=False)
    partner_bigrams: frozenset = field(default=frozenset(), init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "partner_words",
                           frozenset(word_stem(t) for text in self.partner for t in content_tokens(text)))
        object.__setattr__(self, "partner_bigrams",
                           frozenset().union(*(surface_bigrams(text) for text in self.partner)))

    @classmethod
    def from_state(cls, context: ConversationContext, state: object | None):
        partner = [context.current_partner, context.previous_partner]
        mercy = [context.previous_mercy]
        partner_mercy: tuple[str, ...] = ()
        if state is not None:
            partner.extend(row[2] for row in getattr(state, "partner_turns", {}).get(context.session, ()))
            mercy.extend(row[2] for row in getattr(state, "mercy_turns", {}).get(context.session, ()))
            lookup = getattr(state, "partner_mercy_texts", None)
            if context.partner and callable(lookup):
                partner_mercy = lookup(context.partner, exclude_session=context.session)
        mercy_set = tuple(dict.fromkeys(t for t in mercy if t.strip()))
        return cls(tuple(dict.fromkeys(t for t in partner if t.strip())),
                   mercy_set,
                   tuple(t for t in dict.fromkeys(partner_mercy) if t.strip() and t not in mercy_set))


def rejection_reason(candidate: Candidate, surfaces: ConversationSurfaces) -> str | None:
    if candidate.source_kind == "self_history":
        return "self_reply_replay_removed"
    text = candidate.text.strip()
    key = surface_key(text)
    if any(key == surface_key(prior) for prior in surfaces.mercy):
        return "already_said_surface"
    if any(key == surface_key(prior) for prior in surfaces.partner):
        return "partner_surface_echo"
    if _ECHO_FORM.fullmatch(text):
        return "retired_quote_echo_form"

    words = surface_words(text)
    # A changed candidate ID, punctuation, casing, or one-word edit must not
    # turn the same substantial reply into a fresh response.
    for prior in surfaces.mercy:
        old = surface_words(prior)
        if min(len(words), len(old)) >= 6 and SequenceMatcher(
            None, words, old, autojunk=False
        ).ratio() >= 0.9:
            return "near_duplicate_prior_reply"

    # Same rules, across sessions with the same explicit partner (2026-11-08):
    # the v5 policy applies across a restart (AGENTS.md), and a returning
    # partner must not hear the same line again.
    if any(key == surface_key(prior) for prior in surfaces.partner_mercy):
        return "already_said_to_partner"
    for prior in surfaces.partner_mercy:
        old = surface_words(prior)
        if min(len(words), len(old)) >= 6 and SequenceMatcher(
            None, words, old, autojunk=False
        ).ratio() >= 0.9:
            return "near_duplicate_to_partner"

    # Catch other wrappers around a long, almost wholly copied partner line.
    for prior in surfaces.partner:
        old = surface_words(prior)
        if len(old) < 6 or len(words) < 6:
            continue
        copied = SequenceMatcher(None, words, old, autojunk=False).find_longest_match().size
        if copied >= 6 and copied / len(words) >= 0.8:
            return "wrapped_partner_echo"

    # No echo, period (ECHO_RULE_VERSION): a line may not contain any content
    # word (in any form: "work"/"working") or any two-word phrase the partner
    # said this session.
    if surfaces.partner_words and any(word_stem(t) in surfaces.partner_words for t in content_tokens(text)):
        return "partner_word_echo"
    if surfaces.partner_bigrams and surface_bigrams(text) & surfaces.partner_bigrams:
        return "partner_phrase_echo"

    sentences = [surface_key(s) for s in re.split(r"[.!?\n]+", text) if surface_words(s)]
    if len(sentences) != len(set(sentences)):
        return "repeated_sentence_within_reply"
    return None
