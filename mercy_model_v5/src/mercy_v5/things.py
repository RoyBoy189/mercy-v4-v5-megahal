"""Minimal v5-native things record and count-based indexes.

These ports intentionally omit v4's WordNet and parser globals.  Callers may
provide a relation predicate; the storage and probability behavior is frozen
and deterministic without production-time v4 imports.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from .probability import CONCENTRATION, DISCOUNT, pitman_yor

OPEN = "?"
WINDOW = 6
_TOKEN = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*")
_CLOSED = frozenset(
    "a an and are as at be been being but by for from i if in is it of on or the "
    "that this to was were with you your".split()
)


def tokens(text: str) -> list[str]:
    return _TOKEN.findall((text or "").lower())


def sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.!?;])\s+|\s+[-—]\s+", text or "") if part.strip()]


def relation_token(token: str) -> bool:
    """Dependency-free default relation token gate.

    The original experiment additionally consulted its frozen dictionary.
    A caller reproducing that population can inject the exact dictionary gate
    into :func:`windows`; this conservative default is suitable for new data.
    """

    return token.isalpha() and len(token) >= 3 and token not in _CLOSED


def windows(
    text: str,
    thing: str,
    *,
    window: int = WINDOW,
    predicate: Callable[[str], bool] = relation_token,
) -> list[list[str]]:
    """Return relation tokens around the first thing occurrence per sentence."""

    out: list[list[str]] = []
    target = thing.lower()
    for sentence in sentences(text):
        words = tokens(sentence)
        if target not in words:
            continue
        index = words.index(target)
        span = words[max(0, index - window) : index] + words[index + 1 : index + 1 + window]
        out.append([word for word in span if word != target and predicate(word)])
    return out


class Chain:
    """Two-level HPYLM port using the public :func:`pitman_yor` helper."""

    def __init__(self) -> None:
        self.n2: dict[object, Counter] = defaultdict(Counter)
        self.c1: dict[object, dict[object, set]] = defaultdict(lambda: defaultdict(set))
        self.c0: dict[object, set] = defaultdict(set)
        self.syms: set[object] = set()
        self._token_id = 0

    def add(self, context1: object, context2: object, symbol: object) -> None:
        self.syms.add(symbol)
        self._token_id += 1
        token = ("token", self._token_id)
        if context2:
            self.n2[context2][symbol] += 1
            self.c1[context1][symbol].add(context2)
        elif context1:
            self.c1[context1][symbol].add(token)
        self.c0[symbol].add(context1 if context1 else token)

    def dist(
        self, context1: object, context2: object, support: Sequence[object]
    ) -> dict[object, float]:
        if not support:
            raise ValueError("support must not be empty")
        base = {key: 1.0 / len(support) for key in support}
        root = pitman_yor(
            {key: len(self.c0.get(key, ())) for key in support}, base, support
        )
        if not context1:
            return root
        level1 = pitman_yor(
            {
                key: len(values)
                for key, values in self.c1.get(context1, {}).items()
                if key in root
            },
            root,
            support,
        )
        if not context2:
            return level1
        return pitman_yor(
            {key: value for key, value in self.n2.get(context2, {}).items() if key in level1},
            level1,
            support,
        )


@dataclass(slots=True)
class ThingRecord:
    """Append-only in-memory record of mentions and their local windows."""

    thing: str
    mentions: list[dict] = field(default_factory=list)

    def add(self, *, text: str, session: str, turn: int) -> dict:
        entry = {
            "text": text,
            "session": session,
            "turn": turn,
            "windows": windows(text, self.thing),
        }
        self.mentions.append(entry)
        return entry


class ThingsIndex:
    def __init__(self) -> None:
        self.records: dict[str, ThingRecord] = {}

    def add(self, thing: str, *, text: str, session: str, turn: int) -> dict:
        key = thing.lower()
        return self.records.setdefault(key, ThingRecord(key)).add(
            text=text, session=session, turn=turn
        )

    def get(self, thing: str) -> ThingRecord | None:
        return self.records.get(thing.lower())

    def __iter__(self):
        return iter(self.records.values())


def _backoff(counts: dict[str, float]) -> float:
    total = sum(counts.values())
    if total <= 0:
        return 1.0
    types = sum(value > 0 for value in counts.values())
    return (CONCENTRATION + DISCOUNT * types) / (total + CONCENTRATION)


def _direct(counts: dict[str, float], support: Iterable[str]) -> dict[str, float]:
    support = list(support)
    total = sum(counts.values())
    if total <= 0:
        return dict.fromkeys(support, 0.0)
    return {
        key: max(counts.get(key, 0.0) - DISCOUNT, 0.0) / (total + CONCENTRATION)
        for key in support
    }


class RelProb:
    """v4 KP1b partner/thing relation-window probability rows."""

    def __init__(self) -> None:
        self.pos: dict[tuple[str, str], Counter] = defaultdict(Counter)
        self.seen: dict[tuple[str, str], set[str]] = defaultdict(set)
        self.glob: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        self.persona_of: dict[str, str] = {}

    def add_mention(self, partner: str, persona: str, thing: str, window: list[str]) -> bool:
        self.persona_of[partner] = persona
        key = (partner, thing)
        new = any(word not in self.seen[key] for word in window)
        for word in window:
            self.pos[key][word] += 1
            self.glob[thing][word].add(persona)
        self.seen[key].update(window)
        return new

    def dist(self, partner: str, thing: str, use_partner: bool = True) -> dict[str, float]:
        persona = self.persona_of.get(partner)
        row = self.pos.get((partner, thing), Counter()) if use_partner else Counter()
        global_counts = {
            token: len({other for other in personas if other != persona})
            for token, personas in self.glob.get(thing, {}).items()
        }
        global_counts = {token: count for token, count in global_counts.items() if count > 0}
        support = sorted(set(row) | set(global_counts))
        partner_backoff = _backoff(row)
        global_backoff = _backoff(global_counts)
        direct_partner = _direct(row, support)
        direct_global = _direct(global_counts, support)
        out = {
            token: direct_partner[token] + partner_backoff * direct_global[token]
            for token in support
        }
        out[OPEN] = partner_backoff * global_backoff
        return out

    def top(
        self, partner: str, thing: str, use_partner: bool = True, k: int = 3
    ) -> list[tuple[str, float]]:
        dist = self.dist(partner, thing, use_partner)
        return sorted(
            ((token, probability) for token, probability in dist.items() if token != OPEN),
            key=lambda item: -item[1],
        )[:k]

    def p_open(self, partner: str, thing: str, use_partner: bool = True) -> float:
        return self.dist(partner, thing, use_partner)[OPEN]


__all__ = [
    "Chain",
    "OPEN",
    "RelProb",
    "ThingRecord",
    "ThingsIndex",
    "WINDOW",
    "relation_token",
    "sentences",
    "tokens",
    "windows",
]
