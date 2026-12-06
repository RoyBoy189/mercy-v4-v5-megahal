"""Shared helpers for the contradiction benchmark bridge."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional


STRENGTH_WEIGHT = {"weak": 1.0, "confirmed": 3.0, "correction": 6.0}


def load_jsonl(path: Path) -> List[Dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def write_jsonl(path: Path, rows: Iterable[Dict]) -> str:
    import hashlib
    path.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            line = json.dumps(row, ensure_ascii=True, sort_keys=True)
            h.update(line.encode("utf-8") + b"\n")
            fh.write(line + "\n")
    return h.hexdigest()[:16]


def normalise_text(s: str) -> str:
    t = str(s).lower().strip()
    t = re.sub(r"[^\w\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def tokens(s: str) -> List[str]:
    return [t for t in normalise_text(s).split() if t]


def token_f1(pred: Optional[str], gold: str) -> float:
    if not pred:
        return 0.0
    p, g = tokens(pred), tokens(gold)
    if not p and not g:
        return 1.0
    if not p or not g:
        return 0.0
    from collections import Counter
    pc, gc = Counter(p), Counter(g)
    overlap = sum((pc & gc).values())
    if overlap == 0:
        return 0.0
    precision = overlap / len(p)
    recall = overlap / len(g)
    return 2 * precision * recall / (precision + recall)


def exact_match(pred: Optional[str], gold: str) -> bool:
    if pred is None:
        return False
    return normalise_text(pred) == normalise_text(gold)


def user_turns(question_row: Dict) -> List[Dict]:
    """Flatten user turns from haystack sessions in order, with stable ids."""
    out = []
    for si, sess in enumerate(question_row["haystack_sessions"]):
        sid = question_row["haystack_session_ids"][si]
        for ti, turn in enumerate(sess):
            if turn.get("role") != "user":
                continue
            out.append({
                "turn_id": f"{question_row['question_id']}:{sid}:{ti}",
                "session_id": sid,
                "content": turn["content"],
                "has_answer": bool(turn.get("has_answer")),
            })
    return out
