"""Step 0c prep: build the three pool sample files and the "pool" section of corpus/CORPUS_MANIFEST.json.

    <python> -I -B -X utf8 scripts/build_pool_sample.py --dry-run         compute all; print counts and hashes; write nothing
    <python> -I -B -X utf8 scripts/build_pool_sample.py                   write the files (step 0c; needs Roy's go)
    <python> -I -B -X utf8 scripts/build_pool_sample.py --role-evidence   recount the evidence for rule B5; write nothing

The "pool" is mercy_model_v4/experiments/ctp/pool/pool.jsonl: 198,740 rows, each a
(context, response) pair of one dialogue, from two corpora (PersonaChat and
EmpatheticDialogues). A "dialogue" is all rows with the same (corpus, dialogue_id). An
"utterance" is one thing one speaker said. Its "utterance index" u counts the utterances of
the dialogue as it was in the source corpus, from 0.

RULES (BUILD_SPEC S19.3 to S19.6; lead's rulings T8 and N7)

B1  Pool. The pool's raw bytes must have the pinned sha256 and byte count, or the script
    stops. Every row must have exactly the keys context, corpus, dialogue_id, direction,
    response, turn_idx.
B2  Rank. Each dialogue gets the digest sha256("parta-pool-sample-v1|" + corpus + "|" +
    dialogue_id), taken over the UTF-8 bytes and written in hex. Dialogues are sorted by
    (digest, corpus, dialogue_id), smallest first. The position in that order is the rank,
    from 0.
B3  Files, by rank:
        ranks    0 to  999   corpus/pool_sample_v1.jsonl       the scale corpus Q
        ranks 1000 to 1199   corpus/pool_cues_v1.jsonl         cue dialogues; never taken in as corpus
        ranks 1200 to 4799   corpus/pool_voicecheck_v1.jsonl   voice-check blocks (a block is a dialogue)
B4  Utterance index of the two sides of a row:
        personachat           context u = turn_idx        response u = turn_idx + 1
        empatheticdialogues   context u = turn_idx - 1    response u = turn_idx
B5  Class. u odd -> class "seed". u even -> class "partner:human". The odd utterances are
    those of the replying side: the speaker who did not open the dialogue. This is a test
    convention only. It does not decide proposal decision 4.
B6  Lines. A dialogue gives one line per distinct u, in order of u. If two rows give
    different text for one u, the script stops. No dialogue is dropped, whatever its first
    turn_idx. The text is the pool's string, unchanged.
B7  Order and form. Dialogues in rank order, lines in u order. One JSON object per line with
    the keys corpus, dialogue_id, utt, class, text, written with sort_keys, separators
    (",", ":"), ensure_ascii=False, UTF-8, LF line ends, LF after the last line. Before
    writing, each file is parsed back and compared, and the script checks that no text
    holds a character that str.splitlines() treats as a line end.
B8  Nothing is overwritten. The script refuses if any of the three files exists or if the
    manifest already has a "pool" section. The manifest is created if it does not exist; if
    it exists (vendor_copy.py ran first) the section is added and the rest is kept. The two
    scripts may run in either order and give the same manifest bytes.
B9  The manifest records the rules, the counts of the whole pool, and for each file its
    rank range, dialogues, lines, lines per class, first-turn_idx counts, bytes and sha256.
B10 --dry-run does B1 to B7 and B9 in memory and prints them. It creates no file or folder.
    No clock is read anywhere. Standard library only.
B11 The script stops if the cue file has fewer than 1,000 lines. PREREG.md (P3.5, P4.6.5)
    uses cue lines 0 to 999. The number is written into the manifest as
    "min_lines_required" (BUILD_SPEC S19.8). (The other stop rule of P3.5, 3,600
    voice-check dialogues, holds by B3: the script stops if the pool has too few dialogues.)

WHAT WAS FOUND ABOUT turn_idx (T8), 2026-11-19

Source 1: the pool's own builder, mercy_model_v4/experiments/ctp/pool/build_pool.py.
  - PersonaChat (lines 74 to 102). Each source line holds two tab fields, "partner turn" and
    "own turn". The builder appends both to one list of turns and writes row k as
    (turns[k], turns[k+1]) with turn_idx = k. So context u = turn_idx, response
    u = turn_idx + 1, and an odd u is always the second tab field.
  - EmpatheticDialogues (lines 51 to 71). turn_idx is the source's utterance_idx of the
    context, and that index counts from 1. The response is utterance_idx + 1. So counting
    from 0, context u = turn_idx - 1 and response u = turn_idx. The builder writes a row
    only when it believes the context is by the "speaker" (it takes the speaker to be
    whoever wrote the lowest utterance it holds) and the response is by the other worker.
  BUILD_SPEC S19.4 rule 6 names this builder as the basis of the index rule.

Source 2: the pool, recounted by this script on every run and written to the manifest.
  - personachat: 151,157 rows, 10,907 dialogues. Every dialogue starts at turn_idx 0. All
    140,250 pairs of neighbouring rows are one step apart, and the later context equals
    the earlier response. 162,064 lines.
  - empatheticdialogues: 47,583 rows, 23,078 dialogues. All 24,505 pairs of neighbouring
    rows are two steps apart and never share an utterance. 95,166 lines. First turn_idx:
    1 in 23,041 dialogues, 2 in 21, 3 in 9, 4 in 6, 6 in 1. So 37 dialogues start at an
    unusual turn_idx. All 37 are kept.
  - `direction` is "speaker->listener" on every EmpatheticDialogues row and "both" on every
    PersonaChat row.

Source 3: the raw corpus files beside the pool (pool/raw/), read by --role-evidence.
  - The raw EmpatheticDialogues files write a comma inside text as "_comma_", so a line is
    split on ",". Read that way they hold 24,850 conversations. Every one starts at
    utterance_idx 1, has no gap, and alternates strictly between two workers.
  - build_pool.py read them with csv.DictReader instead. That reader treats a double quote
    as a quoting mark. Read that way the files give 23,149 conversations and 99,646
    utterances (the numbers in the pool's POOL_MANIFEST.json), against 24,850 and 107,220
    read line by line. So 7,574 utterances were lost. In every one of the 37 dialogues
    that start late, the reader did not return at least one utterance below the first
    turn_idx. That is why they start late.
  - In the 28 dialogues that start at an even turn_idx (32 rows, 64 lines) the lowest
    utterance the builder held was written by the replying worker. So for those rows the
    pool's `direction` is wrong: the context is by the replying side and the response by
    the side that opened the dialogue. In the 9 dialogues that start at turn_idx 3 the
    `direction` is right.
  - Rule B5 against the raw files: in 95,166 of 95,166 EmpatheticDialogues lines, u is odd
    exactly when the line was written by the worker who did not open the conversation.
    In 162,064 of 162,064 PersonaChat lines the text equals the raw turn at index u, and
    u is odd exactly when it is the second tab field.
  - 19 EmpatheticDialogues lines differ from the raw text. The pool's text is used as it
    is. (A scratch probe on 2026-11-19, not kept as a file, found that all 19 differ only
    in double-quote characters. --role-evidence prints the count, not the cause.)

So rule B5 (class from the parity of u) gives the replying side on every line of the pool.
A rule by the line's place in the dialogue's list would be wrong on those 64 lines, and a
rule by the pool's `direction` field would be wrong on the same 64 lines. Dropping the 37
dialogues is not needed.

The numbers under "Source 3" come from one run of --role-evidence on 2026-11-19. They are
not written to the manifest. Run that command to count them again.

--repo-root names the folder that holds mercy_model_v4/. The default is the parent of this
folder. It exists so that a copy of this folder elsewhere can be tested. The pool's hash is
checked whatever it is.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

# Standard-library imports first, so that nothing in the folder root can shadow them.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # [T21] -I leaves the script's folder off sys.path
    sys.path.insert(0, str(ROOT))

POOL_DIR = "mercy_model_v4/experiments/ctp/pool"
POOL_REL = POOL_DIR + "/pool.jsonl"
POOL_SHA256 = "877cca2a66d9c64790b36676feb376abd36e21260d25cbb7ce997ac88af45945"
POOL_BYTES = 49537811
ROW_KEYS = {"context", "corpus", "dialogue_id", "direction", "response", "turn_idx"}
RANK_LABEL = "parta-pool-sample-v1"
# (file, first rank, one past the last rank, use)                                         B3
OUTPUTS = [
    ("corpus/pool_sample_v1.jsonl", 0, 1000, "the scale corpus Q"),
    ("corpus/pool_cues_v1.jsonl", 1000, 1200, "cue dialogues; never taken in as corpus"),
    ("corpus/pool_voicecheck_v1.jsonl", 1200, 4800, "voice-check blocks; one block is one dialogue"),
]
MIN_LINES = {"corpus/pool_cues_v1.jsonl": 1000}  # B11: PREREG.md P3.5 and P4.6.5
# corpus -> (offset of the context, offset of the response): u = turn_idx + offset        B4
UTT_OFFSET = {"personachat": (0, 1), "empatheticdialogues": (-1, 0)}
CORPUS_MANIFEST = "corpus/CORPUS_MANIFEST.json"
CORPUS_FORMAT = "parta-corpus-manifest-v1"

# Raw source files of the pool and their sha256 as recorded in the pool's POOL_MANIFEST.json
# (read 2026-11-19). Used only by --role-evidence.
RAW_ED = [
    ("raw/ed/empatheticdialogues/train.csv", "35053a4e1ef39f6766e7706c9a3c97b8fa090cfb28d32087a8316a606ab1a7dd"),
    ("raw/ed/empatheticdialogues/valid.csv", "d8a1f0b1281cf60a803b88d5c500f10112461a8fbc87be13dfb5eb5277e664b3"),
    ("raw/ed/empatheticdialogues/test.csv", "a014199d689a11bfd58c19a406ccf18c4fdffd1eb45c5eb31a3a1c880dc15958"),
]
RAW_PC = [
    ("raw/pc/personachat/train_none_original.txt", "8badd13f9c370b8b32fb895005e75d4bb567ab6dc9ac8abd03548a09f77682b9"),
    ("raw/pc/personachat/valid_none_original.txt", "8c6d7a20f0cc8e0ba114a4eec92d3cf89890bec027d6732449dc57ab66063dc9"),
    ("raw/pc/personachat/test_none_original.txt", "da40ab6d4f161c603710969e07a0a511be775def59e89df13547a1165ecad069"),
]


class Stop(Exception):
    """The script will not go on. The message says why."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def klass(u: int) -> str:
    """B5."""
    return "seed" if u % 2 == 1 else "partner:human"


