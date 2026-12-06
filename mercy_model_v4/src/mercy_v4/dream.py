"""Dream: the between-sessions pass (LEARNING-LOOP v4, increment 1: consolidation only).

Lineage: Dreams_Legacy (capture -> validate -> commit -> consolidate; Dream proposes items for
the user to confirm) and mercy_v2 M6 (Dream never creates a binding). Prereg Amendment A1:
**Dream never writes a belief.** It only

  1. queues a question: a candidate heard in >= 2 different sessions whose key vector is peaked
     (top >= 2/3, top != the open column) goes on the next session's AGENDA; the partner's
     answer then writes, or not;
  2. forgets: a candidate not heard for 3 sessions leaves `LearningState.unresolved`;
  3. expires agenda items that were never asked for 3 sessions.

Deterministic (sorted iteration, no randomness), with a receipt.
"""
from __future__ import annotations

from .episodes import AGENDA_MAX, LoopState, key_feats
from .keyprob import M0
from .learning import normal

PEAK = 2.0 / 3.0
MIN_SESSIONS = 2
FORGET_AFTER = 3


def run(loop: LoopState, learning, live_values=()) -> dict:
    """One Dream over the session that just ended. `live_values`: (speaker, normal(value)) pairs
    already held as live beliefs -- never re-asked."""
    now = loop.session_no
    live = set(live_values)
    queued, forgotten, expired = [], [], []
    on_agenda = {(a["speaker"], normal(a["value"])) for a in loop.agenda}
    keep = []
    for x in learning.unresolved:
        seen = loop.cand_sessions.get(f"{x.speaker}|{x.value.lower()}")
        if seen and seen[-1] <= now - FORGET_AFTER:
            forgotten.append(x.value)
            loop.cand_sessions.pop(f"{x.speaker}|{x.value.lower()}", None)
            continue
        keep.append(x)
        ident = (x.speaker, normal(x.value))
        if (not seen or len(set(seen)) < MIN_SESSIONS or ident in on_agenda or ident in live
                or not x.contexts):
            continue
        post = loop.kp.posterior(x.speaker, key_feats(x.value))
        top, p = max(sorted(post.items()), key=lambda kv: kv[1])
        if top != M0 and p >= PEAK:
            loop.agenda.append({"speaker": x.speaker, "value": x.value, "key": top,
                                "p": round(p, 4), "queued": now, "sessions": sorted(set(seen))})
            on_agenda.add(ident)
            queued.append(x.value)
    learning.unresolved[:] = keep
    fresh = []
    for a in loop.agenda:
        if a["queued"] <= now - FORGET_AFTER or (a["speaker"], normal(a["value"])) in live:
            expired.append(a["value"])
        else:
            fresh.append(a)
    loop.agenda[:] = fresh[-AGENDA_MAX:]
    loop.dreamed_through = now
    receipt = {"session": now, "queued": queued, "forgotten": forgotten, "expired": expired,
               "agenda": len(loop.agenda), "unresolved": len(learning.unresolved)}
    loop.dreams.append(receipt)
    del loop.dreams[:-20]
    return receipt


__all__ = ["run"]
