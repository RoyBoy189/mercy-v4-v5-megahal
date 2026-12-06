"""Episode index in the prior's own alphabet (identity prior, step 1, plan section 4).  Stdlib only.

Episode = one transcript turn {partner line, offered lines, STAND-IN pick or none, file, turn}.
Cue (primary) = the set of character 4-grams of the NORMALISED partner line, pg_trgm-style per word: each
space-separated word w is padded to "  " + w + " " (two spaces before, one after) and every 4-symbol window
of the padded word is a cue.  Retrieval = number of shared distinct 4-grams; ties by a seeded hash of the
episode id (never by insertion order).
Baseline = word overlap with the word-key tokenizer regex [a-z0-9]+(?:'[a-z]+)? (copied here, not imported),
applied to the same normalised text (so both cue types see the same input).
"""
from __future__ import annotations

import hashlib
import re

from alphabet import normalize

WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")


def grams4(text: str) -> set:
    out = set()
    for w in normalize(text).split(" "):
        if not w:
            continue
        p = "  " + w + " "
        for i in range(len(p) - 3):
            out.add(p[i:i + 4])
    return out


def words(text: str) -> set:
    return set(WORD.findall(normalize(text)))


def _tie(seed: str, eid: str) -> str:
    return hashlib.sha256(f"{seed}|{eid}".encode("utf-8")).hexdigest()


class EpisodeIndex:
    def __init__(self, seed: str = "episode-index"):
        self.seed = seed
        self.episodes = {}                 # id -> payload
        self.g = {}                        # id -> 4-gram set
        self.w = {}                        # id -> word set

    def add(self, eid: str, text: str, payload: dict | None = None):
        self.episodes[eid] = payload or {}
        self.g[eid] = grams4(text)
        self.w[eid] = words(text)

    def _rank(self, cues: set, table: dict) -> list:
        rows = [(len(cues & v), eid) for eid, v in table.items()]
        rows.sort(key=lambda r: (-r[0], _tie(self.seed, r[1])))
        return rows

    def query(self, text: str, k: int = 1, cue: str = "4gram") -> list:
        """-> [(overlap, episode id)] best first.  Defined on an empty or unmatched query (overlap 0, the
        seeded tie order decides), never an error."""
        if cue == "4gram":
            return self._rank(grams4(text), self.g)[:k]
        if cue == "word":
            return self._rank(words(text), self.w)[:k]
        raise ValueError(cue)