# ------------------------------------------------------------------ the pool
def load_pool(repo: Path) -> list[dict]:
    """B1."""
    path = repo / POOL_REL
    if not path.is_file():
        raise Stop(f"the pool does not exist: {path}")
    data = path.read_bytes()
    got = sha256_bytes(data)
    if len(data) != POOL_BYTES or got != POOL_SHA256:
        raise Stop(f"the pool differs from its pin: {len(data)} bytes sha256 {got}; pinned {POOL_BYTES} bytes sha256 {POOL_SHA256}")
    lines = data.decode("utf-8").split("\n")
    if lines[-1] != "":
        raise Stop("the pool does not end with a line feed")
    rows = []
    for n, line in enumerate(lines[:-1], 1):
        row = json.loads(line)
        ok = (isinstance(row, dict) and set(row) == ROW_KEYS and row["corpus"] in UTT_OFFSET
              and type(row["turn_idx"]) is int and all(isinstance(row[k], str) for k in ROW_KEYS - {"turn_idx"}))
        if not ok:
            raise Stop(f"pool row {n} does not have the expected keys, types or corpus")
        rows.append(row)
    return rows


def group(rows: list[dict]) -> dict:
    """(corpus, dialogue_id) -> its rows in turn_idx order."""
    dialogues: dict = {}
    for row in rows:
        dialogues.setdefault((row["corpus"], row["dialogue_id"]), []).append(row)
    for drows in dialogues.values():
        drows.sort(key=lambda r: r["turn_idx"])
    return dialogues


