"""Self-contained data construction for the chronological-learning preflight."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

TURN_RE = re.compile(
    r"### Turn\s+(\d+)\s+User:\s*(.*?)\s+Mercy:\s*(.*?)(?=\n### Turn|\n## Assessment|\Z)",
    re.DOTALL,
)


def clean(text: str) -> str:
    return " ".join(text.replace("_comma_", ",").split())


def normalized(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+(?:['’][^\W_]+)?", clean(text).lower()))


@dataclass(frozen=True, slots=True)
class PoolRow:
    corpus: str
    dialogue_id: str
    turn_idx: int
    context: str
    response: str
    direction: str

    @property
    def source_id(self) -> str:
        return f"{self.corpus}:{self.dialogue_id}:{self.turn_idx}"


@dataclass(frozen=True, slots=True)
class FitPair:
    source_id: str
    context: str
    candidate: str


@dataclass(frozen=True, slots=True)
class DialogueTriple:
    source_id: str
    dialogue_id: str
    day: int
    history: str
    mercy_line: str
    next_partner_line: str


@dataclass(frozen=True, slots=True)
class SupplyCandidate:
    source: str
    rank: int
    text: str
    source_id: str


@dataclass(frozen=True, slots=True)
class SupplyTurn:
    tid: int
    kind: str
    message: str
    previous: str
    context: str
    candidates: tuple[SupplyCandidate, ...]


def parse_pool(path: Path) -> list[PoolRow]:
    rows: list[PoolRow] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        raw = json.loads(line)
        try:
            row = PoolRow(
                corpus=str(raw["corpus"]),
                dialogue_id=str(raw["dialogue_id"]),
                turn_idx=int(raw["turn_idx"]),
                context=clean(str(raw["context"])),
                response=clean(str(raw["response"])),
                direction=str(raw["direction"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"invalid pool row {line_number}: {exc}") from exc
        if not row.context or not row.response:
            raise RuntimeError(f"blank pool row {line_number}")
        rows.append(row)
    return rows


def fold_key(row: PoolRow) -> str:
    corpus = "empatheticdialogues" if row.corpus == "empatheticdialogues" else row.corpus
    return f"{corpus}|{row.dialogue_id}"


def is_validation_dialogue(key: str, fold: int = 0) -> bool:
    digest = hashlib.sha256(f"learned-selector|{fold}|{key}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % 20 == 0


def train_rows(rows: Sequence[PoolRow], folds_path: Path) -> list[PoolRow]:
    folds = json.loads(folds_path.read_text(encoding="utf-8"))["by_dialogue"]
    output = []
    for row in rows:
        if ":test:" in row.source_id.lower():
            continue
        key = fold_key(row)
        if int(folds[key]) == 0 or is_validation_dialogue(key, 0):
            continue
        output.append(row)
    return output


def validation_rows(rows: Sequence[PoolRow], folds_path: Path) -> list[PoolRow]:
    folds = json.loads(folds_path.read_text(encoding="utf-8"))["by_dialogue"]
    return [
        row
        for row in rows
        if ":test:" not in row.source_id.lower()
        and int(folds[fold_key(row)]) != 0
        and is_validation_dialogue(fold_key(row), 0)
    ]


def _history(utterances: dict[int, str], current: int, maximum: int = 4) -> str:
    positions = sorted(position for position in utterances if position <= current)[-maximum:]
    chunks: list[str] = []
    for position in positions:
        role = "<partner>" if (current - position) % 2 == 0 else "<mercy>"
        chunks.extend((role, utterances[position], "<turn>"))
    return " ".join(chunks)


def build_fit_pairs(rows: Sequence[PoolRow], seed: int, maximum: int = 30_000) -> list[FitPair]:
    grouped: dict[tuple[str, str], list[PoolRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.corpus, row.dialogue_id)].append(row)
    pairs: list[FitPair] = []
    for group_rows in grouped.values():
        utterances: dict[int, str] = {}
        for row in sorted(group_rows, key=lambda item: item.turn_idx):
            utterances[row.turn_idx - 1] = row.context
            utterances[row.turn_idx] = row.response
        for row in group_rows:
            pairs.append(
                FitPair(row.source_id, _history(utterances, row.turn_idx - 1), row.response)
            )
    return deterministic_sample(pairs, seed, maximum, key=lambda item: item.source_id)


def build_human_triples(
    rows: Sequence[PoolRow], seed: int, maximum: int = 30_000
) -> list[DialogueTriple]:
    grouped: dict[tuple[str, str], list[PoolRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.corpus, row.dialogue_id)].append(row)
    triples: list[DialogueTriple] = []
    for (corpus, dialogue_id), group_rows in grouped.items():
        by_turn = {row.turn_idx: row for row in group_rows}
        utterances: dict[int, str] = {}
        for row in sorted(group_rows, key=lambda item: item.turn_idx):
            utterances[row.turn_idx - 1] = row.context
            utterances[row.turn_idx] = row.response
        for turn_idx, row in sorted(by_turn.items()):
            following = by_turn.get(turn_idx + 1)
            if following is None or normalized(following.context) != normalized(row.response):
                continue
            triples.append(
                DialogueTriple(
                    source_id=f"{row.source_id}->{following.source_id}",
                    dialogue_id=f"{corpus}:{dialogue_id}",
                    day=0,
                    history=_history(utterances, turn_idx - 1),
                    mercy_line=row.response,
                    next_partner_line=following.response,
                )
            )
    return deterministic_sample(triples, seed + 1, maximum, key=lambda item: item.source_id)


def parse_casey_day(path: Path, day: int) -> list[DialogueTriple]:
    turns = [(int(n), clean(user), clean(mercy)) for n, user, mercy in TURN_RE.findall(path.read_text(encoding="utf-8"))]
    if len(turns) < 2:
        raise RuntimeError(f"Casey day has fewer than two turns: {path}")
    triples: list[DialogueTriple] = []
    for index, (turn_number, user, mercy) in enumerate(turns[:-1]):
        chunks: list[str] = []
        for _prior_number, prior_user, prior_mercy in turns[max(0, index - 2) : index]:
            chunks.extend(("<partner>", prior_user, "<turn>", "<mercy>", prior_mercy, "<turn>"))
        chunks.extend(("<partner>", user, "<turn>"))
        triples.append(
            DialogueTriple(
                source_id=f"casey:day-{day}:turn-{turn_number}",
                dialogue_id=f"casey:day-{day}",
                day=day,
                history=" ".join(chunks),
                mercy_line=mercy,
                next_partner_line=turns[index + 1][1],
            )
        )
    return triples


def load_supply_unlabelled(path: Path) -> list[SupplyTurn]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    output: list[SupplyTurn] = []
    for turn in raw["turns"]:
        candidates: list[SupplyCandidate] = []
        for source in ("ED", "PC"):
            for rank, candidate in enumerate(turn["cands"][source]):
                candidates.append(
                    SupplyCandidate(source, rank, clean(candidate["line"]), str(candidate["src_id"]))
                )
        message = clean(turn["message"])
        previous = clean(turn["previous"])
        output.append(
            SupplyTurn(
                tid=int(turn["tid"]),
                kind=str(turn["kind"]),
                message=message,
                previous=previous,
                context=f"<mercy> {previous} <turn> <partner> {message} <turn>",
                candidates=tuple(candidates),
            )
        )
    return output


def select_supply_turns(turns: Sequence[SupplyTurn], seed: int = 20261006) -> list[SupplyTurn]:
    selected: list[SupplyTurn] = []
    for kind in ("ASKED", "STATEMENT"):
        eligible = [turn for turn in turns if turn.kind == kind and "casey" not in turn.message.lower()]
        eligible.sort(
            key=lambda turn: hashlib.sha256(f"{seed}|{kind}|{turn.tid}".encode()).hexdigest()
        )
        if len(eligible) < 10:
            raise RuntimeError(f"only {len(eligible)} non-Casey {kind} supply turns")
        selected.extend(eligible[:10])
    return selected


def deterministic_sample(
    rows: Sequence[Any], seed: int, maximum: int, *, key
) -> list[Any]:
    return sorted(
        rows,
        key=lambda item: hashlib.sha256(f"{seed}|{key(item)}".encode()).hexdigest(),
    )[:maximum]


def serializable(rows: Iterable[Any]) -> list[dict[str, Any]]:
    return [asdict(row) for row in rows]

