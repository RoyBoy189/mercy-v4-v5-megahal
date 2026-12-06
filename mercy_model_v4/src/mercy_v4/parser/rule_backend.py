"""The rule parser as an op-emitting backend — the Phase 3 baseline and the
paraphrase vetting oracle.

Replicates `Agent.handle`'s dispatch ORDER exactly (teaching -> valence ->
repudiation -> self_query -> query -> self_assertion -> assertion -> wrong ->
awaiting -> ellipsis -> learned -> abstain), but pure: no store, no state.
What the agent would do with the op (retract target, weights, transitions) is
not the parser's business and is not modelled here.

The store-dependent inputs are passed in as a context, matching the battery
row schema from `docs/PARSER_PREREGISTRATION.md` §3:

    context = {"focus_key": str | None,
               "awaiting_value_for": str | None,
               "patterns": [[surface, key], ...]}

Subject mapping: the store's `self` / `user:<name>` become the grammar's
`agent` / `user` (see `ops_grammar.SUBJECTS`).
"""

from __future__ import annotations

import re
from typing import Dict, Optional, Sequence, Tuple

from mercy_v4 import perception


def _observe(text: str, key: str, value: str, *, subject: str,
             forced_strength: Optional[str] = None) -> Dict:
    strength = forced_strength or perception.strength(text)
    op = {"op": "observe", "subject": subject, "strength": strength,
          "frequency": perception.frequency(text), "key": key, "value": value}
    return op


def parse_op(
    text: str,
    *,
    focus_key: Optional[str] = None,
    awaiting_value_for: Optional[str] = None,
    patterns: Sequence[Tuple[str, str]] = (),
    focus_subject: Optional[str] = None,
    awaiting_subject: Optional[str] = None,
) -> Dict:
    """The op the rule parser commits to for `text` under `context`.

    `focus_subject` / `awaiting_subject` are OPTIONAL grammar-level subjects
    (`"user"` / `"agent"`, per `ops_grammar.SUBJECTS`) saying WHOSE belief the
    focused-or-awaited key belongs to. Absent → `"user"`, which is exactly
    today's hardcoded behaviour, so every existing battery row parses
    identically and no frozen hash moves on their account.

    They exist because the ellipsis and awaiting paths have no other way to know:
    after "your name is Bob", the follow-up "actually it's Nemesis" is about
    MERCY, and without this the parser says `user`. At runtime
    `cascade.ground_subject` re-grounds from the live `Session`, so the being is
    already correct; these parameters are what lets a BATTERY state the case and
    therefore test the parser on it (B5 — `docs/B5_CAPABILITY_BATTERY.md`).
    """

    low = text.strip().lower()
    if not low:
        return {"op": "abstain"}

    taught = perception.teaching(text)
    if taught is not None:
        surface, key = taught
        return {"op": "learn_pattern", "surface": surface, "key": key}

    if any(c in low for c in perception.PRAISE_CUES) and perception.assertion(text) is None:
        return {"op": "valence", "polarity": "praise"}
    if any(c in low for c in perception.CRITICISM_CUES) and perception.assertion(text) is None:
        return {"op": "valence", "polarity": "criticism"}

    if perception.repudiation(low) and perception.assertion(text) is None:
        return {"op": "retract_last"}

    sq = perception.self_query(text)
    if sq is not None:
        return {"op": "self_query", "kind": sq}

    q = perception.query(text)
    if q is not None:
        subject = "agent" if re.search(r"\byour\b", low) else "user"
        return {"op": "query", "subject": subject, "key": q}

    mine = perception.self_assertion(text)
    if mine is not None:
        return _observe(text, mine[0], mine[1], subject="agent")

    pair = perception.assertion(text)
    if pair is not None:
        return _observe(text, pair[0], pair[1], subject="user")

    if any(c == low.strip(".!") or c in low for c in perception.WRONG_CUES):
        return {"op": "clarify", "key": focus_key}

    if awaiting_value_for and perception.resolvable_value(low) and len(low.split()) <= 4:
        return _observe(text, awaiting_value_for, low.strip(".!?"),
                        subject=awaiting_subject or "user",
                        forced_strength="correction")

    focus = perception.focus_assertion(text, focus_key)
    if focus is not None:
        key, value, forced = focus
        if key is None:
            return {"op": "clarify", "key": None}
        return _observe(text, key, value, subject=focus_subject or "user",
                        forced_strength=forced)

    learned = perception.try_learned(text, list(patterns))
    if learned is not None:
        return _observe(text, learned[0], learned[1], subject="user")

    return {"op": "abstain"}


__all__ = ["parse_op"]