def utterances(key: tuple, drows: list[dict]) -> dict:
    """B4 and B6: utterance index -> text for one dialogue."""
    off_c, off_r = UTT_OFFSET[key[0]]
    utts: dict = {}
    for row in drows:
        for u, text in ((row["turn_idx"] + off_c, row["context"]), (row["turn_idx"] + off_r, row["response"])):
            if u < 0:
                raise Stop(f"negative utterance index in {key}")
            if utts.setdefault(u, text) != text:
                raise Stop(f"two rows give different text for utterance {u} of {key}")
    return utts


def rank_digest(key: tuple) -> str:
    """B2."""
    return sha256_bytes(f"{RANK_LABEL}|{key[0]}|{key[1]}".encode("utf-8"))


def counts(dialogues: dict, keys: list) -> dict:
    """B9: the counts of a set of dialogues, per corpus. JSON-ready (string keys, sorted)."""
    out: dict = {}
    for key in keys:
        drows = dialogues[key]
        c = out.setdefault(key[0], {
            "dialogues": 0, "pool_rows": 0, "lines": 0, "lines_by_class": Counter(), "first_turn_idx": Counter(),
            "step_between_neighbouring_rows": Counter(), "neighbouring_rows_that_share_an_utterance": 0,
            "direction": Counter(), "lines_whose_class_differs_from_list_position_parity": 0,
            "dialogues_with_such_lines": 0, "lines_with_no_letter_or_digit": 0})
        utts = utterances(key, drows)
        c["dialogues"] += 1
        c["pool_rows"] += len(drows)
        c["lines"] += len(utts)
        c["first_turn_idx"][drows[0]["turn_idx"]] += 1
        for a, b in zip(drows, drows[1:]):
            c["step_between_neighbouring_rows"][b["turn_idx"] - a["turn_idx"]] += 1
            c["neighbouring_rows_that_share_an_utterance"] += b["context"] == a["response"] and (
                b["turn_idx"] + UTT_OFFSET[key[0]][0] == a["turn_idx"] + UTT_OFFSET[key[0]][1])
        for row in drows:
            c["direction"][row["direction"]] += 1
        differs = 0
        for j, u in enumerate(sorted(utts)):
            c["lines_by_class"][klass(u)] += 1
            differs += (j % 2) != (u % 2)
            c["lines_with_no_letter_or_digit"] += not any(ch.isalnum() for ch in utts[u])
        c["lines_whose_class_differs_from_list_position_parity"] += differs
        c["dialogues_with_such_lines"] += differs > 0
    for c in out.values():
        for name, value in list(c.items()):
            if isinstance(value, Counter):
                c[name] = {str(k): value[k] for k in sorted(value)}
    return {corpus: out[corpus] for corpus in sorted(out)}


