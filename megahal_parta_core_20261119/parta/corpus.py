"""Hash-checked corpus loaders (BUILD_SPEC S19, S20.1 row `corpus`; PREREG P3.4, P3.5, P8.5).

Every loader reads the raw bytes of its file and checks their sha256 against the row of
`files` in corpus/CORPUS_MANIFEST.json whose `file` is the corpus file's path relative to
the folder (S19.8). Only then are the bytes decoded. A mismatch raises InputHashError.

    load_seed()         corpus/personality_default.txt   349 lines, split with splitlines() (S19.1)
    load_pool_sample()  corpus/pool_sample_v1.jsonl      the scale corpus Q (S19.3)
    load_cues()         corpus/pool_cues_v1.jsonl        cue lines, never taken in as corpus (S19.7)
    load_voicecheck()   corpus/pool_voicecheck_v1.jsonl  the blocks of the voice check (S19.3)

A pool file is split on LF only, never with splitlines() (S19.6).

Each loader returns a Corpus: the file's relative path, its sha256, and its rows in file
order. A row of the seed file is the line's text. A row of a pool file is the line's JSON
object, with the keys `class`, `corpus`, `dialogue_id`, `text`, `utt` (S19.6).
"""

import json

from parta import errors
from parta import paths

ROOT = paths.HERE  # tests point this at a copy to show that a changed file is refused
MANIFEST = "corpus/CORPUS_MANIFEST.json"
FORMAT = "parta-corpus-manifest-v1"

SEED_FILE = "corpus/personality_default.txt"
POOL_SAMPLE_FILE = "corpus/pool_sample_v1.jsonl"
CUES_FILE = "corpus/pool_cues_v1.jsonl"
VOICECHECK_FILE = "corpus/pool_voicecheck_v1.jsonl"

SEED_SESSION = "seed:megahal_personality"  # S19.2
POOL_KEYS = ("class", "corpus", "dialogue_id", "text", "utt")  # S19.6


class Corpus:
    """One loaded corpus file. `kind` is "seed" or "pool"."""

    __slots__ = ("file", "sha256", "kind", "rows")

    def __init__(self, file, sha256, kind, rows):
        self.file = file
        self.sha256 = sha256
        self.kind = kind
        self.rows = rows

    def __len__(self):
        return len(self.rows)

    def texts(self):
        """The text of every line, in file order."""
        if self.kind == "seed":
            return list(self.rows)
        return [row["text"] for row in self.rows]

    def items(self):
        """The lines as corpus-intake items `(text, class, session, turn, provenance)`
        (S16.6), by the conventions of S19.2 (seed file) and S19.5 (pool file).
        The cue file is refused: cue lines are never taken in as corpus (S19.7)."""
        if self.file == CUES_FILE:
            raise ValueError("cue lines are never taken in as corpus (S19.7)")
        out = []
        for i, row in enumerate(self.rows):
            prov = {"source": self.file, "sha256": self.sha256, "row": i}
            if self.kind == "seed":
                out.append((row, "seed", SEED_SESSION, i, prov))
            else:
                session = "pool:" + row["corpus"] + ":" + row["dialogue_id"]
                out.append((row["text"], row["class"], session, row["utt"], prov))
        return out


def _manifest_row(rel):
    manifest = json.loads((ROOT / MANIFEST).read_bytes().decode("utf-8"))
    if manifest.get("format") != FORMAT:
        raise errors.InputHashError("%s: format is not %s" % (MANIFEST, FORMAT))
    for row in manifest["files"]:
        if row["file"] == rel:
            return row
    raise errors.InputHashError("%s is not named in %s" % (rel, MANIFEST))


def _read_verified(rel):
    """(raw bytes, manifest row) of a corpus file, after the sha256 check of S19.8."""
    row = _manifest_row(rel)
    data = (ROOT / rel).read_bytes()
    errors.require_sha256(rel, data, row["sha256"])
    return data, row


def _require_lines(rel, got, row):
    if got != row["lines"]:
        raise ValueError("%s: %d lines, the manifest records %d" % (rel, got, row["lines"]))


def load_seed():
    """The 349-line seed (S19.1): hash the raw bytes, decode UTF-8, split with splitlines()."""
    data, row = _read_verified(SEED_FILE)
    lines = data.decode("utf-8").splitlines()
    _require_lines(SEED_FILE, len(lines), row)
    return Corpus(SEED_FILE, row["sha256"], "seed", tuple(lines))


def _load_pool(rel):
    data, row = _read_verified(rel)
    lines = data.decode("utf-8").split("\n")  # LF only (S19.6)
    if lines[-1] != "":
        raise ValueError("%s: the last line has no line feed (S19.6)" % rel)
    lines.pop()
    _require_lines(rel, len(lines), row)
    rows = []
    for n, line in enumerate(lines):
        obj = json.loads(line)
        if tuple(sorted(obj)) != POOL_KEYS:
            raise ValueError("%s line %d: keys are not those of S19.6" % (rel, n))
        rows.append(obj)
    return Corpus(rel, row["sha256"], "pool", tuple(rows))


def load_pool_sample():
    """The scale corpus Q: dialogues of rank 0 to 999 (S19.3)."""
    return _load_pool(POOL_SAMPLE_FILE)


def load_cues():
    """The cue lines: dialogues of rank 1000 to 1199 (S19.3, S19.7). CUE[i] is rows[i]["text"]."""
    return _load_pool(CUES_FILE)


def load_voicecheck():
    """The voice-check blocks: dialogues of rank 1200 to 4799; one block is one dialogue (S19.3)."""
    return _load_pool(VOICECHECK_FILE)
