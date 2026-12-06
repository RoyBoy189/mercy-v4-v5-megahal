"""LEARNING-LOOP v4 state: episodes, the key vector, move counts, Dream's agenda.

experiments/learning_loop_v4/PREREGISTRATION.md. Everything here is counts; nothing here
writes a belief (only the partner's answer does, through `Agent._assert`).

Capture never abstains: every partner turn becomes an Episode in a bounded ring, whatever the
parser made of it. Candidates stay in `LearningState.unresolved` (already persisted); this
state adds WHICH SESSIONS each was heard in, so Dream can tell a passing mention from one that
keeps coming back.

Persisted as the optional `"loop"` section of the state file (persistence.py), written only
when the loop has run, so pre-loop files and the LEARNING_LOOP=False control are unchanged.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from .keyprob import KeyProb, MoveStats

RING = 500
AGENDA_MAX = 20
_WF = None


def _word_features() -> dict:
    """Frozen WordNet word features (SUPPLIED KNOWLEDGE; build_word_features.py). Missing = {}."""
    global _WF
    if _WF is None:
        p = Path(__file__).resolve().parent / "data" / "word_features.json"
        try:
            _WF = json.loads(p.read_text(encoding="utf-8")).get("words", {})
        except (OSError, ValueError):
            _WF = {}
    return _WF


def _toks(span: str) -> List[str]:
    s = re.sub(r"^(?:a|an|the|my|your)\s+", "", span.lower().strip())
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*", s)


def key_feats(span: str) -> List[str]:
    """Rows of the key vector: the whole span, and its head word ("iced latte" shares with
    "latte"). A single word fills both rows with the same evidence: consistently, for every
    key, so it sharpens the vector without favouring any key."""
    t = _toks(span)
    return (["span:" + " ".join(t), "w:" + t[-1]]) if t else []


def move_feats(span: str, has_prior: bool) -> List[str]:
    """What the move-outcome counts condition on: the span's word class (dictionary word or
    not, POS, usage band), its length, whether the frozen prior knows it. Features, never
    gates (prereg §3)."""
    t = _toks(span)
    code = _word_features().get(t[-1], "none") if t else "none"
    return ["all", "wf:" + code, "n:%d" % min(len(t), 3), "prior:%s" % ("y" if has_prior else "n")]


class LoopState:
    def __init__(self):
        self.kp = KeyProb()
        self.moves = MoveStats()
        self.episodes: List[dict] = []
        self.agenda: List[dict] = []
        self.cand_sessions: Dict[str, List[int]] = {}    # "speaker|value" -> sessions heard
        self.session_no = 0
        self.dreamed_through = 0
        self.dreams: List[dict] = []
        self._prior_loaded = False

    # -- the frozen prior as weak global rows (supplied knowledge; not persisted) ---------
    def load_prior(self, table: dict, skip) -> None:
        if self._prior_loaded:
            return
        for span, row in table.items():
            t = _toks(span)
            if not t or " ".join(t) in skip:
                continue
            for f in key_feats(span):
                self.kp.add_prior(f, row["key"])
        self._prior_loaded = True

    def begin_session(self) -> int:
        self.session_no += 1
        return self.session_no

    def saw(self, speaker: str, value: str) -> None:
        k = f"{speaker}|{value.lower()}"
        seen = self.cand_sessions.setdefault(k, [])
        if not seen or seen[-1] != self.session_no:
            seen.append(self.session_no)
            del seen[:-5]

    def log(self, episode: dict) -> None:
        self.episodes.append(episode)
        del self.episodes[:-RING]

    def signature(self) -> tuple:
        kp = sum(sum(c.values()) for c in self.kp.pos.values()) + \
            sum(sum(c.values()) for c in self.kp.neg.values())
        mv = sum(sum(c.values()) for c in self.moves.glob.values())
        return kp, mv, len(self.agenda)

    def empty(self) -> bool:
        return not (self.episodes or self.kp.pos or self.moves.glob or self.agenda or self.session_no)

    # -- persistence ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {"version": 1, "kp": self.kp.to_dict(), "moves": self.moves.to_dict(),
                "episodes": self.episodes, "agenda": self.agenda,
                "cand_sessions": self.cand_sessions, "session_no": self.session_no,
                "dreamed_through": self.dreamed_through, "dreams": self.dreams[-20:]}

    @classmethod
    def from_dict(cls, d: dict) -> "LoopState":
        if not isinstance(d, dict) or d.get("version") != 1:
            raise ValueError("unsupported loop section")
        s = cls()
        s.kp = KeyProb.from_dict(d.get("kp", {}))
        s.moves = MoveStats.from_dict(d.get("moves", {}))
        s.episodes = list(d.get("episodes", []))[-RING:]
        s.agenda = list(d.get("agenda", []))[-AGENDA_MAX:]
        s.cand_sessions = {k: list(v) for k, v in d.get("cand_sessions", {}).items()}
        s.session_no = int(d.get("session_no", 0))
        s.dreamed_through = int(d.get("dreamed_through", 0))
        s.dreams = list(d.get("dreams", []))
        return s


__all__ = ["LoopState", "key_feats", "move_feats", "RING"]