def build_file(dialogues: dict, keys: list) -> tuple[bytes, int]:
    """B6 and B7: the bytes of one output file and its number of lines."""
    objs = []
    for key in keys:
        utts = utterances(key, dialogues[key])
        for u in sorted(utts):
            objs.append({"corpus": key[0], "dialogue_id": key[1], "utt": u, "class": klass(u), "text": utts[u]})
    text = "".join(json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n" for o in objs)
    data = text.encode("utf-8")
    back = data.decode("utf-8").split("\n")
    if back[-1] != "" or [json.loads(line) for line in back[:-1]] != objs:
        raise Stop("an output file does not parse back to what was written")
    if len(text.splitlines()) != len(objs):
        raise Stop("a text holds a character that str.splitlines() treats as a line end")
    return data, len(objs)


def plan(repo: Path) -> dict:
    """Everything the script would write, computed in memory."""
    rows = load_pool(repo)
    dialogues = group(rows)
    ranked = sorted(dialogues, key=lambda key: (rank_digest(key), key))
    need = max(hi for _, _, hi, _ in OUTPUTS)
    if len(ranked) < need:
        raise Stop(f"the pool has {len(ranked)} dialogues; {need} are needed")
    outputs, file_rows, blobs = {}, [], {}
    for rel, lo, hi, use in OUTPUTS:
        keys = ranked[lo:hi]
        data, n_lines = build_file(dialogues, keys)
        if n_lines < MIN_LINES.get(rel, 0):
            raise Stop(f"{rel} would have {n_lines} lines; at least {MIN_LINES[rel]} are needed (B11)")
        per_corpus = counts(dialogues, keys)
        by_class = Counter()
        for c in per_corpus.values():
            by_class.update(c["lines_by_class"])
        outputs[rel] = {
            "use": use, "ranks": [lo, hi - 1], "dialogues": len(keys), "lines": n_lines,
            "min_lines_required": MIN_LINES.get(rel, 0),
            "lines_by_class": {k: by_class[k] for k in sorted(by_class)},
            "bytes": len(data), "sha256": sha256_bytes(data),
            "first_dialogue": {"corpus": keys[0][0], "dialogue_id": keys[0][1], "digest": rank_digest(keys[0])},
            "last_dialogue": {"corpus": keys[-1][0], "dialogue_id": keys[-1][1], "digest": rank_digest(keys[-1])},
            "by_corpus": per_corpus,
        }
        file_rows.append({"file": rel, "section": "pool", "sha256": sha256_bytes(data), "bytes": len(data), "lines": n_lines})
        blobs[rel] = data
    section = {
        "written_by": "scripts/build_pool_sample.py",
        "source": POOL_REL, "source_sha256": POOL_SHA256, "source_bytes": POOL_BYTES, "source_rows": len(rows),
        "source_dialogues": len(dialogues),
        "rank_rule": f'digest = sha256("{RANK_LABEL}|" + corpus + "|" + dialogue_id) over UTF-8 bytes, in hex; '
                     "dialogues sorted by (digest, corpus, dialogue_id), smallest first; rank counts from 0",
        "index_rule": {"personachat": {"context": "u = turn_idx", "response": "u = turn_idx + 1"},
                       "empatheticdialogues": {"context": "u = turn_idx - 1", "response": "u = turn_idx"}},
        "class_rule": "u odd -> seed (the replying side); u even -> partner:human. A test convention only; "
                      "it does not decide proposal decision 4 (BUILD_SPEC S19.4, lead's ruling T8).",
        "line_rule": "one line per distinct utterance index u of a dialogue, in order of u; text is the pool's string "
                     "unchanged; different text for one u stops the build; no dialogue is dropped for its first turn_idx",
        "file_form": "dialogues in rank order, lines in u order; one JSON object per line with keys corpus, dialogue_id, "
                     "utt, class, text; json.dumps(sort_keys=True, separators=(',', ':'), ensure_ascii=False); UTF-8; LF",
        "load_rule": "hash the raw bytes against this manifest, then decode UTF-8 and split on LF only (BUILD_SPEC S19.8)",
        "evidence": "the docstring of scripts/build_pool_sample.py; `--role-evidence` recounts it from the raw corpus files",
        "whole_pool": counts(dialogues, ranked),
        "outputs": outputs,
    }
    return {"section": section, "file_rows": file_rows, "blobs": blobs, "dialogues": dialogues}


# ------------------------------------------------------------------ the manifest
def dump(obj) -> bytes:
    """The byte form of the manifest: sorted keys, two-space indent, LF, UTF-8."""
    return (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def corpus_manifest_with_pool(section: dict, file_rows: list) -> dict:
    """B8. The corpus manifest with the "pool" section added. Refuses to replace an existing section."""
    path = ROOT / CORPUS_MANIFEST
    if path.exists():
        man = json.loads(path.read_text(encoding="utf-8"))
        if man.get("format") != CORPUS_FORMAT or not isinstance(man.get("files"), list):
            raise Stop(f"{CORPUS_MANIFEST} exists and is not a {CORPUS_FORMAT} manifest")
    else:
        man = {"format": CORPUS_FORMAT, "files": []}
    names = {r["file"] for r in file_rows}
    if "pool" in man or any(r.get("file") in names for r in man["files"]):
        raise Stop(f'{CORPUS_MANIFEST} already has a "pool" section; refusing to replace it')
    man["pool"] = section
    man["files"] = sorted(man["files"] + file_rows, key=lambda r: r["file"])
    return man


def write_new(rel: str, data: bytes) -> None:
    """Create a file that must not exist, then read it back and compare."""
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as f:  # "x": fails if the file exists
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if sha256_bytes(path.read_bytes()) != sha256_bytes(data):
        raise Stop(f"{rel} does not read back as written")


def replace_manifest(rel: str, data: bytes) -> None:
    """Write the corpus manifest through a pending file, so a half-written manifest is never left."""
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + ".pending")
    with open(pending, "xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(pending, path)
    if sha256_bytes(path.read_bytes()) != sha256_bytes(data):
        raise Stop(f"{rel} does not read back as written")


# ------------------------------------------------------------------ evidence for rule B5
def clean(s: str) -> str:
    """The pool builder's cleaning (build_pool.py line 46)."""
    return " ".join((s or "").replace("_comma_", ",").split())


def raw_text(repo: Path, rel: str, want: str) -> str:
    path = repo / POOL_DIR / rel
    if not path.is_file():
        raise Stop(f"raw source file does not exist: {path}")
    data = path.read_bytes()
    if sha256_bytes(data) != want:
        raise Stop(f"raw source file differs from the sha256 in POOL_MANIFEST.json: {rel}")
    return data.decode("utf-8")


def role_evidence(repo: Path) -> int:
    """Count, from the raw corpus files, how often rule B5 names the replying side. Writes nothing."""
    dialogues = group(load_pool(repo))
    print("build_pool_sample.py  ROLE EVIDENCE: nothing is written")
    # EmpatheticDialogues: one utterance per line, fields split on ","; field 0 conversation id, 1 utterance_idx
    # (from 1), 4 worker id, 5 text.
    convs: dict = {}
    as_csv: dict = {}  # the same files read the way build_pool.py read them (csv.DictReader)
    for rel, want in RAW_ED:
        text = raw_text(repo, rel, want)
        for line in text.split("\n")[1:]:
            if line.strip():
                p = line.rstrip("\r").split(",")
                convs.setdefault(p[0], {})[int(p[1])] = (p[4], clean(p[5]))
        for x in csv.DictReader(io.StringIO(text, newline="")):
            as_csv.setdefault(x["conv_id"], set()).add(int(x["utterance_idx"]))
    regular = sum(1 for t in convs.values() if sorted(t) == list(range(1, len(t) + 1))
                  and all((t[i][0] == t[1][0]) == (i % 2 == 1) for i in t) and len({w for w, _ in t.values()}) <= 2)
    lines = agree = same_text = direction_true = late = late_with_loss = 0
    wrong_direction = Counter()
    wrong_dialogues = set()
    for key, drows in dialogues.items():
        if key[0] != "empatheticdialogues":
            continue
        raw = convs[key[1]]
        opener = raw[1][0]
        first = drows[0]["turn_idx"]
        if first != 1:
            late += 1
            late_with_loss += not set(range(1, first)) <= as_csv.get(key[1], set())
        for u, text in utterances(key, drows).items():
            lines += 1
            agree += (u % 2 == 1) == (raw[u + 1][0] != opener)
            same_text += raw[u + 1][1] == text
        for row in drows:
            if raw[row["turn_idx"]][0] == opener:
                direction_true += 1
            else:
                wrong_direction[drows[0]["turn_idx"]] += 1
                wrong_dialogues.add(key)
    print("empatheticdialogues")
    print(f"  raw conversations, read line by line: {len(convs)}; that start at utterance_idx 1, have no gap and "
          f"alternate strictly between two workers: {regular}")
    print(f"  raw utterances: {sum(len(t) for t in convs.values())}")
    print(f"  the same files read with csv.DictReader, as build_pool.py read them: {len(as_csv)} conversations, "
          f"{sum(len(t) for t in as_csv.values())} utterances")
    print(f"  pool dialogues whose first turn_idx is not 1: {late}; of these, dialogues where csv.DictReader did not "
          f"return every utterance below the first turn_idx: {late_with_loss}")
    print(f"  pool lines: {lines}; lines where (u odd) == (written by the worker who did not open the conversation): {agree}")
    print(f"  pool lines whose text equals the raw utterance after the pool's cleaning: {same_text}; that differ: {lines - same_text}")
    print(f"  pool rows whose context is by the opener (the pool's `direction` holds): {direction_true}; rows where it does "
          f"not hold: {sum(wrong_direction.values())} in {len(wrong_dialogues)} dialogues, by first turn_idx of the dialogue: "
          f"{dict(sorted(wrong_direction.items()))}")
    ok = agree == lines
    # PersonaChat: parsed as build_pool.py lines 74 to 102 does, keeping which tab field each turn came from.
    raw_pc: dict = {}
    n_dial = 0
    for rel, want in RAW_PC:
        stem = Path(rel).stem
        turns, did = [], None
        for line in raw_text(repo, rel, want).split("\n"):
            m = re.match(r"^(\d+) (.*)$", line)
            if not m:
                continue
            n, body = int(m.group(1)), m.group(2)
            if n == 1:
                if turns:
                    raw_pc[did] = turns
                    n_dial += 1
                turns, did = [], f"{stem}:{n_dial}"
            if body.startswith("your persona:") or body.startswith("partner's persona:"):
                continue
            fields = body.split("\t")
            if len(fields) >= 2:
                turns.append((0, clean(fields[0])))
                turns.append((1, clean(fields[1])))
        if turns:
            raw_pc[did] = turns
            n_dial += 1
    lines = agree = 0
    for key, drows in dialogues.items():
        if key[0] != "personachat":
            continue
        turns = raw_pc.get(key[1], [])
        for u, text in utterances(key, drows).items():
            lines += 1
            agree += u < len(turns) and turns[u] == (u % 2, text)
    print("personachat")
    print(f"  raw dialogues: {len(raw_pc)}")
    print(f"  pool lines: {lines}; lines whose text equals the raw turn at index u, with (u odd) == (second tab field): {agree}")
    ok = ok and agree == lines
    print("RULE B5 NAMES THE REPLYING SIDE ON EVERY LINE" if ok else "RULE B5 DOES NOT HOLD ON EVERY LINE")
    return 0 if ok else 1


# ------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the pool sample files. See the module docstring.")
    ap.add_argument("--dry-run", action="store_true", help="compute everything, print counts and hashes, write nothing")
    ap.add_argument("--role-evidence", action="store_true", help="recount the evidence for the class rule from the raw corpus files; write nothing")
    ap.add_argument("--repo-root", default=str(ROOT.parent), help="folder that holds mercy_model_v4/ (default: the parent of this folder)")
    args = ap.parse_args(argv)
    repo = Path(args.repo_root)
    try:
        if args.role_evidence:
            return role_evidence(repo)
        p = plan(repo)
        problems = [f"destination exists, refusing to overwrite: {rel}" for rel, _, _, _ in OUTPUTS if (ROOT / rel).exists()]
        manifest = None
        try:
            manifest = corpus_manifest_with_pool(p["section"], p["file_rows"])
        except Stop as e:
            problems.append(str(e))
        mode = "DRY RUN: nothing is written" if args.dry_run else "WRITING"
        sec = p["section"]
        print(f"build_pool_sample.py  {mode}")
        print(f"folder  {ROOT.as_posix()}")
        print(f"pool    {(repo / POOL_REL).as_posix()}")
        print(f"        {sec['source_bytes']} bytes  sha256 {sec['source_sha256']}  equals its pin: yes")
        print(f"        {sec['source_rows']} rows  {sec['source_dialogues']} dialogues")
        print("whole pool, per corpus:")
        print(json.dumps(sec["whole_pool"], indent=1, sort_keys=True))
        for rel, out in sec["outputs"].items():
            print(f"{rel}")
            print(f"  ranks {out['ranks'][0]} to {out['ranks'][1]}  ({out['use']})")
            print(f"  dialogues {out['dialogues']}  " + "  ".join(f"{c} {v['dialogues']}" for c, v in out["by_corpus"].items()))
            print(f"  lines {out['lines']}  " + "  ".join(f"{c} {v['lines']}" for c, v in out["by_corpus"].items())
                  + "  |  " + "  ".join(f"{k} {v}" for k, v in out["lines_by_class"].items()))
            print("  first turn_idx  " + "  ".join(f"{c} {v['first_turn_idx']}" for c, v in out["by_corpus"].items()))
            print("  lines whose class differs from list-position parity  "
                  + "  ".join(f"{c} {v['lines_whose_class_differs_from_list_position_parity']}" for c, v in out["by_corpus"].items()))
            print("  lines with no letter or digit  "
                  + "  ".join(f"{c} {v['lines_with_no_letter_or_digit']}" for c, v in out["by_corpus"].items()))
            print(f"  bytes {out['bytes']}  sha256 {out['sha256']}")
        if manifest is not None:
            man_bytes = dump(manifest)
            state = "exists; the pool section is added" if (ROOT / CORPUS_MANIFEST).exists() else "does not exist; it is created"
            print(f"{CORPUS_MANIFEST}  ({state})  sections {sorted(k for k in manifest if k not in ('format', 'files'))}  "
                  f"{len(man_bytes)} bytes  sha256 {sha256_bytes(man_bytes)}")
        if problems:
            raise Stop("nothing written:\n  - " + "\n  - ".join(problems))
        if args.dry_run:
            print(f"would write {len(OUTPUTS)} files and the manifest; no destination exists; nothing was written")
            return 0
        for rel, _, _, _ in OUTPUTS:
            write_new(rel, p["blobs"][rel])
        replace_manifest(CORPUS_MANIFEST, man_bytes)
        print(f"wrote {len(OUTPUTS)} files and the manifest; every file reads back as written")
        return 0
    except Stop as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
