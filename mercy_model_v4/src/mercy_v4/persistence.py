"""Persistence — save/restore the whole belief store as human-readable JSON.

The point of this module is continuity: a being that can be `save`d and `load`ed
faithfully survives a restart. JSON (not pickle) so a constitution is auditable —
you can read what the being protects.

Round-trip fidelity: `from_dict(to_dict(store))` reproduces the store exactly
(beliefs incl. truth/status/budget/provenance, edges, capacity, constitution,
and the internal counters). The debug `trace` is not persisted.

An optional top-level `"session"` blob carries the ONE piece of conversational
state that is a memory property rather than context: `last_belief_id`, the
retraction handle. Without it, "no, i didn't say that" silently no-ops after a
restart. Focus stays volatile by design and is never written here.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict

from .beliefs import Belief
from .graph import Edge
from .kernel import Conflict, Constitution
from .learning import LearningState
from .policy import PolicyState
from .store import BeliefStore
from .subject import SELF
from .truth import Truth


def to_dict(store: BeliefStore, session: Dict[str, Any] | None = None) -> Dict[str, Any]:
    d = {
        "version": SCHEMA_VERSION,
        "learning": store.learning.to_dict(),
        "policy": store.policy.to_dict(),
        "capacity": store.capacity,
        # v3: the second (language) budget. Both are persisted because the whole
        # point of the prefix form is that the budget survives a restart — a being
        # saved with language protection must not load without it. See §2.
        "language_capacity": store.language_capacity,
        "language_prefixes": list(store.language_prefixes),
        "n": store._n,
        "step": store._step,
        "beliefs": [                      # in insertion order (so order is reconstructable)
            {
                "bid": b.bid, "subject": b.subject, "key": b.key, "value": b.value,
                "frequency": b.truth.frequency, "confidence": b.truth.confidence,
                "status": b.status, "priority": b.priority,
                "durability": b.durability, "provenance": b.provenance,
                "superseded_by": b.superseded_by, "confirmations": b.confirmations,
                # WHEN it was formed and last reinforced. Without this a restart
                # erases every belief's age, which is the state that let Mercy tell
                # a stranger "you've said york 11 times".
                "first_step": b.first_step, "last_step": b.last_step,
            }
            for b in (store.by_id[bid] for bid in store.order)
        ],
        "edges": [
            {"source": e.source, "target": e.target, "edge_type": e.edge_type}
            for e in store.edges
        ],
        "constitution": {
            "protected_keys": sorted(store.constitution.protected_keys),
            "challenges_seen": store.constitution.challenges_seen,
            "conflicts": [
                {"key": c.key, "held_value": c.held_value, "incoming_value": c.incoming_value,
                 "incoming_confidence": c.incoming_confidence, "at_step": c.at_step,
                 "count": c.count, "last_step": c.last_step, "subject": c.subject}
                for c in store.constitution.conflicts
            ],
        },
    }
    # LEARNING-LOOP v4: optional, written only once the loop has run, so pre-loop files and
    # the LEARNING_LOOP=False control serialise exactly as before (no schema bump).
    loop = getattr(store, "loop", None)
    if loop is not None and not loop.empty():
        d["loop"] = loop.to_dict()
    if session is not None:
        d["session"] = dict(session)
    return d


def session_from_dict(d: Dict[str, Any]) -> Dict[str, Any]:
    """The session blob from a state dict, validated. Absent → {} (old files).
    A `last_belief_id` naming no belief in the file is DROPPED, not an error —
    the belief may have been evicted in a pre-save cycle."""
    s = d.get("session")
    if not isinstance(s, dict):
        return {}
    out = dict(s)
    bid = out.get("last_belief_id")
    if bid is not None and bid not in {b["bid"] for b in d.get("beliefs", [])}:
        out["last_belief_id"] = None
    return out


def from_dict(d: Dict[str, Any]) -> BeliefStore:
    # `.get` with defaults: v1/v2 files predate the language budget and load to
    # `()` -> single-budget behaviour, exactly as they behaved when written.
    store = BeliefStore(
        capacity=d["capacity"],
        language_capacity=d.get("language_capacity"),
        language_prefixes=tuple(d.get("language_prefixes") or ()),
    )
    if d.get("version", 1) >= 4:
        try:
            store.learning = LearningState.from_dict(d["learning"])
        except (KeyError, TypeError, ValueError) as exc:
            raise StateFormatError(f"invalid learning section: {exc}") from exc
    if d.get("version", 1) >= 5:
        try:
            store.policy = PolicyState.from_dict(d["policy"])
        except (KeyError, TypeError, ValueError) as exc:
            raise StateFormatError(f"invalid policy section: {exc}") from exc
    if "loop" in d:
        from .episodes import LoopState
        try:
            store.loop = LoopState.from_dict(d["loop"])
        except (KeyError, TypeError, ValueError) as exc:
            raise StateFormatError(f"invalid loop section: {exc}") from exc
    store._n = d["n"]
    store._step = d["step"]
    for bd in d["beliefs"]:
        # KEYWORDS, not positional: a positional construction silently shifts every
        # field when one is inserted into Belief (it did — subject landed on the
        # priority slot). The defaults keep pre-change state files loadable.
        b = Belief(bid=bd["bid"], key=bd["key"], value=bd["value"],
                   truth=Truth(bd["frequency"], bd["confidence"]), status=bd["status"],
                   subject=bd.get("subject", SELF),
                   priority=bd["priority"], durability=bd["durability"],
                   provenance=bd["provenance"],
                   superseded_by=bd.get("superseded_by"),
                   confirmations=bd.get("confirmations", 1),
                   # Absent in stores written before beliefs had a time. 0 reads
                   # as "older than anything in this session", which is true.
                   first_step=bd.get("first_step", 0),
                   last_step=bd.get("last_step", 0))
        store.by_id[b.bid] = b
        store.order.append(b.bid)
    store.edges = [Edge(e["source"], e["target"], e["edge_type"]) for e in d["edges"]]
    conflicts = [Conflict(**c) for c in d["constitution"]["conflicts"]]
    store.constitution = Constitution(
        protected_keys=set(d["constitution"]["protected_keys"]),
        conflicts=conflicts,
        # pre-change files have no counter; the conflicts they DO carry are the best
        # available lower bound on how much pressure the core has seen
        challenges_seen=d["constitution"].get(
            "challenges_seen", sum(c.count for c in conflicts)),
    )
    return store


#: v2 added `subject` to beliefs and conflicts. v1 files are still read: they simply
#: predate the distinction, and everything in them was the being's own belief — which
#: is exactly what defaulting to SELF means. No migration script needed.
#:
#: v3 added `language_capacity` + `language_prefixes` — the second budget that keeps
#: learned language from evicting knowledge. v1/v2 files load with the budget absent,
#: which is precisely how they behaved when written, so again no migration.
SCHEMA_VERSION = 5
_READABLE_VERSIONS = (1, 2, 3, 4, 5)


class StateFormatError(ValueError):
    """The state file is not a readable mercy_v4 state."""


def save(store: BeliefStore, path: str | Path,
         session: Dict[str, Any] | None = None) -> None:
    """Write the state **atomically**: serialize to a temp file in the same
    directory, flush to disk, then `os.replace` (atomic on POSIX and Windows).

    The CLI autosaves every turn, so a torn write would otherwise be able to
    destroy the only copy of the being's memory.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(to_dict(store, session), indent=2)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=target.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)          # atomic swap
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def load(path: str | Path) -> BeliefStore:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StateFormatError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise StateFormatError(f"{path}: expected a JSON object")
    version = data.get("version")
    if version not in _READABLE_VERSIONS:
        raise StateFormatError(
            f"{path}: unsupported state version {version!r} "
            f"(readable: {', '.join(map(str, _READABLE_VERSIONS))})")
    for field in ("capacity", "n", "step", "beliefs", "edges", "constitution"):
        if field not in data:
            raise StateFormatError(f"{path}: missing required field {field!r}")
    return from_dict(data)


def _read_state(path: str | Path) -> Dict[str, Any]:
    """The raw state dict, with the same validation load() applies."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StateFormatError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise StateFormatError(f"{path}: expected a JSON object")
    return data


def load_session(path: str | Path) -> Dict[str, Any]:
    """The session blob from a state file ({} when absent — pre-session files)."""
    return session_from_dict(_read_state(path))


__all__ = ["to_dict", "from_dict", "save", "load", "load_session",
           "session_from_dict", "SCHEMA_VERSION", "StateFormatError"]
