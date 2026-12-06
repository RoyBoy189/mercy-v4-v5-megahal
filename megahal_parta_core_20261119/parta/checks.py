"""The checks of PREREG.md P5 (BUILD_SPEC S0.4, S20.1 row `checks`).

Every check is one function here. It returns a dict with "pass" (bool) and the evidence
used. scripts/run_checks.py writes these into the result; the pytest module
tests/test_checks.py asserts the same booleans. One implementation, two interfaces.
A check passes only if every numbered part passes; "parts" holds one boolean per part.
An exception raised inside a check is a FAIL of that check (PREREG P5, P8.14); nothing
here catches one, except where a part's rule is "the call raises".

c0 takes `base`, the BASE of PREREG P4.3.4; its default is the development seed of
P4.3.1. A check that needs a log takes a Run: the run folder under the local data folder,
BASE, and the corpus logs of S and Q, built once per run (P4.1.1). This module never
computes the registered seed and never reads a clock.

Test code (the package `tests`) is imported here and only here (PREREG C10.5).

    c0   Intake is lossless       [S4.1 to S4.6, S4.11]
    c1   The scoring estimator    [S5.5, S7.1 to S7.9]
    c1b  Table equality           [S5.1 to S5.15, S3.13]
    c2   Generation estimator     [S8.1 to S8.7, S5.12]
    c3   Stream, sampler, walk    [S9, S10, S11]  built in full (the X half of C3.4 since
                                             parta/switches.py exists).
    c4   Ledger and record        [S12, S7.6 to S7.8, S15]  built in full: C4.1 to C4.13,
                                             with the records of the sessions D1 to D4.
    c5   Source switches X        [S13]      built in full: C5.1 to C5.8.
    c6   Replay and determinism   [S3, S6]   built: C6.1 to C6.6 and C6.8. C6.7 (two child
                                             processes) waits (C6_WAITING).
    c7   Surface restoration      [S4.7 to S4.10, S14]  built in full: C7.1 to C7.7.
    c8   Degenerate cases         [S18 ...]  built in full: every row, C8.16 with the calls of
                                             S17.9 and S17.10 (slice 10).
    c9   The voice measure        [S17, S11.10]  built in full: C9.1, C9.2, C9.3, C9.6, C9.7,
                                             with the calibration read-outs P6.7 and P6.11
                                             to P6.13 computed inside it (they do not enter
                                             its verdict).

The scripted sessions D1 to D4 (P4.6.3) are run once per Run by _session and read by C4
and C6.

A check with a part that is not built yet returns "pass": False and lists it under
"waiting": it can never pass by leaving a part out.
"""

import bisect
import codecs
import copy
import json
import math
import pathlib
import re
import subprocess
from fractions import Fraction

from parta import corpus
from parta import driver
from parta import errors
from parta import estimator
from parta import intake as _intake
from parta import ledger
from parta import paths
from parta import rng
from parta import surface
from parta import switches
from parta import symbols
from parta import tables
from parta import voice
from parta import walk
from parta.errors import WalkInvariantError
from parta.log import LineLog
from tests import brute
from tests import gen
from tests import gentext
from tests import hashstream
from tests import isolation
from tests import oracle_load
from tests import rawcounts
from tests import rawindex
from tests import tape
from tests import textsplit
from tests import voiceside

DEV_SEED = "dev-20261119"  # PREREG P4.3.1
FIXTURES_FILE = "FIXTURES.json"
KEEP = 5  # failing inputs kept in the evidence, per list

_FIXTURES = None


def _check(ok, **evidence):
    return {"pass": bool(ok), **evidence}


# Lead's ruling E4 (2026-11-23): the conditions that compare a check's inputs with the
# literals PREREG names are one class, "input-fidelity guards". Each can fail only when the
# check ran on something other than its registered input. Every check lists its own under
# "input_fidelity_guards"; the class is item 8 of the lead's list of added conditions.
E4_LINE = ("Input-fidelity guards, as a class (lead's ruling E4): the conditions listed under "
           "input_fidelity_guards compare the check's inputs with the literals PREREG names; "
           "each can fail only when the check ran on something other than its registered input")


def fixtures():
    """FIXTURES.json, the record of every literal expected value (PREREG P4.8.1)."""
    global _FIXTURES
    if _FIXTURES is None:
        _FIXTURES = json.loads((paths.HERE / FIXTURES_FILE).read_bytes().decode("utf-8"))
    return _FIXTURES


def _notes_read(group, item, what):
    """PREREG P4.8.3: a note item "counts as compared when the check has read it". Loads the
    note's text from FIXTURES.json and returns ({"group.item": {"text", ...}}, [item] or [])
    for the evidence and the check's fixture_items. `what` says, as a statement and with no
    pass condition, what of the note the check already does (lead's ruling of 2026-11-26)."""
    text = fixtures()["groups"][group]["items"][item]["text"]
    read = isinstance(text, str) and bool(text)
    return ({group + "." + item: {"text": text, "what this check already does (stated; no "
                                                "pass condition)": what}},
            [item] if read else [])


QUERY_STREAMS_NOTE = ("generators", "query_and_walk_streams")
MODE_NONE_NOTE = ("seed_rule", "mode_none")


def _code_points(text):
    return ["U+%04X" % ord(ch) for ch in text]


# ---------------------------------------------------------------------------- C0
# PREREG C0.5: the word counts of the 23 hand cases, in the order of FX15.
C0_WORD_COUNTS = (0, 1, 0, 1, 1, 3, 4, 4, 2, 1, 1, 60,  # (a) the port's layer 0
                  1, 2, 2, 2, 2, 2, 2, 1, 0, 1, 0)      # (b) the added cases
C0_DONT_ITEM = "added_15_apostrophe"
C0_DONT_WORDS = ("don", "t")                             # C0.5
C0_ISTANBUL_ITEM = "added_13_capital_i_with_dot"
C0_ISTANBUL_WORDS = ("i\u0307stanbul",)                  # C0.5, S4.6: one string, kept whole
C0_POOL_LOADERS = (corpus.load_pool_sample, corpus.load_cues, corpus.load_voicecheck)


def _c0_text(text):
    """Parts C0.1 to C0.3 on one text: (c0_1, c0_2, c0_3, the Intake)."""
    got = _intake.intake(text)
    words, forms, seps = got
    c0_1 = _intake.rebuild(forms, seps) == text
    wordless = not any(ch.isalnum() for ch in text)
    c0_2 = (len(seps) == len(words) + 1
            and all(sep != "" for sep in seps[1:-1])
            and all(form != "" for form in forms)
            and (not wordless or (words == () and forms == () and seps == (text,))))
    # C0.3 (DP 4): the split comes from tests/textsplit.py, not from the vendored segment()
    _, t_forms, t_seps = textsplit.split_intake(text)
    c0_3 = (forms == t_forms and seps == t_seps
            and words == tuple(form.lower() for form in forms))
    return c0_1, c0_2, c0_3, got


def _c0_group(texts, seen):
    """C0.1 to C0.3 over a list of texts. Adds every word met to the set `seen`."""
    out = {"texts": 0, "C0.1": 0, "C0.2": 0, "C0.3": 0, "wordless": 0, "failed": []}
    for text in texts:
        c0_1, c0_2, c0_3, got = _c0_text(text)
        out["texts"] += 1
        out["C0.1"] += c0_1
        out["C0.2"] += c0_2
        out["C0.3"] += c0_3
        out["wordless"] += not got.words
        seen.update(got.words)
        if not (c0_1 and c0_2 and c0_3) and len(out["failed"]) < KEEP:
            out["failed"].append({"text": text, "C0.1": c0_1, "C0.2": c0_2, "C0.3": c0_3})
    return out


def _c0_all(group):
    return all(group[part] == group["texts"] for part in ("C0.1", "C0.2", "C0.3"))


def _c0_counted_parts(a_b, c, d_files, e):
    """Parts C0.1 to C0.4 from the counts of the inputs (a,b), (c), (d) per file and (e)."""
    groups = [a_b, c, e] + list(d_files.values())
    parts = {part: all(g[part] == g["texts"] for g in groups) for part in ("C0.1", "C0.2", "C0.3")}
    # C0.4: 23 of 23 hand cases, 349 of 349 lines of S, every pool sample line and every
    # line of the 300 GENTEXT corpora
    parts["C0.4"] = (a_b["texts"] == 23 and _c0_all(a_b)
                     and c["texts"] == 349 and _c0_all(c)
                     and all(_c0_all(g) for g in d_files.values())
                     and e["corpora"] == 300 and _c0_all(e))
    return parts


def _c0_pieces(forms, seps):
    """The pieces of a line as FX15 writes them: [kind, piece], empty end separators left out."""
    out = []
    for j, sep in enumerate(seps):
        if sep != "":
            out.append(["sep", sep])
        if j < len(forms):
            out.append(["word", forms[j]])
    return out


def _c0_hand_case(item, n_words):
    """C0.5 on one item of FX15: the names of the expected values that differ."""
    got = _intake.intake(item["text"])
    wrong = []
    if _c0_pieces(got.forms, got.seps) != item["pieces"]:
        wrong.append("pieces")
    for key in ("words", "forms", "seps"):
        if list(getattr(got, key)) != item[key]:
            wrong.append(key)
    if len(got.words) != n_words:
        wrong.append("word_count")
    if item["code_points"] is not None and _code_points(item["text"]) != item["code_points"]:
        wrong.append("code_points")
    if "word_code_points" in item and _code_points("".join(got.words)) != item["word_code_points"]:
        wrong.append("word_code_points")
    again = item.get("re_intake_of_the_word")
    if again is not None:
        re_got = _intake.intake(again["text"])
        if (got.words != (again["text"],) or list(re_got.words) != again["words"]
                or list(re_got.seps) != again["seps"]):
            wrong.append("re_intake_of_the_word")
    return wrong, got


def c0(base=DEV_SEED):
    """C0: intake is lossless (PREREG C0; BUILD_SPEC S4.1 to S4.6, S4.11)."""
    fx = fixtures()["groups"]
    group = fx["c0_intake"]
    order = group["order"]
    hand_items = [group["items"][name] for name in order]
    seen = set()

    # the inputs (a) to (e), each as a list of texts
    a_b = _c0_group([item["text"] for item in hand_items], seen)
    c = _c0_group(corpus.load_seed().texts(), seen)
    d_files = {}
    for loader in C0_POOL_LOADERS:
        loaded = loader()
        d_files[loaded.file] = _c0_group(loaded.texts(), seen)
    e_texts, coverage = [], gentext.new_coverage()
    for j in range(gentext.CORPORA):
        e_texts.extend(text for _cls, text in gentext.gentext(base, j, coverage))
    e = _c0_group(e_texts, seen)
    e["corpora"] = gentext.CORPORA
    e["coverage"] = coverage   # lead's ruling B5: what GENTEXT drew, so a collapse shows

    # C0.1 to C0.4; the numbers of lines in (d) and (e) are recorded in the evidence
    parts = _c0_counted_parts(a_b, c, d_files, e)
    d_lines = sum(g["texts"] for g in d_files.values())

    # C0.5: the 23 hand cases against the hand-written pieces of FX15
    hand, got_by_name = [], {}
    for name, item, n_words in zip(order, hand_items, C0_WORD_COUNTS):
        wrong, got = _c0_hand_case(item, n_words)
        got_by_name[name] = got
        hand.append({"item": name, "words": len(got.words), "wrong": wrong})
    dont = fx["misc"]["items"]["intake_of_dont"]
    dont_got = _intake.intake(dont["text"])
    dont_ok = (list(dont_got.words) == dont["words"] and list(dont_got.seps) == dont["seps"]
               and dont_got.words == C0_DONT_WORDS
               and got_by_name[C0_DONT_ITEM].words == C0_DONT_WORDS)
    istanbul_ok = got_by_name[C0_ISTANBUL_ITEM].words == C0_ISTANBUL_WORDS
    parts["C0.5"] = (len(order) == len(C0_WORD_COUNTS) == len(hand) == 23
                     and all(not row["wrong"] for row in hand)
                     and dont_ok and istanbul_ok)

    # TRUE BY CONSTRUCTION (S4.11; PREREG C0). These two asserts cannot fail: str.lower()
    # is idempotent, and a word piece has only alphanumeric characters while "<" is not
    # one. They are kept and labelled, and they are not evidence.
    for word in seen:
        assert _intake.fold(_intake.fold(word)) == _intake.fold(word), "true by construction"
        assert word != symbols.START and word != symbols.END, "true by construction"

    return _check(
        all(parts.values()),
        check="C0",
        base=base,
        parts=parts,
        hand_cases=a_b,
        seed_lines=c,
        pool_lines=d_lines,
        pool_files=d_files,
        gentext_lines=e,
        hand_case_rows=hand,
        dont_ok=dont_ok,
        istanbul_ok=istanbul_ok,
        fixture_items={"c0_intake": list(order), "misc": ["intake_of_dont"]},
        true_by_construction={
            "label": "true by construction: kept, not evidence (S4.11)",
            "asserts": ["fold(fold(w)) == fold(w)", "w is neither <START> nor <END>"],
            "distinct_words": len(seen),
        },
    )


# ---------------------------------------------------------------------------- the run
CORPUS_LOADERS = {"S": corpus.load_seed, "Q": corpus.load_pool_sample}   # PREREG P4.1
C6_3_PREFIXES = {"S": (0, 1, 100, 200, 349), "Q": (0, 1, 1000, 4000)}    # C6.3, plus the full log


class Run:
    """One run (PREREG P4.1.1, BUILD_SPEC S16.7): the run folder under the local data
    folder, BASE (P4.3.4) and the corpus logs of S and Q. A corpus log is built once, by
    corpus intake (S16.6), and is never appended to afterwards; every check rebuilds its
    tables from the log file. While a log is written, the canonical bytes of the live
    tables are kept at the prefixes of C6.3. The caller measures the build time: call
    build(name) and time it."""

    def __init__(self, run_dir, base=DEV_SEED):
        self.dir = pathlib.Path(run_dir)
        if not paths.is_under(self.dir, paths.LOCAL_ROOT):
            raise ValueError("the run folder must be under the local data folder (S3.14)")
        self.base = base
        self.built = {}
        self.sessions = {}   # the scripted sessions D1 to D4, run once per run (P4.6.3)
        self.children = None  # the three child reports of C6.7, kept for C10 and P8.12
        self._folders = 0

    def new_dir(self, name):
        """A new folder in the run folder. No folder is used twice (S3.14)."""
        self._folders += 1
        return paths.new_run_dir("%s_%03d" % (name, self._folders), root=self.dir)

    def build(self, name):
        """Build the log of corpus S or Q. A second build in the same run is refused."""
        if name in self.built:
            raise ValueError("the log of %s is built once per run (P4.1.1)" % name)
        items = CORPUS_LOADERS[name]().items()
        path = paths.new_run_dir("corpus_" + name, root=self.dir) / "log.jsonl"
        log, replayer = LineLog(path), tables.Replayer()
        live, done = {}, 0
        for n in sorted(set(C6_3_PREFIXES[name]) | {len(items)}):
            driver.intake_corpus(log, replayer, items[done:n])
            done = n
            live[n] = tables.canonical_bytes(replayer.tables)
        self.built[name] = {"name": name, "path": path, "events": len(items), "items": items,
                            "live": live}
        return self.built[name]

    def corpus(self, name):
        """The built log of S or Q: {"name", "path", "events", "items", "live"}. The log
        must have been built by the caller, who also times the build (P4.1.1, P4.9.2; the
        lead's ruling B3): a log that is not built raises ValueError, it is never built here."""
        if name not in self.built:
            raise ValueError("the log of %s is not built: the caller builds it with "
                             "Run.build(%r) and times the build (P4.1.1)" % (name, name))
        return self.built[name]


def _lines_of(fixture_log):
    """[(class, text)] of a fixture log, whose rows are [event id, class, text]."""
    return [(cls, text) for _lid, cls, text in fixture_log]


def _with_ids(lines):
    """[(lid, class, text)] of lines logged in this order from an empty log (S3.5)."""
    return [("E%08d" % i, cls, text) for i, (cls, text) in enumerate(lines)]


def _small_log(folder, name, lines):
    """Log `lines`, [(class, text)], by corpus intake (S16.6) into the new file
    folder/name.jsonl. Returns (the path, the Replayer that was applied live)."""
    path = folder / (name + ".jsonl")
    if path.exists():
        raise FileExistsError(str(path))
    log, replayer = LineLog(path), tables.Replayer()
    driver.intake_corpus(log, replayer,
                         [(text, cls, name, turn, None) for turn, (cls, text) in enumerate(lines)])
    return path, replayer


def _replay(path, n=None):
    """The tables rebuilt from the log file, read afresh from disk (S3.11); from its first
    `n` events when `n` is given."""
    events = LineLog(path).events()
    return tables.build_tables(events if n is None else events[:n])


def _append_rows(log, rows, replayer=None):
    """Append fixture rows [event id, class, learn, answers, status, text] with LineLog,
    no driver. Each event is applied when a Replayer is given. Returns the ids written."""
    ids = []
    for _lid, cls, learn, answers, status, text in rows:
        event = log.append_line(text, cls, "rows", len(log), learn=learn, answers=answers,
                                status=status)
        if replayer is not None:
            replayer.apply(event)
        ids.append(event.event_id)
    return ids


def _raised(call):
    """The exception that `call` raises, or None when it returns."""
    try:
        call()
    except Exception as exc:  # the rule of the part is "the call raises"
        return exc
    return None


def _count_floats(obj):
    """How many float values there are anywhere in tables or in a JSON object."""
    kind = type(obj)
    if kind is str or kind is int:
        return 0
    if isinstance(obj, float):
        return 1
    if isinstance(obj, dict):
        return sum(_count_floats(k) + _count_floats(v) for k, v in obj.items())
    if isinstance(obj, (list, tuple)):
        return sum(_count_floats(x) for x in obj)
    return sum(_count_floats(getattr(obj, name)) for name in getattr(kind, "__slots__", ()))


def _table_literals(tabs, item):
    """The names of the expected values of a fixture `corpus` item that the tables do not
    give: N, df, learned, words, voice_V_n0_q0 (BUILD_SPEC S5.5 to S5.8)."""
    zero = tabs.by_class["seed"].fwd.c[0].get((), {})
    lines = sorted([lid, list(words)] for ct in tabs.by_class.values()
                   for lid, words in ct.lines.items())
    got = {
        "N": tabs.N,
        "df": sorted([w, count] for w, count in tabs.df.items()),
        "learned": list(tabs.learned),
        "words": [list(_intake.intake(text).words) for _lid, _cls, text in item["log"]],
        "voice_V_n0_q0": [len(zero), tabs.by_class["seed"].fwd.n[0].get((), 0), len(zero)],
    }
    want = dict(item, words=[words for _lid, words in item["words"]])
    wrong = [key for key in got if got[key] != want[key]]
    if lines != [row for row in item["words"] if row[1]]:
        wrong.append("lines")
    return wrong


# ---------------------------------------------------------------------------- C1b
C1B_PARTS = ("C1b.1", "C1b.2", "C1b.3", "C1b.4", "C1b.5", "C1b.6")
C1B_INPUTS = {"TINY": 1, "TINY8": 1, "GEN": 300, "GENTEXT": 300, "S": 1, "Q": 1}
C1B_GUARDS = ["inputs == C1B_INPUTS: the corpora judged per group are those of PREREG C1b's "
              "inputs (TINY 1, TINY8 1, GEN 300, GENTEXT 300, S 1, Q 1)"]
C1B_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    "C1b.fixtures: a compared fixture value that differs fails the check (ruling B1)",
    E4_LINE]


def _class_is_empty(ct):
    return not (ct.lines or ct.case or ct.sep
                or any(d for tab in (ct.fwd, ct.bwd) for group in (tab.c, tab.src, tab.n)
                       for d in group))


def _c1b_precondition(lines, learn):
    """PREREG C1b builds CHK from each class's lines "in learned order". The lines below are
    fed in log order. That is learned order only when every line has learn "now" (S3.9), so
    this is asserted here (lead's ruling B4): `learn` holds the learn value of each line of
    `lines`, in the same order, as the log records it. The order is never taken from the
    package's own `learned` list. A corpus that breaks it raises, which fails the check."""
    learn = list(learn)
    if len(learn) != len(lines) or any(value != "now" for value in learn):
        raise AssertionError("C1b precondition broken: every line of a C1b input has learn "
                             "'now', so log order is learned order (S3.9; ruling B4)")


def _log_lines(path):
    """[(lid, class, text)] and the learn values of a log file, read afresh from disk."""
    events = LineLog(path).events()
    return ([(e.event_id, e.payload["class"], e.payload["text"]) for e in events],
            [e.payload["learn"] for e in events])


def _c1b_corpus(oracles, lines, tabs, learn):
    """C1b.1 to C1b.6 on one corpus whose lines all have learn "now". `lines` is
    [(lid, class, text)] in log order; `learn` the learn value of each line (asserted to be
    "now", see _c1b_precondition); `tabs` is the package's tables, built from the log."""
    _c1b_precondition(lines, learn)
    parts = dict.fromkeys(C1B_PARTS, True)
    raw = rawindex.Raw(lines)
    for cls in symbols.LEARNED_CLASSES:
        ct = tabs.by_class[cls]
        fed = [(lid, _intake.intake(text).words) for lid, c, text in lines if c == cls]
        chk = oracles.chk_tables([(lid, words) for lid, words in fed if words], cls)  # P4.7.1
        for direction in ("fwd", "bwd"):
            tab, chk_tab = getattr(ct, direction), getattr(chk, direction)
            for k in (0, 1, 2):
                parts["C1b.1"] &= tab.c[k] == chk_tab.c[k]
                parts["C1b.2"] &= tab.src[k] == chk_tab.src[k]
                lengths = {ctx: {w: len(src) for w, src in row.items()}
                           for ctx, row in tab.src[k].items()}
                parts["C1b.3"] &= tab.n[k] == chk_tab._n[k] and tab.c[k] == lengths
        held = {w: src for w, src in ct.fwd.src[0].get((), {}).items() if w != symbols.END}
        parts["C1b.4"] &= (ct.lines == {lid: tuple(words) for lid, words in chk.lines}
                           and held == dict(chk.holds))
        raw_cls = raw.classes[cls]
        parts["C1b.5"] &= ct.lines == raw_cls.lines and (bool(raw_cls.lines) or _class_is_empty(ct))
    named = set(tabs.learned).union(*(tabs.by_class[cls].lines for cls in symbols.LEARNED_CLASSES))
    parts["C1b.5"] &= (tabs.N == raw.N and tabs.df == raw.df and tabs.learned == raw.learned
                       and not named.intersection(raw.wordless))
    parts["C1b.6"] = _count_floats(tabs) == 0
    return parts


def _c1b_tiny_literals(tabs, items):
    """TINY against tiny.cells, tiny.totals and tiny.counts: the names that differ."""
    obj = json.loads(tables.canonical_bytes(tabs).decode("utf-8"))
    zero = tabs.by_class["seed"].fwd.c[0].get((), {})
    vocab = sorted(tables.voice_vocab(tabs))
    counts = items["counts"]
    got = {"cells": (obj["cells"], len(obj["cells"])), "totals": (obj["totals"], len(obj["totals"])),
           "V": len(zero), "q0": len(zero), "n0": tabs.by_class["seed"].fwd.n[0].get((), 0),
           "voice_vocabulary": vocab, "voice_vocabulary_size": len(vocab)}
    want = {"cells": (items["cells"]["rows"], items["cells"]["count"]),
            "totals": (items["totals"]["rows"], items["totals"]["count"]),
            "V": counts["V"], "q0": counts["q0"], "n0": counts["n0"],
            "voice_vocabulary": counts["voice_vocabulary"],
            "voice_vocabulary_size": counts["voice_vocabulary_size"]}
    return [key for key in got if got[key] != want[key]]


def c1b(run):
    """C1b: table equality (PREREG C1b; BUILD_SPEC S5.1 to S5.15, S3.13)."""
    fx = fixtures()
    groups = fx["groups"]
    differ = gen.anchors_differ(fx)  # P4.4.1: before any check uses GEN
    if differ:
        return _check(False, check="C1b", base=run.base, reason=gen.ANCHORS_DIFFER,
                      anchors_that_differ=differ)
    oracles = oracle_load.load()
    rule = groups["generators"]["items"]["generator_rule"]
    tiny, tiny8 = groups["tiny"]["items"], groups["seed_rule"]["items"]
    small = [("TINY", "tiny", _lines_of(tiny["corpus"]["log"])),
             ("TINY8", "tiny8", _lines_of(tiny8["corpus"]["log"]))]
    small += [("GEN", "gen_c1b_%03d" % j, gen.gen(run.base, "c1b", j, rule))
              for j in range(rule["parameters"]["c1b"]["corpora"])]
    coverage = gentext.new_coverage()   # lead's ruling B5: what GENTEXT drew
    small += [("GENTEXT", "gentext_%03d" % j, gentext.gentext(run.base, j, coverage))
              for j in range(gentext.CORPORA)]

    tally, literals = {}, {}

    def judge(group, name, lines, path):
        tabs = _replay(path)
        parts = _c1b_corpus(oracles, lines, tabs, _log_lines(path)[1])
        t = tally.setdefault(group, dict({"corpora": 0, "lines": 0, "failed": []},
                                         **dict.fromkeys(C1B_PARTS, 0)))
        t["corpora"] += 1
        t["lines"] += len(lines)
        for part in C1B_PARTS:
            t[part] += parts[part]
        if not all(parts.values()) and len(t["failed"]) < KEEP:
            t["failed"].append({"corpus": name, "parts": [p for p in C1B_PARTS if not parts[p]]})
        return tabs

    for name in ("S", "Q"):
        run.corpus(name)          # built by the caller before any check (ruling B3)
    folder = run.new_dir("c1b")
    for group, name, lines in small:
        path, _live = _small_log(folder, name, lines)
        tabs = judge(group, name, _with_ids(lines), path)
        if group == "TINY":
            literals["tiny.corpus"] = _table_literals(tabs, tiny["corpus"])
            literals["tiny.cells, tiny.totals, tiny.counts"] = _c1b_tiny_literals(tabs, tiny)
        elif group == "TINY8":
            literals["seed_rule.corpus"] = _table_literals(tabs, tiny8["corpus"])
    for name in ("S", "Q"):
        built = run.corpus(name)
        judge(name, name, _with_ids([(item[1], item[0]) for item in built["items"]]),
              built["path"])

    parts = {part: all(t[part] == t["corpora"] for t in tally.values()) for part in C1B_PARTS}
    # "Independent backing": the tables also equal the literals of FIXTURES.json
    parts["C1b.fixtures"] = len(literals) == 3 and not any(literals.values())
    inputs = {group: t["corpora"] for group, t in tally.items()}
    return _check(
        all(parts.values()) and inputs == C1B_INPUTS,
        check="C1b",
        base=run.base,
        parts=parts,
        inputs=inputs,
        corpora=tally,
        gentext_coverage=coverage,
        precondition="every line of every C1b input has learn 'now' (asserted per corpus "
                     "from its log; ruling B4), so CHK is fed log order = learned order",
        literals_that_differ=literals,
        fixture_items={"tiny": ["cells", "corpus", "counts", "totals"],
                       "seed_rule": ["corpus"],
                       "generators": ["anchors_dev_seed", "generator_rule"]},
        fixture_values_left_to_other_checks={"tiny.counts": ["floor", "floor_float"]},
        true_by_construction=[],
        input_fidelity_guards=C1B_GUARDS,
        lead_added_conditions=C1B_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- C1
C1_PARTS = ("C1.1", "C1.2", "C1.3", "C1.4", "C1.5")
C1_TINY_V_N0_Q0 = (12, 20, 12)                     # C1.1, as the clause writes them
C1_PRINTED_TOL = 1e-6                              # C1.1: float P against the printed decimals
C1_REF_TOL = 1e-12                                 # C1.3, C1.4; C1.5 bits_per_word against REF
C1_FSUM_TOL = 1e-9                                 # C1.2, float form
C1_BITS_TOL = 1e-6                                 # C1.5: bits of the cut rows against FX2
C1_ROUNDED_TOL = 5e-4                              # C1.5: against the printed 0.74, 0.899, 4.086
C1_UNCUT = ((("i", "love", "my", "dog"), 5, 0.74),           # C1.5: words, terms, printed value
            (("i", "love", "my", "name", "is", "hal"), 7, 0.899),
            (("my", "dog", "is", "green"), 5, 4.086))
C1_CUT = ((3, "cut_fwd"), (4, "cut_bwd"), (2, "cut_both"))   # C1.5: the cut rows of S21.3
C1_QUERIES = 20                                    # per GEN(c1, j) corpus
C1_PER_KIND = 40                                   # contexts of each kind K1 .. K5
C1_K5_EACH = 19
C1_SYMBOLS = 9                                     # symbols drawn per context, then ZZ9
C1_INPUTS = {"FX1": 5, "GEN": 300, "GEN queries": 6000, "S contexts": 400, "Q contexts": 400,
             "FX2 rows": 6}
C1_GUARDS = ["inputs == C1_INPUTS: the FX1 queries, GEN corpora, GEN queries, S and Q "
             "contexts and FX2 rows are those PREREG C1's inputs name",
             "query_counts_as_registered: C1.2 judged the 800 contexts and C1.3 and C1.4 the "
             "5 + 6,000 + 10 * 800 queries PREREG C1 names"]
C1_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    "C1.fixtures: a compared fixture value that differs fails the check (ruling B1)",
    E4_LINE]
ZZ = "zz"                                          # C1: the last entry of U
ZZ9 = "zz9"                                        # C1: a symbol in no line


def _pick(st, xs):
    """pick(st, xs) of PREREG P4.3.6."""
    return xs[st.below(len(xs))]


def _close(a, b, tol):
    return isinstance(a, float) and isinstance(b, float) and abs(a - b) <= tol


class _C1Tally:
    """Counts of C1.2 to C1.4 over the queries, with the largest differences seen."""

    def __init__(self):
        self.n = {"C1.2": 0, "C1.3": 0, "C1.4": 0}
        self.ok = {"C1.2": 0, "C1.3": 0, "C1.4": 0}
        self.worst = {"C1.2 float": 0.0, "C1.3": 0.0, "C1.4": 0.0}
        self.failed = []
        # lead's ruling C5 of the 4-5 review (D9): float P values bit-equal to a test-side
        # recomputation in the operation order of S7.1 / S7.2. Evidence only, no pass rule.
        self.order = {"compared": 0, "bit_equal": 0, "first_that_differ": []}

    def note(self, part, ok, where):
        self.n[part] += 1
        self.ok[part] += bool(ok)
        if not ok and len(self.failed) < KEEP:
            self.failed.append([part] + where)

    def query(self, oracles, ref, tab, w, ctx, where, order=None):
        """C1.3 and C1.4 at one query: the float P against REF, the exact against the float.
        With `order` (a _S7Order), also the bit-equality count of ruling C5 (no pass rule)."""
        pf = estimator.P(tab, w, ctx)
        pe = estimator.P(tab, w, ctx, exact=True)
        pr = oracles.ref_P(ref, w, ctx)
        if order is not None:
            mine = order.p(w, ctx)
            same = isinstance(pf, float) and pf.hex() == mine.hex()
            self.order["compared"] += 1
            self.order["bit_equal"] += same
            if not same and len(self.order["first_that_differ"]) < KEEP:
                self.order["first_that_differ"].append(where + [w, list(ctx), repr(pf), repr(mine)])
        d3 = abs(pf - pr) if isinstance(pf, float) else math.inf
        d4 = abs(float(pe) - pf) if isinstance(pe, Fraction) and isinstance(pf, float) else math.inf
        self.worst["C1.3"] = max(self.worst["C1.3"], d3)
        self.worst["C1.4"] = max(self.worst["C1.4"], d4)
        self.note("C1.3", d3 <= C1_REF_TOL, where + [w, list(ctx)])
        self.note("C1.4", d4 <= C1_REF_TOL, where + [w, list(ctx)])

    def evidence(self):
        return {"queries": self.n, "passed": self.ok, "largest_difference": self.worst,
                "failed": self.failed,
                "float P bit-equal to a test-side recomputation in the order of S7.1 "
                "(ruling C5; no pass rule)": self.order}


class _S7Order:
    """Test code: the float form of S7.1 with the operations in the order S7.1 and S7.2
    write them, starting from 1.0 / (V + 1), on counts taken from RAW (tests/rawindex,
    tests/rawcounts), never from the package's tables. `direction` is fwd or bwd."""

    def __init__(self, raw_cls, direction):
        skip = symbols.START if direction == "fwd" else symbols.END    # context only (S5.3, S5.4)
        self.rows = {(): {s: len(p) for s, p in raw_cls.positions.items() if s != skip}}
        rc = rawcounts.RawCounts(raw_cls)
        self.rows.update(rc.c1[direction])
        self.rows.update(rc.c2[direction])

    def p(self, w, ctx):
        ctx = tuple(ctx)
        p = 1.0 / (len(self.rows[()]) + 1)                # V = q_0(()) (S5.5)
        for k in range(min(len(ctx), 2) + 1):
            row = self.rows.get(ctx[len(ctx) - k:])
            if row:                                       # seen at length k
                c, q, n = row.get(w, 0), len(row), sum(row.values())
                p = (c + q * p) / (n + q)
        return p


def _c1_lists(raw_cls, direction):
    """The sorted lists of PREREG C1 for one direction of a voice, from RAW: C2, C1, WD, ED,
    PR and the boundary B."""
    start, end = symbols.START, symbols.END
    b, other = (start, end) if direction == "fwd" else (end, start)
    seqs = [(start,) + words + (end,) for words in raw_cls.lines.values()]
    if direction == "bwd":
        seqs = [s[::-1] for s in seqs]
    c2 = sorted({(s[j], s[j + 1]) for s in seqs for j in range(len(s) - 2)})
    c1 = sorted({s[j] for s in seqs for j in range(len(s) - 1)})
    wd = sorted({w for s in seqs for w in s[1:-1]})
    ed = sorted({s[1] for s in seqs})
    pr = sorted(set(wd) | {other})
    return {"B": b, "C2": c2, "C1": c1, "WD": wd, "ED": ed, "PR": pr}


def _c1_contexts(st, lists):
    """The 200 contexts of one (corpus, direction) and their nine symbols each, drawn in the
    fixed order of PREREG C1 (steps 1 to 6). Returns [(kind, context, symbols)]."""
    c2, c1, wd, ed, b = lists["C2"], lists["C1"], lists["WD"], lists["ED"], lists["B"]
    seen2 = set(c2)
    out = [("K1", _pick(st, c2)) for _ in range(C1_PER_KIND)]
    out += [("K2", (ZZ9, _pick(st, c1))) for _ in range(C1_PER_KIND)]
    for _ in range(C1_PER_KIND):
        while True:
            x2 = _pick(st, c1)
            x1 = _pick(st, c1)
            if (x2, x1) not in seen2:
                break
        out.append(("K3", (x2, x1)))
    out += [("K4", (_pick(st, wd), ZZ9)) for _ in range(C1_PER_KIND)]
    out += [("K5", ()), ("K5", (b,))]
    out += [("K5", (b, _pick(st, ed))) for _ in range(C1_K5_EACH)]
    out += [("K5", (_pick(st, wd),)) for _ in range(C1_K5_EACH)]
    return [(kind, ctx, [_pick(st, lists["PR"]) for _ in range(C1_SYMBOLS)])
            for kind, ctx in out]


def _c1_big(run, oracles, tally):
    """C1.2 to C1.4 on S and Q: 200 contexts in each direction of each voice (PREREG C1)."""
    evidence = {}
    for name in ("S", "Q"):
        built = run.corpus(name)
        lines = _with_ids([(item[1], item[0]) for item in built["items"]])
        voice = _replay(built["path"]).by_class["seed"]
        raw_cls = rawindex.Raw(lines).classes["seed"]
        fed = [(lid, _intake.intake(text).words) for lid, cls, text in lines if cls == "seed"]
        fed = [(lid, words) for lid, words in fed if words]
        for direction in ("fwd", "bwd"):
            tab = getattr(voice, direction)
            ref = oracles.ref_tab(fed, backward=direction == "bwd")
            lists = _c1_lists(raw_cls, direction)
            order = _S7Order(raw_cls, direction)
            st = gentext.labelled(run.base, "c1|ctx|" + name + "|" + direction)
            contexts = _c1_contexts(st, lists)
            kinds = {}
            for kind, ctx, drawn in contexts:
                kinds[kind] = kinds.get(kind, 0) + 1
                where = [name, direction, kind]
                exact = [estimator.P(tab, w, ctx, exact=True) for w in lists["PR"] + [ZZ9]]
                floats = [estimator.P(tab, w, ctx) for w in lists["PR"] + [ZZ9]]
                exact_ok = (all(isinstance(p, Fraction) for p in exact)
                            and sum(exact, Fraction(0)) == 1)
                gap = (abs(math.fsum(floats) - 1)
                       if all(isinstance(p, float) for p in floats) else math.inf)
                tally.worst["C1.2 float"] = max(tally.worst["C1.2 float"], gap)
                tally.note("C1.2", exact_ok and gap <= C1_FSUM_TOL, where + [list(ctx)])
                for w in drawn + [ZZ9]:
                    tally.query(oracles, ref, tab, w, ctx, where, order)
            evidence[name + " " + direction] = {
                "contexts": len(contexts), "by_kind": kinds,
                "list_sizes": {key: len(lists[key]) for key in ("C2", "C1", "WD", "ED", "PR")},
                "V": len(tab.c[0].get((), {}))}
    return evidence


def _c1_gen(run, oracles, rule, tally):
    """C1.3 and C1.4 on the 300 corpora GEN(c1, j), 20 queries each (PREREG C1)."""
    folder = run.new_dir("c1")
    corpora = queries = 0
    for j in range(rule["parameters"]["c1"]["corpora"]):
        lines = gen.gen(run.base, "c1", j, rule)
        path, _live = _small_log(folder, "gen_c1_%03d" % j, lines)
        voice = _replay(path).by_class["seed"]
        ided = _with_ids(lines)
        fed = [(lid, _intake.intake(text).words) for lid, cls, text in ided if cls == "seed"]
        fed = [(lid, words) for lid, words in fed if words]
        refs = {"fwd": oracles.ref_tab(fed), "bwd": oracles.ref_tab(fed, backward=True)}
        raw_seed = rawindex.Raw(ided).classes["seed"]       # the voice vocabulary, from RAW
        u = sorted({w for words in raw_seed.lines.values() for w in words}) + [
            symbols.START, symbols.END, ZZ]
        orders = {d: _S7Order(raw_seed, d) for d in ("fwd", "bwd")}
        st = gentext.labelled(run.base, "c1|q|" + str(j))
        for r in range(C1_QUERIES):
            k = st.below(3)
            ctx = tuple(_pick(st, u) for _ in range(k))
            w = _pick(st, u)
            direction = "fwd" if r % 2 == 0 else "bwd"
            tally.query(oracles, refs[direction], getattr(voice, direction), w, ctx,
                        ["GEN c1 %d" % j, direction, "query %d" % r], orders[direction])
            queries += 1
        corpora += 1
    return corpora, queries


def _c1_tiny(run, oracles, items, tally):
    """C1.1, C1.3 and C1.4 at the FX1 queries, C1.5, and the other values of the tiny items
    C1 serves (tiny.counts floor, tiny.normalisation_at_love_my, the z and predicted
    symbols of tiny.bits_per_word). Returns (parts, the names of fixture values that
    differ, evidence)."""
    path, _live = _small_log(run.new_dir("c1_tiny"), "tiny", _lines_of(items["corpus"]["log"]))
    fwd = _replay(path).by_class["seed"].fwd
    ided = _with_ids(_lines_of(items["corpus"]["log"]))
    fed = [(lid, _intake.intake(text).words) for lid, _cls, text in ided]
    ref = oracles.ref_tab(fed)
    order = _S7Order(rawindex.Raw(ided).classes["seed"], "fwd")
    wrong, saved = [], oracles.ref_saved_output.split("\n")

    # C1.1: V, n_0, q_0; the five FX1 values against the printed decimals and as fractions
    zero = fwd.c[0].get((), {})
    v_n0_q0 = (len(zero), fwd.n[0].get((), 0), len(zero))
    counts = items["counts"]
    c1_1 = v_n0_q0 == C1_TINY_V_N0_Q0 == (counts["V"], counts["n0"], counts["q0"])
    rows = items["scoring_probabilities"]["rows"]
    fx1 = []
    for row in rows:
        ctx = tuple(row["ctx"])
        pf = estimator.P(fwd, row["w"], ctx)
        pe = estimator.P(fwd, row["w"], ctx, exact=True)
        printed = float(row["printed"].rsplit(" = ", 1)[1]) if row["printed"] in saved else None
        ok = (printed is not None and _close(pf, printed, C1_PRINTED_TOL)
              and isinstance(pe, Fraction) and pe == Fraction(row["exact"])
              and _close(pf, row["float"], C1_REF_TOL))
        c1_1 = c1_1 and ok
        tally.query(oracles, ref, fwd, row["w"], ctx, ["TINY", "fwd", "FX1"], order)
        fx1.append({"w": row["w"], "ctx": list(ctx), "float": pf, "exact": str(pe),
                    "printed": printed, "ok": ok})
    c1_1 = c1_1 and len(fx1) == C1_INPUTS["FX1"]

    # the floor of tiny.counts and tiny.normalisation_at_love_my (C1.fixtures)
    v = len(zero)
    if str(Fraction(1, v + 1)) != counts["floor"] or 1.0 / (v + 1) != counts["floor_float"]:
        wrong.append("tiny.counts.floor")
    norm = items["normalisation_at_love_my"]
    at = ("love", "my")
    bucket = estimator.P(fwd, ZZ9, at, exact=True)
    total = sum((estimator.P(fwd, w, at, exact=True) for w in norm["types"]), Fraction(0)) + bucket
    if (norm["types"] != sorted(zero) or bucket != Fraction(norm["unknown_bucket"])
            or total != Fraction(norm["sum_exact"])):
        wrong.append("tiny.normalisation_at_love_my")

    # C1.5: bits per word (FX2)
    fx2, c1_5 = [], True
    bpw_rows = items["bits_per_word"]["rows"]
    uncut = [row for row in bpw_rows if not (row["cut"]["fwd"] or row["cut"]["bwd"])]
    cut = [row for row in bpw_rows if row["cut"]["fwd"] or row["cut"]["bwd"]]
    c1_5 = (len(uncut) == len(C1_UNCUT) and len(cut) == len(C1_CUT)
            and len(bpw_rows) == C1_INPUTS["FX2 rows"])
    for row, (words, terms, rounded) in zip(uncut, C1_UNCUT):
        got = estimator.H(fwd, words)
        ref_bpw = oracles.ref.bits_per_word(list(words))    # REF on its own TINY (P4.7.5)
        ok = (tuple(row["words"]) == words and got["terms"] == terms == row["terms"]
              and _close(got["bits_per_word"], ref_bpw, C1_REF_TOL)
              and _close(got["bits_per_word"], rounded, C1_ROUNDED_TOL)
              and _close(got["bits_per_word"], row["bits_per_word"], C1_REF_TOL)
              and _close(got["bits"], row["bits"], C1_BITS_TOL)
              and got["scope"] == "full" == row["scope"])
        c1_5 = c1_5 and ok
        fx2.append(dict(got, words=list(words), ref_bits_per_word=ref_bpw, ok=ok))
    for row, (terms, scope) in zip(cut, C1_CUT):
        got = estimator.H(fwd, tuple(row["words"]), cut_fwd=row["cut"]["fwd"],
                          cut_bwd=row["cut"]["bwd"])
        ok = (got["terms"] == terms == row["terms"]
              and _close(got["bits"], row["bits"], C1_BITS_TOL)
              and _close(got["bits_per_word"], row["bits_per_word"], C1_BITS_TOL)
              and got["scope"] == scope == row["scope"])
        if scope == "cut_bwd":   # the first word is scored from the empty context, and counted
            ok = ok and row["predicted"][0][1] == [] and row["predicted"][0][0] == row["words"][0]
        c1_5 = c1_5 and ok
        fx2.append(dict(got, words=row["words"], ok=ok))
    for row in bpw_rows:     # z and the predicted symbols of every row, by the text of S7.6
        z = (([] if row["cut"]["bwd"] else [symbols.START]) + row["words"]
             + ([] if row["cut"]["fwd"] else [symbols.END]))
        want = [[z[i], z[max(0, i - 2):i]] for i in range(len(z)) if z[i] != symbols.START]
        if (row["z"] != z or [p[:2] for p in row["predicted"]] != want
                or any(estimator.P(fwd, sym, tuple(ctx), exact=True) != Fraction(exact)
                       for sym, ctx, exact in row["predicted"])):
            wrong.append("tiny.bits_per_word: " + " ".join(row["words"]))
    return ({"C1.1": c1_1, "C1.5": c1_5}, wrong,
            {"V_n0_q0": list(v_n0_q0), "FX1": fx1, "FX2": fx2})


def c1(run):
    """C1: the scoring estimator (PREREG C1; BUILD_SPEC S5.5, S7.1 to S7.9)."""
    fx = fixtures()
    groups = fx["groups"]
    differ = gen.anchors_differ(fx)  # P4.4.1: before any check uses GEN
    if differ:
        return _check(False, check="C1", base=run.base, reason=gen.ANCHORS_DIFFER,
                      anchors_that_differ=differ)
    oracles = oracle_load.load()
    if not oracles.ref_output_ok:    # P4.7.2
        return _check(False, check="C1", base=run.base, reason=oracle_load.OUTPUT_DIFFERS)
    for name in ("S", "Q"):
        run.corpus(name)             # built by the caller before any check (ruling B3)
    rule = groups["generators"]["items"]["generator_rule"]
    tally = _C1Tally()
    tiny_parts, wrong, tiny_ev = _c1_tiny(run, oracles, groups["tiny"]["items"], tally)
    corpora, queries = _c1_gen(run, oracles, rule, tally)
    big = _c1_big(run, oracles, tally)
    parts = {
        "C1.1": tiny_parts["C1.1"],
        "C1.2": tally.n["C1.2"] == tally.ok["C1.2"],
        "C1.3": tally.n["C1.3"] == tally.ok["C1.3"],
        "C1.4": tally.n["C1.4"] == tally.ok["C1.4"],
        "C1.5": tiny_parts["C1.5"],
        "C1.fixtures": not wrong,   # ruling B1: a compared fixture value that differs fails
    }
    inputs = {"FX1": len(tiny_ev["FX1"]), "GEN": corpora, "GEN queries": queries,
              "S contexts": sum(big[k]["contexts"] for k in big if k.startswith("S ")),
              "Q contexts": sum(big[k]["contexts"] for k in big if k.startswith("Q ")),
              "FX2 rows": len(tiny_ev["FX2"])}
    # C1.2 counts the 800 contexts; C1.3 and C1.4 the 5 + 6,000 + 10 * 800 queries
    contexts = C1_INPUTS["S contexts"] + C1_INPUTS["Q contexts"]
    sizes_ok = (tally.n["C1.2"] == contexts and tally.n["C1.3"] == tally.n["C1.4"] ==
                C1_INPUTS["FX1"] + C1_INPUTS["GEN queries"] + (C1_SYMBOLS + 1) * contexts)
    notes, note_items = _notes_read(*QUERY_STREAMS_NOTE, what=(
        "C1 draws its query and context inputs with labelled streams whose labels are written "
        "out in this module and start with a letter: 'c1|q|<j>' and "
        "'c1|ctx|<name>|<direction>' (P4.3.6)"))
    return _check(
        all(parts.values()) and inputs == C1_INPUTS and sizes_ok,
        check="C1",
        query_counts_as_registered=sizes_ok,
        base=run.base,
        parts=parts,
        inputs=inputs,
        queries=tally.evidence(),
        tiny=tiny_ev,
        contexts=big,
        fixture_values_that_differ=wrong,
        fixture_items={"tiny": ["bits_per_word", "counts", "normalisation_at_love_my",
                                "scoring_probabilities"],
                       "generators": ["anchors_dev_seed", "generator_rule"] + note_items},
        notes_read=notes,
        true_by_construction=[],
        input_fidelity_guards=C1_GUARDS,
        lead_added_conditions=C1_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- C2
C2_PARTS = ("C2.1", "C2.2", "C2.3", "C2.4", "C2.5", "C2.6")
TAU_GRID = ((0, 1), (1, 2), (1, 1))                # PREREG P4.2.1
C2_UNSEEN_PAIRS = 200                              # C2 inputs: unseen pairs per table
C2_ZZ = 50                                         # zz0 .. zz49; zz0 .. zz24 alone
C2_ZZ_ALONE = 25
C2_TOL = 1e-12                                     # C2.6
C2_INPUTS = {"TINY": 1, "GEN": 300, "S tables": 2, "Q tables": 2,
             "unseen pairs per S or Q table": C2_UNSEEN_PAIRS,
             "unseen x1 per S or Q table": C2_ZZ}


def _fs(p):
    """A Fraction as FIXTURES.json writes it: 'a/b' in lowest terms."""
    return "%d/%d" % (p.numerator, p.denominator)


class _C2Tally:
    """Counts of the parts of C2 over every context, with the largest oracle differences."""

    def __init__(self):
        self.n = dict.fromkeys(C2_PARTS, 0)
        self.ok = dict.fromkeys(C2_PARTS, 0)
        self.worst = {"CHK": 0.0, "REF": 0.0}
        self.contexts = {}
        self.failed = []

    def note(self, part, ok, where):
        self.n[part] += 1
        self.ok[part] += bool(ok)
        if not ok and len(self.failed) < KEEP:
            self.failed.append([part] + where)

    def passed(self, part):
        return self.n[part] == self.ok[part]

    def oracle(self, name, got, dist, where):
        """C2.6 against one oracle's distribution {symbol: float}: the same support and
        every W/T within C2_TOL."""
        if dist is None:
            self.note("C2.6", False, where + [name + " is undefined"])
            return
        cands, total = got
        gap = max([abs(weight / total - dist.get(w, math.inf)) for w, weight in cands] or [0.0])
        self.worst[name] = max(self.worst[name], gap)
        self.note("C2.6", set(dist) == {w for w, _weight in cands} and gap <= C2_TOL,
                  where + [name])


def _c2_shape(got):
    """C2.1 on one result of G: candidates sorted by symbol, every W > 0, sum exactly T."""
    if not (isinstance(got, tuple) and len(got) == 2):
        return False
    cands, total = got
    syms = [w for w, _weight in cands]
    return (type(total) is int and total > 0 and all(type(weight) is int and weight > 0
                                                     for _w, weight in cands)
            and all(x < y for x, y in zip(syms, syms[1:]))
            and sum(weight for _w, weight in cands) == total)


def _c2_context(tally, tab, ctx, tau, kind, where, rc=None, direction=None, s81=False,
                oracle_tabs=()):
    """C2.1 to C2.4 and C2.6 at one context of one table. `kind` is "seen", "unseen pair"
    (an unseen pair with a seen x1) or "unseen x1". `rc` is RAW's counts (tests/rawcounts);
    `oracle_tabs` is [(name, distribution function)]."""
    key = kind + " " + _tau_text(tau)
    tally.contexts[key] = tally.contexts.get(key, 0) + 1
    got = walk.G(tab, ctx, tau)
    a, b = tau
    if kind == "unseen x1":
        tally.note("C2.4", got is None, where + [list(ctx)])
        return
    shape = _c2_shape(got)
    tally.note("C2.1", shape, where + [list(ctx)])
    if not shape:
        return
    cands, total = got
    syms = {w for w, _weight in cands}
    if rc is not None:
        tally.note("C2.3", syms == rc.support(direction, ctx, a, b), where + [list(ctx)])
    if s81:
        expect = rc.s81(direction, ctx, a, b)
        tally.note("C2.2", expect is not None and all(expect.equals(weight, total, w)
                                                      for w, weight in cands),
                   where + [list(ctx)])
    if kind == "unseen pair":
        tally.note("C2.4", got == walk.G(tab, ctx[-1:], tau), where + [list(ctx)])
    for name, dist in oracle_tabs:
        tally.oracle(name, got, dist(ctx, a / b), where + [list(ctx)])


def _tau_text(tau):
    """tau as PREREG writes it: a/b."""
    return "%d/%d" % tuple(tau)


def _c2_unseen(st, lists):
    """The unseen contexts of one S or Q table, in the fixed draw order of PREREG C2:
    [(kind, context)]."""
    c2_seen, xd = set(lists["C2"]), lists["WD"] + [ZZ9]
    out = []
    for _ in range(C2_UNSEEN_PAIRS):
        while True:
            x1 = _pick(st, lists["C1"])
            x2 = _pick(st, xd)
            if (x2, x1) not in c2_seen:
                break
        out.append(("unseen pair", (x2, x1)))
    out += [("unseen x1", ("zz" + str(i),)) for i in range(C2_ZZ_ALONE)]
    out += [("unseen x1", (_pick(st, xd), "zz" + str(i))) for i in range(C2_ZZ_ALONE, C2_ZZ)]
    return out


C2_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    "C2.fixtures: a compared fixture value that differs fails the check (ruling B1). It "
    "compares 0 values: the FX3 values count under C2.6 only (lead's rulings D4 and E9), so "
    "the part is kept as a key and cannot fail",
    E4_LINE]
C2_GUARDS = ["sizes == C2_INPUTS: TINY 1, GEN 300, the S and Q table sets, and the unseen pairs "
             "and unseen x1 contexts drawn per S or Q table are those PREREG C2's inputs name"]
C2_FIXTURES_COMPARED = 0    # lead's ruling E9: C2.fixtures compares no value
# Withdrawn: the structural comparison of ruling C12 in C2.5, by Roy's ruling of 2026-11-21
# (lead's ruling D1). C2.5 is PREREG's text: tables_sha256 before and after the reads. The
# canonical bytes have no row for an empty container (S6), so C2.5 cannot see one created on
# read; S5.12 "reading never changes a table" is guarded on every read path by unit tests only.


def _c2_unchanged(tally, tabs, before, label):
    """C2.5 on one table set: tables_sha256 now equals `before`, the hash taken before the
    reads (PREREG C2.5, S5.12)."""
    tally.note("C2.5", tables.tables_sha256(tabs) == before, [label])


def _c2_snapshot(tabs):
    """What C2.5 compares after the reads: tables_sha256 of the table set (S6.5)."""
    return tables.tables_sha256(tabs)


def _c2_table_set(tally, tabs, raw_cls, label, oracles, chk, refs=None, s81=False, base=None):
    """Every context of the voice tables of one corpus, at each tau of the grid; with
    `base`, also the unseen contexts of C2 drawn for that corpus. C2.5 on the table set."""
    before = _c2_snapshot(tabs)
    rc = rawcounts.RawCounts(raw_cls)
    voice = tabs.by_class["seed"]
    drawn = {}
    for direction in ("fwd", "bwd"):
        tab = getattr(voice, direction)
        lists = _c1_lists(raw_cls, direction)
        seen = [("seen", (x,)) for x in lists["C1"]] + [("seen", ctx) for ctx in lists["C2"]]
        unseen = []
        if base is not None:
            st = gentext.labelled(base, "c2|unseen|" + label + "|" + direction)
            unseen = _c2_unseen(st, lists)
            drawn[direction] = {"unseen pair": sum(k == "unseen pair" for k, _c in unseen),
                                "unseen x1": sum(k == "unseen x1" for k, _c in unseen),
                                "a zz symbol is in a line": any(
                                    ("zz" + str(i),) in rc.c1[direction] for i in range(C2_ZZ))}
        chk_tab = getattr(chk, direction)
        named = [("CHK", lambda ctx, t, tb=chk_tab: oracles.core.G(tb, tuple(ctx), t))]
        if refs is not None:
            named.append(("REF", lambda ctx, t, tb=refs[direction]: oracles.ref_G(tb, ctx, t)))
        for tau in TAU_GRID:
            for kind, ctx in seen:
                _c2_context(tally, tab, ctx, tau, kind, [label, direction, _tau_text(tau)],
                            rc, direction, s81, named)
            for kind, ctx in unseen:
                _c2_context(tally, tab, ctx, tau, kind, [label, direction, _tau_text(tau)],
                            rc, direction, s81)
    _c2_unchanged(tally, tabs, before, label)
    return drawn


def _c2_fx3(tabs, items):
    """FX3: the dial tables at (love, my) forward and (name, my) backward, and the counts of
    tiny.dial_inputs_love_my. Returns the names of the values that differ."""
    wrong = []
    voice = tabs.by_class["seed"]
    for key in ("dial_table_love_my", "dial_table_backward_name_my"):
        item = items[key]
        tab = getattr(voice, item["dir"])
        got = []
        for tau in TAU_GRID:
            g = walk.G(tab, tuple(item["ctx"]), tau)
            got.append(None if g is None else {
                "tau": list(tau), "T": g[1],
                "candidates": [[w, weight, _fs(Fraction(weight, g[1]))] for w, weight in g[0]]})
        want = [{key2: row.get(key2) for key2 in ("tau", "T", "candidates")} for row in item["rows"]]
        if got != want:
            wrong.append("tiny." + key)
    inputs = items["dial_inputs_love_my"]
    fwd = voice.fwd
    row2 = fwd.c[2].get(("love", "my"), {})
    got = {"c1": sorted([w, count] for w, count in fwd.c[1].get(("my",), {}).items()),
           "c2": sorted([w, count] for w, count in row2.items()),
           "n1": fwd.n[1].get(("my",), 0), "n2": fwd.n[2].get(("love", "my"), 0), "q2": len(row2)}
    wrong += ["tiny.dial_inputs_love_my." + key for key in got if got[key] != inputs[key]]
    return wrong


def _c2_small(tally, oracles, folder, name, lines):
    """C2 on a small corpus with CHK and REF (TINY, GEN(c2, j)). Returns its tables."""
    path, _live = _small_log(folder, name, lines)
    tabs = _replay(path)
    ided = _with_ids(lines)
    raw_cls = rawindex.Raw(ided).classes["seed"]
    fed = [(lid, _intake.intake(text).words) for lid, cls, text in ided if cls == "seed"]
    fed = [(lid, words) for lid, words in fed if words]
    refs = {"fwd": oracles.ref_tab(fed), "bwd": oracles.ref_tab(fed, backward=True)}
    _c2_table_set(tally, tabs, raw_cls, name, oracles, oracles.chk_tables(fed, "seed"), refs)
    return tabs


def c2(run):
    """C2: the generation estimator (PREREG C2; BUILD_SPEC S8.1 to S8.7, S5.12)."""
    fx = fixtures()
    groups = fx["groups"]
    differ = gen.anchors_differ(fx)  # P4.4.1: before any check uses GEN
    if differ:
        return _check(False, check="C2", base=run.base, reason=gen.ANCHORS_DIFFER,
                      anchors_that_differ=differ)
    oracles = oracle_load.load()
    if not oracles.ref_output_ok:    # P4.7.2: C2.6 uses REF
        return _check(False, check="C2", base=run.base, reason=oracle_load.OUTPUT_DIFFERS)
    for name in ("S", "Q"):
        run.corpus(name)             # built by the caller before any check (ruling B3)
    rule = groups["generators"]["items"]["generator_rule"]
    tiny = groups["tiny"]["items"]
    tally = _C2Tally()
    folder = run.new_dir("c2")
    inputs = {}

    tiny_tabs = _c2_small(tally, oracles, folder, "tiny", _lines_of(tiny["corpus"]["log"]))
    before_fx3 = _c2_snapshot(tiny_tabs)
    wrong = _c2_fx3(tiny_tabs, tiny)
    _c2_unchanged(tally, tiny_tabs, before_fx3, "tiny, the reads of FX3")
    inputs["TINY"] = 1
    inputs["GEN"] = 0
    for j in range(rule["parameters"]["c2"]["corpora"]):
        _c2_small(tally, oracles, folder, "gen_c2_%03d" % j, gen.gen(run.base, "c2", j, rule))
        inputs["GEN"] += 1
    drawn = {}
    for name in ("S", "Q"):
        built = run.corpus(name)
        lines = _with_ids([(item[1], item[0]) for item in built["items"]])
        tabs = _replay(built["path"])
        raw_cls = rawindex.Raw(lines).classes["seed"]
        fed = [(lid, _intake.intake(text).words) for lid, cls, text in lines if cls == "seed"]
        fed = [(lid, words) for lid, words in fed if words]
        drawn[name] = _c2_table_set(tally, tabs, raw_cls, name, oracles,
                                    oracles.chk_tables(fed, "seed"), s81=True, base=run.base)
        inputs[name + " tables"] = len(drawn[name])
    inputs["unseen pairs per S or Q table"] = sorted(
        {d["unseen pair"] for per in drawn.values() for d in per.values()})
    inputs["unseen x1 per S or Q table"] = sorted(
        {d["unseen x1"] for per in drawn.values() for d in per.values()})
    sizes = dict(inputs, **{key: (value[0] if len(value) == 1 else value)
                            for key, value in inputs.items() if isinstance(value, list)})
    parts = {part: tally.passed(part) for part in C2_PARTS}
    # C2.6 names "on TINY (with the FX3 integers exact)": the FX3 values count toward C2.6
    # and only toward C2.6 (ruling C3 as worded; lead's ruling D4). C2.fixtures keeps the
    # compared values no numbered part names: C2 compares none, so its list is empty.
    parts["C2.6"] = parts["C2.6"] and not wrong
    unnamed = []
    parts["C2.fixtures"] = not unnamed   # ruling B1: a compared fixture value that differs fails
    no_zz_in_lines = not any(d["a zz symbol is in a line"] for per in drawn.values()
                             for d in per.values())
    notes, note_items = _notes_read(*QUERY_STREAMS_NOTE, what=(
        "C2 draws its unseen-context queries with labelled streams whose labels are written "
        "out in this module and start with a letter: 'c2|unseen|<label>|<direction>' (P4.3.6)"))
    return _check(
        all(parts.values()) and sizes == C2_INPUTS,
        check="C2",
        base=run.base,
        parts=parts,
        inputs=sizes,
        inputs_as_registered=sizes == C2_INPUTS,
        no_zz_symbol_is_in_a_line=no_zz_in_lines,
        judged={"contexts": tally.n, "passed": tally.ok},
        contexts_by_kind_and_tau=tally.contexts,
        largest_difference=tally.worst,
        failed=tally.failed,
        unseen_draws=drawn,
        fixture_values_that_differ=wrong + unnamed,
        fixture_values_counted_under={"C2.6": wrong, "C2.fixtures": unnamed},
        fixture_values_compared_by_c2_fixtures=C2_FIXTURES_COMPARED,   # E9: none
        fixture_items={"tiny": ["dial_inputs_love_my", "dial_table_backward_name_my",
                                "dial_table_love_my"],
                       "generators": ["anchors_dev_seed", "generator_rule"] + note_items},
        notes_read=notes,
        true_by_construction=[],
        input_fidelity_guards=C2_GUARDS,
        lead_added_conditions=C2_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- C3
C3_LITERAL_LISTS = ([0, 3, 0, 2], [5, 0], [0, 0, 1], [1], [2, 0, 0, 7, 0])   # C3 inputs (a)
C3_TOTALS = (1, 2, 3, 7, 12, 2 ** 64, 2 ** 127 + 1, 2 ** 128 - 1)            # C3 inputs (a)
C3_DRAWS = 1000


class _FixedDraw:
    """A stand-in stream whose below returns `u` (PREREG C3.1). It records each total."""

    def __init__(self, u):
        self.u, self.totals = u, []

    def below(self, total):
        self.totals.append(total)
        return self.u


def _c3_1_list(weights):
    """C3.1 on one weight list: every u in range(T) through the package's chooser."""
    total = sum(weights)
    hits = [0] * len(weights)
    ok = True
    running, cumulative = 0, []
    for w in weights:                          # W_0 + ... + W_i for each i
        running += w
        cumulative.append(running)
    for u in range(total):
        stand_in = _FixedDraw(u)
        got = rng.StreamChooser(stand_in).choose(list(weights), total)
        want = bisect.bisect_right(cumulative, u)   # the smallest i with u < W_0 + ... + W_i
        ok = ok and got == want and stand_in.totals == [total]
        if isinstance(got, int) and 0 <= got < len(weights):
            hits[got] += 1
    ok = ok and hits == list(weights)          # exactly W_i values of u give index i
    return ok, {"weights": list(weights), "T": total, "hits": hits, "ok": ok}


def _c3_2_literal(lit):
    """C3.2: the key, block 0, u, limit and below(12) of FX4 (tiny.sampler_literal), and the
    choice its weights give. Returns the names of the values that differ."""
    wrong = []
    st = rng.Stream.for_walk(lit["run_seed"], 0, 0)
    if lit["label"] != "0|0" or rng.Stream.labelled(lit["run_seed"], lit["label"]).key_hex != st.key_hex:
        wrong.append("label")
    if st.key_hex != lit["key_hex"]:
        wrong.append("key_hex")
    block0 = st.block(0)
    if block0.hex() != lit["block0_hex"]:
        wrong.append("block0_hex")
    u = int.from_bytes(block0[:16], "big")
    if str(u) != lit["u"]:
        wrong.append("u")
    total = lit["total"]
    limit = (2 ** 128 // total) * total
    if str(limit) != lit["limit"]:
        wrong.append("limit")
    if (u < limit) is not lit["u_below_limit"]:
        wrong.append("u_below_limit")
    if (st.below(total), st.draws) != (lit["below"], 1) or lit["below"] != 7:
        wrong.append("below")
    names = [name for name, _w in lit["weights"]]
    weights = [w for _name, w in lit["weights"]]
    index = rng.StreamChooser(rng.Stream.for_walk(lit["run_seed"], 0, 0)).choose(weights, total)
    if index != lit["choice_index"] or sum(weights) != total:
        wrong.append("choice_index")
    if names[index] != lit["choice"]:
        wrong.append("choice")
    return wrong


def _c3_2_draws(base):
    """C3.2: 1,000 draws on each of the eight streams of C3 (a), against the hashlib copy."""
    rows, ok = [], True
    for n, total in enumerate(C3_TOTALS):
        st = rng.Stream.for_walk(base + "|C3a", n, 0)
        twin = hashstream.HashStream(base + "|C3a", str(n) + "|0")   # test code, hashlib only
        got = [st.below(total) for _ in range(C3_DRAWS)]
        want = [twin.below(total) for _ in range(C3_DRAWS)]
        good = (got == want and st.draws == C3_DRAWS == twin.draws
                and st.key_hex == twin.key.hex())
        ok = ok and good
        rows.append({"turn": n, "total": str(total), "draws": st.draws, "equal": got == want,
                     "first": str(got[0]), "ok": good})
    return ok and len(rows) == 8, rows


def _c3_stream(base):
    """C3.1 on its five literal weight lists, and C3.2 (inputs (a)). Needs no table."""
    lit = fixtures()["groups"]["tiny"]["items"]["sampler_literal"]
    lists = [_c3_1_list(weights) for weights in C3_LITERAL_LISTS]
    literal_wrong = _c3_2_literal(lit)
    draws_ok, draws = _c3_2_draws(base)
    return {"C3.1 literal lists": all(ok for ok, _ev in lists),
            "C3.2": draws_ok and not literal_wrong}, {
        "C3.1 literal lists": [ev for _ok, ev in lists],
        "C3.2": {"fx4_values_that_differ": literal_wrong, "streams": draws}}


C3_PARTS = ("C3.1", "C3.2", "C3.3", "C3.4", "C3.5", "C3.6", "C3.7", "C3.8", "C3.9")
C3_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    "C3.fixtures: a compared fixture value that differs fails the check (ruling B1)",
    "C3.7 item 4: an unseeded input_word walk lists no candidates and has reason "
    "no_voice_word or wordless_partner (ruling C7)",
    "C3.7 item 5: in mode none the candidate list is empty (ruling C2)",
    E4_LINE]
C3_GUARDS = ["inputs == C3_INPUTS: the literal lists, S contexts, streams, b1 and d "
             "enumerations, d seed items, b2 corpora and the W and WC walks are those PREREG "
             "C3's inputs name"]
C3_PARTLY = {}     # the X half of C3.4 is built (parta/switches.py)
C3_S_CONTEXTS = 50                         # C3 inputs (a)
C3_S_TAU = (1, 2)
C3B_GUARD = 3                              # C3 inputs (b2)
C3_ZZ_PARTNER = "zz"                       # C3 inputs (b2) (iii)
C3_SETS = (("W", 1000, 40), ("WC", 200, 3))   # PREREG P4.6.1, P4.6.2: name, cue rows, maxlen
SEED_MODES = ("input_word", "none")
C3_TOL = 1e-12                             # C3.6
C3_OUTCOME_KEYS = ("words", "cut_fwd", "cut_bwd", "p", "footprints", "H_scope", "reaches_guard")
C3_OUTCOME_KEYS_C3_4 = ("words", "cut_fwd", "cut_bwd", "p")      # C3.4: words, cut flags, p
C3_ENUM_KEYS = ("seed", "tau", "maxlen", "total", "cut_mass", "paths",
                "excluded_from_oracle_comparison")
C3_REPLY_KEYS = ("rows", "z", "p_path", "footprint", "depth1_total", "exact_prob")
C3_REPLY_WAITING = ("H", "X_seed", "X_over_seed_and_heard", "whole_line")   # C4, C5
# (of the seed_rule reply items, whose group C4 and C5 do not serve, C3 compares these too:
#  see _c3_seed_rule_reply)
C3_ENUM_WAITING = ("X",)          # C5; the fallbacks are C3's own since slice 8 (ruling D12)
C3_INPUTS = {"C3.1 literal lists": 5, "C3.1 S contexts": C3_S_CONTEXTS, "C3.2 streams": 8,
             "b1 enumerations": 64, "b2 corpora": 100, "d enumerations": 8, "d seed items": 10,
             "W walks": 12000, "WC walks": 2400}


def _c3_b1_cases(groups):
    """PREREG C3 inputs (b1): [(name, corpus log, enumeration rows, settings)], where
    settings is (seeds, taus, maxlen) as the clause states them; seeds "voice" means START
    and every voice word."""
    t, o, g = groups["tiny"]["items"], groups["overlap"]["items"], groups["guard_cuts"]["items"]
    e, gn = groups["edge_cases"]["items"], groups["generators"]["items"]
    grid, zero, one = TAU_GRID, ((0, 1),), ((1, 1),)
    return [
        ("tiny.enumerations", t["corpus"]["log"], t["enumerations"]["rows"], ("voice", grid, 40)),
        ("overlap.start_walks", o["corpus"]["log"], o["start_walks"]["rows"], ((None,), grid, 40)),
        ("guard_cuts.start_maxlen_4", g["line_a_to_g"]["corpus"]["log"],
         [g["start_maxlen_4"]["enumeration"]], ((None,), zero, 4)),
        ("guard_cuts.seed_d_maxlen_2", g["line_a_to_g"]["corpus"]["log"],
         [g["seed_d_maxlen_2"]["enumeration"]], (("d",), zero, 2)),
        ("guard_cuts.a_b_a_tau_1_maxlen_4", g["line_a_b_a"]["corpus"]["log"],
         [g["a_b_a_tau_1_maxlen_4"]["enumeration"]], ((None,), one, 4)),
        ("guard_cuts.a_b_a_maxlen_3_all_starts", g["line_a_b_a"]["corpus"]["log"],
         g["a_b_a_maxlen_3_all_starts"]["rows"], ((None, "a", "b"), grid, 3)),
        ("guard_cuts.line_of_exactly_maxlen_words", g["line_of_exactly_maxlen_words"]["corpus"]["log"],
         [g["line_of_exactly_maxlen_words"]["enumeration"]], ((None,), zero, 4)),
        ("edge_cases.b_c_boundary_switches", e["b_c_boundary_switches"]["corpus"]["log"],
         [e["b_c_boundary_switches"]["enumeration_from_START_tau_1"]], ((None,), one, 40)),
        ("edge_cases.a_c_jump_within_one_line", e["a_c_jump_within_one_line"]["corpus"]["log"],
         [e["a_c_jump_within_one_line"]["enumeration_from_START_tau_1"]], ((None,), one, 5)),
        ("edge_cases.a_b_c_e_equals_a_heard_line", e["a_b_c_e_equals_a_heard_line"]["corpus"]["log"],
         [e["a_b_c_e_equals_a_heard_line"]["enumeration_from_START_tau_1"]], ((None,), one, 40)),
        ("generators.c3b_anchor_0_enumeration", gn["c3b_anchor_0_enumeration"]["corpus"]["log"],
         gn["c3b_anchor_0_enumeration"]["rows"], ("voice", grid, C3B_GUARD)),
    ]


def _c3_corpus_items(groups):
    """The `corpus` items of the groups C3 serves that hold the corpora of C3's inputs."""
    t, o, g = groups["tiny"]["items"], groups["overlap"]["items"], groups["guard_cuts"]["items"]
    e, s, gn = groups["edge_cases"]["items"], groups["seed_rule"]["items"], groups["generators"]["items"]
    return [("overlap.corpus", o["corpus"]), ("guard_cuts.line_a_to_g", g["line_a_to_g"]["corpus"]),
            ("guard_cuts.line_a_b_a", g["line_a_b_a"]["corpus"]),
            ("guard_cuts.line_of_exactly_maxlen_words.corpus",
             g["line_of_exactly_maxlen_words"]["corpus"])] + [
        ("edge_cases.%s.corpus" % key, e[key]["corpus"])
        for key in ("a_b_c_e_equals_a_heard_line", "a_c_jump_within_one_line",
                    "b_c_boundary_switches")] + [
        ("generators.c3b_anchor_0_enumeration.corpus", gn["c3b_anchor_0_enumeration"]["corpus"]),
        ("seed_rule.single_line_a_b_uniform.corpus", s["single_line_a_b_uniform"]["corpus"]),
        ("tiny.corpus", t["corpus"])]


def _c3_reply_items(groups):
    """The reply items of the groups C3 serves: [(name, corpus log, item)]."""
    t, o, g = groups["tiny"]["items"], groups["overlap"]["items"], groups["guard_cuts"]["items"]
    e, s = groups["edge_cases"]["items"], groups["seed_rule"]["items"]
    out = [("tiny.ledgers." + key, t["corpus"]["log"], item)
           for key, item in sorted(t["ledgers"]["replies"].items())]
    out += [("overlap." + key, o["corpus"]["log"], o[key])
            for key in ("a_b_c_d_y_tau_0", "a_b_c_d_y_tau_1")]
    out += [("guard_cuts.start_maxlen_4", g["line_a_to_g"]["corpus"]["log"], g["start_maxlen_4"]),
            ("guard_cuts.seed_d_maxlen_2", g["line_a_to_g"]["corpus"]["log"], g["seed_d_maxlen_2"]),
            ("guard_cuts.line_of_exactly_maxlen_words",
             g["line_of_exactly_maxlen_words"]["corpus"]["log"], g["line_of_exactly_maxlen_words"])]
    out += [("guard_cuts.a_b_a_tau_1_maxlen_4." + key, g["line_a_b_a"]["corpus"]["log"],
             g["a_b_a_tau_1_maxlen_4"][key]) for key in ("a", "a_b_a", "a_b_a_b_cut")]
    out += [("edge_cases." + key, e[key]["corpus"]["log"], e[key])
            for key in ("a_b_c_e_equals_a_heard_line", "a_c_jump_within_one_line",
                        "b_c_boundary_switches")]
    out += [("seed_rule.do_you_like_birds.reply_i_like_green_tea_tau_0", s["corpus"]["log"],
             s["do_you_like_birds"]["reply_i_like_green_tea_tau_0"])]
    out += [("seed_rule.seed_dog_empty_forward_half." + key, s["corpus"]["log"],
             s["seed_dog_empty_forward_half"][key]) for key in ("tau_0", "tau_1")]
    return out


def _c3_enum(tabs, seed, tau, maxlen, partner=None):
    """Every branch of the real walk through the tape (PREREG C3 inputs (b)): from START in
    mode none; "with seed v" in mode input_word with the one word v as the partner line; or
    in mode input_word with the given partner words. Leaves carry the chooser's calls."""
    if partner is not None:
        mode, words = "input_word", tuple(partner)
    elif seed is None:
        mode, words = "none", ()
    else:
        mode, words = "input_word", (seed,)
    return tape.enumerate_branches(
        lambda chooser: walk.walk(tabs, words, tau=tau, seed_mode=mode, maxlen=maxlen,
                                  chooser=chooser), with_calls=True)


def _seed_mass(res, calls):
    """The mass of the seed choice as the chooser received it (C3.5); 1 with no seed."""
    if res.seed_word is None:
        return Fraction(1)
    weights, total, choice = calls[0]
    return Fraction(weights[choice], total)


def _footprint(rows):
    """Rows at depth 1 that are not the first forward step (S12.7), counted by test code."""
    return sum(1 for row in rows if row["depth"] == 1 and not row["first_fwd"])


def _reaches_guard(words, seed, maxlen):
    """True when some split of an uncut seeded reply has a half of maxlen words or more."""
    if seed is None:
        return False
    return any(w == seed and (j >= maxlen or len(words) - j - 1 >= maxlen)
               for j, w in enumerate(words))


def _c3_summary(tabs, leaves, seed, tau, maxlen):
    """One enumeration in the form of a FIXTURES.json enumeration row, given the seed word,
    with C3.3 (the leaf masses sum to exactly 1) and C3.5 (each uncut outcome's mass given
    the seed equals exact_prob). Returns (summary, c3_3, c3_5)."""
    fwd = tabs.by_class["seed"].fwd
    by, feet, paths = {}, {}, []
    mass_sum, given_sum, cut = Fraction(0), Fraction(0), Fraction(0)
    same_seed = True
    for res, mass, _choices, calls in leaves:
        p = mass / _seed_mass(res, calls)
        foot = _footprint(res.rows)
        key = (tuple(res.words), res.cut_fwd, res.cut_bwd)
        by[key] = by.get(key, Fraction(0)) + p
        feet.setdefault(key, set()).add(foot)
        paths.append([list(res.words), res.seed_pos, res.cut_fwd, res.cut_bwd, _fs(p), foot])
        mass_sum += mass
        given_sum += p
        cut += p if (res.cut_fwd or res.cut_bwd) else 0
        same_seed = same_seed and res.seed_word == seed
    outcomes, c3_5, excluded = [], True, 0
    for (words, cut_fwd, cut_bwd), p in sorted(by.items()):
        row = {"words": list(words), "cut_fwd": cut_fwd, "cut_bwd": cut_bwd, "p": _fs(p),
               "footprints": sorted(feet[(words, cut_fwd, cut_bwd)]),
               "H_scope": estimator.H(fwd, words, cut_fwd, cut_bwd)["scope"]}
        if not (cut_fwd or cut_bwd):
            row["reaches_guard"] = _reaches_guard(words, seed, maxlen)
            excluded += row["reaches_guard"]
            c3_5 = c3_5 and walk.exact_prob(tabs, words, seed, tau, maxlen) == p
        outcomes.append(row)
    paths.sort()
    summary = {"seed": seed, "tau": list(tau), "maxlen": maxlen, "leaves": len(leaves),
               "total": _fs(given_sum), "cut_mass": _fs(cut), "paths": paths,
               "outcomes": outcomes, "excluded_from_oracle_comparison": excluded}
    return summary, mass_sum == 1 and same_seed, c3_5


def _c3_fallbacks(tabs, row):
    """The `fallbacks` of each outcome of one enumeration row against the package's restore
    (S14.5, S14.6) on the outcome's words and cut flags: the names of those that differ.
    Every group whose enumerations hold them is served by C3 (P4.8.4), and no numbered part
    names them, so they count under C3.fixtures (lead's ruling D12)."""
    return ["fallbacks of %s cut_fwd %s cut_bwd %s" % (" ".join(o["words"]) or "(no word)",
                                                       o["cut_fwd"], o["cut_bwd"])
            for o in row["outcomes"]
            if "fallbacks" not in o or surface.restore(
                tabs, tuple(o["words"]), o["cut_fwd"], o["cut_bwd"])[1] != o["fallbacks"]]


def _c3_compare(summary, row):
    """(the C3.4 values that differ, the other fixture values that differ) of one
    enumeration against its FIXTURES.json row. X is C5's; the fallbacks are compared by
    _c3_fallbacks."""
    c3_4 = []
    if summary["leaves"] != row["leaves"]:
        c3_4.append("leaves")
    if ([{k: o[k] for k in C3_OUTCOME_KEYS_C3_4} for o in summary["outcomes"]]
            != [{k: o[k] for k in C3_OUTCOME_KEYS_C3_4} for o in row["outcomes"]]):
        c3_4.append("outcomes: words, cut flags, p")
    other = [key for key in C3_ENUM_KEYS if summary[key] != row[key]]
    # the outcome values C3.4 does not name; a value C3.4 names (words, cut flags, p) counts
    # under C3.4 only (ruling C3 as worded; ruling D4)
    rest = [k for k in C3_OUTCOME_KEYS if k not in C3_OUTCOME_KEYS_C3_4]
    if ([{k: o[k] for k in rest if k in o} for o in summary["outcomes"]]
            != [{k: o[k] for k in rest if k in o} for o in row["outcomes"]]):
        other.append("outcomes: footprints, H_scope, reaches_guard")
    return c3_4, other


def _outcomes(summary):
    return {(" ".join(o["words"]), o["cut_fwd"], o["cut_bwd"]): o["p"] for o in summary["outcomes"]}


def _c3_4_clause(done, special):
    """The values C3.4 writes out itself. `done` maps (case, seed, tau, maxlen) to the
    summary; `special` holds the exact_prob values the clause names. Returns the failures."""
    def out(case, seed, tau, maxlen):
        return _outcomes(done[(case, seed, tau, maxlen)])
    f, t = False, True
    want = {
        "FX5: 7 replies from START at tau 1/1, i love my name is hal at 1/12":
            len(out("tiny.enumerations", None, (1, 1), 40)) == 7
            and out("tiny.enumerations", None, (1, 1), 40).get(("i love my name is hal", f, f)) == "1/12",
        "FX5: i love my name is hal has probability 0 from START at tau 0/1":
            ("i love my name is hal", f, f) not in out("tiny.enumerations", None, (0, 1), 40)
            and special["tiny i love my name is hal tau 0/1"] == 0,
        "FX8: four replies at 1/4 (overlap, START, tau 0/1)":
            out("overlap.start_walks", None, (0, 1), 40) == {
                (w, f, f): "1/4" for w in ("a b c d e", "a b c d y", "x b c d e", "x b c d y")},
        "FX8: a b c d with probability 1 and cut_fwd":
            out("guard_cuts.start_maxlen_4", None, (0, 1), 4) == {("a b c d", t, f): "1/1"},
        "FX8: b c d e f with both cuts":
            out("guard_cuts.seed_d_maxlen_2", "d", (0, 1), 2) == {("b c d e f", t, t): "1/1"},
        "FX8: a b a 9/16, a 1/4, cut a b a b 3/16":
            out("guard_cuts.a_b_a_tau_1_maxlen_4", None, (1, 1), 4) == {
                ("a b a", f, f): "9/16", ("a", f, f): "1/4", ("a b a b", t, f): "3/16"},
        "FX9: b c 1/48": out("edge_cases.b_c_boundary_switches", None, (1, 1), 40).get(
            ("b c", f, f)) == "1/48",
        "FX9: a c 1/4": out("edge_cases.a_c_jump_within_one_line", None, (1, 1), 5).get(
            ("a c", f, f)) == "1/4",
        "FX9: a b c e 1/8": out("edge_cases.a_b_c_e_equals_a_heard_line", None, (1, 1), 40).get(
            ("a b c e", f, f)) == "1/8",
        "FX9: exact_prob of a b c e at maxlen 3 is 0": special["a b c e maxlen 3"] == 0,
        "a b c d at maxlen 4: one leaf of mass 1 with cut_fwd, exact_prob 0":
            done[("guard_cuts.line_of_exactly_maxlen_words", None, (0, 1), 4)]["leaves"] == 1
            and out("guard_cuts.line_of_exactly_maxlen_words", None, (0, 1), 4)
            == {("a b c d", t, f): "1/1"} and special["a b c d maxlen 4"] == 0,
        "a b c d at maxlen 4: whole_line.seed true":
            special.get("a b c d whole_line.seed") == [True],
        "a b c d at maxlen 4: X = 0 with the end open":
            special.get("a b c d X with the ends of the cut flags") == [0],
        "a b a at maxlen 3 from START, tau 0/1: a b a cut, mass 1":
            out("guard_cuts.a_b_a_maxlen_3_all_starts", None, (0, 1), 3) == {("a b a", t, f): "1/1"},
        "a b a at maxlen 3 from START, tau 1/2: a 1/6 uncut, a b a 5/6 cut":
            out("guard_cuts.a_b_a_maxlen_3_all_starts", None, (1, 2), 3) == {
                ("a", f, f): "1/6", ("a b a", t, f): "5/6"},
        "a b a at maxlen 3 from START, tau 1/1: a 1/4 uncut, a b a 3/4 cut":
            out("guard_cuts.a_b_a_maxlen_3_all_starts", None, (1, 1), 3) == {
                ("a", f, f): "1/4", ("a b a", t, f): "3/4"},
    }
    return [name for name, ok in want.items() if not ok]


def _c3_b1(run, groups):
    """C3 inputs (b1): every fixture enumeration at its own settings; C3.3, C3.4, C3.5."""
    folder = run.new_dir("c3_b1")
    done, wrong, c3_4_wrong, rows_ev = {}, [], [], []
    c3_3 = c3_5 = True
    special = {}
    count = 0
    for name, log, rows, (seeds, taus, maxlen) in _c3_b1_cases(groups):
        lines = _lines_of(log)
        path, _live = _small_log(folder, name.replace(".", "_"), lines)
        tabs = _replay(path)
        if seeds == "voice":       # START and every voice word, from RAW
            raw_cls = rawindex.Raw(_with_ids(lines)).classes["seed"]
            seeds = (None,) + tuple(sorted({w for ws in raw_cls.lines.values() for w in ws}))
        settings = sorted(((s or ""), tuple(tau), maxlen) for s in seeds for tau in taus)
        given = sorted(((r["seed"] or ""), tuple(r["tau"]), r["maxlen"]) for r in rows)
        if given != settings:
            wrong.append(name + ": the settings of the fixture rows are not those of C3 (b1)")
        for row in rows:
            tau = tuple(row["tau"])
            leaves = _c3_enum(tabs, row["seed"], tau, row["maxlen"])
            summary, ok3, ok5 = _c3_summary(tabs, leaves, row["seed"], tau, row["maxlen"])
            done[(name, row["seed"], tau, row["maxlen"])] = summary
            c3_3, c3_5 = c3_3 and ok3, c3_5 and ok5
            differ4, other = _c3_compare(summary, row)
            other += _c3_fallbacks(tabs, row)          # C3.fixtures (lead's ruling D12)
            where = "%s seed %s tau %s maxlen %d" % (name, row["seed"], _tau_text(tau), row["maxlen"])
            c3_4_wrong += [where + ": " + key for key in differ4]
            wrong += [where + ": " + key for key in other]
            rows_ev.append([name, row["seed"], _tau_text(tau), row["maxlen"], summary["leaves"]])
            count += 1
        if name == "tiny.enumerations":
            special["tiny i love my name is hal tau 0/1"] = walk.exact_prob(
                tabs, "i love my name is hal".split(), None, (0, 1), 40)
        if name == "edge_cases.a_b_c_e_equals_a_heard_line":
            item = groups["edge_cases"]["items"]["a_b_c_e_equals_a_heard_line"]
            special["a b c e maxlen 3"] = walk.exact_prob(tabs, "a b c e".split(), None, (1, 1), 3)
            if _fs(special["a b c e maxlen 3"]) != item["exact_prob_at_maxlen_3"]:
                wrong.append(name + ": exact_prob_at_maxlen_3")
        if name == "guard_cuts.line_of_exactly_maxlen_words":
            special["a b c d maxlen 4"] = walk.exact_prob(tabs, "a b c d".split(), None, (0, 1), 4)
            # C3.4: whole_line.seed of that one leaf (S12.8: taken on the words, cut or not)
            special["a b c d whole_line.seed"] = [
                ledger.whole_line_flags(tabs, res.words)["seed"]
                for res, _m, _c, _k in _c3_enum(tabs, None, (0, 1), 4)]
            # C3.4: X = 0 with the end open (S13.6: open_start = cut_bwd, open_end = cut_fwd),
            # as PREREG writes it. The leaf's cut_fwd is judged by the clause item above. The
            # value cannot tell an open end from a closed one here (a b c d is the whole line);
            # C5.1 covers open ends (lead's ruling D2: no echo of the open_end passed in).
            index = _c5_index(tabs, ("seed",))
            special["a b c d X with the ends of the cut flags"] = [
                switches.min_switches(res.words, index, res.cut_bwd, res.cut_fwd)["value"]
                for res, _m, _c, _k in _c3_enum(tabs, None, (0, 1), 4)]
    clause = _c3_4_clause(done, special)
    return {"C3.3": c3_3, "C3.4": not c3_4_wrong and not clause, "C3.5": c3_5}, wrong, {
        "enumerations": count, "leaves": rows_ev, "C3.4 values that differ": c3_4_wrong,
        "C3.4 clause values that fail": clause,
        "special": {key: (value if isinstance(value, list) else _fs(value))
                    for key, value in special.items()}}


def _c3_splits(leaves, words, seed, maxlen):
    """exact_prob of `words` split by the seed position (S10.15): [seed position, the mass
    given the seed of the uncut paths with that position, or None for a split the guard
    drops]. From START: [] (or [[None, None]] when the reply has maxlen words or more)."""
    if seed is None:
        return [] if len(words) < maxlen else [[None, None]]
    out = []
    for j, w in enumerate(words):
        if w != seed:
            continue
        if j >= maxlen or len(words) - j - 1 >= maxlen:
            out.append([j + 1, None])
            continue
        p = sum((mass / _seed_mass(res, calls) for res, mass, _c, calls in leaves
                 if tuple(res.words) == words and res.seed_pos == j + 1
                 and not (res.cut_fwd or res.cut_bwd)), Fraction(0))
        out.append([j + 1, _fs(p)])
    return out


def _c3_reply(tabs, item):
    """The fixture values of one reply item that the walk gives: its rows (found as one leaf
    of the enumeration), z, p_path, footprint, depth1_total and exact_prob with its splits.
    Returns the names of the values that differ."""
    seed, tau, maxlen = item["seed_word"], tuple(item["tau"]), item["maxlen"]
    words = tuple(item["words"])
    cut_fwd, cut_bwd = item["cut"]["fwd"], item["cut"]["bwd"]
    leaves = _c3_enum(tabs, seed, tau, maxlen)
    hits = [(res, mass, calls) for res, mass, _c, calls in leaves
            if tuple(res.words) == words and res.seed_pos == item["seed_pos"]
            and (res.cut_fwd, res.cut_bwd) == (cut_fwd, cut_bwd)]
    if len(hits) != 1:
        return ["the path is not exactly one leaf of the walk"]
    res, mass, calls = hits[0]
    value = _fs(walk.exact_prob(tabs, words, seed, tau, maxlen))
    got = {"rows": res.rows,
           "z": ([] if cut_bwd else [symbols.START]) + list(words) + ([] if cut_fwd else [symbols.END]),
           "p_path": _fs(mass / _seed_mass(res, calls)),
           "footprint": _footprint(res.rows),
           "depth1_total": sum(1 for row in res.rows if row["depth"] == 1),
           "exact_prob": {"value": value, "splits": _c3_splits(leaves, words, seed, maxlen)},
           "exact_prob_uncut": {"value": value}}
    want = {key: item[key] for key in C3_REPLY_KEYS if key in item}
    if "exact_prob" in item:          # only an uncut reply has it (S10.15)
        want["exact_prob"] = {key: item["exact_prob"][key] for key in ("value", "splits")}
    if "exact_prob_uncut" in item:    # a cut reply whose words a walk could not give uncut
        want["exact_prob_uncut"] = {"value": item["exact_prob_uncut"]["value"]}
    if len(want) < len(C3_REPLY_KEYS) - 1:
        return ["the item lacks values C3 compares"]
    return [key for key in want if got[key] != want[key]]


def _c3_seed_rule_reply(tabs, raw, item):
    """The values of a seed_rule reply item that no other check compares: whole_line, H and
    X_seed (slice-6 gap G2; group seed_rule serves only C3 and C8, P4.8.4). H by C4's own
    comparison (estimator.H and the exact P of each predicted symbol), X_seed by C5's (the
    package's result and the two exact searches on RAW lines). Returns the names that differ."""
    wrong = []
    if ledger.whole_line_flags(tabs, tuple(item["words"])) != item["whole_line"]:
        wrong.append("whole_line")
    wrong += _c4_h_item(tabs.by_class["seed"].fwd, item)
    wrong += ["X_seed: " + key for key in _c5_x_object(tabs, raw, ("seed",), item["X_seed"],
                                                       item["cut"])]
    return wrong


def _c3_replies(run, groups):
    """The reply items of FX5 to FX10 that C3 compares. Returns (values that differ under
    C3.fixtures, values that differ under C3.8, names). The seed_rule reply items are named
    by C3.8 (`i like green tea` with probability 1 at tau 0/1; seed `dog` with the forward
    half empty), so every value of theirs counts toward C3.8 (ruling C3; slice-6 gap G2), and
    C3 also compares their whole_line, H and X_seed, which no other check does."""
    folder = run.new_dir("c3_replies")
    wrong, named, names, tabs_of = [], [], [], {}
    for number, (name, log, item) in enumerate(_c3_reply_items(groups)):
        key = json.dumps(log)
        if key not in tabs_of:
            path, _live = _small_log(folder, "corpus_%02d" % number, _lines_of(log))
            tabs_of[key] = (_replay(path), rawindex.Raw(_with_ids(_lines_of(log))))
        tabs, raw = tabs_of[key]
        differ = [name + ": " + value for value in _c3_reply(tabs, item)]
        if name.startswith("seed_rule."):
            differ += [name + ": " + value for value in _c3_seed_rule_reply(tabs, raw, item)]
            named += differ
        else:
            wrong += differ
        names.append(name)
    return wrong, named, names


def _c3_tiny_values(run, items):
    """FX5 values on TINY that are not enumerations: the walk from START of
    i love my name is hal step by step, and the seeded values with maxlen 40 (C3.5);
    exact_prob of i love zebra (C3.5). Returns (c3_5, fixture values that differ)."""
    path, _live = _small_log(run.new_dir("c3_tiny"), "tiny", _lines_of(items["corpus"]["log"]))
    tabs = _replay(path)
    fwd = tabs.by_class["seed"].fwd
    wrong, c3_5 = [], True
    item = items["start_walk_i_love_my_name_is_hal"]
    for row in item["rows"]:
        tau = tuple(row["tau"])
        p = walk.exact_prob(tabs, item["words"], None, tau, 40)
        steps = []
        for sym, ctx, _prob, _wt in row["steps"]:
            cands, total = walk.G(fwd, tuple(ctx), tau)
            weight = dict(cands).get(sym, 0)
            steps.append([sym, ctx, _fs(Fraction(weight, total)), [weight, total]])
        if _fs(p) != row["p"] or steps != row["steps"]:
            wrong.append("tiny.start_walk_i_love_my_name_is_hal tau " + _tau_text(tau))
    for key in ("seeded_i_love_my_dog", "seeded_i_love_my_name_is_hal"):
        for row in items[key]["rows"]:
            tau = tuple(row["tau"])
            for seed, exact, _ref, _chk in row["per_seed"]:
                ok = _fs(walk.exact_prob(tabs, items[key]["words"], seed, tau, 40)) == exact
                c3_5 = c3_5 and ok
    zebra = []
    for tau in TAU_GRID:
        for seed in (None, "love"):
            got = _raised(lambda: walk.exact_prob(tabs, ("i", "love", "zebra"), seed, tau, 40))
            zebra.append(got is None and walk.exact_prob(tabs, ("i", "love", "zebra"), seed, tau, 40) == 0)
    c3_5 = c3_5 and len(zebra) == 6 and all(zebra)
    return c3_5, wrong


def _c3_seed_item(tabs, item, tau=(0, 1), maxlen=40):
    """One seed item of FX10 through the real walk with its partner line: the values the
    item holds (partner_words, N, candidates, reason, seed_draws, total, P_seed). Returns
    (got, the leaves)."""
    words = _intake.intake(item["partner_text"]).words
    leaves = _c3_enum(tabs, None, tau, maxlen, partner=words)
    first, _mass, _choices, calls = leaves[0]
    p_seed = {}
    for res, _m, _c, calls_of in leaves:
        if res.seed_word is not None:
            p_seed[res.seed_word] = _seed_mass(res, calls_of)
    got = {"partner_words": list(words), "N": first.N,
           "candidates": [list(c) for c in first.seed_candidates],
           "reason": first.seed_reason,
           "seed_draws": first.draws - sum(1 for row in first.rows if row["dir"] != "seed")}
    if first.seed_word is not None:
        got["total"] = calls[0][1]
        got["P_seed"] = [[w, _fs(p_seed.get(w, Fraction(0)))] for w, _wi, _df in first.seed_candidates]
    return got, leaves


C3_P_SEED_FLOAT_TOL = 1e-15     # the float column of P_seed (PREREG states no tolerance)


def _c3_seed_compare(got, item):
    """The names of the values of a seed item that differ. P_seed: the package's exact
    value equal to the fixture's, and the package's value as a float within 1e-15 of the
    fixture's float column (review of slices 4 and 5, defect 10: the float column is
    compared with the package, not with the fixture's own fraction)."""
    wrong = [key for key in ("partner_words", "N", "candidates", "reason", "seed_draws", "total")
             if key in item and got.get(key) != item[key]]
    if "P_seed" in item:
        want = item["P_seed"]
        mine = got.get("P_seed") or []
        if (mine != [row[:2] for row in want] or len(mine) != len(want)
                or any(abs(float(Fraction(m[1])) - row[2]) > C3_P_SEED_FLOAT_TOL
                       for m, row in zip(mine, want))):
            wrong.append("P_seed")
    return wrong


def _c3_seed_rule(run, groups):
    """C3 inputs (d): FX10 on TINY8 and on the single line a b; the seed draws of the line
    a b a (guard_cuts.a_b_a_maxlen_3_all_starts.partner_lines). C3.8, and C3.3 and C3.5 on
    the enumerations of FX10."""
    s, g = groups["seed_rule"]["items"], groups["guard_cuts"]["items"]
    folder = run.new_dir("c3_d")
    path8, _live = _small_log(folder, "tiny8", _lines_of(s["corpus"]["log"]))
    tiny8 = _replay(path8)
    path_ab, _live = _small_log(folder, "a_b", _lines_of(s["single_line_a_b_uniform"]["corpus"]["log"]))
    a_b = _replay(path_ab)
    path_aba, _live = _small_log(folder, "a_b_a", _lines_of(g["line_a_b_a"]["corpus"]["log"]))
    a_b_a = _replay(path_aba)
    wrong, clause, got_of, leaves_of = [], {}, {}, {}
    # FX10 values C3.8 names count toward C3.8 only; `wrong` (C3.fixtures) keeps the values
    # no numbered part names (ruling C3 as worded; lead's ruling D4)
    named = []
    items = [("seed_rule." + key, tiny8, s[key]) for key in (
        "do_you_like_birds", "dogs", "my_dog", "my_my_dog_repeated_word",
        "i_love_my_dog_four_candidates", "wordless_dots", "wordless_empty_string")]
    items += [("seed_rule.single_line_a_b_uniform", a_b, s["single_line_a_b_uniform"])]
    items += [("guard_cuts.a_b_a_maxlen_3_all_starts.partner_lines." + key, a_b_a,
               g["a_b_a_maxlen_3_all_starts"]["partner_lines"][key]) for key in ("a", "b")]
    for name, tabs, item in items:
        got, leaves = _c3_seed_item(tabs, item)
        got_of[name], leaves_of[name] = got, leaves
        differ = [name + ": " + key for key in _c3_seed_compare(got, item)]
        if name.startswith("seed_rule."):    # the items of FX10; a_b_a's are C3 (b1) inputs
            named += differ
        else:
            wrong += differ

    def cands(name):
        return got_of["seed_rule." + name]["candidates"]
    birds = leaves_of["seed_rule.do_you_like_birds"]
    clause["do you like birds: one candidate like, reason drawn; i like green tea with "
           "probability 1 at tau 0/1"] = (
        [c[0] for c in cands("do_you_like_birds")] == ["like"]
        and cands("do_you_like_birds")[0][1] > 0
        and got_of["seed_rule.do_you_like_birds"]["reason"] == "drawn"
        and all(tuple(res.words) == ("i", "like", "green", "tea") for res, _m, _c, _k in birds)
        and sum(m for _r, m, _c, _k in birds) == 1)
    dogs = leaves_of["seed_rule.dogs"]
    clause["dogs: no candidate, reason no_voice_word, a walk from START"] = (
        cands("dogs") == [] and got_of["seed_rule.dogs"]["reason"] == "no_voice_word"
        and all(res.seed_word is None and not any(r["dir"] == "bwd" for r in res.rows)
                for res, _m, _c, _k in dogs))
    my_dog = dict((w, wi) for w, wi, _df in cands("my_dog"))
    p_dog = got_of["seed_rule.my_dog"].get("P_seed", [])
    clause["my dog: the seed is dog with probability w_int(dog) / (w_int(dog) + w_int(my))"] = (
        sorted(my_dog) == ["dog", "my"] and ["dog", _fs(Fraction(my_dog["dog"], my_dog["dog"] + my_dog["my"]))]
        in p_dog)
    ab = got_of["seed_rule.single_line_a_b_uniform"]
    clause["a b with partner a b: both weights 0, uniform_all_zero, each seed mass 1/2"] = (
        ab["candidates"] == [["a", 0, 1], ["b", 0, 1]] and ab["reason"] == "uniform_all_zero"
        and ab.get("P_seed") == [["a", "1/2"], ["b", "1/2"]])
    clause["my my dog: the same candidates as my dog"] = cands("my_my_dog_repeated_word") == cands("my_dog")
    four = got_of["seed_rule.i_love_my_dog_four_candidates"]
    clause["i love my dog: candidates dog, i, love, my; total 18144304597"] = (
        [c[0] for c in four["candidates"]] == ["dog", "i", "love", "my"]
        and four.get("total") == 18144304597)
    for key in ("wordless_dots", "wordless_empty_string"):
        got = got_of["seed_rule." + key]
        clause[key + ": no candidate, reason wordless_partner, no seed draw"] = (
            got["candidates"] == [] and got["reason"] == "wordless_partner"
            and got["seed_draws"] == 0)
    # with seed dog the forward half is empty and the first backward context is (END, dog)
    empty_half = True
    for key in ("tau_0", "tau_1"):
        item = s["seed_dog_empty_forward_half"][key]
        for res, _m, _c, _k in _c3_enum(tiny8, "dog", tuple(item["tau"]), 40):
            fwd_rows = [r for r in res.rows if r["dir"] == "fwd"]
            bwd_rows = sorted((r for r in res.rows if r["dir"] == "bwd"), key=lambda r: r["draw"])
            empty_half = (empty_half and len(fwd_rows) == 1 and fwd_rows[0]["sym"] == symbols.END
                          and fwd_rows[0]["first_fwd"] and fwd_rows[0]["depth"] == 1
                          and bool(bwd_rows) and bwd_rows[0]["ctx"] == [symbols.END, "dog"])
    clause["seed dog: forward half empty, first backward context (<END>, dog)"] = empty_half

    # the enumerations of FX10 (C3.3, C3.5, and their fixture values)
    c3_3 = c3_5 = True
    enums = [("seed_rule.do_you_like_birds.walks_from_seed_like", tiny8, None,
              s["do_you_like_birds"]["walks_from_seed_like"]),
             ("seed_rule.dogs.walks_from_START", tiny8, ("dogs",), s["dogs"]["walks_from_START"]),
             ("seed_rule.single_line_a_b_uniform.walks", a_b, None,
              s["single_line_a_b_uniform"]["walks"])]
    count = 0
    for name, tabs, partner, rows in enums:
        for row in rows:
            tau = tuple(row["tau"])
            leaves = _c3_enum(tabs, row["seed"], tau, row["maxlen"], partner=partner)
            summary, ok3, ok5 = _c3_summary(tabs, leaves, row["seed"], tau, row["maxlen"])
            c3_3, c3_5 = c3_3 and ok3, c3_5 and ok5
            differ4, other = _c3_compare(summary, row)
            # the X of each outcome (S13.6: open ends = the cut flags): the group seed_rule is
            # served by C3 and C8 only (P4.8.4), so C3 compares it (slice-6 gap G2, extended).
            # C3.8 names no X value, so X counts under C3.fixtures (lead's ruling D5).
            index = _c5_index(tabs, ("seed",))
            other += ["X of %s" % (" ".join(o["words"]) or "(no word)") for o in row["outcomes"]
                      if switches.min_switches(tuple(o["words"]), index, o["cut_bwd"],
                                               o["cut_fwd"])["value"] != o["X"]]
            # the fallbacks of each outcome (S14), under C3.fixtures (lead's ruling D12)
            other += _c3_fallbacks(tabs, row)
            wrong += ["%s tau %s: %s" % (name, _tau_text(tau), key) for key in other]
            named += ["%s tau %s: %s" % (name, _tau_text(tau), key) for key in differ4]
            count += 1
    wrong += ["seed_rule.corpus: " + key for key in _table_literals(tiny8, s["corpus"])]
    failed = [name for name, ok in clause.items() if not ok]
    return {"C3.8": not failed and not named, "C3.3": c3_3, "C3.5": c3_5}, wrong, {
        "seed items": len(items), "enumerations": count, "clause values that fail": failed,
        "FX10 values that differ (C3.8)": named, "seed items read": sorted(got_of)}


def _c3_b2(run, oracles, rule, corpora):
    """C3 inputs (b2): GEN(c3b, j) at maxlen 3, each tau, inputs (i) to (iv). C3.3, C3.5,
    C3.6, with what C3 records."""
    folder = run.new_dir("c3_b2")
    c3_3 = c3_5 = c3_6 = True
    rec = {"corpora": 0, "enumerations": 0, "leaves": 0, "uncut replies": 0,
           "compared with CHK": 0, "left out of the CHK comparison (C3.6)": 0,
           "candidates with w_int 0 beside a positive one (i)": 0,
           "largest difference from CHK": 0.0, "reasons": {}}
    failed, by_kind = [], {}
    for j in corpora:
        lines = gen.gen(run.base, "c3b", j, rule)
        path, _live = _small_log(folder, "gen_c3b_%03d" % j, lines)
        tabs = _replay(path)
        ided = _with_ids(lines)
        raw_cls = rawindex.Raw(ided).classes["seed"]
        vocab = sorted({w for ws in raw_cls.lines.values() for w in ws})
        fed = [(lid, _intake.intake(text).words) for lid, cls, text in ided if cls == "seed"]
        chk = oracles.chk_tables([(lid, ws) for lid, ws in fed if ws], "seed")
        every = _intake.intake(" ".join(vocab)).words
        for tau in TAU_GRID:
            starts = [("i", every)] + [("ii", (w,)) for w in vocab] + [
                ("iii", _intake.intake(C3_ZZ_PARTNER).words), ("iv", None)]
            for kind, partner in starts:
                leaves = _c3_enum(tabs, None, tau, C3B_GUARD, partner=partner)
                rec["enumerations"] += 1
                rec["leaves"] += len(leaves)
                rec["largest enumeration (leaves; read-out P6.5)"] = max(
                    rec.get("largest enumeration (leaves; read-out P6.5)", 0), len(leaves))
                per = by_kind.setdefault(kind, {"enumerations": 0, "leaves": 0,
                                                "uncut replies": 0, "left out": 0})
                per["enumerations"] += 1
                per["leaves"] += len(leaves)
                first = leaves[0][0]
                rec["reasons"][kind + " " + first.seed_reason] = rec["reasons"].get(
                    kind + " " + first.seed_reason, 0) + 1
                if kind == "i":
                    weights = [wi for _w, wi, _df in first.seed_candidates]
                    if sum(weights) > 0:
                        rec["candidates with w_int 0 beside a positive one (i)"] += weights.count(0)
                c3_3 = c3_3 and sum(m for _r, m, _c, _k in leaves) == 1
                grouped = {}
                for res, mass, _c, calls in leaves:
                    if not (res.cut_fwd or res.cut_bwd):
                        key = (res.seed_word, tuple(res.words))
                        grouped[key] = grouped.get(key, Fraction(0)) + mass / _seed_mass(res, calls)
                for (seed, words), p in grouped.items():
                    rec["uncut replies"] += 1
                    per["uncut replies"] += 1
                    ok5 = walk.exact_prob(tabs, words, seed, tau, C3B_GUARD) == p
                    c3_5 = c3_5 and ok5
                    if seed is None:
                        reaches = len(words) >= C3B_GUARD
                    else:
                        reaches = any(w == seed and (k >= C3B_GUARD or len(words) - k - 1 >= C3B_GUARD)
                                      for k, w in enumerate(words))
                    if reaches:
                        rec["left out of the CHK comparison (C3.6)"] += 1
                        per["left out"] += 1
                        continue
                    o = oracles.chk_exact_prob(words, chk, tau[0] / tau[1], seed)
                    gap = abs(float(p) - o)
                    rec["largest difference from CHK"] = max(rec["largest difference from CHK"], gap)
                    rec["compared with CHK"] += 1
                    c3_6 = c3_6 and gap <= C3_TOL
                    if (not ok5 or gap > C3_TOL) and len(failed) < KEEP:
                        failed.append(["GEN c3b %d" % j, _tau_text(tau), kind, seed, list(words)])
        rec["corpora"] += 1
    rec["failed"] = failed
    rec["by input"] = by_kind
    return {"C3.3": c3_3, "C3.5": c3_5, "C3.6": c3_6}, rec


def _w_int(n, df):
    """S9.3, written out by test code: floor(log((N + 1) / (df + 1)) * 2**32 + 0.5)."""
    return math.floor(math.log((n + 1) / (df + 1)) * 4294967296.0 + 0.5)


def _smallest_index(weights, u):
    """The smallest i with u < W_0 + ... + W_i (S11.5), by test code."""
    running = 0
    for i, w in enumerate(weights):
        running += w
        if u < running:
            return i
    return None


def _c3_9_replay(res, rc, run_seed, turn, tau):
    """C3.9 on one reply: a test-side stream copy, the rows in draw order, the candidates of
    each row from RAW counts by S8.3."""
    twin = hashstream.HashStream(run_seed, str(turn) + "|0")
    a, b = tau
    for row in sorted(res.rows, key=lambda r: r["draw"]):
        if row["dir"] == "seed":
            weights = [wi for _v, wi, _df in res.seed_candidates]
            if not weights:
                return False
            if sum(weights) == 0:
                weights = [1] * len(weights)
            i = _smallest_index(weights, twin.below(sum(weights)))
            if res.seed_candidates[i][0] != row["sym"] or row["sym"] != res.seed_word:
                return False
            continue
        g = rc.integer_weights(row["dir"], tuple(row["ctx"]), a, b)
        if g is None or row["p"] is None or g[1] != row["p"][1]:
            return False
        i = _smallest_index([w for _s, w in g[0]], twin.below(g[1]))
        if g[0][i][0] != row["sym"]:
            return False
    return twin.draws == len(res.rows)


def _c3_7(res, cue, maxlen, tau, mode, raw, view):
    """C3.7 1 to 6 on one reply, against RAW (`view` holds the pairs, windows and words of
    the seed lines). Returns {item: bool}."""
    words = tuple(res.words)
    z = (([] if res.cut_bwd else [symbols.START]) + list(words)
         + ([] if res.cut_fwd else [symbols.END]))
    out = {"1": all((x, y) in view["pairs"] for x, y in zip(z, z[1:])),
           "2": tau != (0, 1) or all(t in view["windows"] for t in zip(z, z[1:], z[2:])),
           "3": all(w in view["words"] for w in words)}
    seeded = res.seed_word is not None
    if mode == "input_word":
        cue_words = textsplit.split_intake(cue)[0]       # the test-side split of C0.3
        want = [[v, _w_int(raw.N, raw.df[v]), raw.df[v]]
                for v in sorted(set(cue_words) & view["words"])]
        listed = [list(c) for c in res.seed_candidates]
        if seeded:
            out["4"] = (res.seed_word in cue_words and res.seed_word in view["words"]
                        and res.seed_reason in ("drawn", "uniform_all_zero") and listed == want)
        else:
            out["4"] = listed == want == [] and res.seed_reason == (
                "no_voice_word" if cue_words else "wordless_partner")
    else:
        # PREREG C3.7 item 5, plus the lead-added condition of ruling C2 (lead's rulings after
        # review 4-5, section 3 item 3): in mode none the candidate list is empty (S9.8: the
        # partner line is not consulted)
        out["5"] = (not seeded and res.seed_reason == "mode_none"
                    and not any(r["dir"] == "bwd" for r in res.rows)
                    and list(res.seed_candidates) == [])
    fwd_rows = sorted((r for r in res.rows if r["dir"] == "fwd"), key=lambda r: r["draw"])
    bwd_rows = sorted((r for r in res.rows if r["dir"] == "bwd"), key=lambda r: r["draw"])
    fwd_half = words[res.seed_pos:] if seeded else words
    ok6 = res.cut_fwd == (len(fwd_half) == maxlen) and (
        res.cut_fwd or (len(fwd_half) < maxlen and bool(fwd_rows)
                        and fwd_rows[-1]["sym"] == symbols.END))
    if seeded:
        bwd_half = words[:res.seed_pos - 1]
        ok6 = ok6 and res.cut_bwd == (len(bwd_half) == maxlen) and (
            res.cut_bwd or (len(bwd_half) < maxlen and bool(bwd_rows)
                            and bwd_rows[-1]["sym"] == symbols.START))
    else:
        ok6 = ok6 and not res.cut_bwd and not bwd_rows
    out["6"] = ok6
    return out


def _bookkeeping(res, rec=None):
    """The bookkeeping facts PREREG C3 calls true by construction: the seed word is at
    seed_pos in the reply; draws equals the number of rows. Raises AssertionError (an
    explicit raise, so it holds under -O too) when one is broken."""
    if res.seed_word is not None and res.words[res.seed_pos - 1] != res.seed_word:
        if rec is not None:
            rec["seed_word_at_seed_pos"] = False
        raise AssertionError("the seed word is not at seed_pos (PREREG C3, true by construction)")
    if res.draws != len(res.rows):
        if rec is not None:
            rec["draws_equal_rows"] = False
        raise AssertionError("draws differs from the number of rows (PREREG C3, true by "
                             "construction)")


def _c3_walk_sets(run, tabs_of, sets=C3_SETS):
    """C3 inputs (c): the walk sets W and WC (P4.6.1, P4.6.2). C3.7 and C3.9, with the
    replies by reason and by cut flags. `tabs_of` maps S and Q to tables rebuilt from
    their logs."""
    cues = corpus.load_cues().texts()
    parts = {"C3.7": True, "C3.9": True}
    items = dict.fromkeys(("1", "2", "3", "4", "5", "6", "7"), 0)
    passed = dict(items)
    rec = {"walks": {}, "by_reason": {}, "by_cut": {}, "seed_word_at_seed_pos": True,
           "draws_equal_rows": True, "mode none walks that list candidates": 0, "failed": []}
    for name in ("S", "Q"):
        built = run.corpus(name)
        lines = _with_ids([(item[1], item[0]) for item in built["items"]])
        raw = rawindex.Raw(lines)
        cls = raw.classes["seed"]
        rc = rawcounts.RawCounts(cls)
        view = {"pairs": set(cls.pairs["fwd"]), "windows": set(cls.windows["fwd"]),
                "words": {w for ws in cls.lines.values() for w in ws}}
        for set_name, count, maxlen in sets:
            for tau in TAU_GRID:
                for mode in SEED_MODES:
                    run_seed = "|".join((run.base, set_name, name, _tau_text(tau), mode))
                    for i in range(count):
                        key = set_name + " " + name
                        rec["walks"][key] = rec["walks"].get(key, 0) + 1
                        chooser = rng.StreamChooser(rng.Stream.for_walk(run_seed, i, 0))
                        try:
                            res = walk.walk(tabs_of[name], _intake.intake(cues[i]).words, tau=tau,
                                            seed_mode=mode, maxlen=maxlen, chooser=chooser)
                        except WalkInvariantError as exc:       # C3.7 item 7
                            items["7"] += 1
                            if len(rec["failed"]) < KEEP:
                                rec["failed"].append([key, _tau_text(tau), mode, i, "7", str(exc)])
                            parts["C3.7"] = False
                            continue
                        items["7"] += 1
                        passed["7"] += 1
                        got = _c3_7(res, cues[i], maxlen, tau, mode, raw, view)
                        for item, ok in got.items():
                            items[item] += 1
                            passed[item] += ok
                        replay = _c3_9_replay(res, rc, run_seed, i, tau)
                        parts["C3.7"] = parts["C3.7"] and all(got.values())
                        parts["C3.9"] = parts["C3.9"] and replay
                        if not (all(got.values()) and replay) and len(rec["failed"]) < KEEP:
                            rec["failed"].append([key, _tau_text(tau), mode, i,
                                                  [k for k, ok in got.items() if not ok],
                                                  "C3.9" if not replay else ""])
                        reason = key + " " + res.seed_reason
                        rec["by_reason"][reason] = rec["by_reason"].get(reason, 0) + 1
                        cut = "%s cut_fwd %s cut_bwd %s" % (key, res.cut_fwd, res.cut_bwd)
                        rec["by_cut"][cut] = rec["by_cut"].get(cut, 0) + 1
                        if mode == "none" and res.seed_candidates:   # fails item 5 (ruling C2)
                            rec["mode none walks that list candidates"] += 1
                        # PREREG C3 "true by construction": bookkeeping asserts. A broken one
                        # raises, and an exception makes the check FAIL (P5); review 4-5, defect 4.
                        _bookkeeping(res, rec)
    rec["C3.7 items"] = {"judged": items, "passed": passed}
    return parts, rec


def _c3_1_s(tabs, raw_cls):
    """C3.1 on the candidate weight lists of the first 50 seen forward two-symbol contexts
    of S, in sorted order, at tau 1/2 (C3 inputs (a))."""
    contexts = _c1_lists(raw_cls, "fwd")["C2"][:C3_S_CONTEXTS]
    ok, ev = True, []
    for ctx in contexts:
        got = walk.G(tabs.by_class["seed"].fwd, ctx, C3_S_TAU)
        weights = [w for _s, w in got[0]] if got else []
        good, detail = _c3_1_list(weights)
        ok = ok and good and bool(weights)
        ev.append({"ctx": list(ctx), "T": detail["T"], "candidates": len(weights), "ok": good})
    return ok and len(contexts) == C3_S_CONTEXTS, ev


def c3(run):
    """C3: the stream, the sampler and the walk (PREREG C3; BUILD_SPEC S9, S10, S11)."""
    fx = fixtures()
    groups = fx["groups"]
    differ = gen.anchors_differ(fx)  # P4.4.1: before any check uses GEN
    if differ:
        return _check(False, check="C3", base=run.base, reason=gen.ANCHORS_DIFFER,
                      anchors_that_differ=differ)
    oracles = oracle_load.load()
    for name in ("S", "Q"):
        run.corpus(name)             # built by the caller before any check (ruling B3)
    rule = groups["generators"]["items"]["generator_rule"]
    tabs_of = {name: _replay(run.corpus(name)["path"]) for name in ("S", "Q")}
    s_lines = _with_ids([(item[1], item[0]) for item in run.corpus("S")["items"]])

    stream_parts, stream_ev = _c3_stream(run.base)
    s_ok, s_ev = _c3_1_s(tabs_of["S"], rawindex.Raw(s_lines).classes["seed"])
    b1_parts, b1_wrong, b1_ev = _c3_b1(run, groups)
    reply_wrong, reply_named, reply_names = _c3_replies(run, groups)
    tiny_c3_5, tiny_wrong = _c3_tiny_values(run, groups["tiny"]["items"])
    d_parts, d_wrong, d_ev = _c3_seed_rule(run, groups)
    folder = run.new_dir("c3_corpora")
    corpus_wrong = []
    for number, (name, item) in enumerate(_c3_corpus_items(groups)):
        path, _live = _small_log(folder, "corpus_%02d" % number, _lines_of(item["log"]))
        corpus_wrong += [name + ": " + key for key in _table_literals(_replay(path), item)]
    b2_parts, b2_ev = _c3_b2(run, oracles, rule,
                             range(rule["parameters"]["c3b"]["corpora"]))
    set_parts, set_ev = _c3_walk_sets(run, tabs_of)
    # the rule item of (b2) holds the inputs C3 takes; the measurement is read, not judged
    rule_item = groups["generators"]["items"]["walk_enumeration_c3b"]
    if (rule_item["guard"] != C3B_GUARD
            or [tuple(t) for t in rule_item["taus"]] != list(TAU_GRID)):
        corpus_wrong.append("generators.walk_enumeration_c3b: guard or taus")
    measured = groups["generators"]["items"]["c3b_measurement_dev_seed"]
    starts = [b2_ev["by input"].get(k, {}) for k in ("ii", "iv")]
    b2_ev["measurement_dev_seed (read, no pass rule)"] = {
        "fixture": {key: measured[key] for key in ("starts", "leaves_total", "complete_replies",
                                                   "replies_left_out_of_the_oracle_comparison")},
        "this run, inputs (ii) and (iv)": {
            "starts": sum(s.get("enumerations", 0) for s in starts),
            "leaves_total": sum(s.get("leaves", 0) for s in starts),
            "complete_replies": sum(s.get("uncut replies", 0) for s in starts),
            "replies_left_out_of_the_oracle_comparison": sum(s.get("left out", 0) for s in starts)},
        "same_run_seed": measured["run_seed"] == run.base}

    wrong = b1_wrong + reply_wrong + tiny_wrong + d_wrong + corpus_wrong
    parts = {
        "C3.1": stream_parts["C3.1 literal lists"] and s_ok,
        "C3.2": stream_parts["C3.2"],
        "C3.3": b1_parts["C3.3"] and d_parts["C3.3"] and b2_parts["C3.3"],
        "C3.4": b1_parts["C3.4"],
        "C3.5": b1_parts["C3.5"] and d_parts["C3.5"] and b2_parts["C3.5"] and tiny_c3_5,
        "C3.6": b2_parts["C3.6"],
        "C3.7": set_parts["C3.7"],
        "C3.8": d_parts["C3.8"] and not reply_named,
        "C3.9": set_parts["C3.9"],
        "C3.fixtures": not wrong,    # ruling B1: a compared fixture value that differs fails
    }
    partly = {part: {"built_half_passes": False, "waiting": why}
              for part, why in C3_PARTLY.items()}
    inputs = {"C3.1 literal lists": len(stream_ev["C3.1 literal lists"]),
              "C3.1 S contexts": len(s_ev), "C3.2 streams": len(stream_ev["C3.2"]["streams"]),
              "b1 enumerations": b1_ev["enumerations"], "b2 corpora": b2_ev["corpora"],
              "d enumerations": d_ev["enumerations"], "d seed items": d_ev["seed items"],
              "W walks": sum(v for k, v in set_ev["walks"].items() if k.startswith("W ")),
              "WC walks": sum(v for k, v in set_ev["walks"].items() if k.startswith("WC "))}
    notes, note_items = _notes_read(*MODE_NONE_NOTE, what=(
        "C3.7 item 5 on every walk of W and WC in seed mode none: no seed word, reason "
        "mode_none, no backward row (so no seed draw and a walk from START), and, by the "
        "lead-added condition of ruling C2, an empty candidate list (S9.8); the START "
        "enumerations of tiny.enumerations (rows with seed null) are compared under C3.3 to "
        "C3.5 (inputs b1)"))
    return _check(
        all(parts.values()) and all(p["built_half_passes"] for p in partly.values())
        and inputs == C3_INPUTS and not C3_PARTLY,
        check="C3",
        base=run.base,
        parts=parts,
        partly=partly,
        waiting=[],
        inputs=inputs,
        inputs_as_registered=inputs == C3_INPUTS,
        evidence={"C3.1 literal lists": stream_ev["C3.1 literal lists"], "C3.1 S contexts": s_ev,
                  "C3.2": stream_ev["C3.2"], "b1": b1_ev, "b2": b2_ev, "d": d_ev,
                  "walk sets": set_ev, "reply items compared": reply_names,
                  "seed_rule reply values that differ (C3.8)": reply_named},
        fixture_values_that_differ=wrong + reply_named,
        fixture_items={
            "tiny": ["corpus", "enumerations", "ledgers", "sampler_literal",
                     "seeded_i_love_my_dog", "seeded_i_love_my_name_is_hal",
                     "start_walk_i_love_my_name_is_hal"],
            "overlap": ["a_b_c_d_y_tau_0", "a_b_c_d_y_tau_1", "corpus", "start_walks"],
            "guard_cuts": ["a_b_a_maxlen_3_all_starts", "a_b_a_tau_1_maxlen_4", "line_a_b_a",
                           "line_a_to_g", "line_of_exactly_maxlen_words", "seed_d_maxlen_2",
                           "start_maxlen_4"],
            "edge_cases": ["a_b_c_e_equals_a_heard_line", "a_c_jump_within_one_line",
                           "b_c_boundary_switches"],
            "seed_rule": ["corpus", "do_you_like_birds", "dogs", "i_love_my_dog_four_candidates",
                          "my_dog", "my_my_dog_repeated_word", "seed_dog_empty_forward_half",
                          "single_line_a_b_uniform", "wordless_dots", "wordless_empty_string"]
            + note_items,
            "generators": ["anchors_dev_seed", "c3b_anchor_0_enumeration",
                           "c3b_measurement_dev_seed", "generator_rule",
                           "walk_enumeration_c3b"]},
        notes_read=notes,
        fixture_values_left_to_other_checks={
            "reply items outside seed_rule": list(C3_REPLY_WAITING),
            "enumeration outcomes": list(C3_ENUM_WAITING)},
        true_by_construction=["the seed word is at seed_pos in the reply",
                              "draws equals the number of rows"],
        input_fidelity_guards=C3_GUARDS,
        lead_added_conditions=C3_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- sessions D1 to D4
# PREREG P4.6.3: name -> (session name, corpus, cue rows (first, count), tau, mode, maxlen).
# D1's entries are FX16's session_a (P4.6.4), so it has no cue range here.
SESSIONS = {
    "D1": ("c6a", "S", None, (1, 2), "input_word", 40),
    "D2": ("d2", "S", (220, 60), (1, 1), "input_word", 2),
    "D3": ("d3", "S", (280, 30), (0, 1), "none", 40),
    "D4": ("d4", "Q", (310, 40), (1, 2), "input_word", 40),
}
SESSION_ENTRIES = {"D1": 225, "D2": 60, "D3": 30, "D4": 40}               # P4.6.3
C6_4_PREFIXES = (349, 350, 439, 620, 798)                                 # C6.4 writes them out
C6_5_UNANSWERED = {350: 0, 620: 135, 798: 224}   # C6.5: prefix -> the entry its last line opens
D1_WORDLESS = ("", "...", "?!", "   ", "— —")                     # P4.6.4


def _d1_rule(cues):
    """D1's 225 entries as P4.6.4 writes the rule; compared with FX16's session_a (read-out)."""
    out, human, llm = [], 0, 0
    for k in range(225):
        j = k % 45
        if j == 44:
            out.append((D1_WORDLESS[k // 45], "partner:human", "c6a", k))
        elif j in (10, 21, 32, 43):
            out.append((cues[200 + llm], "partner:llm", "c6a", k))
            llm += 1
        else:
            out.append((cues[human], "partner:human", "c6a", k))
            human += 1
    return out


def _script(name, cues):
    """The entries (text, class, session, turn) of session `name` (P4.6.3, P4.6.4). D1's are
    taken from FX16's session_a (FIXTURES.json is what the checks read, P4.8.3)."""
    session, _corpus, rows, _tau, _mode, _maxlen = SESSIONS[name]
    if rows is None:
        item = fixtures()["groups"]["c6_session"]["items"]["session_a"]
        literals = item["wordless_literals"]
        return [(cues[number] if kind == "cue_row" else literals[number], cls, session, k)
                for k, cls, kind, number in item["entries"]]
    first, count = rows
    return [(cues[first + k], "partner:human", session, k) for k in range(count)]


class _Watched(tables.Replayer):
    """The package's Replayer, watched by test code: after each event it applies, it keeps
    the canonical bytes of the live tables when the number of events applied so far is one
    of `at` (C6.4: the live tables as they were when the log had that many events). It
    changes nothing in the tables."""

    __slots__ = ("applied", "at", "seen")

    def __init__(self, at=()):
        super().__init__()
        self.applied = 0
        self.at = frozenset(at)
        self.seen = {}

    def apply(self, event):
        super().apply(event)
        self.applied += 1
        if self.applied in self.at:
            self.seen[self.applied] = tables.canonical_bytes(self.tables)


C6_5B_SEED_KEYS = ("lines", "cells", "totals", "case", "sep")             # PREREG C6.5b


def _c6_digest(tabs):
    """What C6.5b compares of a canonical object, by test code: a sha256 of each of its ten
    keys, of the rows of class seed of the five keys C6.5b names, and the learned ids."""
    obj = json.loads(tables.canonical_bytes(tabs).decode("utf-8"))

    def sha(value):
        return errors.sha256_hex(json.dumps(value, ensure_ascii=False).encode("utf-8"))
    keys = {key: sha(value) for key, value in obj.items()}
    seed = {key: sha([row for row in obj[key] if row[0] == "seed"]) for key in C6_5B_SEED_KEYS}
    return {"keys": keys, "seed rows": seed, "learned": [lid for _i, lid in obj["learned"]]}


def _session(run, name):
    """Run scripted session `name` once per run (P4.6.3) and keep what C4 and C6 read: the
    log and ledger paths, the script, the number n_c of corpus events, the live canonical
    bytes at the end, and for D1 the live bytes at the prefixes of C6.4 and the C6.5b digest
    before and after every step. The session works on a fresh copy of the corpus log in a
    new run folder (S16.7, P4.1.2)."""
    if name in run.sessions:
        return run.sessions[name]
    session, corpus_name, _rows, tau, mode, maxlen = SESSIONS[name]
    built = run.corpus(corpus_name)
    script = _script(name, corpus.load_cues().texts())
    folder = run.new_dir("session_" + name)
    path = folder / "log.jsonl"
    path.write_bytes(built["path"].read_bytes())        # a fresh copy; the corpus log is untouched
    log = LineLog(path)
    replayer = _Watched(C6_4_PREFIXES if name == "D1" else ())
    for event in log.events():
        replayer.apply(event)
    n_c = len(log)
    cfg = driver.RunConfig(run.base + "|" + name, tau, mode, maxlen)
    ledger_path = folder / "ledger.jsonl"
    digests = []
    if name == "D1":
        digests.append(_c6_digest(replayer.tables))
        for entry in script:
            driver.scripted_step(log, replayer, entry, cfg, ledger_path)
            digests.append(_c6_digest(replayer.tables))
    else:
        driver.run_script(log, replayer, script, cfg, ledger_path)
    run.sessions[name] = {
        "name": name, "session": session, "corpus": corpus_name, "path": path,
        "ledger": ledger_path, "n_c": n_c, "script": script, "run_seed": cfg.run_seed,
        "tau": tau, "mode": mode, "maxlen": maxlen,
        "live": tables.canonical_bytes(replayer.tables), "seen": dict(replayer.seen),
        "digests": digests}
    return run.sessions[name]


def _ledger_lines(path):
    """The lines of a ledger.jsonl as bytes, each with its LF (S15.1); a missing file has none."""
    if not path.exists():
        return []
    data = path.read_bytes()
    lines = data.split(b"\n")
    return [line + b"\n" for line in lines[:-1]] + ([lines[-1]] if lines[-1] else [])


# ---------------------------------------------------------------------------- C4
C4_PARTS = ("C4.1", "C4.2", "C4.3", "C4.4", "C4.5", "C4.6", "C4.7", "C4.8", "C4.9", "C4.10",
            "C4.11", "C4.12", "C4.13")
C4_BUILT = C4_PARTS                                       # built in full (slice 9)
C4_PARTLY = {}
C4_WAITING = ()
C4_SESSIONS = ("D1", "D2", "D3", "D4")
# S15.2, written out by test code: field -> the type(s) its value has (C4.9)
C4_9_FIELDS = {"format": str, "reply_id": str, "answers": str, "status": str, "words": list,
               "text": str, "seed_mode": str, "seed": dict, "tau": list, "beta": list, "K": int,
               "maxlen": int, "rng": dict, "cut": dict, "rows": list, "footprint": int,
               "depth1_total": int, "X": dict, "whole_line": dict, "H": (dict, type(None)),
               "surface": dict, "tables_sha256": str, "events_before": int}
C4_9_INNER = {"seed": ("N", "candidates", "reason", "word"),
              "rng": ("draws", "key_sha256", "run_seed", "turn", "walk"),
              "cut": ("bwd", "fwd"), "X": ("seed",), "whole_line": ("heard", "seed", "self"),
              "surface": ("fallbacks", "from_heard")}
C4_9_X_KEYS = ("defined", "missing", "open_end", "open_start", "reason", "runs", "value")  # S13.8
C4_9_H_KEYS = ("bits", "bits_per_word", "scope", "terms")                                  # S15.2
C4_9_H_FLOATS = ("bits", "bits_per_word")                    # S15.5: the only floats of a record


def _c4_9_shape(rec):
    """C4.9, 'exactly the fields of S15.2', by test code: the 23 fields with the types of the
    S15.2 table, the inner keys of seed, rng, cut, X, whole_line, H and surface, and the
    constants format, beta and K. Returns the names that are wrong."""
    wrong = []
    if sorted(rec) != sorted(C4_9_FIELDS):
        return ["fields"]
    for key, kind in C4_9_FIELDS.items():
        value = rec[key]
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            wrong.append("type of " + key)
    if wrong:
        return wrong
    for key, inner in C4_9_INNER.items():
        if sorted(rec[key]) != sorted(inner):
            wrong.append("keys of " + key)
    if not wrong and sorted(rec["X"]["seed"]) != sorted(C4_9_X_KEYS):
        wrong.append("keys of X.seed")
    if rec["H"] is not None and sorted(rec["H"]) != sorted(C4_9_H_KEYS):
        wrong.append("keys of H")
    if (rec["format"] != "parta-reply-v1" or rec["beta"] != [0, 1] or rec["K"] != 1
            or rec["status"] not in ("ok", "no_voice")):
        wrong.append("format, beta, K or status")
    return wrong


def _c4_s15_4(n):
    """The no_voice record of S15.4, written out by test code (the fields S15.4 names)."""
    return {"words": [], "text": "", "rows": [], "footprint": 0, "depth1_total": 0,
            "seed": {"word": None, "reason": "no_voice", "candidates": [], "N": n},
            "cut": {"fwd": False, "bwd": False}, "H": None,
            "X": {"seed": {"defined": False, "value": None, "reason": "empty_source_set",
                           "missing": [], "open_start": False, "open_end": False, "runs": []}},
            "whole_line": {"seed": False, "self": False, "heard": False},
            "surface": {"fallbacks": [], "from_heard": []}}


class _RecordView:
    """A record read as the walk result that C3.9's replay and C4.5 read."""

    def __init__(self, rec):
        self.rows = rec["rows"]
        self.seed_word = rec["seed"]["word"]
        self.seed_candidates = [tuple(c) for c in rec["seed"]["candidates"]]


C4_11_READING = (  # lead's ruling E1: a reading of "recomputing", not an added condition
    "C4.11: the recomputed record is assembled in check code, field by field from S15.2 to "
    "S15.8, from the parts S15.6 names (the walk and the rows it writes, min_switches, "
    "whole_line_flags, estimator.H, restore); ledger.build_record is not called. The pass "
    "condition is byte equality of the ledger line (lead's ruling E1)")


def _c4_recompute(tabs, events, rec, tables_hash):
    """C4.11: the record recomputed from the log prefix (the tables `tabs`) and the record's
    own rng.run_seed, rng.turn, tau, seed_mode and maxlen, as the bytes of one ledger line
    written by test code (S15.1, S15.6).

    Lead's ruling E1: the record is ASSEMBLED HERE from the parts S15.6 names ("the walk,
    ledger, X, flags, H and restoration"), field by field from the text of S15.2 to S15.8.
    ledger.build_record is not called, so a wrong assembly inside it can fail C4.11.
    `tables_hash` is the sha256 of the tables replayed from the prefix (S15.3)."""
    n = rec["events_before"]
    partner, reply = events[n - 1], events[n]
    run_seed, turn = rec["rng"]["run_seed"], rec["rng"]["turn"]
    tau = tuple(rec["tau"])
    stream = rng.Stream.for_walk(run_seed, turn, 0)                      # S15.8, S11.1
    res = walk.walk(tabs, _intake.intake(partner.payload["text"]).words, tau=tau,
                    seed_mode=rec["seed_mode"], maxlen=rec["maxlen"],
                    chooser=rng.StreamChooser(stream))
    words = tuple(res.words)
    cut_fwd, cut_bwd = res.cut_fwd, res.cut_bwd
    text, fallbacks, from_heard = surface.restore(tabs, words, cut_fwd, cut_bwd)      # S14
    voice = tabs.by_class["seed"]
    seed_lines = dict(voice.lines)                   # S15.2 X: over the learned seed lines
    index = switches.SourceIndex(seed_lines, {lid: "seed" for lid in seed_lines})
    rows = json.loads(json.dumps(res.rows))          # S15.2 rows: the rows of S12.2 the walk wrote
    again = {
        "format": "parta-reply-v1",                  # S15.2
        "reply_id": reply.event_id,                  # the reply (self) line
        "answers": partner.event_id,                 # the partner line
        "status": res.status,
        "words": list(words),
        "text": text,                                # the restored text (S14)
        "seed_mode": rec["seed_mode"],
        "seed": {"word": res.seed_word, "reason": res.seed_reason,
                 "candidates": [[w, w_int, df] for w, w_int, df in res.seed_candidates],
                 "N": res.N},
        "tau": [tau[0], tau[1]],
        "beta": [0, 1],                              # constant (S1.2)
        "K": 1,                                      # constant
        "maxlen": rec["maxlen"],
        "rng": {"run_seed": run_seed, "turn": turn, "walk": 0,      # S15.8, field by field
                "key_sha256": stream.key_hex, "draws": stream.draws},
        "cut": {"fwd": cut_fwd, "bwd": cut_bwd},
        "rows": rows,
        "footprint": sum(1 for row in rows if row["depth"] == 1 and not row["first_fwd"]),  # S12.7
        "depth1_total": sum(1 for row in rows if row["depth"] == 1),                       # S12.7
        "X": {"seed": switches.min_switches(words, index, open_start=cut_bwd,
                                            open_end=cut_fwd)},     # S13.6: open at a cut end
        "whole_line": ledger.whole_line_flags(tabs, words),        # S12.8
        "H": (None if res.status == "no_voice"                     # S15.4, S7.9
              else estimator.H(voice.fwd, words, cut_fwd, cut_bwd)),
        "surface": {"fallbacks": [list(f) for f in fallbacks],
                    "from_heard": [list(f) for f in from_heard]},
        "tables_sha256": tables_hash,                # S15.3
        "events_before": n,
    }
    return json.dumps(again, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8") + b"\n"


def _c4_sessions(run, tally):
    """C4.4, C4.5, C4.7 and C4.9 to C4.13 on the records of D1 to D4, read from each
    session's ledger.jsonl. RAW is built from the corpus lines and, turn by turn, the
    partner:human lines learned before that turn (P4.5.3), by test code. Returns the counts
    of records per session and what C4 records about them."""
    counts, rec_ev = {}, {"whole_line self true": 0, "no_voice records": 0,
                          "records by reason": {}, "S15.6 records recomputed": 0}
    for name in C4_SESSIONS:
        s = _session(run, name)
        built = run.corpus(s["corpus"])
        raw = rawindex.Raw(_with_ids([(item[1], item[0]) for item in built["items"]]))
        raw_cls = raw.classes["seed"]
        rc = rawcounts.RawCounts(raw_cls)           # the seed class: a session adds no seed line
        seed_lines = set(raw_cls.lines.values())
        heard = set(raw.classes["partner:human"].lines.values())
        n_learned, df = raw.N, dict(raw.df)
        said = set()
        events = LineLog(s["path"]).events()        # read afresh from disk
        lines = _ledger_lines(s["ledger"])
        replay, applied = tables.Replayer(), 0
        counts[name] = len(lines)
        for k, (text, cls, _session_name, _turn) in enumerate(s["script"]):
            where = [name, k]
            if k >= len(lines):
                for part in ("C4.4", "C4.5", "C4.7", "C4.9", "C4.10", "C4.11", "C4.12", "C4.13"):
                    tally.note(part, False, where + ["no record"])
                continue
            rec = json.loads(lines[k].decode("utf-8"))
            ok_rec = isinstance(rec, dict)
            view = _RecordView(rec)
            n = rec.get("events_before")
            reply_text = events[n].payload["text"] if isinstance(n, int) and n < len(events) else None
            # C4.9
            shape = _c4_9_shape(rec)
            # S15.5 (lead's ruling E2): the only floats are H.bits and H.bits_per_word, so
            # the floats inside H are counted too, those two left out
            h = rec.get("H")
            floats = _count_floats(dict(rec, H=None)) + (
                _count_floats({k: v for k, v in h.items() if k not in C4_9_H_FLOATS})
                if isinstance(h, dict) else _count_floats(h))
            s15_4 = (rec.get("status") != "no_voice"
                     or {key: rec[key] for key in _c4_s15_4(0)} == _c4_s15_4(n_learned))
            tally.note("C4.9", ok_rec and not shape and floats == 0 and s15_4
                       and rec["text"] == reply_text, where + shape)
            rec_ev["no_voice records"] += rec["status"] == "no_voice"
            reason = name + " " + rec["seed"]["reason"]
            rec_ev["records by reason"][reason] = rec_ev["records by reason"].get(reason, 0) + 1
            # C4.4, C4.5 against RAW of the corpus's seed lines
            tally.note("C4.4", _c4_support(rec["rows"], raw_cls), where)
            tally.note("C4.5", _c4_seed_row(view, rec["rows"], raw_cls), where)
            # C4.7 against RAW of the lines learned before this turn and the earlier replies
            words = tuple(rec["words"])
            want = {"seed": bool(words) and words in seed_lines,
                    "self": bool(words) and words in said,
                    "heard": bool(words) and words in heard}
            tally.note("C4.7", rec["whole_line"] == want, where)
            rec_ev["whole_line self true"] += want["self"]
            # C4.12: N and df from the lines learned before this turn (P4.5.3)
            tally.note("C4.12", rec["seed"]["N"] == n_learned and all(
                c[2] == df.get(c[0]) for c in rec["seed"]["candidates"]), where)
            # C4.10 and C4.11 on the tables replayed from the first events_before events
            while applied < n:
                replay.apply(events[applied])
                applied += 1
            digest = tables.tables_sha256(replay.tables)
            tally.note("C4.10", rec["tables_sha256"] == digest, where)
            tally.note("C4.11", _c4_recompute(replay.tables, events, rec, digest) == lines[k], where)
            rec_ev["S15.6 records recomputed"] += 1
            # C4.13: the record is tied to the stream
            turn = rec["rng"]["turn"]
            items13 = [rec["rng"]["run_seed"] == run.base + "|" + name,
                       turn == n - 1 == s["n_c"] + 2 * k,
                       rec["rng"]["walk"] == 0,
                       rec["rng"]["key_sha256"] == hashstream.HashStream(
                           rec["rng"]["run_seed"], str(turn) + "|0").key.hex(),
                       rec["rng"]["draws"] == len(rec["rows"])]
            if rec["status"] == "no_voice":
                items13.append(rec["rng"]["draws"] == 0)
            else:
                items13.append(_c3_9_replay(view, rc, rec["rng"]["run_seed"], turn, s["tau"]))
            tally.note("C4.13", all(items13), where + [i + 1 for i, ok in enumerate(items13) if not ok])
            # TRUE BY CONSTRUCTION (PREREG C4): a record survives json.loads(json.dumps(...))
            assert json.loads(json.dumps(rec)) == rec, "true by construction"
            # what the test side learns at this turn (S3.9, S16.3 step 5): the reply joins
            # the earlier replies; a partner:human line with a word is learned
            reply_words = rawindex.split(reply_text)[0] if reply_text is not None else ()
            if reply_words:
                said.add(reply_words)
            if cls == "partner:human":
                line_words = rawindex.split(text)[0]
                if line_words:
                    heard.add(line_words)
                    n_learned += 1
                    for w in set(line_words):
                        df[w] = df.get(w, 0) + 1
    return counts, rec_ev
C4_BITS_REL = 1e-9          # C4.8: bits within 1e-9 * max(1, bits) of REF
C4_BPW_TOL = 1e-12          # C4.8: bits_per_word == bits / terms within 1e-12
C4_SCOPES = {(False, False): "full", (True, False): "cut_fwd", (False, True): "cut_bwd",
             (True, True): "cut_both"}                    # S7.8, written out by test code
C4_1_CLAUSE = {  # PREREG C4.1 writes these out: (footprint, depth1_total)
    "tiny.ledgers.start_i_love_my_name_is_hal_tau_1": (1, 2),
    "tiny.ledgers.seed_name_i_love_my_name_is_hal_tau_1": (1, 2),
    "tiny.ledgers.seed_my_i_love_my_name_is_hal_tau_1": (1, 2),
    "tiny.ledgers.start_i_love_my_dog_tau_1": (0, 1)}
C4_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    "C4.fixtures: a compared fixture value that differs fails the check (ruling B1)",
    "C4.8: both H values (bits, bits_per_word) are Python floats (ruling D3)",
    "C4.7: the tables' `said` is empty for the W and WC walks (ruling D3)",
    "C4.1: the rebuilt seed rows of the mixed seed b equal the walked ones (ruling D3)",
    E4_LINE,
    "C4.9: the constants format, beta and K, the status set {ok, no_voice} and the inner keys "
    "of the object fields (seed, rng, cut, X, X.seed, whole_line, H, surface) are read into "
    "'exactly the fields of S15.2' (the lead's reading, ruling E4)"]
C4_GUARDS = ["inputs == C4_INPUTS: the FX6 ledgers, FX8 and FX9 reply items, b1 enumerations, "
             "W and WC walks and the records of D1 to D4 are those PREREG C4's inputs name"]
C4_TINY_LEDGERS = 9        # C4.1: the nine ledgers of tiny.ledgers
C4_INPUTS = {"FX6 ledgers": C4_TINY_LEDGERS, "FX8 and FX9 reply items": 11,
             "b1 enumerations": 64, "W walks": 12000, "WC walks": 2400,
             "D1 records": 225, "D2 records": 60, "D3 records": 30, "D4 records": 40}


def _c4_reply_items(groups):
    """The reply items of the groups C4 serves (FX6, FX8, FX9): [(name, corpus log, item)].
    The same list as C3's, without the seed_rule group, which C4 does not serve (P4.8.4)."""
    return [row for row in _c3_reply_items(groups) if not row[0].startswith("seed_rule.")]


def _z(words, cut_fwd, cut_bwd):
    """The scored sequence of S10.9, by test code."""
    return ([] if cut_bwd else [symbols.START]) + list(words) + ([] if cut_fwd else [symbols.END])


class _C4Tally:
    """Counts per part over the walks judged, with the first failures."""

    def __init__(self):
        self.n, self.ok, self.failed = {}, {}, []
        self.worst = {"C4.8 bits": 0.0, "C4.8 bits_per_word": 0.0}
        self.flags = {}     # C4.7: how many replies are whole lines, per set and corpus

    def note(self, part, ok, where):
        self.n[part] = self.n.get(part, 0) + 1
        self.ok[part] = self.ok.get(part, 0) + bool(ok)
        if not ok and len(self.failed) < KEEP:
            self.failed.append([part] + list(where))

    def passed(self, part):
        return self.n.get(part, 0) > 0 and self.ok.get(part, 0) == self.n[part]


def _c4_shape(res, rows):
    """C4.3 on one walk: rows in the order of z, z[row.i] == row.sym, the number of rows,
    exactly one first_fwd row, and the draw of every row by S11.7, all by test code."""
    z = _z(res.words, res.cut_fwd, res.cut_bwd)
    seeded = res.seed_word is not None
    first = 0 if seeded else 1                      # a walk from START has no START row
    if [r["i"] for r in rows] != list(range(first, len(z))):
        return False
    if any(z[r["i"]] != r["sym"] for r in rows) or len(rows) != len(z) - first:
        return False
    if sum(1 for r in rows if r["first_fwd"] is True) != 1:
        return False
    if seeded:
        at = res.seed_pos - 1 + (0 if res.cut_bwd else 1)       # the seed's index in z
        before, seed_row, after = rows[:at], rows[at], rows[at + 1:]
        if seed_row["dir"] != "seed" or seed_row["draw"] != 0:
            return False
        want_fwd = list(range(1, 1 + len(after)))
        want_bwd = list(range(len(after) + len(before), len(after), -1))
    else:
        before, after = [], rows
        want_fwd, want_bwd = list(range(len(after))), []
    return ([r["dir"] for r in after] == ["fwd"] * len(after)
            and [r["dir"] for r in before] == ["bwd"] * len(before)
            and [r["draw"] for r in after] == want_fwd
            and [r["draw"] for r in before] == want_bwd
            and bool(after) and after[0]["first_fwd"] is True)


def _c4_support(rows, raw_cls):
    """C4.4 on the sampled rows of one walk, against RAW: depth 2 exactly when RAW shows the
    two-symbol context followed by the symbol; the support is every such place (or, at
    depth 1, every place the nearer context symbol is followed by it), as a list in learning
    order (S5.13), and is not empty."""
    for r in rows:
        if r["dir"] == "seed":
            continue
        ctx, sym, d = tuple(r["ctx"]), r["sym"], r["dir"]
        if d not in ("fwd", "bwd") or not ctx:
            return False
        window = raw_cls.windows[d].get(ctx + (sym,)) if len(ctx) == 2 else None
        if window:
            depth, want = 2, window
        else:
            depth, want = 1, raw_cls.pairs[d].get((ctx[-1], sym), [])
        if not want or r["depth"] != depth or r["support"] != [list(e) for e in want]:
            return False
    return True


def _c4_seed_row(res, rows, raw_cls):
    """C4.5 on one walk: a seed row exactly when there is a seed word, with depth 0, ctx [],
    p null, draw 0 and as support every position of the word in the seed lines per RAW, in
    log order."""
    seed_rows = [r for r in rows if r["dir"] == "seed"]
    if res.seed_word is None:
        return seed_rows == []
    if len(seed_rows) != 1:
        return False
    r = seed_rows[0]
    want = raw_cls.positions.get(res.seed_word, [])
    return (r["sym"] == res.seed_word and r["depth"] == 0 and r["ctx"] == [] and r["p"] is None
            and r["draw"] == 0 and bool(want) and r["support"] == [list(e) for e in want])


def _c4_rows(tally, tabs, res, tau, raw_cls, where):
    """C4.2 to C4.5 on one walk."""
    rows = res.rows
    tally.note("C4.2", rows == ledger.ledger_for_path(tabs, res.words, res.seed_pos, tau,
                                                       res.cut_fwd, res.cut_bwd), where)
    tally.note("C4.3", _c4_shape(res, rows), where)
    tally.note("C4.4", _c4_support(rows, raw_cls), where)
    tally.note("C4.5", _c4_seed_row(res, rows, raw_cls), where)


class _RefH:
    """C4.8's yardstick: the sum of -log2 of REF Tab.P over the symbols and contexts of
    S7.6 to S7.8, with REF's table built from the corpus's seed lines (fed the package's
    word tuples, P4.7.1). REF's value at each (symbol, context) is kept once it is asked,
    since REF's table does not change after it has learned."""

    def __init__(self, oracles, fed):
        self.oracles = oracles
        self.ref = oracles.ref_tab(fed)
        self.memo = {}

    def p(self, w, ctx):
        key = (w, ctx)
        if key not in self.memo:
            self.memo[key] = self.oracles.ref_P(self.ref, w, list(ctx))
        return self.memo[key]

    def bits(self, z, first):
        return sum(-math.log2(self.p(z[i], tuple(z[max(0, i - 2):i]))) for i in range(first, len(z)))


def _c4_h(tally, fwd, res, ref_h, where):
    """C4.8 on one reply: terms and scope from the cut flags; bits against REF; bits per
    word against bits / terms."""
    got = estimator.H(fwd, res.words, res.cut_fwd, res.cut_bwd)
    z = _z(res.words, res.cut_fwd, res.cut_bwd)
    first = 0 if res.cut_bwd else 1                  # START is never predicted
    want = ref_h.bits(z, first)
    ok = (got["terms"] == len(z) - first and got["scope"] == C4_SCOPES[(res.cut_fwd, res.cut_bwd)]
          and isinstance(got["bits"], float) and isinstance(got["bits_per_word"], float))
    gap = abs(got["bits"] - want) if isinstance(got["bits"], float) else math.inf
    gap_bpw = (abs(got["bits_per_word"] - got["bits"] / got["terms"])
               if ok and got["terms"] else math.inf)
    tally.worst["C4.8 bits"] = max(tally.worst["C4.8 bits"], gap)
    tally.worst["C4.8 bits_per_word"] = max(tally.worst["C4.8 bits_per_word"], gap_bpw)
    tally.note("C4.8", ok and gap <= C4_BITS_REL * max(1.0, want) and gap_bpw <= C4_BPW_TOL, where)


def _c4_walk_sets(run, tabs_of, oracles, tally, sets=C3_SETS):
    """C4 on the walk sets W and WC (P4.6.1, P4.6.2): the same walks as C3 (c), with the
    same streams. C4.2 to C4.8 per reply. Returns the counts of walks."""
    cues = corpus.load_cues().texts()
    walks = {}
    for name in ("S", "Q"):
        built = run.corpus(name)
        lines = _with_ids([(item[1], item[0]) for item in built["items"]])
        raw = rawindex.Raw(lines)
        raw_cls = raw.classes["seed"]
        seed_lines = set(raw_cls.lines.values())
        heard_lines = set(raw.classes["partner:human"].lines.values())
        fed = [(lid, _intake.intake(text).words) for lid, cls, text in lines if cls == "seed"]
        ref_h = _RefH(oracles, [(lid, words) for lid, words in fed if words])
        tabs = tabs_of[name]
        fwd = tabs.by_class["seed"].fwd
        for set_name, count, maxlen in sets:
            for tau in TAU_GRID:
                for mode in SEED_MODES:
                    run_seed = "|".join((run.base, set_name, name, _tau_text(tau), mode))
                    for i in range(count):
                        key = set_name + " " + name
                        walks[key] = walks.get(key, 0) + 1
                        chooser = rng.StreamChooser(rng.Stream.for_walk(run_seed, i, 0))
                        res = walk.walk(tabs, _intake.intake(cues[i]).words, tau=tau,
                                        seed_mode=mode, maxlen=maxlen, chooser=chooser)
                        where = [key, _tau_text(tau), mode, i]
                        _c4_rows(tally, tabs, res, tau, raw_cls, where)
                        if tau == (0, 1):                                    # C4.6
                            tally.note("C4.6", ledger.footprint(res.rows) == 0 == _footprint(res.rows)
                                       and ledger.depth1_total(res.rows) == 1, where)
                        words = tuple(res.words)                             # C4.7
                        want = {"seed": bool(words) and words in seed_lines, "self": False,
                                "heard": bool(words) and words in heard_lines}
                        tally.note("C4.7", ledger.whole_line_flags(tabs, words) == want
                                   and not tabs.said, where)
                        for flag in ("seed", "heard"):
                            if want[flag]:
                                count_key = "%s %s true" % (key, flag)
                                tally.flags[count_key] = tally.flags.get(count_key, 0) + 1
                        _c4_h(tally, fwd, res, ref_h, where)                 # C4.8
    return walks


def _c4_b1(run, groups, tally):
    """C4.2 to C4.5 on every leaf of the enumerations (b1) of C3. Returns (enumerations,
    leaves)."""
    folder = run.new_dir("c4_b1")
    enumerations = leaves_seen = 0
    for name, log, rows, _settings in _c3_b1_cases(groups):
        lines = _lines_of(log)
        path, _live = _small_log(folder, name.replace(".", "_"), lines)
        tabs = _replay(path)
        raw_cls = rawindex.Raw(_with_ids(lines)).classes["seed"]
        for row in rows:
            tau = tuple(row["tau"])
            for res, _mass, _choices, _calls in _c3_enum(tabs, row["seed"], tau, row["maxlen"]):
                _c4_rows(tally, tabs, res, tau, raw_cls,
                         [name, row["seed"], _tau_text(tau), row["maxlen"], list(res.words)])
                leaves_seen += 1
            enumerations += 1
    return enumerations, leaves_seen


def _c4_h_item(fwd, item):
    """The H values of a reply item against estimator.H and the exact P of each predicted
    symbol (C4.fixtures). Returns the names of the values that differ."""
    want = item["H"]
    cut_fwd, cut_bwd = item["cut"]["fwd"], item["cut"]["bwd"]
    got = estimator.H(fwd, tuple(item["words"]), cut_fwd, cut_bwd)
    z = _z(item["words"], cut_fwd, cut_bwd)
    first = 0 if cut_bwd else 1
    predicted = [[z[i], z[max(0, i - 2):i],
                  _fs(estimator.P(fwd, z[i], z[max(0, i - 2):i], exact=True))]
                 for i in range(first, len(z))]
    wrong = [key for key in ("terms", "scope") if got[key] != want[key]]
    if abs(got["bits"] - want["bits"]) > C4_BITS_REL * max(1.0, abs(want["bits"])):
        wrong.append("bits")
    if abs(got["bits_per_word"] - want["bits_per_word"]) > C4_BPW_TOL:
        wrong.append("bits_per_word")
    if want["cut"] != item["cut"] or want["words"] != item["words"] or want["z"] != z:
        wrong.append("cut, words or z")
    if want["predicted"] != predicted:
        wrong.append("predicted")
    return ["H." + key for key in wrong]


def _c4_reply(tabs, name, item):
    """C4.1 on one reply item: the rows the walk writes on that path (found as exactly one
    leaf of the enumeration) and ledger_for_path of the path, both equal to the fixture rows,
    with footprint and depth1_total; then the item's other values C4 compares (whole_line, H).
    Returns (C4.1 values that differ, other fixture values that differ)."""
    seed, tau, maxlen = item["seed_word"], tuple(item["tau"]), item["maxlen"]
    words = tuple(item["words"])
    cut_fwd, cut_bwd = item["cut"]["fwd"], item["cut"]["bwd"]
    hits = [res for res, _m, _c, _k in _c3_enum(tabs, seed, tau, maxlen)
            if tuple(res.words) == words and res.seed_pos == item["seed_pos"]
            and (res.cut_fwd, res.cut_bwd) == (cut_fwd, cut_bwd)]
    c4_1 = []
    if len(hits) != 1:
        c4_1.append("the path is not exactly one leaf of the walk")
        walked = None
    else:
        walked = hits[0].rows
    rebuilt = ledger.ledger_for_path(tabs, words, item["seed_pos"], tau, cut_fwd, cut_bwd)
    if walked != item["rows"]:
        c4_1.append("rows the walk wrote")
    if rebuilt != item["rows"]:
        c4_1.append("rows of ledger_for_path")
    for rows, label in ((walked or [], "walk"), (rebuilt, "ledger_for_path")):
        if ledger.footprint(rows) != item["footprint"]:
            c4_1.append("footprint (%s)" % label)
        if ledger.depth1_total(rows) != item["depth1_total"]:
            c4_1.append("depth1_total (%s)" % label)
    if name in C4_1_CLAUSE and C4_1_CLAUSE[name] != (ledger.footprint(rebuilt),
                                                     ledger.depth1_total(rebuilt)):
        c4_1.append("the footprint and depth1_total C4.1 writes out")
    other = []
    if ledger.whole_line_flags(tabs, words) != item["whole_line"]:
        other.append("whole_line")
    other += _c4_h_item(tabs.by_class["seed"].fwd, item)
    return c4_1, other


def _c4_fixtures(run, groups):
    """C4.1 on FX6, FX8 and FX9, and the other values of the items C4 serves (C4.fixtures).
    Returns (C4.1 values that differ, other values that differ, counts, items compared)."""
    folder = run.new_dir("c4_replies")
    c4_1, other, tabs_of = [], [], {}
    counts = {"FX6 ledgers": 0, "FX8 and FX9 reply items": 0}
    for number, (name, log, item) in enumerate(_c4_reply_items(groups)):
        key = json.dumps(log)
        if key not in tabs_of:
            path, _live = _small_log(folder, "corpus_%02d" % number, _lines_of(log))
            tabs_of[key] = _replay(path)
        differ, rest = _c4_reply(tabs_of[key], name, item)
        c4_1 += [name + ": " + value for value in differ]
        other += [name + ": " + value for value in rest]
        counts["FX6 ledgers" if name.startswith("tiny.") else "FX8 and FX9 reply items"] += 1
    missing = sorted(set(C4_1_CLAUSE) - {name for name, _l, _i in _c4_reply_items(groups)})
    c4_1 += ["C4.1 names %s, which is not a reply item" % name for name in missing]

    # the mixed example (FX8): the seed row of b, the two corpora and the flags
    m = groups["mixed"]["items"]
    path, _live = _small_log(folder, "mixed", _lines_of(m["corpus"]["log"]))
    mixed = _replay(path)
    want = m["seed_b_voice_positions"]["support"]
    seen = 0
    for tau in TAU_GRID:
        for res, _m2, _c, _k in _c3_enum(mixed, "b", tau, 40):
            seed_rows = [r for r in res.rows if r["dir"] == "seed"]
            rebuilt = ledger.ledger_for_path(mixed, res.words, res.seed_pos, tau,
                                             res.cut_fwd, res.cut_bwd)
            if (len(seed_rows) != 1 or seed_rows[0]["support"] != want
                    or [r for r in rebuilt if r["dir"] == "seed"] != seed_rows):
                c4_1.append("mixed.seed_b_voice_positions tau %s" % _tau_text(tau))
            seen += 1
    if not seen:
        c4_1.append("mixed.seed_b_voice_positions: no walk with seed b")
    other += ["mixed.corpus: " + key for key in _table_literals(mixed, m["corpus"])]
    same = m["same_line_in_two_classes"]
    path, _live = _small_log(folder, "mixed_same_line", _lines_of(same["corpus"]["log"]))
    same_tabs = _replay(path)
    other += ["mixed.same_line_in_two_classes.corpus: " + key
              for key in _table_literals(same_tabs, same["corpus"])]
    words = tuple(same["X_over_seed_only"]["words"])
    if ledger.whole_line_flags(same_tabs, words) != same["whole_line"]:
        other.append("mixed.same_line_in_two_classes: whole_line")
    note_read = bool(m["out_of_scope_note"]["text"])
    items = {
        "tiny": ["ledgers"],
        "overlap": ["a_b_c_d_y_tau_0", "a_b_c_d_y_tau_1"],
        "mixed": ["corpus", "same_line_in_two_classes", "seed_b_voice_positions"]
                 + (["out_of_scope_note"] if note_read else []),
        "guard_cuts": ["a_b_a_tau_1_maxlen_4", "line_of_exactly_maxlen_words",
                       "seed_d_maxlen_2", "start_maxlen_4"],
        "edge_cases": ["a_b_c_e_equals_a_heard_line", "a_c_jump_within_one_line",
                       "b_c_boundary_switches"]}
    return c4_1, other, counts, items


def c4(run):
    """C4: the ledger and the record (PREREG C4; BUILD_SPEC S12, S7.6 to S7.8, S15). Built in
    full: C4.1 to C4.13, on FX6, FX8, FX9, the (b1) leaves, W, WC and the records of the
    scripted sessions D1 to D4."""
    fx = fixtures()
    groups = fx["groups"]
    oracles = oracle_load.load()
    if not oracles.ref_output_ok:    # P4.7.2: C4.8 uses REF
        return _check(False, check="C4", base=run.base, reason=oracle_load.OUTPUT_DIFFERS)
    for name in ("S", "Q"):
        run.corpus(name)             # built by the caller before any check (ruling B3)
    tabs_of = {name: _replay(run.corpus(name)["path"]) for name in ("S", "Q")}
    before = {name: tables.tables_sha256(tabs) for name, tabs in tabs_of.items()}

    c4_1, other, counts, items = _c4_fixtures(run, groups)
    tally = _C4Tally()
    enumerations, leaves = _c4_b1(run, groups, tally)
    walks = _c4_walk_sets(run, tabs_of, oracles, tally)
    records, rec_ev = _c4_sessions(run, tally)
    unchanged = all(tables.tables_sha256(tabs_of[name]) == before[name] for name in before)

    parts = {"C4.1": not c4_1}
    for part in C4_PARTS[1:]:
        parts[part] = tally.passed(part)
    parts["C4.fixtures"] = not other    # ruling B1: a compared fixture value that differs fails
    partly = {part: {"built_half_passes": tally.passed(part), "waiting": why}
              for part, why in C4_PARTLY.items()}
    inputs = dict(counts, **{"b1 enumerations": enumerations,
                             "W walks": sum(v for k, v in walks.items() if k.startswith("W ")),
                             "WC walks": sum(v for k, v in walks.items() if k.startswith("WC "))})
    inputs.update({name + " records": records[name] for name in C4_SESSIONS})
    return _check(
        all(parts.values()) and all(p["built_half_passes"] for p in partly.values())
        and inputs == C4_INPUTS and not C4_WAITING and not C4_PARTLY,
        check="C4",
        base=run.base,
        parts=parts,
        partly=partly,
        waiting=list(C4_WAITING),
        inputs=inputs,
        inputs_as_registered=inputs == C4_INPUTS,
        evidence={"judged": tally.n, "passed": tally.ok, "failed": tally.failed,
                  "largest_difference": tally.worst, "b1 leaves": leaves, "walks": walks,
                  "whole-line replies (C4.7)": tally.flags,
                  "records of D1 to D4": rec_ev,
                  "C4.1 values that differ": c4_1,
                  "S and Q tables unchanged by the reads of C4 (S5.12)": unchanged},
        fixture_values_that_differ=other,
        fixture_items=items,
        fixture_values_left_to_other_checks={
            "reply items": ["X_seed, X_over_seed_and_heard (C5)", "surface (C7)",
                            "z, p_path, exact_prob, enumerations (C3)"],
            "mixed": ["X_over_seed_and_heard, X_over_seed_only (C5)"]},
        true_by_construction=["a record survives json.loads(json.dumps(...)) unchanged "
                              "(asserted on every record of D1 to D4, not evidence)"],
        input_fidelity_guards=C4_GUARDS,
        readings={"C4.11": C4_11_READING},
        lead_added_conditions=C4_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- C5
C5_PARTS = ("C5.1", "C5.2", "C5.3", "C5.4", "C5.5", "C5.6", "C5.7", "C5.8")
C5_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    "C5.fixtures: a compared fixture value that differs fails the check (ruling B1)",
    E4_LINE]
C5_GUARDS = ["inputs == C5_INPUTS: the FX7 cases, GEN corpora, walked replies, string "
             "measurements and the W and WC replies are those PREREG C5's inputs name"]
C5_SEED, C5_BOTH = ("seed",), ("seed", "partner:human")      # the two source sets of C5
C5_SOURCE_SET_TEXT = {C5_SEED: "seed lines only", C5_BOTH: "seed and partner:human lines"}
C5_SETTINGS = ((False, False), (False, True), (True, False), (True, True))  # (open_start, open_end)
C5_CUTS_LONGEST = 12       # C5.7: CUTS runs on W and WC only where z has at most 12 symbols
C5_EMPTY_SET_CASE = "any_reply_empty_source_set"   # the tiny.X case measured over no line
C5_EXTRAS = {  # PREREG C5 inputs as the clause writes them; generators.c5_extras holds them too
    "walked_replies_per_corpus": 20, "walk_maxlen": 6, "arbitrary_strings_per_corpus": 20,
    "arbitrary_length": [0, 6], "unknown_symbol": "zz", "literal_enumeration_cap": 20000}
C5_INPUTS = {"FX7 cases": 10, "GEN corpora": 300, "walked replies": 6000,
             "string measurements": 48000, "W replies": 12000, "WC replies": 2400}
C5_6_ITEMS = ("1 runs join to z, X + 1 of them", "2 holders by direct search",
              "3 X = 0 exactly for a whole line (ends closed)", "4 unattested windows <= 2X")


def _c5_index(tabs, classes, reverse=False):
    """The package's SourceIndex over the learned lines of `classes`, taken from the tables
    (S13.2: the record uses by_class["seed"].lines). With `reverse`, the same lines are given
    to SourceIndex in the reverse order (C5.8)."""
    rows = [(lid, words, cls) for cls in classes
            for lid, words in tabs.by_class[cls].lines.items()]
    if reverse:
        rows.reverse()
    return switches.SourceIndex({lid: words for lid, words, _cls in rows},
                                {lid: cls for lid, _words, cls in rows})


def _c5_sources(raw, classes, longest=None):
    """The same source set by test code: the lines of RAW (P4.5), never the tables."""
    return brute.Sources([(lid, cls, words) for cls in classes
                          for lid, words in raw.classes[cls].lines.items()], longest)


class _C5Tally:
    """Counts per part over the cases judged, the first failures, and the read-outs."""

    def __init__(self):
        self.n, self.ok, self.failed, self.counts = {}, {}, [], {}

    def note(self, part, ok, where):
        self.n[part] = self.n.get(part, 0) + 1
        self.ok[part] = self.ok.get(part, 0) + bool(ok)
        if not ok and len(self.failed) < KEEP:
            self.failed.append([part] + list(where))

    def count(self, key, by=1):
        self.counts[key] = self.counts.get(key, 0) + by

    def passed(self, part):
        return self.n.get(part, 0) > 0 and self.ok.get(part, 0) == self.n[part]


def _c5_value_holders(res):
    """What C5.8 compares: the value and the sorted holders of every run."""
    return res["value"], [run["holders"] for run in res["runs"]]


def _c5_6(tally, words, open_start, open_end, got, src, where):
    """C5.6 1 to 4 on one defined result, by test code (tests/brute.py on RAW lines)."""
    z = list(brute.scored(words, open_start, open_end))
    runs, x = got["runs"], got["value"]
    items = {
        C5_6_ITEMS[0]: ([s for run in runs for s in run["symbols"]] == z
                        and len(runs) == x + 1 and all(run["symbols"] for run in runs)),
        C5_6_ITEMS[1]: all(run["holders"] == brute.holders(run["symbols"], src) for run in runs),
        C5_6_ITEMS[2]: (open_start or open_end) or (x == 0) == brute.whole_line(words, src),
        C5_6_ITEMS[3]: brute.unattested_windows(z, src) <= 2 * x,
    }
    for item, ok in items.items():
        if not ok:
            tally.count("C5.6 failed: " + item)
    tally.note("C5.6", all(items.values()), where)


def _c5_judge(tally, words, open_start, open_end, index, rev, src, where):
    """C5.5, C5.6 and C5.8 on one measurement. Returns the package's result."""
    got = switches.min_switches(words, index, open_start, open_end)
    again = switches.min_switches(words, rev, open_start, open_end)
    tally.note("C5.8", _c5_value_holders(got) == _c5_value_holders(again), where)
    reason, missing = brute.domain(words, src, open_start, open_end)
    tally.note("C5.5", got["defined"] is (reason is None) and got["reason"] == reason
               and got["missing"] == missing and (got["value"] is None) is (reason is not None)
               and (got["defined"] or got["runs"] == []), where)
    if got["defined"]:
        _c5_6(tally, words, open_start, open_end, got, src, where)
    return got


def _c5_random_case(tally, oracles, case, where):
    """C5.2 to C5.6 and C5.8 on one case of the random set. `case` is (words, open_start,
    open_end, package index, reversed index, test-side sources, CHK index, REF occurrences)."""
    words, open_start, open_end, index, rev, src, chk, occ = case
    got = _c5_judge(tally, words, open_start, open_end, index, rev, src, where)
    value = got["value"] if got["defined"] else None
    c = brute.cuts(words, src, open_start, open_end)
    p = brute.path(words, src, open_start, open_end)
    tally.note("C5.2", value == c and value == p and (c is None) is (not got["defined"]), where)
    a = brute.assign(words, src, open_start, open_end)
    tally.count("random cases")
    if a != brute.SKIPPED:
        tally.count("ASSIGN ran")
        tally.note("C5.3", value == a, where)
    reason, _missing = brute.domain(words, src, open_start, open_end)
    if not open_start and not open_end and reason is None:       # C5.4: closed, every word held
        chk_value = oracles.core.X_brute_cuts(list(words), chk)
        ref_value = oracles.ref.min_switches_dp(list(words), occ)
        tally.note("C5.4", value == chk_value and value == ref_value, where)


def _c5_oracle_sets(oracles, src):
    """CHK's SrcIndex and REF's occurrence index of a test-side source set, both fed the
    RAW word tuples (P4.7.1)."""
    chk = oracles.core.SrcIndex([(lid, cls, list(seq)) for lid, cls, seq in src.seqs])
    occ = oracles.ref.occ_index({lid: list(words) for lid, _cls, words in src.lines})
    return chk, occ


def _c5_random(run, oracles, rule, extras, tally, corpora):
    """C5 inputs: GEN(c5, j). Per corpus, the walked replies (source set: the seed lines,
    open ends = the cut flags) and the arbitrary strings (two source sets, four settings)."""
    folder = run.new_dir("c5_random")
    counts = {"GEN corpora": 0, "walked replies": 0, "string measurements": 0}
    for j in corpora:
        lines = gen.gen(run.base, "c5", j, rule)
        path, _live = _small_log(folder, "gen_c5_%03d" % j, lines)
        tabs = _replay(path)
        raw = rawindex.Raw(_with_ids(lines))
        sets = {}
        for classes in (C5_SEED, C5_BOTH):
            src = _c5_sources(raw, classes)
            chk, occ = _c5_oracle_sets(oracles, src)
            sets[classes] = (_c5_index(tabs, classes), _c5_index(tabs, classes, reverse=True),
                             src, chk, occ)
        index, rev, src, chk, occ = sets[C5_SEED]
        run_seed = run.base + "|C5|" + str(j)
        for n in range(extras["walked_replies_per_corpus"]):
            tau, mode = TAU_GRID[n % 3], SEED_MODES[n % 2]     # input_word when n is even
            partner = _intake.intake(lines[n % len(lines)][1]).words
            chooser = rng.StreamChooser(rng.Stream.for_walk(run_seed, n, 0))
            res = walk.walk(tabs, partner, tau=tau, seed_mode=mode,
                            maxlen=extras["walk_maxlen"], chooser=chooser)
            _c5_random_case(tally, oracles, (res.words, res.cut_bwd, res.cut_fwd, index, rev,
                                             src, chk, occ),
                            ["GEN c5 %d" % j, "walk", n, list(res.words), res.cut_bwd, res.cut_fwd])
            counts["walked replies"] += 1
        st = gentext.labelled(run.base, "c5|str|" + str(j))
        vocab = sorted({w for cls in C5_BOTH for ws in raw.classes[cls].lines.values() for w in ws})
        alphabet = vocab + [extras["unknown_symbol"]]
        low, high = extras["arbitrary_length"]
        for k in range(extras["arbitrary_strings_per_corpus"]):
            length = low + st.below(high - low + 1)
            words = tuple(gentext.pick(st, alphabet) for _ in range(length))
            for classes in (C5_SEED, C5_BOTH):
                index_s, rev_s, src_s, chk_s, occ_s = sets[classes]
                for open_start, open_end in C5_SETTINGS:
                    _c5_random_case(tally, oracles, (words, open_start, open_end, index_s, rev_s,
                                                     src_s, chk_s, occ_s),
                                    ["GEN c5 %d" % j, "string", k, list(words),
                                     " and ".join(classes), open_start, open_end])
                    counts["string measurements"] += 1
        counts["GEN corpora"] += 1
    return counts


def _c5_walk_sets(run, tabs_of, tally, sets=C3_SETS):
    """C5.5 to C5.8 on the walk sets W and WC (P4.6.1, P4.6.2): the same walks as C3 (c),
    with the same streams; X over the seed lines with the open ends of S13.6. PATH on every
    reply; CUTS where z has at most 12 symbols. Returns (walks, CUTS coverage)."""
    cues = corpus.load_cues().texts()
    walks, coverage = {}, {}
    for name in ("S", "Q"):
        built = run.corpus(name)
        raw = rawindex.Raw(_with_ids([(item[1], item[0]) for item in built["items"]]))
        src = _c5_sources(raw, C5_SEED, longest=C5_CUTS_LONGEST)
        tabs = tabs_of[name]
        index, rev = _c5_index(tabs, C5_SEED), _c5_index(tabs, C5_SEED, reverse=True)
        for set_name, count, maxlen in sets:
            key = set_name + " " + name
            for side in (" z <= 12", " z > 12"):
                coverage.setdefault(key + side, 0)
            for tau in TAU_GRID:
                for mode in SEED_MODES:
                    run_seed = "|".join((run.base, set_name, name, _tau_text(tau), mode))
                    for i in range(count):
                        walks[key] = walks.get(key, 0) + 1
                        chooser = rng.StreamChooser(rng.Stream.for_walk(run_seed, i, 0))
                        res = walk.walk(tabs, _intake.intake(cues[i]).words, tau=tau,
                                        seed_mode=mode, maxlen=maxlen, chooser=chooser)
                        where = [key, _tau_text(tau), mode, i]
                        got = _c5_judge(tally, res.words, res.cut_bwd, res.cut_fwd,
                                        index, rev, src, where)
                        ok = got["defined"] and got["value"] == brute.path(
                            res.words, src, res.cut_bwd, res.cut_fwd)
                        if len(brute.scored(res.words, res.cut_bwd, res.cut_fwd)) <= C5_CUTS_LONGEST:
                            coverage[key + " z <= 12"] += 1
                            ok = ok and got["value"] == brute.cuts(res.words, src, res.cut_bwd,
                                                                   res.cut_fwd)
                        else:
                            coverage[key + " z > 12"] += 1
                        tally.note("C5.7", ok, where)
    return walks, coverage


def _c5_x_objects(groups):
    """Every X object of the groups C5 serves: [(name, corpus log, source classes, object,
    cut flags of its reply item or None, the part it counts toward)]. FX7, FX8 and FX9 count
    toward C5.1; the X of the FX6 ledgers (group tiny) toward C5.fixtures."""
    t, o, m = groups["tiny"]["items"], groups["overlap"]["items"], groups["mixed"]["items"]
    g, e = groups["guard_cuts"]["items"], groups["edge_cases"]["items"]
    out = [("tiny.X.cases." + key, t["corpus"]["log"], () if key == C5_EMPTY_SET_CASE else C5_SEED,
            case, None, "C5.1") for key, case in sorted(t["X"]["cases"].items())]
    out += [("tiny.ledgers.replies.%s.X_seed" % key, t["corpus"]["log"], C5_SEED, item["X_seed"],
             item["cut"], "C5.fixtures") for key, item in sorted(t["ledgers"]["replies"].items())]
    out += [("overlap.%s.X_seed" % key, o["corpus"]["log"], C5_SEED, o[key]["X_seed"],
             o[key]["cut"], "C5.1") for key in ("a_b_c_d_y_tau_0", "a_b_c_d_y_tau_1")]
    same = m["same_line_in_two_classes"]
    for label, log, holder in (("mixed", m["corpus"]["log"], m),
                               ("mixed.same_line_in_two_classes", same["corpus"]["log"], same)):
        out += [(label + ".X_over_seed_only", log, C5_SEED, holder["X_over_seed_only"], None, "C5.1"),
                (label + ".X_over_seed_and_heard", log, C5_BOTH, holder["X_over_seed_and_heard"],
                 None, "C5.1")]
    a_to_g, a_b_a = g["line_a_to_g"]["corpus"]["log"], g["line_a_b_a"]["corpus"]["log"]
    out += [("guard_cuts.start_maxlen_4.X_seed", a_to_g, C5_SEED, g["start_maxlen_4"]["X_seed"],
             g["start_maxlen_4"]["cut"], "C5.1"),
            ("guard_cuts.seed_d_maxlen_2.X_seed", a_to_g, C5_SEED, g["seed_d_maxlen_2"]["X_seed"],
             g["seed_d_maxlen_2"]["cut"], "C5.1"),
            ("guard_cuts.line_of_exactly_maxlen_words.X_seed",
             g["line_of_exactly_maxlen_words"]["corpus"]["log"], C5_SEED,
             g["line_of_exactly_maxlen_words"]["X_seed"], g["line_of_exactly_maxlen_words"]["cut"],
             "C5.1")]
    out += [("guard_cuts.a_b_a_tau_1_maxlen_4.%s.X_seed" % key, a_b_a, C5_SEED,
             g["a_b_a_tau_1_maxlen_4"][key]["X_seed"], g["a_b_a_tau_1_maxlen_4"][key]["cut"], "C5.1")
            for key in ("a", "a_b_a", "a_b_a_b_cut")]
    for key in ("a_b_c_e_equals_a_heard_line", "a_c_jump_within_one_line", "b_c_boundary_switches"):
        out.append(("edge_cases.%s.X_seed" % key, e[key]["corpus"]["log"], C5_SEED,
                    e[key]["X_seed"], e[key]["cut"], "C5.1"))
    item = e["a_b_c_e_equals_a_heard_line"]
    out.append(("edge_cases.a_b_c_e_equals_a_heard_line.X_over_seed_and_heard",
                item["corpus"]["log"], C5_BOTH, item["X_over_seed_and_heard"], item["cut"], "C5.1"))
    return out


def _c5_x_object(tabs, raw, classes, obj, cut):
    """One X object against the package (result, closed_value) and against the two exact
    searches on RAW lines (exact_searches). Returns the names of the values that differ."""
    words = tuple(obj["words"])
    if cut is not None:                   # S13.6: open_start = cut_bwd, open_end = cut_fwd
        open_start, open_end = cut["bwd"], cut["fwd"]
    else:
        open_start, open_end = obj["result"]["open_start"], obj["result"]["open_end"]
    index = _c5_index(tabs, classes)
    src = _c5_sources(raw, classes)
    wrong = []
    if switches.min_switches(words, index, open_start, open_end) != obj["result"]:
        wrong.append("result")
    if "exact_searches" in obj and obj["exact_searches"] != {
            "cut_subsets": brute.cuts(words, src, open_start, open_end),
            "best_path": brute.path(words, src, open_start, open_end)}:
        wrong.append("exact_searches")
    if "closed_value" in obj and switches.min_switches(words, index)["value"] != obj["closed_value"]:
        wrong.append("closed_value")
    if "source_set" in obj and obj["source_set"] != C5_SOURCE_SET_TEXT.get(classes):
        wrong.append("source_set")
    return wrong


def _c5_1_clause(tabs_for, groups):
    """The values C5.1 writes out itself, each measured here with its own ends. Returns the
    names of those that fail."""
    t, m, g = groups["tiny"]["items"], groups["mixed"]["items"], groups["guard_cuts"]["items"]
    same = m["same_line_in_two_classes"]

    def x(log, classes, words, open_start=False, open_end=False):
        return switches.min_switches(tuple(words.split()), _c5_index(tabs_for(log), classes),
                                     open_start, open_end)

    def value(res):
        return res["value"] if res["defined"] else ("undefined", res["reason"], res["missing"])
    tiny = t["corpus"]["log"]
    over_seed = x(same["corpus"]["log"], C5_SEED, "a b c")
    over_both = x(same["corpus"]["log"], C5_BOTH, "a b c")
    ids = sorted(lid for lid, _cls, _text in same["corpus"]["log"])
    flags = ledger.whole_line_flags(tabs_for(same["corpus"]["log"]), ("a", "b", "c"))
    want = {
        "i love my: 1 closed": value(x(tiny, C5_SEED, "i love my")) == 1,
        "i love my: 0 with the forward end open": value(x(tiny, C5_SEED, "i love my", False, True)) == 0,
        "i love zebra: undefined, missing [zebra]":
            value(x(tiny, C5_SEED, "i love zebra")) == ("undefined", "missing_symbols", ["zebra"]),
        "no word, both ends closed: 1": value(x(tiny, C5_SEED, "")) == 1,
        "no word, both ends open: undefined (empty_sequence)":
            value(x(tiny, C5_SEED, "", True, True)) == ("undefined", "empty_sequence", []),
        "an empty source set: undefined (empty_source_set)":
            value(x(tiny, (), "i love my dog")) == ("undefined", "empty_source_set", []),
        "mixed: undefined over the seed line alone":
            value(x(m["corpus"]["log"], C5_SEED, "a b c")) == ("undefined", "missing_symbols", ["c"]),
        "mixed: 1 over both classes": value(x(m["corpus"]["log"], C5_BOTH, "a b c")) == 1,
        "a b c d cut forward: 0": (
            value(x(g["line_a_to_g"]["corpus"]["log"], C5_SEED, "a b c d", False, True)) == 0
            and value(x(g["line_of_exactly_maxlen_words"]["corpus"]["log"], C5_SEED, "a b c d",
                        False, True)) == 0),
        "b c d e f cut at both ends: 0":
            value(x(g["line_a_to_g"]["corpus"]["log"], C5_SEED, "b c d e f", True, True)) == 0,
        "the cut reply a b a b: 1":
            value(x(g["line_a_b_a"]["corpus"]["log"], C5_SEED, "a b a b", False, True)) == 1,
        "a b c in two classes: 0 over the seed line, one holder":
            value(over_seed) == 0 and len(over_seed["runs"]) == 1
            and len(over_seed["runs"][0]["holders"]) == 1,
        "a b c in two classes: 0 over both, both lines holders":
            value(over_both) == 0 and len(over_both["runs"]) == 1
            and sorted(h[0] for h in over_both["runs"][0]["holders"]) == ids and len(ids) == 2,
        "a b c in two classes: whole_line.seed and whole_line.heard true":
            flags["seed"] is True and flags["heard"] is True,
    }
    return [name for name, ok in want.items() if not ok]


def _c5_pointer(groups, item):
    """A pointer item (edge_cases.empty_reply, edge_cases.unknown_word) names a tiny.X case;
    it is compared through that case (P4.8.3). True when the case it names exists."""
    head = "groups.tiny.items.X.cases."
    text = item.get("see", "")
    if not text.startswith(head):
        return False
    return text[len(head):].split(" ")[0] in groups["tiny"]["items"]["X"]["cases"]


def _c5_fixtures(run, groups):
    """C5.1 and C5.fixtures: every X object and every enumeration outcome's X of the groups
    C5 serves, the values C5.1 writes out, the pointers and generators.c5_extras. Returns
    (C5.1 values that differ, other values that differ, evidence)."""
    folder = run.new_dir("c5_fixtures")
    cache = {}

    def tabs_raw(log):
        key = json.dumps(log)
        if key not in cache:
            lines = _lines_of(log)
            path, _live = _small_log(folder, "corpus_%02d" % len(cache), lines)
            cache[key] = (_replay(path), rawindex.Raw(_with_ids(lines)))
        return cache[key]

    c5_1, other, counted = [], [], {"X objects": 0, "enumeration outcomes": 0, "FX7 cases": 0}
    for name, log, classes, obj, cut, part in _c5_x_objects(groups):
        tabs, raw = tabs_raw(log)
        differ = [name + ": " + key for key in _c5_x_object(tabs, raw, classes, obj, cut)]
        (c5_1 if part == "C5.1" else other).extend(differ)
        counted["X objects"] += 1
        counted["FX7 cases"] += name.startswith("tiny.X.cases.")
    for name, log, rows, _settings in _c3_b1_cases(groups):
        tabs, _raw = tabs_raw(log)
        index = _c5_index(tabs, C5_SEED)
        part = "C5.fixtures" if name.startswith(("tiny.", "generators.")) else "C5.1"
        for row in rows:
            for outcome in row["outcomes"]:
                got = switches.min_switches(tuple(outcome["words"]), index,
                                            outcome["cut_bwd"], outcome["cut_fwd"])
                counted["enumeration outcomes"] += 1
                if not got["defined"] or got["value"] != outcome["X"]:
                    (c5_1 if part == "C5.1" else other).append(
                        "%s seed %s tau %s maxlen %d: X of %s" % (
                            name, row["seed"], _tau_text(tuple(row["tau"])), row["maxlen"],
                            " ".join(outcome["words"]) or "(no word)"))
    clause = _c5_1_clause(lambda log: tabs_raw(log)[0], groups)
    c5_1 += ["C5.1 writes out: " + text for text in clause]
    e = groups["edge_cases"]["items"]
    for key in ("empty_reply", "unknown_word"):
        if not _c5_pointer(groups, e[key]):
            other.append("edge_cases.%s: the case it points to" % key)
    extras = groups["generators"]["items"]["c5_extras"]
    other += ["generators.c5_extras: %s differs from PREREG C5" % key
              for key, want in sorted(C5_EXTRAS.items()) if extras.get(key) != want]
    items = {
        "tiny": ["X", "enumerations", "ledgers"],
        "overlap": ["a_b_c_d_y_tau_0", "a_b_c_d_y_tau_1", "start_walks"],
        "mixed": ["X_over_seed_and_heard", "X_over_seed_only", "same_line_in_two_classes"],
        "guard_cuts": ["a_b_a_maxlen_3_all_starts", "a_b_a_tau_1_maxlen_4",
                       "line_of_exactly_maxlen_words", "seed_d_maxlen_2", "start_maxlen_4"],
        "edge_cases": ["a_b_c_e_equals_a_heard_line", "a_c_jump_within_one_line",
                       "b_c_boundary_switches", "empty_reply", "unknown_word"],
        "generators": ["anchors_dev_seed", "c3b_anchor_0_enumeration", "c5_extras",
                       "generator_rule"]}
    return c5_1, other, {"counted": counted, "C5.1 clause values that fail": clause,
                         "items": items}


def c5(run):
    """C5: minimum source switches (PREREG C5; BUILD_SPEC S13). Built in full."""
    fx = fixtures()
    groups = fx["groups"]
    differ = gen.anchors_differ(fx)  # P4.4.1: before any check uses GEN
    if differ:
        return _check(False, check="C5", base=run.base, reason=gen.ANCHORS_DIFFER,
                      anchors_that_differ=differ)
    oracles = oracle_load.load()
    if not oracles.ref_output_ok:    # P4.7.2: C5.4 uses REF
        return _check(False, check="C5", base=run.base, reason=oracle_load.OUTPUT_DIFFERS)
    for name in ("S", "Q"):
        run.corpus(name)             # built by the caller before any check (ruling B3)
    tabs_of = {name: _replay(run.corpus(name)["path"]) for name in ("S", "Q")}
    before = {name: tables.tables_sha256(tabs) for name, tabs in tabs_of.items()}
    rule = groups["generators"]["items"]["generator_rule"]
    extras = groups["generators"]["items"]["c5_extras"]

    c5_1, other, fx_ev = _c5_fixtures(run, groups)
    tally = _C5Tally()
    counts = _c5_random(run, oracles, rule, extras, tally,
                        range(rule["parameters"]["c5"]["corpora"]))
    walks, coverage = _c5_walk_sets(run, tabs_of, tally)
    unchanged = all(tables.tables_sha256(tabs_of[name]) == before[name] for name in before)

    parts = {"C5.1": not c5_1}
    for part in C5_PARTS[1:]:
        parts[part] = tally.passed(part)
    parts["C5.fixtures"] = not other    # ruling B1: a compared fixture value that differs fails
    inputs = dict(counts, **{"FX7 cases": fx_ev["counted"]["FX7 cases"],
                             "W replies": sum(v for k, v in walks.items() if k.startswith("W ")),
                             "WC replies": sum(v for k, v in walks.items() if k.startswith("WC "))})
    ran = tally.counts.get("ASSIGN ran", 0)
    notes, note_items = _notes_read(*QUERY_STREAMS_NOTE, what=(
        "C5 draws its arbitrary strings with labelled streams whose labels are written out in "
        "this module and start with a letter ('c5|str|<j>', P4.3.6), and walks W and WC with "
        "the streams Stream.for_walk of P4.6.1 and P4.6.2 (S11.1)"))
    items = dict(fx_ev["items"], generators=fx_ev["items"]["generators"] + note_items)
    return _check(
        all(parts.values()) and inputs == C5_INPUTS,
        check="C5",
        base=run.base,
        parts=parts,
        waiting=[],
        inputs=inputs,
        inputs_as_registered=inputs == C5_INPUTS,
        evidence={"judged": tally.n, "passed": tally.ok, "failed": tally.failed,
                  "counts": tally.counts, "walks": walks,
                  "fixtures": fx_ev["counted"],
                  "C5.1 values that differ": c5_1,
                  "C5.1 clause values that fail": fx_ev["C5.1 clause values that fail"],
                  "S and Q tables unchanged by the reads of C5 (S5.12)": unchanged},
        recorded={  # PREREG C5 "Recorded" and P6.6: read-outs, no pass rule
            "ASSIGN ran on": [ran, tally.counts.get("random cases", 0)],
            "CUTS coverage on W and WC (z <= 12 / z > 12)": coverage},
        fixture_values_that_differ=other,
        fixture_items=items,
        notes_read=notes,
        fixture_values_left_to_other_checks={
            "seed_rule": "the X_seed of its reply items: C3 (C3.8); C5 does not serve the "
                         "group (P4.8.4)",
            "c8_degenerate": "its X values: C8; C5 does not serve the group (P4.8.4)"},
        true_by_construction=[],
        input_fidelity_guards=C5_GUARDS,
        lead_added_conditions=C5_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- C6
C6_WAITING = ()        # C6.7 built in slice 11: every part of C6 is built
C6_GUARDS = ["C6.4: the D1 prefixes FX16 gives equal the five numbers C6.4 writes out "
             "(list(prefixes) == C6_4_PREFIXES)",
             "C6.4: each session's log holds n_c + 2 * (its entries) events "
             "(len(events) == n_c + 2 * len(script))"]
C6_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    E4_LINE]                                               # lead's ruling E3
C6_ACTOR = {"seed": "operator", "partner:human": "partner", "partner:llm": "partner",
            "self": "system"}  # S3.2, written out by test code (C6.6)
C6_KEYS = ("N", "case", "cells", "df", "format", "learned", "lines", "said", "sep", "totals")
C6_SORTED_BY = {"learned": 1, "df": 1, "said": 1, "lines": 2, "cells": 5, "totals": 4,
                "case": 3, "sep": 4}   # S6.2: a row list is sorted by its first so many elements
C6_ATTRIBUTES = {                      # the left column of S6.4
    "Tables": ("N", "learned", "df", "said", "by_class"),
    "ClassTables": ("cls", "lines", "case", "sep", "fwd", "bwd"),
    "Tab": ("c", "src", "n"),
}
C6_FX11_BYTES = 1068                   # C6.1 writes this number out
C6_8_LINE, C6_8_N = "E00000100", 348   # C6.8


def _c6_form(data):
    """The rules of S6.1 and S6.2 that canonical bytes break, as names; [] when none."""
    obj = json.loads(data.decode("utf-8"))
    wrong = []
    if sorted(obj) != sorted(C6_KEYS):
        return ["keys"]
    if obj["format"] != "parta-tables-v1":
        wrong.append("format")
    for key, width in C6_SORTED_BY.items():
        keys = [row[:width] for row in obj[key]]
        if any(a >= b for a, b in zip(keys, keys[1:])):
            wrong.append("order of " + key)
    if [row[0] for row in obj["learned"]] != list(range(len(obj["learned"]))):
        wrong.append("learned index")
    if _count_floats(obj) or isinstance(obj["N"], bool) or not isinstance(obj["N"], int):
        wrong.append("float")
    again = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                       allow_nan=False).encode("utf-8")
    if again != data:
        wrong.append("byte form")
    return wrong


def _c6_1(small, fx11, big):
    """C6.1. `small` holds the log path of each FX11 item; `big` the canonical bytes of the
    tables of S and Q rebuilt from their logs."""
    literal, canon = {}, {}
    for name, item in fx11.items():
        data = tables.canonical_bytes(_replay(small[name]))
        obj = json.loads(data.decode("utf-8"))
        wrong = []
        if len(data) != item["bytes"]:
            wrong.append("bytes")
        if errors.sha256_hex(data) != item["sha256"]:
            wrong.append("sha256")
        if {key: len(obj[key]) for key in item["rows"]} != item["rows"]:
            wrong.append("rows")
        if "text" in item and data != item["text"].encode("utf-8"):
            wrong.append("text")
        if "object" in item and obj != item["object"]:
            wrong.append("object")
        literal[name], canon[name] = wrong, data
    one = fx11["one_line_Yes"]
    fx11_exact = (len(literal) == 3 and not any(literal.values())
                  and "text" in one and "object" in one
                  and len(canon["one_line_Yes"]) == one["bytes"] == C6_FX11_BYTES)
    canon.update(big)
    round_trip = {name: tables.canonical_bytes(tables.from_canonical(canon[name])) == canon[name]
                  for name in ("tiny_eight_lines", "S", "Q")}
    other = canon["tiny_eight_lines"].replace(b'"format":"parta-tables-v1"',
                                              b'"format":"parta-tables-v2"')
    exc = _raised(lambda: tables.from_canonical(other))
    refused = other != canon["tiny_eight_lines"] and isinstance(exc, ValueError)
    form = {name: _c6_form(data) for name, data in canon.items()}
    ok = fx11_exact and all(round_trip.values()) and refused and not any(form.values())
    return ok, {"fx11_values_that_differ": literal, "round_trip": round_trip,
                "another_format_raises": type(exc).__name__, "form_rules_broken": form,
                "sha256": {name: errors.sha256_hex(data) for name, data in canon.items()},
                "bytes": {name: len(data) for name, data in canon.items()}}


def _c6_2_changes():
    """One change of one value for each attribute of S6.4: {"Class.attribute": function}."""
    def seed(t):
        return t.by_class["seed"]

    def learned(t):
        t.learned[0], t.learned[1] = t.learned[1], t.learned[0]

    def lines(t):
        lid = min(seed(t).lines)
        seed(t).lines[lid] += ("x",)

    def src(t):
        cells = seed(t).fwd.src[2][min(seed(t).fwd.src[2])]
        lid, pos = cells[min(cells)][0]
        cells[min(cells)][0] = (lid, pos + 1)

    def bump(pick, index=None):
        def change(t):
            holder = pick(t)
            key = min(holder)
            if index is None:
                holder[key] += 1
            else:
                holder[key][index] += 1
        return change

    return {
        "Tables.N": lambda t: setattr(t, "N", t.N + 1),
        "Tables.learned": learned,
        "Tables.df": bump(lambda t: t.df),
        "Tables.said": lambda t: t.said.append(("E00000099", ("x",))),
        "Tables.by_class": lambda t: t.by_class.update(
            {"partner:human": tables.ClassTables("partner:human")}),
        "ClassTables.cls": lambda t: setattr(seed(t), "cls", "partner:llm"),
        "ClassTables.lines": lines,
        "ClassTables.case": bump(lambda t: seed(t).case[min(seed(t).case)], 0),
        "ClassTables.sep": bump(lambda t: seed(t).sep[min(seed(t).sep)], 2),
        "ClassTables.fwd": lambda t: setattr(seed(t), "fwd", tables.Tab()),
        "ClassTables.bwd": lambda t: setattr(seed(t), "bwd", tables.Tab()),
        "Tab.c": bump(lambda t: seed(t).fwd.c[2][min(seed(t).fwd.c[2])]),
        "Tab.src": src,
        "Tab.n": bump(lambda t: seed(t).bwd.n[1]),
    }


def _c6_2(tiny8_tables):
    """C6.2: the attributes listed from __slots__ are the left column of S6.4, and one
    change of each in a copy of the TINY8 tables changes the canonical bytes."""
    slots = {cls.__name__: sorted(cls.__slots__)
             for cls in (tables.Tables, tables.ClassTables, tables.Tab)}
    listed = slots == {name: sorted(attrs) for name, attrs in C6_ATTRIBUTES.items()}
    before = tables.canonical_bytes(tiny8_tables)
    changed = {}
    for name, change in _c6_2_changes().items():
        trial = copy.deepcopy(tiny8_tables)
        change(trial)
        changed[name] = tables.canonical_bytes(trial) != before
    every = sorted(changed) == sorted(cls + "." + attr for cls, attrs in C6_ATTRIBUTES.items()
                                      for attr in attrs)
    untouched = tables.canonical_bytes(tiny8_tables) == before
    return (listed and every and untouched and all(changed.values()),
            {"slots": slots, "slots_equal_S6_4": listed, "bytes_changed": changed})


def _c6_3(run):
    """C6.3: for S and Q, live against rebuilt at each prefix. Also returns the canonical
    bytes rebuilt from each full log."""
    evidence, full, ok = {}, {}, True
    for name in ("S", "Q"):
        built = run.corpus(name)
        events = LineLog(built["path"]).events()  # read afresh from disk
        want = sorted(set(C6_3_PREFIXES[name]) | {built["events"]})
        rows = []
        for n in want:
            data = tables.canonical_bytes(tables.build_tables(events[:n]))
            rows.append({"events": n, "bytes": len(data), "sha256": errors.sha256_hex(data),
                         "equal": data == built["live"].get(n)})
        full[name] = data
        good = (len(events) == built["events"] == want[-1] and sorted(built["live"]) == want
                and all(row["equal"] for row in rows))
        ok = ok and good
        evidence[name] = {"events_in_the_log": len(events), "prefixes": rows, "ok": good}
    return ok and evidence["S"]["events_in_the_log"] == 349, evidence, full


def _c6_8(run):
    """C6.8: drop one event of S from the event list (a test helper) and rebuild."""
    events = LineLog(run.corpus("S")["path"]).events()
    kept = [event for event in events if event.event_id != C6_8_LINE]
    tabs = tables.build_tables(kept)
    data = tables.canonical_bytes(tabs)
    found = C6_8_LINE.encode("ascii") in data
    return (len(kept) == len(events) - 1 and not found and tabs.N == C6_8_N,
            {"events": len(events), "kept": len(kept), "N": tabs.N, "line_id_in_the_bytes": found})


def _c6_4(run, prefixes):
    """C6.4: for D1 to D4 the live tables after the last step equal those rebuilt from the
    session's log file; for D1 also at the five prefixes of FX16 (`prefixes`, which must be
    the five numbers C6.4 writes out)."""
    ev, ok = {}, list(prefixes) == list(C6_4_PREFIXES)
    for name in C4_SESSIONS:
        s = _session(run, name)
        events = LineLog(s["path"]).events()          # read afresh from disk
        whole = tables.canonical_bytes(tables.build_tables(events)) == s["live"]
        row = {"events": len(events), "live_equals_replay": whole}
        good = whole and len(events) == s["n_c"] + 2 * len(s["script"])
        if name == "D1":
            at = {}
            for n in prefixes:
                data = tables.canonical_bytes(tables.build_tables(events[:n]))
                at[str(n)] = s["seen"].get(n) is not None and data == s["seen"][n]
            row["prefixes"] = at
            good = good and len(at) == len(C6_4_PREFIXES) and all(at.values())
        ev[name] = row
        ok = ok and good
    return ok, ev


def _c6_5(run):
    """C6.5: the D1 prefixes of 350, 620 and 798 events end with a partner line of entries
    0, 135 and 224 that has no reply yet; rebuilt from them, `learned` does not hold that
    line and the bytes equal those of the prefix one event shorter."""
    s = _session(run, "D1")
    events = LineLog(s["path"]).events()
    ev, ok = {}, True
    for n, entry in sorted(C6_5_UNANSWERED.items()):
        last = events[n - 1]
        opens = (last.payload["class"] in ("partner:human", "partner:llm")
                 and last.turn == entry and last.event_id == "E%08d" % (s["n_c"] + 2 * entry)
                 and all(e.payload["answers"] != last.event_id for e in events[:n]))
        tabs = tables.build_tables(events[:n])
        shorter = tables.build_tables(events[:n - 1])
        row = {"line": last.event_id, "a partner line of that entry, not answered": opens,
               "not learned": last.event_id not in tabs.learned,
               "bytes equal the prefix one shorter":
                   tables.canonical_bytes(tabs) == tables.canonical_bytes(shorter)}
        ev[str(n)] = row
        ok = ok and all(row[key] for key in row if key != "line")
    return ok, ev


def _c6_5b(run):
    """C6.5b on D1: the canonical object before and after each step. After a partner:llm
    step and after a wordless step at most `said` differs; after a partner:human step with
    words, `learned` has gained exactly that line's id and no seed row of lines, cells,
    totals, case or sep has changed. A step is wordless by the test-side split of RAW."""
    s = _session(run, "D1")
    ok, kinds, failed = True, {}, []
    for k, (text, cls, _session_name, _turn) in enumerate(s["script"]):
        before, after = s["digests"][k], s["digests"][k + 1]
        changed = sorted(key for key in before["keys"] if before["keys"][key] != after["keys"][key])
        words = rawindex.split(text)[0]
        if cls == "partner:llm" or not words:
            kind = "partner:llm" if cls == "partner:llm" else "wordless"
            good = set(changed) <= {"said"}
        else:
            kind = "partner:human with words"
            line = "E%08d" % (s["n_c"] + 2 * k)
            good = (after["learned"] == before["learned"] + [line]
                    and after["seed rows"] == before["seed rows"])
        kinds[kind] = kinds.get(kind, 0) + 1
        ok = ok and good
        if not good and len(failed) < KEEP:
            failed.append([k, kind, changed])
    return ok and len(s["digests"]) == len(s["script"]) + 1, {"steps by kind": kinds, "failed": failed}


def _c6_6(run):
    """C6.6: the logs of D1 to D4 open without error; every event id is that of its place;
    the actor of every event is that of S3.2 for its class. The ids and actors are read from
    the raw JSON lines of the file by test code, as well as through LineLog."""
    ev, ok = {}, True
    for name in C4_SESSIONS:
        s = _session(run, name)
        opened = _raised(lambda: LineLog(s["path"]).events()) is None
        records = [json.loads(line) for line in s["path"].read_bytes().decode("utf-8").split("\n")
                   if line]
        ids = all(r["event_id"] == "E%08d" % i for i, r in enumerate(records))
        wrong = [r["event_id"] for r in records
                 if C6_ACTOR.get(r["payload"]["class"]) != r["actor"]]
        classes = {}
        for r in records:
            classes[r["payload"]["class"]] = classes.get(r["payload"]["class"], 0) + 1
        ev[name] = {"opens": opened, "ids": ids, "events": len(records),
                    "actors_that_differ": wrong[:KEEP], "events by class": classes}
        ok = ok and opened and ids and not wrong
    return ok, ev


# PREREG C6.7: the three children and their run seeds (P4.3.5), the house flags (P3.6)
C6_7_CHILDREN = (("A", "|C6c"), ("B", "|C6c"), ("C", "|C6c-other"))
C6_7_FLAGS = ("-I", "-B", "-X", "utf8")
C6_7_SCRIPT = "scripts/child_determinism.py"
C6_7_TAUS = ("0/1", "1/2", "1/1")                    # the grid, in the order of FX16 child_c
C6_7_VALUES = ("log", "tables", "ledger", "replies")  # the four sha256 values per tau
C6_7_REPORT_KEYS = ("hash_a", "taus", "error", "audit", "first_modules", "later_modules",
                    "interpreter")
C6_7_TRUE_BY_CONSTRUCTION = (
    "C's ledger.jsonl hash differs from A's, because a record stores its run seed and stream "
    "key (PREREG C6, 'True by construction'): recorded, not evidence")


def _c6_7_argv(run_seed, out):
    """The command line of one child: the pinned interpreter, the house flags, the script,
    then the child's run seed and its run folder (PREREG C6.7, C10.2)."""
    return ([isolation.EXECUTABLE] + list(C6_7_FLAGS)
            + [str(paths.HERE / C6_7_SCRIPT), run_seed, str(out)])


def _c6_7_start(run):
    """Start the three children of C6.7 with pipes for their output (never
    subprocess.DEVNULL, which opens the null device for writing). Returns
    {name: (process, folder, run seed, argv)}. A child that cannot be started raises after
    the ones already started have been waited for."""
    folder = run.new_dir("c6_children")
    started = {}
    try:
        for name, suffix in C6_7_CHILDREN:
            out = paths.new_run_dir("child_" + name, root=folder)
            argv = _c6_7_argv(run.base + suffix, out)
            proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    cwd=str(paths.HERE))
            started[name] = (proc, out, run.base + suffix, argv)
    except BaseException:
        _c6_7_collect(run, started)
        raise
    return started


def _c6_7_complete(report):
    """A complete report (P8.12): every key, no error, and the four values of every tau."""
    return (isinstance(report, dict) and all(key in report for key in C6_7_REPORT_KEYS)
            and report["error"] is None and isinstance(report["hash_a"], int)
            and sorted(report["taus"]) == sorted(C6_7_TAUS)
            and all(isinstance(report["taus"][tau].get(value), str)
                    for tau in C6_7_TAUS for value in C6_7_VALUES))


def _c6_7_collect(run, started):
    """Wait for every started child and read its report from its standard output. Keeps
    {name: {...}} on run.children for C10 and P8.12. Returns it."""
    children = {}
    for name, (proc, out, run_seed, argv) in started.items():
        stdout, stderr = proc.communicate()
        stdout, stderr = stdout or b"", stderr or b""    # None when a stream is not a pipe
        try:
            report = json.loads(stdout.decode("utf-8"))
        except ValueError:
            report = None
        children[name] = {"run_seed": run_seed, "folder": str(out), "argv": argv,
                          "returncode": proc.returncode, "report": report,
                          "complete": _c6_7_complete(report),
                          "stderr_tail": stderr.decode("utf-8", "replace")[-2000:]}
    run.children = children
    return children


def _c6_7_tau_folder(child, tau):
    return pathlib.Path(child["folder"]) / ("tau_" + tau.replace("/", "_"))


def _c6_7(run, children):
    """C6.7 parts 1 to 4 on the three reports. The main process finds A's and B's log and
    ledger files itself, in each child's run folder, hashes them, and replays A's logs."""
    complete = all(name in children and children[name]["complete"] for name, _s in C6_7_CHILDREN)
    ev = {"children": {name: {k: v for k, v in child.items() if k != "report"}
                       for name, child in children.items()},
          "complete reports": complete}
    if not complete:
        return {"1": False, "2": False, "3": False, "4": False}, ev
    rep = {name: children[name]["report"] for name, _s in C6_7_CHILDREN}
    values = {name: {tau: {v: rep[name]["taus"][tau][v] for v in C6_7_VALUES}
                     for tau in C6_7_TAUS} for name in rep}
    ev["hash_a"] = {name: rep[name]["hash_a"] for name in rep}
    ev["values"] = values
    ev["steps per tau"] = {name: {tau: rep[name]["taus"][tau].get("steps") for tau in C6_7_TAUS}
                           for name in rep}
    part1 = rep["A"]["hash_a"] != rep["B"]["hash_a"]
    twelve_a = [values["A"][tau][v] for tau in C6_7_TAUS for v in C6_7_VALUES]
    twelve_b = [values["B"][tau][v] for tau in C6_7_TAUS for v in C6_7_VALUES]
    part2 = len(twelve_a) == 12 and twelve_a == twelve_b
    own = {}
    part3 = True
    for name in ("A", "B"):
        for tau in C6_7_TAUS:
            here = _c6_7_tau_folder(children[name], tau)
            row = {}
            for value, file in (("log", "log.jsonl"), ("ledger", "ledger.jsonl")):
                path = here / file
                row[value] = errors.sha256_hex(path.read_bytes()) if path.is_file() else None
            if name == "A":
                path = here / "log.jsonl"
                row["tables"] = (errors.sha256_hex(tables.canonical_bytes(_replay(path)))
                                 if path.is_file() else None)
            own[name + " " + tau] = row
            part3 = part3 and all(row[v] == values[name][tau][v] for v in row)
    ev["hashed and replayed by the main process"] = own
    part4 = any(values["C"][tau]["replies"] != values["A"][tau]["replies"] for tau in C6_7_TAUS)
    ev["true_by_construction"] = {
        "label": C6_7_TRUE_BY_CONSTRUCTION,
        "C ledger differs from A's at every tau": all(
            values["C"][tau]["ledger"] != values["A"][tau]["ledger"] for tau in C6_7_TAUS)}
    return {"1": part1, "2": part2, "3": part3, "4": part4}, ev


def c6(run):
    """C6: replay and determinism (PREREG C6). Every part is built: C6.1 to C6.8. The three
    children of C6.7 are started first and run while the other parts are checked; they are
    always waited for, also when a part raises."""
    groups = fixtures()["groups"]
    fx11 = groups["canonical_bytes"]["items"]
    session = groups["c6_session"]["items"]
    child_c = session["child_c"]
    started = _c6_7_start(run)
    try:
        folder = run.new_dir("c6")
        small = {name: _small_log(folder, name, _lines_of(item["log"]))[0]
                 for name, item in fx11.items()}
        ok3, ev3, full = _c6_3(run)
        ok1, ev1 = _c6_1(small, fx11, full)
        ok2, ev2 = _c6_2(_replay(small["tiny_eight_lines"]))
        ok4, ev4 = _c6_4(run, session["prefixes_b"]["event_counts"])
        ok5, ev5 = _c6_5(run)
        ok5b, ev5b = _c6_5b(run)
        ok6, ev6 = _c6_6(run)
        ok8, ev8 = _c6_8(run)
    finally:
        children = _c6_7_collect(run, started)
    sub7, ev7 = _c6_7(run, children)
    ev7["parts"] = sub7
    ev7["child script (FX16 child_c, read)"] = {
        "rule": child_c["rule"], "cue_rows_needed": child_c["cue_rows_needed"]}
    parts = {"C6.1": ok1, "C6.2": ok2, "C6.3": ok3, "C6.4": ok4, "C6.5": ok5, "C6.5b": ok5b,
             "C6.6": ok6, "C6.7": all(sub7.values()), "C6.8": ok8}
    cues = corpus.load_cues().texts()
    note_read = bool(session["requirement_on_the_cue_file"]["text"])
    return _check(
        all(parts.values()) and not C6_WAITING,
        check="C6",
        base=run.base,
        parts=parts,
        waiting=list(C6_WAITING),
        evidence={"C6.1": ev1, "C6.2": ev2, "C6.3": ev3, "C6.4": ev4, "C6.5": ev5,
                  "C6.5b": ev5b, "C6.6": ev6, "C6.7": ev7, "C6.8": ev8,
                  "sessions": {name: {"entries": len(_session(run, name)["script"]),
                                      "run_seed": _session(run, name)["run_seed"]}
                               for name in C4_SESSIONS},
                  "D1 entries equal the rule of P4.6.4 (read-out, no pass rule)":
                      _script("D1", cues) == _d1_rule(cues)},
        fixture_items={"canonical_bytes": sorted(fx11),
                       "c6_session": ["child_c", "prefixes_b", "session_a"]
                       + (["requirement_on_the_cue_file"] if note_read else [])},
        true_by_construction=[C6_7_TRUE_BY_CONSTRUCTION],
        input_fidelity_guards=C6_GUARDS,
        lead_added_conditions=C6_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- C7
C7_PARTS = ("C7.1", "C7.2", "C7.3", "C7.4", "C7.5", "C7.6", "C7.7")
C7_INPUTS = {"TINY8": 1, "GENTEXT": 300, "S": 1, "Q": 1, "W walks": 12000, "WC walks": 2400,
             "FX12 cases": 11, "FX8 cut cases": 2}
C7_6_CLAUSE = {  # PREREG C7.6 writes these out: case -> (text, fallbacks, from_heard)
    "most_frequent_form": ("HAL", [], []),
    "tie_goes_to_first_seen": ("Hal", [], []),
    "most_frequent_separator": ("hello there", [], []),
    "voice_entry_wins_over_more_frequent_heard": ("hello there", [], []),
    "heard_serves_what_voice_lacks": (
        "Good day!", [], [["sep", 0], ["case", 1], ["sep", 1], ["case", 2], ["sep", 2]]),
    "fallback_when_no_table_has_it": (
        "zebra dog", [["sep", 0], ["case", 1], ["sep", 1], ["case", 2], ["sep", 2]], []),
    "boundary_separators": ("  Hello, World!  ", [], []),
    "cut_boundaries_are_not_looked_up": ("Hello, World", [["sep", 0], ["sep", 2]], []),
    "empty_word_sequence": ("", [], []),
}
C7_6_FX8 = {  # PREREG C7.6: the two cut cases of FX8 -> (text, fallbacks)
    "start_maxlen_4": ("a b c d", [["sep", 4]]),
    "seed_d_maxlen_2": ("b c d e f", [["sep", 0], ["sep", 5]]),
}
C7_ISTANBUL = "İstanbul"                      # PREREG C7.7
C7_ISTANBUL_WORD = "i̇stanbul"                # its word (S4.6)
C7_ISTANBUL_SPLIT = ("i", "stanbul")              # C7.7: the forced fallback split again
C7_7_CASES = ("capital_i_with_dot_round_trip", "capital_i_with_dot_forced_fallback")
C7_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    "C7.fixtures: a compared fixture value that differs fails the check (ruling B1)",
    E4_LINE]
C7_GUARDS = ["inputs == C7_INPUTS: TINY8, the 300 GENTEXT corpora, S, Q, the W and WC walks, "
             "the FX12 cases and the FX8 cut cases are those PREREG C7's inputs name"]


def _c7_surface_tables(tabs, lines):
    """C7.1 on one corpus: for both classes the package's case and sep equal RAW's forms and
    seps entry by entry (S4.7 to S4.9). `lines` is [(lid, class, text)] in log order.
    Returns (ok, counts) with the number of entries compared."""
    raw = rawindex.Raw(lines)
    ok, counts = True, {"case": 0, "sep": 0, "boundary empty separators": 0}
    for cls in symbols.LEARNED_CLASSES:
        ct, rc = tabs.by_class[cls], raw.classes[cls]
        ok = ok and ct.case == rc.forms and ct.sep == rc.seps
        counts["case"] += sum(len(entry) for entry in rc.forms.values())
        counts["sep"] += sum(len(entry) for entry in rc.seps.values())
        counts["boundary empty separators"] += sum(
            1 for (a, b), entry in rc.seps.items()
            if symbols.START in (a, b) or symbols.END in (a, b) for s in entry if s == "")
    return ok, counts


def _c7_reply(words, cut_fwd, cut_bwd, got, raw):
    """C7.2 to C7.5 on one walked reply. `got` is the package's restore; `raw` RAW of the
    corpus (RAW of the seed lines for C7.2). Returns {part: bool}."""
    voice = raw.classes["seed"]
    n = len(words)
    seq = (symbols.START,) + tuple(words) + (symbols.END,)
    pairs = [(seq[j], seq[j + 1]) for j in range(n + 1)
             if n and not ((j == 0 and cut_bwd) or (j == n and cut_fwd))]
    text, fallbacks, from_heard = got
    want = rawindex.restore(raw, words, cut_fwd, cut_bwd)
    return {
        "C7.2": all(w in voice.forms for w in words) and all(p in voice.seps for p in pairs),
        "C7.3": (fallbacks == ([["sep", 0]] if cut_bwd else []) + ([["sep", n]] if cut_fwd else [])
                 and from_heard == []),
        "C7.4": text == want[0],
        "C7.5": textsplit.split_intake(text)[0] == tuple(words),
    }


def _c7_walk_sets(run, tabs_of, sets=C3_SETS):
    """C7.2 to C7.5 on the walk sets W and WC (P4.6.1, P4.6.2): the walks of C3 (c), with the
    same streams; restore on each reply. Returns (tally, walks)."""
    cues = corpus.load_cues().texts()
    tally = {"judged": dict.fromkeys(C7_PARTS[1:5], 0), "passed": dict.fromkeys(C7_PARTS[1:5], 0),
             "failed": [], "cut replies": 0, "from_heard items": 0}
    walks = {}
    for name in ("S", "Q"):
        built = run.corpus(name)
        raw = rawindex.Raw(_with_ids([(item[1], item[0]) for item in built["items"]]))
        tabs = tabs_of[name]
        for set_name, count, maxlen in sets:
            for tau in TAU_GRID:
                for mode in SEED_MODES:
                    run_seed = "|".join((run.base, set_name, name, _tau_text(tau), mode))
                    for i in range(count):
                        key = set_name + " " + name
                        walks[key] = walks.get(key, 0) + 1
                        chooser = rng.StreamChooser(rng.Stream.for_walk(run_seed, i, 0))
                        res = walk.walk(tabs, _intake.intake(cues[i]).words, tau=tau,
                                        seed_mode=mode, maxlen=maxlen, chooser=chooser)
                        words = tuple(res.words)
                        got = surface.restore(tabs, words, res.cut_fwd, res.cut_bwd)
                        tally["cut replies"] += res.cut_fwd or res.cut_bwd
                        tally["from_heard items"] += len(got[2])
                        ok = _c7_reply(words, res.cut_fwd, res.cut_bwd, got, raw)
                        for part, good in ok.items():
                            tally["judged"][part] += 1
                            tally["passed"][part] += good
                        if not all(ok.values()) and len(tally["failed"]) < KEEP:
                            tally["failed"].append([key, _tau_text(tau), mode, i,
                                                    [p for p, good in ok.items() if not good]])
    return tally, walks


def _c7_case_rows(tabs):
    """The case and sep rows of the canonical object (S6.2)."""
    obj = json.loads(tables.canonical_bytes(tabs).decode("utf-8"))
    return obj["case"], obj["sep"]


def _c7_item(tabs, item):
    """One FX12 item: restore on its words and cut flags, and the tables' CASE and SEP rows.
    Returns (the package's text, fallbacks, from_heard; the names of the values that differ)."""
    cut = item.get("cut", {"fwd": False, "bwd": False})
    got = surface.restore(tabs, tuple(item["words"]), cut["fwd"], cut["bwd"])
    wrong = [key for key, value in zip(("text", "fallbacks", "from_heard"), got)
             if value != item[key]]
    case_rows, sep_rows = _c7_case_rows(tabs)
    if "case_rows" in item and case_rows != item["case_rows"]:
        wrong.append("case_rows")
    if "sep_rows" in item and sep_rows != item["sep_rows"]:
        wrong.append("sep_rows")
    return got, wrong


def _c7_fixtures(run, groups):
    """C7.6, C7.7 and the values of the items C7 serves that no numbered part names.
    Returns ({part: [what differs]}, counts, evidence)."""
    folder = run.new_dir("c7_cases")
    items = groups["surface"]["items"]
    out = {"C7.6": [], "C7.7": [], "C7.fixtures": []}
    counts = {"FX12 cases": 0, "FX8 cut cases": 0}

    def tables_for(name, log):
        path, _live = _small_log(folder, name, _lines_of(log))
        return _replay(path)

    for name, (text, fallbacks, from_heard) in C7_6_CLAUSE.items():
        item = items[name]
        got, wrong = _c7_item(tables_for(name, item.get("log", [])), item)
        out["C7.6"] += ["surface.%s: %s" % (name, key) for key in wrong]
        if list(got) != [text, fallbacks, from_heard]:
            out["C7.6"].append("surface.%s: the values the clause writes out" % name)
        counts["FX12 cases"] += 1
    g = groups["guard_cuts"]["items"]
    line_a_to_g = tables_for("line_a_to_g", g["line_a_to_g"]["corpus"]["log"])
    for name, (text, fallbacks) in C7_6_FX8.items():
        item = g[name]
        got = surface.restore(line_a_to_g, tuple(item["words"]), item["cut"]["fwd"],
                              item["cut"]["bwd"])
        want = item["surface"]
        out["C7.6"] += ["guard_cuts.%s.surface: %s" % (name, key)
                        for key, value in zip(("text", "fallbacks", "from_heard"), got)
                        if value != want[key]]
        if list(got) != [text, fallbacks, []]:
            out["C7.6"].append("guard_cuts.%s: the values the clause writes out" % name)
        counts["FX8 cut cases"] += 1

    # C7.7: the U+0130 round trip and the forced fallback (S14.8, S14.9)
    evidence = {}
    for name in C7_7_CASES:
        item = items[name]
        tabs = tables_for(name, item.get("log", []))
        got, wrong = _c7_item(tabs, item)
        split = list(textsplit.split_intake(got[0])[0])      # the test-side split of C0.3
        if split != item["intake_of_text"]:
            wrong.append("intake_of_text")
        out["C7.7"] += ["surface.%s: %s" % (name, key) for key in wrong]
        evidence[name] = {"text": _code_points(got[0]), "fallbacks": got[1], "split": split}
        counts["FX12 cases"] += 1
    trip, forced = (items[name] for name in C7_7_CASES)
    clause = {
        "the one seed line is U+0130 stanbul": [row[1:] for row in trip["log"]]
                                               == [["seed", C7_ISTANBUL]],
        "the reply's one word restores to that text, and splitting it gives the same word":
            evidence[C7_7_CASES[0]]["text"] == _code_points(C7_ISTANBUL)
            and evidence[C7_7_CASES[0]]["split"] == [C7_ISTANBUL_WORD]
            and trip["words"] == [C7_ISTANBUL_WORD],
        "an empty log: the word itself, ['case', 1] among the fallbacks, split into i and "
        "stanbul": forced.get("log", []) == []
            and evidence[C7_7_CASES[1]]["text"] == _code_points(C7_ISTANBUL_WORD)
            and ["case", 1] in evidence[C7_7_CASES[1]]["fallbacks"]
            and evidence[C7_7_CASES[1]]["split"] == list(C7_ISTANBUL_SPLIT),
    }
    out["C7.7"] += ["C7.7 clause: " + key for key, ok in clause.items() if not ok]

    # guard_cuts.a_b_a_tau_1_maxlen_4.a_b_a_b_cut.surface: no C7 part names it (C8.7 does);
    # the group serves C7, so it is compared here under C7.fixtures
    aba = tables_for("line_a_b_a", g["line_a_b_a"]["corpus"]["log"])
    item = g["a_b_a_tau_1_maxlen_4"]["a_b_a_b_cut"]
    got = surface.restore(aba, tuple(item["words"]), item["cut"]["fwd"], item["cut"]["bwd"])
    out["C7.fixtures"] += ["guard_cuts.a_b_a_tau_1_maxlen_4.a_b_a_b_cut.surface: " + key
                           for key, value in zip(("text", "fallbacks", "from_heard"), got)
                           if value != item["surface"][key]]
    return out, counts, evidence


def c7(run):
    """C7: surface tables and restoration (PREREG C7; BUILD_SPEC S4.7 to S4.10, S14). Built
    in full: C7.1 to C7.7 need the tables, the walk and restore, not the driver."""
    fx = fixtures()
    groups = fx["groups"]
    for name in ("S", "Q"):
        run.corpus(name)             # built by the caller before any check (ruling B3)
    tabs_of = {name: _replay(run.corpus(name)["path"]) for name in ("S", "Q")}
    before = {name: tables.tables_sha256(tabs) for name, tabs in tabs_of.items()}

    # C7.1 on TINY8, the 300 corpora GENTEXT(j), S and Q
    folder = run.new_dir("c7_tables")
    small = [("TINY8", "tiny8", _lines_of(groups["seed_rule"]["items"]["corpus"]["log"]))]
    coverage = gentext.new_coverage()
    small += [("GENTEXT", "gentext_%03d" % j, gentext.gentext(run.base, j, coverage))
              for j in range(gentext.CORPORA)]
    c7_1 = {}
    for group, name, lines in small:
        path, _live = _small_log(folder, name, lines)
        ok, counts = _c7_surface_tables(_replay(path), _with_ids(lines))
        t = c7_1.setdefault(group, {"corpora": 0, "passed": 0, "entries": {}, "failed": []})
        t["corpora"] += 1
        t["passed"] += ok
        for key, value in counts.items():
            t["entries"][key] = t["entries"].get(key, 0) + value
        if not ok and len(t["failed"]) < KEEP:
            t["failed"].append(name)
    for name in ("S", "Q"):
        built = run.corpus(name)
        ok, counts = _c7_surface_tables(tabs_of[name],
                                        _with_ids([(item[1], item[0]) for item in built["items"]]))
        c7_1[name] = {"corpora": 1, "passed": int(ok), "entries": counts, "failed": [] if ok else [name]}

    tally, walks = _c7_walk_sets(run, tabs_of)
    fx_out, fx_counts, fx_ev = _c7_fixtures(run, groups)
    unchanged = all(tables.tables_sha256(tabs_of[name]) == before[name] for name in before)

    parts = {"C7.1": all(t["passed"] == t["corpora"] for t in c7_1.values())}
    for part in C7_PARTS[1:5]:
        parts[part] = tally["judged"][part] > 0 and tally["passed"][part] == tally["judged"][part]
    parts["C7.6"] = not fx_out["C7.6"]
    parts["C7.7"] = not fx_out["C7.7"]
    parts["C7.fixtures"] = not fx_out["C7.fixtures"]  # ruling B1
    inputs = dict({group: t["corpora"] for group, t in c7_1.items()}, **fx_counts)
    inputs["W walks"] = sum(v for k, v in walks.items() if k.startswith("W "))
    inputs["WC walks"] = sum(v for k, v in walks.items() if k.startswith("WC "))
    return _check(
        all(parts.values()) and inputs == C7_INPUTS,
        check="C7",
        base=run.base,
        parts=parts,
        waiting=[],
        inputs=inputs,
        inputs_as_registered=inputs == C7_INPUTS,
        evidence={"C7.1": c7_1, "gentext_coverage": coverage,
                  "walk sets": {"walks": walks, "judged": tally["judged"],
                                "passed": tally["passed"], "failed": tally["failed"],
                                "cut replies": tally["cut replies"],
                                "from_heard items": tally["from_heard items"]},
                  "C7.6 values that differ": fx_out["C7.6"],
                  "C7.7 values that differ": fx_out["C7.7"], "C7.7": fx_ev,
                  "S and Q tables unchanged by the reads of C7 (S5.12)": unchanged},
        fixture_values_that_differ=fx_out["C7.6"] + fx_out["C7.7"] + fx_out["C7.fixtures"],
        fixture_values_counted_under=fx_out,
        fixture_items={"surface": sorted(groups["surface"]["items"]),
                       "guard_cuts": ["a_b_a_tau_1_maxlen_4", "line_a_b_a", "line_a_to_g",
                                      "seed_d_maxlen_2", "start_maxlen_4"]},
        inputs_taken_from={"seed_rule.corpus": "the log of TINY8 (a group C7 does not serve)"},
        fixture_values_left_to_other_checks={
            "guard_cuts": "the fallbacks of its enumeration outcomes: C3 (C3.fixtures)",
            "c8_degenerate": "its fallbacks, restored_text and expected_record.surface: C8"},
        true_by_construction=[],
        input_fidelity_guards=C7_GUARDS,
        lead_added_conditions=C7_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- C8
C8_WAITING = ()
C8_PARTLY = {}  # rows of which a part waits: none since slice 10 (the S17 calls of C8.16)
C8_ROWS = tuple("C8.%d" % n for n in range(1, 18))
C8_STEP_SESSION = "c8"          # PREREG C8 names no session name for its scripted steps
C8_1_PARTNER = ("hello there", "partner:human")                   # C8.1 as written
C8_5_SCRIPT = ("", "...", "?!")                                    # C8.5 as written
C8_5_TAU = (1, 2)
C8_6_TINY = ("dogs", "Zebra crossing!")                            # C8.6 as written
C8_6_BIG = "qzx9 7vvk"
C8_2_TEXT, C8_3_TEXTS = "Yes.", ("Hello there!", "My name is HAL.")   # C8.2, C8.3 as written
C8_4_SUPPORT = [["E00000000", 1], ["E00000000", 2], ["E00000000", 3]]  # C8.4: positions 1, 2, 3
C8_8_LONG_P = Fraction(1, 715)                                     # C8.8 as written
C8_9_PARTNER = "do you like dogs"
C8_12_PARTNER = "dog dog DOG"
C8_ORACLE_TOL = 1e-12          # the oracle floats of c8_degenerate.line_a_a_a's splits item
C8_GUARDS = [  # lead's ruling E4: the row conditions that compare FX13's literal inputs with PREREG's
    "C8.1: the script is the one step `hello there` (partner:human) and the fixture log is empty",
    "C8.2: three enumeration rows from START and three with partner yes",
    "C8.3: the seeds and tau values of the fixture walks are those C8.3 names",
    "C8.4: the seeds, tau values and maxlen 4 of the fixture walks and settings.maxlen are those "
    "C8.4 names; the fixture's seed_row_support is positions 1, 2 and 3",
    "C8.6: the words of `qzx9 7vvk` are qzx9 and 7vvk",
    "C8.7: the fixture enumerations have no seed (a b a) and seed d (a to g)",
    "C8.9: the script is the one step `do you like dogs` (partner:llm)",
    "C8.12: the fixture partner text is `dog dog DOG`",
    "C8.17: the fixture's expected keys are the keys the check reads"]
C8_LEAD_ADDED = [  # lead's rulings, not PREREG's words; each can only turn a PASS into a FAIL
    "C8.16: four append cases run on the TINY log plus set-up lines, each saying so and why "
    "(ruling B7)",
    E4_LINE]                                               # lead's ruling E3


def _c8_steps(folder, name, lines, script, tau, base):
    """A small log of `lines` (corpus intake), then scripted steps (S16.3) with run_seed
    BASE|C8, mode input_word and maxlen 40 (PREREG C8). Returns (log path, records read back
    from ledger.jsonl, canonical bytes before the first step and after each step, the
    Replayer)."""
    ledger_path = folder / (name + "_ledger.jsonl")
    if ledger_path.exists():                               # lead's ruling E11
        raise FileExistsError(str(ledger_path))
    path, replayer = _small_log(folder, name, lines)
    log = LineLog(path)
    cfg = driver.RunConfig(base + "|C8", tuple(tau), "input_word", 40)
    canon = [tables.canonical_bytes(replayer.tables)]
    for k, (text, cls) in enumerate(script):
        driver.scripted_step(log, replayer, (text, cls, C8_STEP_SESSION, k), cfg, ledger_path)
        canon.append(tables.canonical_bytes(replayer.tables))
    records = [json.loads(line.decode("utf-8")) for line in _ledger_lines(ledger_path)]
    return path, records, canon, replayer


def _changed_keys(before, after):
    """The keys of two canonical objects (as bytes) whose values differ."""
    a, b = json.loads(before.decode("utf-8")), json.loads(after.decode("utf-8"))
    return sorted(key for key in set(a) | set(b) if a.get(key) != b.get(key))


def _log_rows(path, start=0):
    """[event id, class, learn, answers, status, text] of the events of a log from `start`."""
    return [[e.event_id] + [e.payload[k] for k in ("class", "learn", "answers", "status", "text")]
            for e in LineLog(path).events()[start:]]


def _tables_after(tabs, want):
    """The names of the values of an `expected_tables_after` item that the tables do not give."""
    got = {"N": tabs.N, "df": sorted([w, c] for w, c in tabs.df.items()),
           "learned": list(tabs.learned),
           "said": [[lid, list(words)] for lid, words in tabs.said],
           "partner:human_lines": len(tabs.by_class["partner:human"].lines),
           "seed_lines": len(tabs.by_class["seed"].lines)}
    return ["expected_tables_after." + key for key in want if got.get(key) != want[key]]


def _record_seed(rec, text):
    """The seed values of a seed item as a record gives them (C8.5, C8.15)."""
    return {"N": rec["seed"]["N"], "candidates": rec["seed"]["candidates"],
            "partner_text": text, "partner_words": list(_intake.intake(text).words),
            "reason": rec["seed"]["reason"],
            "seed_draws": sum(1 for row in rec["rows"] if row["dir"] == "seed")}


def _seed_item_wrong(got, item, label):
    keys = [k for k in ("N", "candidates", "partner_text", "partner_words", "reason", "seed_draws")
            if k in item and got.get(k) != item[k]]
    return [label + "." + k for k in keys]


def _c8_enum_rows(tabs, label, rows, partner=None):
    """Every enumeration row of a fixture item through the real walk: leaves, masses, cut
    flags, p, footprints, H scope (C3's comparison), X with the cut ends open and the
    fallbacks; the masses sum to 1; each uncut outcome's mass given the seed is exact_prob.
    Returns (values that differ, [(row, leaves)])."""
    wrong, got = [], []
    index = _c5_index(tabs, ("seed",))
    for row in rows:
        tau = tuple(row["tau"])
        leaves = _c3_enum(tabs, row["seed"], tau, row["maxlen"], partner=partner)
        summary, ok3, ok5 = _c3_summary(tabs, leaves, row["seed"], tau, row["maxlen"])
        differ4, other = _c3_compare(summary, row)
        other += ["X of %s" % (" ".join(o["words"]) or "(no word)") for o in row["outcomes"]
                  if switches.min_switches(tuple(o["words"]), index, o["cut_bwd"],
                                           o["cut_fwd"])["value"] != o["X"]]
        other += _c3_fallbacks(tabs, row)
        if not ok3:
            other.append("the leaf masses do not sum to 1")
        if not ok5:
            other.append("an uncut mass differs from exact_prob")
        where = "%s seed %s tau %s" % (label, row["seed"], _tau_text(tau))
        wrong += [where + ": " + key for key in differ4 + other]
        got.append((row, leaves))
    return wrong, got


def _c8_reply(tabs, lines, item, label):
    """A reply item: rows, z, p_path, footprint, depth1_total, exact_prob (C3's comparison),
    whole_line, H and X_seed (C4's and C5's comparisons)."""
    raw = rawindex.Raw(_with_ids(lines))
    return [label + ": " + key for key in _c3_reply(tabs, item) + _c3_seed_rule_reply(tabs, raw, item)]


def _c8_tabs(folder, name, lines):
    path, _live = _small_log(folder, name, lines)
    return _replay(path)


def _all_leaves(got):
    return [leaf for _row, leaves in got for leaf in leaves]


def _c8_1(folder, item, base):
    """C8.1 empty voice: an empty log, one scripted step `hello there` (partner:human, 1/1)."""
    script = [tuple(e) for e in item["script"]]
    path, recs, _canon, replayer = _c8_steps(folder, "c8_1", _lines_of(item["log"]), script,
                                             item["settings"]["tau"], base)
    wrong = []
    rec = recs[0] if len(recs) == 1 else None
    want = _c4_s15_4(0)
    clause = (rec is not None and script == [C8_1_PARTNER] and not item["log"]
              and {k: rec[k] for k in want} == want and rec["status"] == "no_voice"
              and rec["rng"]["draws"] == 0)
    rows = _log_rows(path)
    clause = clause and len(rows) == 2 and rows[0][1:] == ["partner:human", "on_answer", None, None,
                                                         "hello there"] \
        and rows[1][1:] == ["self", "never", rows[0][0], "no_voice", ""]
    for tabs in (replayer.tables, _replay(path)):
        clause = clause and tabs.N == 1 and tabs.learned == ["E00000000"] and tabs.said == []
    if rec is not None:
        for key, value in item["expected_record"].items():
            mine = rec["rng"]["draws"] if key == "rng_draws" else rec.get(key)
            if mine != value:
                wrong.append("expected_record." + key)
    if rows != item["expected_log_after"]:
        wrong.append("expected_log_after")
    wrong += _tables_after(replayer.tables, item["expected_tables_after"])
    return clause and not wrong, {"values_that_differ": wrong, "record": rec, "log": rows}


def _c8_2_walks(folder, item):
    """C8.2, walk half: the seed line `Yes.`; every branch at each tau from START, with
    partner `yes` and with partner `no`."""
    lines = _lines_of(item["corpus"]["log"])
    tabs = _c8_tabs(folder, "c8_2_walks", lines)
    index = _c5_index(tabs, ("seed",))
    wrong, got = _c8_enum_rows(tabs, "one_word_line.walk_from_START", item["walk_from_START"])
    more, got_yes = _c8_enum_rows(tabs, "one_word_line.walk_seed_yes", item["walk_seed_yes"])
    wrong += more
    got_no = [(None, _c3_enum(tabs, None, tau, 40, partner=("no",))) for tau in TAU_GRID]
    every = _all_leaves(got) + _all_leaves(got_yes) + _all_leaves(got_no)
    enums = [leaves for _r, leaves in got + got_yes + got_no]
    clause = (len(got) == len(got_yes) == 3 and all(sum(m for _r, m, _c, _k in leaves) == 1
                                                    for leaves in enums)
              and all(tuple(r.words) == ("yes",) and not r.cut_fwd and not r.cut_bwd
                      and switches.min_switches(r.words, index, r.cut_bwd, r.cut_fwd)["value"] == 0
                      and ledger.whole_line_flags(tabs, r.words)["seed"] is True
                      and surface.restore(tabs, r.words, r.cut_fwd, r.cut_bwd)[0] == C8_2_TEXT
                      for r, _m, _c, _k in every)
              and all(r.seed_candidates == [("yes", 0, 1)] and r.seed_reason == "uniform_all_zero"
                      for r, _m, _c, _k in _all_leaves(got_yes))
              and all(r.seed_reason == "no_voice_word" for r, _m, _c, _k in _all_leaves(got_no)))
    for key in ("partner_yes", "partner_no"):
        wrong += ["one_word_line.%s: %s" % (key, k)
                  for k in _c3_seed_compare(_c3_seed_item(tabs, item[key])[0], item[key])]
    for key in ("reply_from_START", "reply_seed_yes"):
        wrong += _c8_reply(tabs, lines, item[key], "one_word_line." + key)
    if surface.restore(tabs, ("yes",))[0] != item["restored_text"]:
        wrong.append("one_word_line.restored_text")
    return clause and not wrong, {"values_that_differ": wrong, "leaves": len(every)}


def _c8_3_walks(folder, two, one):
    """C8.3, walk half: `Hello there!` and `My name is HAL.`, every branch."""
    wrong, clause, count = [], True, 0
    for name, item, want, text in (("two_word_line", two, ("hello", "there"), C8_3_TEXTS[0]),
                                   ("one_line", one, ("my", "name", "is", "hal"), C8_3_TEXTS[1])):
        lines = _lines_of(item["corpus"]["log"])
        tabs = _c8_tabs(folder, "c8_3_walks_" + name, lines)
        index = _c5_index(tabs, ("seed",))
        more, got = _c8_enum_rows(tabs, name + ".walks", item["walks"])
        wrong += more
        every = _all_leaves(got)
        count += len(every)
        clause = clause and bool(every) and all(
            sum(m for _r, m, _c, _k in leaves) == 1 for _row, leaves in got) and all(
            tuple(r.words) == want and not (r.cut_fwd or r.cut_bwd)
            and switches.min_switches(r.words, index, False, False)["value"] == 0
            and surface.restore(tabs, r.words)[0] == text for r, _m, _c, _k in every)
        for key in [k for k in item if k.startswith("reply_")]:
            wrong += _c8_reply(tabs, lines, item[key], name + "." + key)
        if surface.restore(tabs, want)[0] != item["restored_text"]:
            wrong.append(name + ".restored_text")
    two_seeds = sorted(str(r["seed"]) for r in two["walks"])
    one_rows = sorted((str(r["seed"]), tuple(r["tau"])) for r in one["walks"])
    clause = clause and two_seeds == ["None", "hello", "there"] and one_rows == sorted(
        (str(s), t) for s in (None, "my", "name", "is", "hal") for t in ((0, 1), (1, 1)))
    return clause and not wrong, {"values_that_differ": wrong, "leaves": count}


def _split_p(tabs, words, j, tau):
    """The probability, given the seed at position j (from 1), of the walk that yields
    `words` uncut through that split: the forward product from (v) and the backward product
    from (f_1, v), by G step by step (S10.15 for one position), by test code."""
    v, after, before = words[j - 1], tuple(words[j:]), tuple(words[:j - 1])
    voice = tabs.by_class["seed"]
    p = Fraction(1)
    for tab, ctx, path in ((voice.fwd, (v,), after + (symbols.END,)),
                           (voice.bwd, ((after[0] if after else symbols.END), v),
                            tuple(reversed(before)) + (symbols.START,))):
        for w in path:
            step = walk.G(tab, ctx, tau)
            weight = dict(step[0]).get(w, 0) if step else 0
            if not weight:
                return Fraction(0)
            p *= Fraction(weight, step[1])
            ctx = (ctx[-1], w)
    return p


def _c8_4_walks(folder, item):
    """C8.4, walk half: `a a a` at maxlen 4, every branch from START and with seed a at tau
    0/1 and 1/1: the seed row, leaves, masses, cut flags, X, H.scope, fallbacks, exact_prob."""
    lines = _lines_of(item["corpus"]["log"])
    tabs = _c8_tabs(folder, "c8_4_walks", lines)
    wrong, got = _c8_enum_rows(tabs, "line_a_a_a.walks", item["walks"])
    seeded = [r for r, _m, _c, _k in _all_leaves(got) if r.seed_word is not None]
    support_ok = bool(seeded) and all(
        [row["support"] for row in r.rows if row["dir"] == "seed"] == [C8_4_SUPPORT] for r in seeded)
    settings = sorted((str(r["seed"]), tuple(r["tau"]), r["maxlen"]) for r in item["walks"])
    clause = support_ok and item["seed_row_support"] == C8_4_SUPPORT and settings == sorted(
        (s, t, 4) for s in ("None", "a") for t in ((0, 1), (1, 1)))
    for key in [k for k in item if k.startswith("reply_")]:
        wrong += _c8_reply(tabs, lines, item[key], "line_a_a_a." + key)
    sp = item["splits_of_a_a_a_seed_a_tau_1"]
    words = ("a", "a", "a")
    whole = walk.exact_prob(tabs, words, "a", (1, 1), 40)
    per = [[j, _fs(_split_p(tabs, words, j, (1, 1)))] for j in (1, 2, 3)]
    if _fs(whole) != sp["exact_prob_maxlen_40"] or abs(float(whole) - sp["R3_exact_prob"]) > C8_ORACLE_TOL:
        wrong.append("line_a_a_a.splits_of_a_a_a_seed_a_tau_1: exact_prob")
    if per != sp["per_seed_position"] or any(
            abs(float(Fraction(p)) - f) > C8_ORACLE_TOL
            for (_j, p), f in zip(per, sp["ref2_p_seeded_per_position"])) \
            or sum(Fraction(p) for _j, p in per) != whole:
        wrong.append("line_a_a_a.splits_of_a_a_a_seed_a_tau_1: per_seed_position")
    if item["settings"]["maxlen"] != 4:
        wrong.append("line_a_a_a.settings.maxlen")
    return clause and not wrong, {"values_that_differ": wrong, "seeded leaves": len(seeded)}


def _c8_5(folder, items, tiny_lines, base):
    """C8.5: TINY, then the scripted steps "", "..." and "?!" (partner:human, 1/2)."""
    script = [(text, "partner:human") for text in C8_5_SCRIPT]
    _path, recs, canon, _rep = _c8_steps(folder, "c8_5", tiny_lines, script, C8_5_TAU, base)
    changed = [_changed_keys(canon[k], canon[k + 1]) for k in range(len(script))]
    clause = len(recs) == len(script) and all(
        r["seed"]["reason"] == "wordless_partner" and r["seed"]["word"] is None
        and r["seed"]["candidates"] == [] and not any(row["dir"] in ("bwd", "seed") for row in r["rows"])
        for r in recs) and all(set(c) <= {"said"} for c in changed)
    wrong = []
    by_text = {text: rec for (text, _cls), rec in zip(script, recs)}
    for key in ("partner_empty", "partner_dots", "partner_question_mark_bang"):
        text = items[key]["partner_text"]
        if text not in by_text:
            wrong.append("wordless_partner.%s: no step" % key)
            continue
        wrong += _seed_item_wrong(_record_seed(by_text[text], text), items[key],
                                  "wordless_partner." + key)
    return clause and not wrong, {"values_that_differ": wrong, "keys changed per step": changed}


def _c8_6(folder, items, tiny_lines, run):
    """C8.6: TINY with the partners `dogs` and `Zebra crossing!` (every branch at each tau);
    S and Q with `qzx9 7vvk` (one walk per tau, stream BASE|C8), after RAW confirms that
    neither word is in a seed line of S or Q."""
    tabs = _c8_tabs(folder, "c8_6_tiny", tiny_lines)
    leaves = [leaf for text in C8_6_TINY for tau in TAU_GRID
              for leaf in _c3_enum(tabs, None, tau, 40, partner=_intake.intake(text).words)]
    absent, walks = {}, []
    big_words = _intake.intake(C8_6_BIG).words
    for name in ("S", "Q"):
        built = run.corpus(name)
        raw_cls = rawindex.Raw(_with_ids([(it[1], it[0]) for it in built["items"]])).classes["seed"]
        vocab = {w for ws in raw_cls.lines.values() for w in ws}
        absent[name] = not ({"qzx9", "7vvk"} & vocab) and set(big_words) == {"qzx9", "7vvk"}
        big = _replay(built["path"])
        for tau in TAU_GRID:
            chooser = rng.StreamChooser(rng.Stream.for_walk(run.base + "|C8", 0, 0))
            walks.append(walk.walk(big, big_words, tau=tau, seed_mode="input_word", maxlen=40,
                                   chooser=chooser))
    every = [r for r, _m, _c, _k in leaves] + walks
    clause = all(absent.values()) and len(walks) == 6 and all(
        r.seed_reason == "no_voice_word" and r.seed_candidates == [] and r.seed_word is None
        and not any(row["dir"] in ("bwd", "seed") for row in r.rows) for r in every)
    wrong = []
    for key in ("partner_dogs", "partner_zebra_crossing"):
        wrong += ["no_voice_word.%s: %s" % (key, k)
                  for k in _c3_seed_compare(_c3_seed_item(tabs, items[key])[0], items[key])]
    return clause and not wrong, {"values_that_differ": wrong, "absent_from_RAW": absent,
                                  "walks": len(every)}


def _c8_7(folder, groups):
    """C8.7: the loop `a b a` (mode none, 1/1, maxlen 4) and `a b c d e f g` at 0/1, from
    START at maxlen 4 and with partner d at maxlen 2."""
    g = groups["guard_cuts"]["items"]
    aba = _c8_tabs(folder, "c8_7_aba", _lines_of(g["line_a_b_a"]["corpus"]["log"]))
    atog = _c8_tabs(folder, "c8_7_atog", _lines_of(g["line_a_to_g"]["corpus"]["log"]))
    wrong, got1 = _c8_enum_rows(aba, "guard_cuts.a_b_a_tau_1_maxlen_4",
                                [g["a_b_a_tau_1_maxlen_4"]["enumeration"]])
    more, got2 = _c8_enum_rows(atog, "guard_cuts.start_maxlen_4", [g["start_maxlen_4"]["enumeration"]])
    wrong += more
    more, got3 = _c8_enum_rows(atog, "guard_cuts.seed_d_maxlen_2", [g["seed_d_maxlen_2"]["enumeration"]])
    wrong += more

    def look(tabs, leaves, words):
        hits = [r for r, _m, _c, _k in leaves if tuple(r.words) == words]
        if not hits:
            return None
        r = hits[0]
        x = switches.min_switches(r.words, _c5_index(tabs, ("seed",)), r.cut_bwd, r.cut_fwd)
        return {"cut": (r.cut_fwd, r.cut_bwd), "X": x["value"],
                "scope": estimator.H(tabs.by_class["seed"].fwd, r.words, r.cut_fwd, r.cut_bwd)["scope"],
                "fallbacks": surface.restore(tabs, r.words, r.cut_fwd, r.cut_bwd)[1]}
    abab = look(aba, _all_leaves(got1), ("a", "b", "a", "b"))
    abcd = look(atog, _all_leaves(got2), ("a", "b", "c", "d"))
    bcdef = look(atog, _all_leaves(got3), ("b", "c", "d", "e", "f"))
    clause = {
        "a b a b: cut_fwd, X 1 with the forward end open, H.scope cut_fwd, fallback [sep, 4]":
            abab == {"cut": (True, False), "X": 1, "scope": "cut_fwd", "fallbacks": [["sep", 4]]},
        "a b c d: cut_fwd, X 0": abcd is not None and abcd["cut"] == (True, False) and abcd["X"] == 0,
        "b c d e f: both cut, X 0, H.scope cut_both, fallbacks [sep, 0] and [sep, 5]":
            bcdef == {"cut": (True, True), "X": 0, "scope": "cut_both",
                      "fallbacks": [["sep", 0], ["sep", 5]]}}
    settings = (g["a_b_a_tau_1_maxlen_4"]["enumeration"]["seed"] is None
                and g["seed_d_maxlen_2"]["enumeration"]["seed"] == "d")
    failed = [name for name, ok in clause.items() if not ok]
    return not failed and settings and not wrong, {"values_that_differ": wrong,
                                                   "clause values that fail": failed}


def _c8_8_walks(folder, dup, long_line):
    """C8.8, walk half: the reply `a b` over the two equal lines (probability 1, X 0 with one
    run held by both at position 0); exact_prob of `w0 w1` over the long line is 1/715."""
    lines = _lines_of(dup["corpus"]["log"])
    tabs = _c8_tabs(folder, "c8_8_walks", lines)
    item = dup["reply_a_b"]
    leaves = _c3_enum(tabs, None, tuple(item["tau"]), item["maxlen"])
    x = switches.min_switches(("a", "b"), _c5_index(tabs, ("seed",)))
    clause = (len(leaves) == 1 and tuple(leaves[0][0].words) == ("a", "b") and leaves[0][1] == 1
              and not (leaves[0][0].cut_fwd or leaves[0][0].cut_bwd)
              and x["value"] == 0 and x["runs"] == [
                  {"symbols": [symbols.START, "a", "b", symbols.END],
                   "holders": [["E00000000", 0, "seed"], ["E00000001", 0, "seed"]]}])
    wrong = _c8_reply(tabs, lines, item, "duplicate_lines.reply_a_b")
    text = " ".join("w%d" % (i % 7) for i in range(5000))
    long_tabs = _c8_tabs(folder, "c8_8_long_walk", [("seed", text)])
    p = walk.exact_prob(long_tabs, ("w0", "w1"), None, (0, 1), 40)
    clause = clause and p == C8_8_LONG_P
    if _fs(p) != long_line["expected"]["P_reply_w0_w1_from_START_tau_0"]:
        wrong.append("line_of_5000_words.expected.P_reply_w0_w1_from_START_tau_0")
    return clause and not wrong, {"values_that_differ": wrong, "exact_prob_w0_w1": _fs(p)}


def _c8_9(folder, item, tiny_lines, base):
    """C8.9: TINY, then one scripted step `do you like dogs`, class partner:llm, tau 0/1."""
    script = [tuple(e) for e in item["script"]]
    path, recs, canon, replayer = _c8_steps(folder, "c8_9", tiny_lines, script,
                                            item["settings"]["tau"], base)
    before = tables.from_canonical(canon[0])
    rows = _log_rows(path, 4)
    rec = recs[0] if len(recs) == 1 else None
    tabs = replayer.tables
    clause = (script == [(C8_9_PARTNER, "partner:llm")] and rec is not None
              and rec["seed"]["word"] == "like" and rec["words"] == ["i", "like", "green", "tea"]
              and [r[:3] for r in rows] == [["E00000004", "partner:llm", "never"],
                                            ["E00000005", "self", "never"]]
              and rows[1][3:5] == ["E00000004", "ok"]
              and tabs.N == 4 and tabs.learned == before.learned
              and not tabs.by_class["partner:human"].lines
              and _changed_keys(canon[0], canon[1]) == ["said"])
    wrong = [] if rows == item["expected_log_after"] else ["expected_log_after"]
    wrong += _tables_after(tabs, item["expected_tables_after"])
    wrong += ["partner_llm_line.seed: " + k
              for k in _c3_seed_compare(_c3_seed_item(before, item["seed"])[0], item["seed"])]
    more, _got = _c8_enum_rows(before, "partner_llm_line.walk_from_seed_like",
                               [item["walk_from_seed_like"]],
                               partner=_intake.intake(C8_9_PARTNER).words)
    wrong += more
    return clause and not wrong, {"values_that_differ": wrong, "log": rows}


def _c8_11(folder, groups):
    """C8.11: one seed line `a b`, partner `a b`, every branch (FX10)."""
    item = groups["seed_rule"]["items"]["single_line_a_b_uniform"]
    tabs = _c8_tabs(folder, "c8_11", _lines_of(item["corpus"]["log"]))
    ok, count = bool(item["walks"]), 0
    for row in item["walks"]:
        leaves = _c3_enum(tabs, None, tuple(row["tau"]), row["maxlen"], partner=("a", "b"))
        seeds = {}
        for res, mass, _c, calls in leaves:
            seeds[res.seed_word] = _seed_mass(res, calls)
            ok = ok and res.seed_candidates == [("a", 0, 1), ("b", 0, 1)] and res.N == 1 \
                and res.seed_reason == "uniform_all_zero" and tuple(res.words) == ("a", "b")
        ok = ok and seeds == {"a": Fraction(1, 2), "b": Fraction(1, 2)} and sum(
            m for _r, m, _c, _k in leaves) == 1
        count += len(leaves)
    return ok, {"leaves": count}


def _c8_12(folder, groups, item):
    """C8.12: TINY8, partner `dog dog DOG`: exactly one candidate, dog."""
    tabs = _c8_tabs(folder, "c8_12", _lines_of(groups["seed_rule"]["items"]["corpus"]["log"]))
    got, leaves = _c3_seed_item(tabs, item["seed"])
    clause = (item["seed"]["partner_text"] == C8_12_PARTNER
              and all(len(r.seed_candidates) == 1 and r.seed_candidates[0][0] == "dog"
                      for r, _m, _c, _k in leaves))
    wrong = ["repeated_partner_word.seed: " + k for k in _c3_seed_compare(got, item["seed"])]
    return clause and not wrong, {"values_that_differ": wrong, "candidates": got["candidates"]}


def _c8_13(folder, groups):
    """C8.13: TINY8, partner `dog`, tau 0/1, every branch (FX10)."""
    s = groups["seed_rule"]["items"]
    lines = _lines_of(s["corpus"]["log"])
    tabs = _c8_tabs(folder, "c8_13", lines)
    leaves = _c3_enum(tabs, None, (0, 1), 40, partner=("dog",))
    ok = len(leaves) == 1
    if ok:
        r = leaves[0][0]
        fwd = sorted((row for row in r.rows if row["dir"] == "fwd"), key=lambda row: row["draw"])
        bwd = sorted((row for row in r.rows if row["dir"] == "bwd"), key=lambda row: row["draw"])
        ok = (tuple(r.words) == ("i", "love", "my", "dog") and bool(fwd) and bool(bwd)
              and fwd[0]["sym"] == symbols.END and fwd[0]["first_fwd"] is True and fwd[0]["depth"] == 1
              and bwd[0]["sym"] == "my" and bwd[0]["ctx"] == [symbols.END, "dog"]
              and bwd[0]["depth"] == 2)
    wrong = ["seed_rule.seed_dog_empty_forward_half.tau_0: " + key
             for key in _c3_reply(tabs, s["seed_dog_empty_forward_half"]["tau_0"])]
    return ok and not wrong, {"values_that_differ": wrong, "leaves": len(leaves)}


def _c8_15(folder, item, base):
    """C8.15: one seed line `yes`; scripted steps `no` and `maybe` (partner:human, 1/2)."""
    script = [tuple(e) for e in item["script"]]
    lines = _lines_of(item["log"])
    path, recs, _canon, replayer = _c8_steps(folder, "c8_15", lines, script,
                                             item["settings"]["tau"], base)
    flags = [r["whole_line"] for r in recs]
    clause = (len(flags) == 2 and flags[0]["self"] is False and flags[1]["self"] is True
              and flags[0]["seed"] is True and flags[1]["seed"] is True)
    wrong = [] if _log_rows(path, 1) == item["expected_log_after"] else ["expected_log_after"]
    wrong += _tables_after(replayer.tables, item["expected_tables_after"])
    for k, key in enumerate(("step_1", "step_2")):
        if k < len(recs):
            if flags[k] != item["expected_whole_line"][key]:
                wrong.append("expected_whole_line." + key)
            wrong += _seed_item_wrong(_record_seed(recs[k], script[k][0]), item[key + "_seed"],
                                      "repeated_own_reply.%s_seed" % key)
    more, _got = _c8_enum_rows(_c8_tabs(folder, "c8_15_walks", lines),
                               "repeated_own_reply.walk_from_START", [item["walk_from_START"]])
    wrong += more
    return clause and not wrong, {"values_that_differ": wrong, "whole_line": flags}


C8_16_MORE = (  # the cases of the C8.16 list that are calls of S12.10 and S13.2
    "ledger_for_path on TINY from START with i love zebra at tau 1/1 (S12.10)",
    "ledger_for_path on TINY from START with i love my name at tau 0/1 (S12.10)",
    "SourceIndex given the two lines () and (a) (S13.2)")
C8_16_S17 = ("permutation_test (S17.10)", "block_statistic (S17.9)")
# PREREG C8.16 writes the two calls out: (blocks, labels, train ids, test ids)
C8_16_BLOCK_STATISTIC = ({"b0": [("b0:0", "ab")],
                          "b1": [("b1:0", "abcdef"), ("b1:1", "ghijkl")],
                          "b2": [("b2:0", "cd")],
                          "b3": [("b3:0", "ef")]},
                         {"b0": "V", "b1": "H", "b2": "V", "b3": "H"}, {"b0", "b1"}, {"b2", "b3"})
C8_16_BLOCK_STATISTIC_LABEL = "voice|C8|s17_9"
C8_16_PERMUTATION_TEST = ({"b0": [("b0:0", "ab")],
                           "b1": [("b1:0", "cd")],
                           "b2": [("b2:0", "ef")],
                           "b3": [("b3:0", "")]},
                          {"b0": "V", "b1": "H", "b2": "V", "b3": "H"}, {"b0", "b1"}, {"b2", "b3"})
C8_16_PERMUTATION_B, C8_16_PERMUTATION_LABEL = 1, "voice|C8|s17_10"


def _c8_16_more(folder, tiny_lines, base=DEV_SEED):
    """C8.16: the calls of S12.10, S13.2, S17.10 and S17.9; each raises ValueError and no log
    file and no table changes (judged on a TINY log and its tables, as for the other cases).
    `base` is BASE (the streams of the two S17 calls)."""
    path, _live = _small_log(folder, "c8_16_more", tiny_lines)
    tabs = _replay(path)
    before, data = tables.canonical_bytes(tabs), path.read_bytes()
    blocks, labels, train_ids, test_ids = copy.deepcopy(C8_16_PERMUTATION_TEST)
    sb, sl, st, ss = copy.deepcopy(C8_16_BLOCK_STATISTIC)
    calls = [lambda: ledger.ledger_for_path(tabs, ("i", "love", "zebra"), None, (1, 1)),
             lambda: ledger.ledger_for_path(tabs, ("i", "love", "my", "name"), None, (0, 1)),
             lambda: switches.SourceIndex({"E00000000": (), "E00000001": ("a",)},
                                          {"E00000000": "seed", "E00000001": "seed"}),
             lambda: voice.permutation_test(blocks, labels, train_ids, test_ids,
                                            C8_16_PERMUTATION_B, base, C8_16_PERMUTATION_LABEL),
             lambda: voice.block_statistic(sb, sl, st, ss, rng.Stream.labelled(
                 base, C8_16_BLOCK_STATISTIC_LABEL))]
    cases = []
    for case, call in zip(C8_16_MORE + C8_16_S17, calls):
        exc = _raised(call)
        unchanged = tables.canonical_bytes(tabs) == before and path.read_bytes() == data
        cases.append({"case": case, "raised": type(exc).__name__, "unchanged": unchanged,
                      "ok": isinstance(exc, ValueError) and unchanged})
    return all(row["ok"] for row in cases), {"cases": cases}
C8_10_LEARNED = "E00000002"
_PARTNER = [None, "partner:human", "on_answer", None, None, "hello"]   # becomes E00000004
_REPLY = [None, "self", "never", "E00000004", "ok", "hi"]              # becomes E00000005
C8_16_APPENDS = (  # (the case of the C8.16 list, set-up rows, class, learn, answers, status, text)
    ("class user", (), "user", "now", None, None, "hello"),
    ("learn later", (), "partner:human", "later", None, None, "hello"),
    ("a seed line with learn on_answer", (), "seed", "on_answer", None, None, "hello"),
    ("a partner:llm line with learn now", (), "partner:llm", "now", None, None, "hello"),
    ("a self line with no answers", (_PARTNER,), "self", "never", None, "ok", "hi"),
    ("a self line with status null", (_PARTNER,), "self", "never", "E00000004", None, "hi"),
    ("a partner:human line with answers set", (_PARTNER,), "partner:human", "on_answer",
     "E00000004", None, "hello"),
    ("answers naming an event that does not exist", (), "self", "never", "E00000099", "ok", "hi"),
    ("answers naming a seed line", (), "self", "never", "E00000000", "ok", "hi"),
    ("a second self line answering the same partner line", (_PARTNER, _REPLY), "self", "never",
     "E00000004", "ok", "hi again"),
    ("appending the text \\ud800", (), "seed", "now", None, None, "\ud800"),
)
C8_16_TINY_ALONE = "a fresh copy of the TINY log"
C8_16_H_CASE = "H of the TINY voice forward table with no word and both ends cut (S7.9)"
C8_16_SET_UP = {  # lead's ruling B7: a case run on more than the TINY log says so, and why
    "a self line with no answers": (
        "a fresh copy of the TINY log plus one partner:human line E00000004 (learn on_answer)",
        "TINY holds no partner line, so on TINY alone every self line is refused for having "
        "no line to answer (S3.7); with E00000004 there to answer, the missing answers is "
        "the only fault, so the refusal tests the rule the case names. This set-up is "
        "stricter than PREREG C8.16's 'a fresh copy of the TINY log'"),
    "a self line with status null": (
        "a fresh copy of the TINY log plus one partner:human line E00000004 (learn on_answer)",
        "the self line answers E00000004, so the null status is its only fault (S3.7); on "
        "TINY alone it would be refused for the missing partner line as well. This set-up is "
        "stricter than PREREG C8.16's 'a fresh copy of the TINY log'"),
    "a partner:human line with answers set": (
        "a fresh copy of the TINY log plus one partner:human line E00000004 (learn on_answer)",
        "answers names E00000004, an existing partner line, so the answers field being set "
        "is the only fault (S3.7)"),
    "a second self line answering the same partner line": (
        "a fresh copy of the TINY log plus E00000004 (partner:human, learn on_answer) and "
        "E00000005 (self, answers E00000004)",
        "the rule of S3.8 needs a partner line that is already answered once"),
}
C8_16_WALK_PARTNER = ("my", "dog")                 # PREREG C8.16: the walk cases
C8_16_WALK_DEFAULTS = {"tau": (1, 2), "seed_mode": "input_word", "maxlen": 40}
C8_16_WALK = (  # (the case of the C8.16 list, the argument it sets)
    ("maxlen 0", {"maxlen": 0}),
    ("maxlen -1", {"maxlen": -1}),
    ("tau (3, 2)", {"tau": (3, 2)}),
    ("tau (-1, 2)", {"tau": (-1, 2)}),
    ("tau (1, 0)", {"tau": (1, 0)}),
    ("tau (2, 4)", {"tau": (2, 4)}),
    ("tau (0, 2)", {"tau": (0, 2)}),
    ("tau 0.5", {"tau": 0.5}),
    ("seed mode keyword", {"seed_mode": "keyword"}),
)
C8_16_FILES = (  # (the case of the C8.16 list, the fault written into the second record)
    ("opening a log file whose second event id is E00000005", "event id"),
    ("opening a log file whose kind is note", "kind"),
    ("opening a log file whose payload lacks learn", "lacks learn"),
    ("opening a log file whose payload has a sixth key", "sixth key"),
)


def _canonical_literal(data, want):
    """True when canonical bytes have the length and sha256 of a fixture value."""
    return {"bytes": len(data), "sha256": errors.sha256_hex(data)} == want


def _c8_2_tables(folder, item, fx11):
    """C8.2, table half: the ten cells of S5.10 and the canonical bytes of FX11."""
    path, _live = _small_log(folder, "c8_2", _lines_of(item["corpus"]["log"]))
    tabs = _replay(path)
    data = tables.canonical_bytes(tabs)
    wrong = _table_literals(tabs, item["corpus"])
    if [row[:6] for row in json.loads(data.decode("utf-8"))["cells"]] != item["cells_of_S5_10"]:
        wrong.append("cells_of_S5_10")
    if (item["canonical"] != "groups.canonical_bytes.items.one_line_Yes"
            or data != fx11["text"].encode("utf-8")
            or not _canonical_literal(data, {"bytes": fx11["bytes"], "sha256": fx11["sha256"]})):
        wrong.append("canonical")
    return not wrong, {"values_that_differ": wrong}


def _c8_3_tables(folder, two, one):
    """C8.3, table half: the corpus values of the logs `Hello there!` and `My name is HAL.`
    (N, df, learned, words, lines, V, n_0, q_0) and the canonical bytes of the second."""
    wrong = []
    for name, item in (("two_word_line", two), ("one_line", one)):
        path, _live = _small_log(folder, "c8_3_" + name, _lines_of(item["corpus"]["log"]))
        tabs = _replay(path)
        wrong += [name + ".corpus." + key for key in _table_literals(tabs, item["corpus"])]
        if "canonical" in item and not _canonical_literal(tables.canonical_bytes(tabs),
                                                          item["canonical"]):
            wrong.append(name + ".canonical")
    return not wrong, {"values_that_differ": wrong}


def _c8_4_tables(folder, item):
    """C8.4, table half: the corpus values of the log `a a a`, and the forward source list
    of `a` after the empty context: every position of the word, 1, 2 and 3 (S18.8). The
    seed row of the ledger, which must carry that list, waits for the walk."""
    path, _live = _small_log(folder, "c8_4", _lines_of(item["corpus"]["log"]))
    tabs = _replay(path)
    wrong = _table_literals(tabs, item["corpus"])
    support = [list(entry) for entry in tabs.by_class["seed"].fwd.src[0].get((), {}).get("a", ())]
    if support != item["seed_row_support"]:
        wrong.append("seed_row_support: the forward source list of a")
    return not wrong, {"values_that_differ": wrong, "forward_sources_of_a": support}


def _c8_8_tables(folder, duplicate, long_line, oracles):
    """C8.8, table half: the forward cells of two equal lines; the line of 5,000 words."""
    path, _live = _small_log(folder, "c8_8_duplicates", _lines_of(duplicate["corpus"]["log"]))
    tabs = _replay(path)
    forward = [row for row in json.loads(tables.canonical_bytes(tabs).decode("utf-8"))["cells"]
               if row[1] == "fwd"]
    wrong = _table_literals(tabs, duplicate["corpus"])
    if forward != duplicate["cells"] or any(
            row[5] != 2 or [entry[0] for entry in row[6]] != ["E00000000", "E00000001"]
            for row in forward):
        wrong.append("duplicate_lines.cells")

    text = " ".join("w%d" % (i % 7) for i in range(5000))
    if (len(text) != long_line["line_chars"]
            or errors.sha256_hex(text.encode("utf-8")) != long_line["line_sha256"]):
        wrong.append("line_of_5000_words: the line")
    path, _live = _small_log(folder, "c8_8_long_line", [("seed", text)])
    tabs = _replay(path)
    fwd = tabs.by_class["seed"].fwd
    zero = fwd.c[0].get((), {})
    got = {"N": tabs.N, "words": len(tabs.by_class["seed"].lines.get("E00000000", ())),
           "V": len(zero), "n0": fwd.n[0].get((), 0),
           "forward_cells": sum(len(row) for k in (0, 1, 2) for row in fwd.c[k].values()),
           "c2_w0_w1": sorted([w, count] for w, count in fwd.c[2].get(("w0", "w1"), {}).items())}
    wrong += ["line_of_5000_words." + key for key in got if got[key] != long_line["expected"][key]]
    c1b_parts = _c1b_corpus(oracles, [("E00000000", "seed", text)], tabs, _log_lines(path)[1])
    if not all(c1b_parts[part] for part in C1B_PARTS[:4]):
        wrong.append("line_of_5000_words: C1b.1 to C1b.4")
    return not wrong, {"values_that_differ": wrong, "long_line": got, "long_line_C1b": c1b_parts}


def _c8_10(folder, item):
    """C8.10: wordless corpus lines are logged and change no table."""
    path, _live = _small_log(folder, "c8_10", _lines_of(item["corpus"]["log"]))
    events = LineLog(path).events()
    tabs = tables.build_tables(events)
    data = tables.canonical_bytes(tabs)
    ids_named = sorted(set(re.findall("E[0-9]{8}", data.decode("utf-8"))))
    ids_in_lines = sorted(lid for ct in tabs.by_class.values() for lid in ct.lines)
    lone_path, _live = _small_log(folder, "c8_10_yes_alone", [("seed", "yes")])
    wrong = _table_literals(tabs, item["corpus"])
    if not _canonical_literal(data, item["canonical"]):
        wrong.append("canonical")
    if not _canonical_literal(tables.canonical_bytes(_replay(lone_path)),
                              item["canonical_of_the_plain_line_yes_alone"]):
        wrong.append("canonical_of_the_plain_line_yes_alone")
    ok = (len(events) == 4 and tabs.N == 1 and tabs.learned == [C8_10_LEARNED]
          and ids_in_lines == [C8_10_LEARNED] and ids_named == [C8_10_LEARNED] and not wrong)
    return ok, {"events": len(events), "N": tabs.N, "learned": list(tabs.learned),
                "ids_in_lines": ids_in_lines, "ids_named_in_the_canonical_form": ids_named,
                "values_that_differ": wrong}


def _c8_14(folder, item, tiny_lines):
    """C8.14: a partner line that is never answered is never learned."""
    path, live = _small_log(folder, "c8_14", tiny_lines)
    tiny_alone = tables.canonical_bytes(live.tables)
    ids = _append_rows(LineLog(path), [item["appended"]], live)
    events = LineLog(path).events()
    again = tables.Replayer()
    for event in events:
        again.apply(event)
    last = events[-1]
    written = [last.event_id] + [last.payload[key] for key in
                                 ("class", "learn", "answers", "status", "text")]
    data = tables.canonical_bytes(again.tables)
    ok = (ids == [item["appended"][0]] and written == item["appended"] and len(events) == 5
          and data == tiny_alone == tables.canonical_bytes(live.tables)
          and _canonical_literal(data, item["expected_canonical_after_replay"])
          and sorted(again.pending) == sorted(live.pending) == ids)
    return ok, {"appended": written, "replay_equals_tiny_alone": data == tiny_alone,
                "bytes": len(data), "sha256": errors.sha256_hex(data),
                "pending": sorted(again.pending)}


def _c8_17(folder, item):
    """C8.17: learned order differs from log order. Live tables and replay."""
    expected = item["expected"]
    path = folder / "c8_17.jsonl"
    if path.exists():                                      # lead's ruling E11
        raise FileExistsError(str(path))
    live = tables.Replayer()
    ids = _append_rows(LineLog(path), item["log"], live)   # LineLog and apply, no driver
    again = tables.Replayer()
    for event in LineLog(path).events():
        again.apply(event)
    wrong = [] if ids == [row[0] for row in item["log"]] else ["event ids"]
    seen = {}
    for label, replayer in (("live", live), ("replay", again)):
        tabs = replayer.tables
        data = tables.canonical_bytes(tabs)
        obj = json.loads(data.decode("utf-8"))
        cell, case = expected["heard_forward_cell_c0_hal"], expected["heard_case_row_hal"]
        heard = tabs.by_class["partner:human"]
        got = {
            "N": tabs.N, "df": obj["df"], "learned": obj["learned"], "lines": obj["lines"],
            "said": obj["said"], "pending_after": sorted(replayer.pending),
            "heard_forward_cell_c0_hal": next((r for r in obj["cells"] if r[:5] == cell[:5]), None),
            "heard_case_row_hal": next((r for r in obj["case"] if r[:3] == case[:3]), None),
            "canonical": {"bytes": len(data), "sha256": errors.sha256_hex(data)},
        }
        wrong += [label + ": " + key for key in expected if got.get(key) != expected[key]]
        if data != item["canonical_text"].encode("utf-8"):
            wrong.append(label + ": canonical_text")
        if (heard.fwd.c[0].get((), {}).get("hal") != cell[5]
                or [list(e) for e in heard.fwd.src[0].get((), {}).get("hal", ())] != cell[6]
                or heard.case.get("hal", {}).get(case[2]) != case[3:]):
            wrong.append(label + ": the heard cell or case entry, read from the tables")
        seen[label] = got["canonical"]
    return not wrong and sorted(expected) == sorted(got), {"values_that_differ": wrong,
                                                           "canonical": seen}


def _c8_16_file(fault=None):
    """The bytes of a two-line log file written by test code, not by LineLog, with one
    fault in its second record (S3.12). With no fault it is a good log."""
    records = [{"schema_version": 1, "event_id": "E%08d" % place, "kind": "line",
                "session": "c8_16", "turn": place, "actor": "operator",
                "observed_at": float(place), "provenance": {}, "authorization": None,
                "payload": {"text": "a b", "class": "seed", "learn": "now", "answers": None,
                            "status": None}} for place in (0, 1)]
    second = records[1]
    if fault == "event id":
        second["event_id"] = "E00000005"
    elif fault == "kind":
        second["kind"] = "note"
    elif fault == "lacks learn":
        del second["payload"]["learn"]
    elif fault == "sixth key":
        second["payload"]["extra"] = None
    elif fault is not None:
        raise ValueError(fault)
    return "".join(json.dumps(record, ensure_ascii=False, allow_nan=False, sort_keys=True,
                              separators=(",", ":")) + "\n" for record in records).encode("utf-8")


def _c8_16_log(folder, tiny_lines, base=DEV_SEED):
    """C8.16, the cases that are calls of LineLog, of the run folder, of H (S7.9) and of
    walk (maxlen, tau, seed mode): each raises ValueError (the run folder: any exception)
    and no log file and no table changes. `base` is BASE (the walk cases' stream)."""
    tiny_path, _live = _small_log(folder, "c8_16_tiny", tiny_lines)
    tiny_bytes = tiny_path.read_bytes()
    cases = []
    for number, (case, setup, cls, learn, answers, status, text) in enumerate(C8_16_APPENDS):
        path = folder / ("c8_16_append_%02d.jsonl" % number)
        path.write_bytes(tiny_bytes)                       # a fresh copy of the TINY log
        log = LineLog(path)
        _append_rows(log, setup)
        before = path.read_bytes()
        tables_before = tables.canonical_bytes(_replay(path))
        exc = _raised(lambda: log.append_line(text, cls, "c8_16", len(log), learn=learn,
                                              answers=answers, status=status))
        unchanged = (path.read_bytes() == before
                     and tables.canonical_bytes(_replay(path)) == tables_before)
        row = {"case": case, "raised": type(exc).__name__, "unchanged": unchanged,
               "ok": isinstance(exc, ValueError) and unchanged, "log": C8_16_TINY_ALONE}
        if setup:
            row["log"], row["why"] = C8_16_SET_UP[case]
        cases.append(row)
    for number, (case, fault) in enumerate(C8_16_FILES):
        path = folder / ("c8_16_file_%02d.jsonl" % number)
        data = _c8_16_file(fault)
        path.write_bytes(data)
        exc = _raised(lambda: LineLog(path))
        unchanged = path.read_bytes() == data
        cases.append({"case": case, "raised": type(exc).__name__, "unchanged": unchanged,
                      "ok": isinstance(exc, ValueError) and unchanged})
    # the file with no fault opens, and LineLog writes the same bytes for the same lines
    good = folder / "c8_16_file_good.jsonl"
    good.write_bytes(_c8_16_file())
    twin = folder / "c8_16_file_twin.jsonl"
    twin_log = LineLog(twin)
    for place in (0, 1):
        twin_log.append_line("a b", "seed", "c8_16", place, learn="now")
    control = len(LineLog(good).events()) == 2 and twin.read_bytes() == good.read_bytes()
    made = paths.new_run_dir("c8_16_run_folder", root=folder)
    (made / "kept.txt").write_bytes(b"kept")
    exc = _raised(lambda: paths.new_run_dir("c8_16_run_folder", root=folder))
    unchanged = sorted(p.name for p in made.iterdir()) == ["kept.txt"]
    cases.append({"case": "creating a run folder that exists", "raised": type(exc).__name__,
                  "unchanged": unchanged, "ok": exc is not None and unchanged})
    # S7.9: H of the TINY voice forward table with no word and both ends cut
    tiny_tables = _replay(tiny_path)
    tables_before = tables.canonical_bytes(tiny_tables)
    exc = _raised(lambda: estimator.H(tiny_tables.by_class["seed"].fwd, (),
                                      cut_fwd=True, cut_bwd=True))
    unchanged = (tiny_path.read_bytes() == tiny_bytes
                 and tables.canonical_bytes(tiny_tables) == tables_before)
    cases.append({"case": C8_16_H_CASE, "raised": type(exc).__name__, "unchanged": unchanged,
                  "ok": isinstance(exc, ValueError) and unchanged})
    # the maxlen, tau and seed-mode cases: one direct call of walk on the TINY tables each
    for case, changed in C8_16_WALK:
        args = dict(C8_16_WALK_DEFAULTS, **changed)
        stream = rng.Stream.for_walk(base + "|C8", 0, 0)
        exc = _raised(lambda: walk.walk(tiny_tables, C8_16_WALK_PARTNER,
                                        chooser=rng.StreamChooser(stream), **args))
        unchanged = (tiny_path.read_bytes() == tiny_bytes
                     and tables.canonical_bytes(tiny_tables) == tables_before)
        cases.append({"case": case, "raised": type(exc).__name__, "unchanged": unchanged,
                      "draws_before_the_refusal": stream.draws,
                      "ok": isinstance(exc, ValueError) and unchanged})
    ok = (control and len(cases) == len(C8_16_APPENDS) + len(C8_16_FILES) + 2 + len(C8_16_WALK)
          and all(row["ok"] for row in cases))
    return ok, {"cases": cases, "the_file_with_no_fault_is_a_good_log": control}


def _both(first, second):
    """A row made of two halves: (ok, evidence) of each."""
    return first[0] and second[0], {"tables": first[1], "walks": second[1]}


def c8(run):
    """C8: degenerate cases (PREREG C8). Built in full: every row, C8.16 with the calls of
    S17.9 and S17.10 (slice 10)."""
    groups = fixtures()["groups"]
    items = groups["c8_degenerate"]["items"]
    tiny_lines = _lines_of(groups["tiny"]["items"]["corpus"]["log"])
    folder = run.new_dir("c8")
    for name in ("S", "Q"):
        run.corpus(name)             # built by the caller before any check (ruling B3)
    results = {
        "C8.1": _c8_1(folder, items["empty_corpus"], run.base),
        "C8.2": _both(_c8_2_tables(folder, items["one_word_line"],
                                   groups["canonical_bytes"]["items"]["one_line_Yes"]),
                      _c8_2_walks(folder, items["one_word_line"])),
        "C8.3": _both(_c8_3_tables(folder, items["two_word_line"], items["one_line"]),
                      _c8_3_walks(folder, items["two_word_line"], items["one_line"])),
        "C8.4": _both(_c8_4_tables(folder, items["line_a_a_a"]),
                      _c8_4_walks(folder, items["line_a_a_a"])),
        "C8.5": _c8_5(folder, items["wordless_partner"], tiny_lines, run.base),
        "C8.6": _c8_6(folder, items["no_voice_word"], tiny_lines, run),
        "C8.7": _c8_7(folder, groups),
        "C8.8": _both(_c8_8_tables(folder, items["duplicate_lines"], items["line_of_5000_words"],
                                   oracle_load.load()),
                      _c8_8_walks(folder, items["duplicate_lines"], items["line_of_5000_words"])),
        "C8.9": _c8_9(folder, items["partner_llm_line"], tiny_lines, run.base),
        "C8.10": _c8_10(folder, items["wordless_corpus_lines"]),
        "C8.11": _c8_11(folder, groups),
        "C8.12": _c8_12(folder, groups, items["repeated_partner_word"]),
        "C8.13": _c8_13(folder, groups),
        "C8.14": _c8_14(folder, items["unanswered_partner_line"], tiny_lines),
        "C8.15": _c8_15(folder, items["repeated_own_reply"], run.base),
        "C8.17": _c8_17(folder, items["learned_order_differs_from_log_order"]),
    }
    log16 = _c8_16_log(folder, tiny_lines, run.base)
    more16 = _c8_16_more(folder, tiny_lines, run.base)
    results["C8.16"] = (log16[0] and more16[0],
                        {"cases": log16[1]["cases"] + more16[1]["cases"],
                         "the_file_with_no_fault_is_a_good_log":
                             log16[1]["the_file_with_no_fault_is_a_good_log"]})
    parts = {row: results[row][0] for row in C8_ROWS}
    partly = {row: {"built_half_passes": False, "waiting": why} for row, why in C8_PARTLY.items()}
    evidence = {row: results[row][1] for row in C8_ROWS}
    return _check(
        all(parts.values()) and not C8_WAITING and not C8_PARTLY,
        check="C8",
        base=run.base,
        parts=parts,
        partly=partly,
        waiting=list(C8_WAITING),
        evidence=evidence,
        fixture_items={
            "c8_degenerate": sorted(items),
            "canonical_bytes": ["one_line_Yes", "tiny_four_replies"],
            "guard_cuts": ["a_b_a_tau_1_maxlen_4", "line_a_b_a", "line_a_to_g",
                           "seed_d_maxlen_2", "start_maxlen_4"],
            "seed_rule": ["corpus", "seed_dog_empty_forward_half", "single_line_a_b_uniform"]},
        fixture_values_left_to_other_checks={
            "c8_degenerate.refused_inputs": "a pointer to the list of C8.16 (read)",
            "c8_degenerate.loop_corpus_maxlen_4": "a pointer to guard_cuts.a_b_a_tau_1_maxlen_4",
            "c8_degenerate.no_voice_word.walk, wordless_partner.walk":
                "pointers to tiny.enumerations (compared by C3)"},
        steps={"session": C8_STEP_SESSION, "run_seed": run.base + "|C8", "seed_mode": "input_word",
               "maxlen": 40},
        true_by_construction=[],
        input_fidelity_guards=C8_GUARDS,
        lead_added_conditions=C8_LEAD_ADDED,
    )


# ---------------------------------------------------------------------------- C9
C9_PARTS = ("C9.1", "C9.2", "C9.3", "C9.6", "C9.7")
C9_ORDER_LABEL = "voice|C9|order"          # PREREG C9, "Blocks"
C9_1_LINES = 73                            # C9.1: the normalised lines 0 to 72 of S
C9_1_PREFIXES = (1, 3, 5)                  # C9.1: their first 1, 3 and 5 characters
C9_1_TOL = 1e-9                            # C9.1: the 28 probabilities sum to 1 within 1e-9
C9_1_CHARS = 17                            # C9.1: FX14, `chars` of the string is 17
C9_7_TOL = 1e-9                            # C9.7 parts 1 and 4
C9_PART4_FITS = 6                          # C9.7 part 4: the observed fit and five permutations
# The 65 permutation tests (PREREG C9.3, C9.7; read-outs P6.7, P6.11 to P6.13): (name, the
# slice ORD[first:last], the planted share (a, b) of the H blocks or None, B, stream label)
C9_TESTS = (("C9.3", 0, 240, (1, 1), 199, "voice|C9c|1/1"),
            ("P6.7", 0, 240, (1, 10), 199, "voice|C9c|1/10"),
            ("P6.11 f=1/2", 0, 240, (1, 2), 199, "voice|C9c|1/2"),
            ("P6.11 f=1/4", 0, 240, (1, 4), 199, "voice|C9c|1/4"),
            ("P6.12", 240, 480, None, 999, "voice|C9d")) + tuple(
    ("P6.13 d=%d" % d, 60 * d, 60 * d + 60, None, 99, "voice|C9e|%d" % d) for d in range(60))
C9_REPEATED = ("P6.11 f=1/4",) + tuple("P6.13 d=%d" % d for d in range(5))    # C9.7 part 1
C9_PART4 = tuple(spec[0] for spec in C9_TESTS if spec[0] != "P6.7")          # C9.7 part 4: 64
C9_TIE = ({"t0": [("t0:0", "aaaa")], "t1": [("t1:0", "bbbb")],              # C9.7 part 5
           "t2": [("t2:0", "aaaa")], "t3": [("t3:0", "bbbb")]},
          {"t0": "V", "t1": "H", "t2": "V", "t3": "H"}, {"t0", "t1"}, {"t2", "t3"})
C9_TIE_B, C9_TIE_LABEL = 99, "voice|C9g|tie"
C9_READINGS = [  # where PREREG C9 names no input or rule, the smallest reading (reported)
    "block id: corpus + ':' + dialogue_id (the item id without its ':' + utt); 'block-id "
    "order' (S17.9, S17.10) is the sorted order of these ids",
    "two thirds of a list of n blocks are its first 2n // 3 (160 of 240, 40 of 60)",
    "C9.1: the probabilities at a context x are LetterPrior.prob(x + s, len(x)) of the model "
    "voice.train gave, for the 28 symbols s, so a context that ends in a space is kept as "
    "it is (LetterPrior.distribution would strip it); the empty model is checked at the "
    "same 220 contexts, each probability == 1/28",
    "C9.2 names no inputs: two models trained on the 349 lines of S (the second on them in "
    "reverse order) and D == 0.0 on every block of the voice-check file that has a "
    "character; D None with a heard model trained on no line and on two lines with no "
    "normalised character; VoiceLeakError for a voice-model id and a heard-model id in D, "
    "and for a model's own id in bpc; the two-line block is the first two lines of ORD[0], "
    "the test-side model a vendored LetterPrior trained on S, compared with ==",
    "C9.6 and C9.7: the fits are rebuilt by check code from the labels it builds with "
    "rng.shuffle and the streams S17.10 names; part 4's statistic is computed by "
    "tests/voiceside.py from the two sets the C9.6 call of equalise returned"]


def _c9_blocks():
    """The blocks of PREREG C9: each dialogue of pool_voicecheck_v1.jsonl, all its lines in
    file order as items (corpus:dialogue_id:utt, text). Returns (blocks, ids in file order)."""
    blocks, order = {}, []
    for row in corpus.load_voicecheck().rows:
        block_id = row["corpus"] + ":" + row["dialogue_id"]
        if block_id not in blocks:
            blocks[block_id] = []
            order.append(block_id)
        blocks[block_id].append((row["corpus"] + ":" + row["dialogue_id"] + ":" + str(row["utt"]),
                                 row["text"]))
    return blocks, order


def _c9_rotated(j, share):
    """PREREG C9, the planted change: line j (from 0) is rotated when
    ((j + 1) * a) // b > (j * a) // b for the share f = a/b."""
    a, b = share
    return ((j + 1) * a) // b > (j * a) // b


def _c9_input(blocks, ordered, first, last, share):
    """One test's input: the blocks ORD[first:last] (H blocks with the share `share` of their
    lines rotated by codecs rot_13), the labels by place (even V, odd H), the train ids
    (the first two thirds) and the test ids (the last third)."""
    chosen = ordered[first:last]
    labels = {block_id: ("V" if place % 2 == 0 else "H") for place, block_id in enumerate(chosen)}
    cut = 2 * len(chosen) // 3
    data = {}
    for block_id in chosen:
        items = blocks[block_id]
        if share is not None and labels[block_id] == "H":
            items = [(item_id, codecs.encode(text, "rot_13") if _c9_rotated(j, share) else text)
                     for j, (item_id, text) in enumerate(items)]
        data[block_id] = list(items)
    return data, labels, set(chosen[:cut]), set(chosen[cut:])


def _c9_fit(base, label, r, labels, train_order, test_order):
    """The labels of fit r of a test (r = 0: the given labels) as check code builds them with
    shuffle and the streams S17.10 names, and the stream label of that fit's equalising."""
    if r == 0:
        return dict(labels), label + "|obs"
    stem = label + "|perm|" + str(r)
    new = dict(labels)
    for ids, part in ((train_order, "|train"), (test_order, "|test")):
        new.update(zip(ids, rng.shuffle([labels[b] for b in ids],
                                        rng.Stream.labelled(base, stem + part))))
    return new, stem + "|eq"


def _c9_sizes(labels, train_ids, test_ids):
    """[train V, train H, test V, test H] of a labelling."""
    return [sum(1 for b in ids if labels.get(b) == x) for ids in (train_ids, test_ids)
            for x in ("V", "H")]


class _C9Tally:
    """What C9.6 and C9.7 parts 1 to 4 counted, with the first failures."""

    def __init__(self):
        self.fits, self.fit_faults = 0, []
        self.fits_ok = 0
        self.labellings, self.labellings_ok, self.labelling_faults = 0, 0, []
        self.part1, self.part2 = {}, {}
        self.part4, self.part4_ok, self.part4_faults, self.part4_worst = 0, 0, [], 0.0
        self.part1_worst = 0.0
        self.largest_gap, self.largest_gap_share = None, None

    def gap(self, info):
        if info["target"] > 0:
            share = info["gap"] / info["target"]
            if self.largest_gap is None or info["gap"] > self.largest_gap:
                self.largest_gap = info["gap"]
            if self.largest_gap_share is None or share > self.largest_gap_share:
                self.largest_gap_share = share


def _c9_test(base, spec, blocks, ordered, tally, repeated=C9_REPEATED, part4=C9_PART4):
    """One permutation test: the call of permutation_test, then C9.6 on every fit, C9.7 part
    2, part 3 on every permutation, part 1 if the test is one of `repeated`, part 4 on the
    first C9_PART4_FITS fits if it is one of `part4`. Returns the returned result."""
    name, first, last, share, b, label = spec
    data, labels, train_ids, test_ids = _c9_input(blocks, ordered, first, last, share)
    res = voice.permutation_test(data, labels, train_ids, test_ids, b, base, label)
    train_order, test_order = sorted(train_ids), sorted(test_ids)
    given = _c9_sizes(labels, train_ids, test_ids)
    own = []
    for r in range(b + 1):
        labels_r, fit_label = _c9_fit(base, label, r, labels, train_order, test_order)
        if r >= 1:   # C9.7 part 3: the permuted labelling keeps the ids and the group sizes
            tally.labellings += 1
            good = (set(labels_r) == train_ids | test_ids and not train_ids & test_ids
                    and all(labels_r[x] in ("V", "H") for x in labels_r)
                    and _c9_sizes(labels_r, train_ids, test_ids) == given)
            tally.labellings_ok += good
            if not good and len(tally.labelling_faults) < KEEP:
                tally.labelling_faults.append([name, r])
        # C9.6: the two training sets rebuilt from these labels, equalised by the package
        voice_set = [item for x in train_order if labels_r[x] == "V" for item in data[x]]
        heard_set = [item for x in train_order if labels_r[x] == "H" for item in data[x]]
        kept_v, kept_h, info = voice.equalise(voice_set, heard_set,
                                              rng.Stream.labelled(base, fit_label))
        faults, _want = voiceside.equalise_faults(voice_set, heard_set, kept_v, kept_h, info)
        tally.fits += 1
        tally.fits_ok += not faults
        tally.gap(info)
        if faults and len(tally.fit_faults) < KEEP:
            tally.fit_faults.append([name, r, faults])
        statistic = None
        if name in repeated:   # C9.7 part 1: check code repeats every fit
            statistic = voice.block_statistic(data, labels_r, train_ids, test_ids,
                                              rng.Stream.labelled(base, fit_label))
            own.append(statistic)
        if name in part4 and r < C9_PART4_FITS:   # C9.7 part 4: the vendored model alone
            if statistic is None:
                statistic = voice.block_statistic(data, labels_r, train_ids, test_ids,
                                                  rng.Stream.labelled(base, fit_label))
            side = voiceside.statistic(kept_v, kept_h, data, labels_r, test_ids)
            diff = None if side is None else abs(side - statistic)
            good = diff is not None and diff <= C9_7_TOL
            tally.part4 += 1
            tally.part4_ok += good
            if diff is not None:
                tally.part4_worst = max(tally.part4_worst, diff)
            if not good and len(tally.part4_faults) < KEEP:
                tally.part4_faults.append([name, r, side, statistic])
    # C9.7 part 2: the returned B, an integer count from 0 to B, p by the formula
    count_ge = res.get("count_ge")
    tally.part2[name] = (res.get("B") == b and type(count_ge) is int and 0 <= count_ge <= b
                         and res.get("p") == (1 + count_ge) / (1 + b))
    if name in repeated:
        t_obs = own[0]
        count = sum(1 for t in own[1:] if abs(t) >= abs(t_obs))
        tally.part1_worst = max(tally.part1_worst, abs(t_obs - res["T_obs"]))
        tally.part1[name] = {"T_obs within 1e-9": abs(t_obs - res["T_obs"]) <= C9_7_TOL,
                             "count_ge equals the count of check code": count == count_ge,
                             "p == (1 + count) / (1 + B)": res["p"] == (1 + count) / (1 + b),
                             "count": count}
    return {"T_obs": res["T_obs"], "B": res["B"], "count_ge": count_ge, "p": res["p"],
            "blocks": len(data), "group_sizes": given}


def _c9_1(seed_texts, fx14):
    """C9.1: a proper distribution at the 220 contexts; 1/28 from a model trained on
    nothing; FX14."""
    model = voice.train([("S:%d" % i, text) for i, text in enumerate(seed_texts)], "S")
    empty = voice.train([], "nothing")
    symbols28 = voiceside.letter_symbols()
    contexts = [""] + [voiceside.normalize(seed_texts[i])[:n]
                       for i in range(C9_1_LINES) for n in C9_1_PREFIXES]
    worst, smallest, uniform = 0.0, None, True
    for ctx in contexts:
        probs = [model.prior.prob(ctx + s, len(ctx)) for s in symbols28]
        worst = max(worst, abs(math.fsum(probs) - 1.0))
        smallest = min(probs) if smallest is None else min(smallest, min(probs))
        uniform = uniform and all(empty.prior.prob(ctx + s, len(ctx)) == 1 / 28
                                  for s in symbols28)
    fx_ok = (voice.chars(fx14["text"]) == fx14["chars"] == C9_1_CHARS
             and voiceside.chars(fx14["text"]) == C9_1_CHARS
             and voiceside.normalize(fx14["text"]) == fx14["normalised"])
    ok = (len(symbols28) == 28 and worst <= C9_1_TOL and smallest > 0 and uniform and fx_ok)
    return ok, {"contexts": len(contexts), "largest |sum - 1|": worst,
                "smallest probability": smallest, "empty model gives 1/28": uniform,
                "misc.normalised_characters_example": fx_ok}


def _c9_2(seed_texts, blocks, ordered):
    """C9.2: identities (see C9_READINGS for the inputs, which PREREG C9.2 does not name)."""
    items = [("S:%d" % i, text) for i, text in enumerate(seed_texts)]
    one, two = voice.train(items, "same lines"), voice.train(list(reversed(items)), "same again")
    zero, judged, left_out = True, 0, 0
    for block_id in ordered:
        if sum(voiceside.chars(t) for _i, t in blocks[block_id]) == 0:
            left_out += 1
            continue
        judged += 1
        zero = zero and voice.D(blocks[block_id], one, two) == 0.0
    first, second = blocks[ordered[0]], blocks[ordered[1]]
    nothing = voice.train([], "nothing")
    no_char = voice.train([("w:0", ""), ("w:1", " \t ")], "no character")
    none_ok = (voice.D(first, one, nothing) is None and voice.D(first, one, no_char) is None)
    heard = voice.train(second, "heard")
    leaks = {"an id of the voice model, in D": _raised(lambda: voice.D([items[0]], one, heard)),
             "an id of the heard model, in D": _raised(lambda: voice.D([second[0]], one, heard)),
             "a model's own id, in bpc": _raised(lambda: voice.bpc(one, [items[0]]))}
    leak_ok = all(isinstance(exc, errors.VoiceLeakError) for exc in leaks.values())
    prior = voiceside.trained(seed_texts)
    (b1, c1), (b2, c2) = (voiceside.line_score(prior, t) for _i, t in first[:2])
    want = (b1 + b2) / (c1 + c2)
    got = voice.bpc(one, first[:2])
    ok = zero and judged > 0 and none_ok and leak_ok and len(first) >= 2 and got == want
    return ok, {"D == 0.0 on every block with a character": zero, "blocks judged": judged,
                "blocks with no character": left_out, "D None for a heard model with no "
                "character": none_ok,
                "VoiceLeakError": {k: type(v).__name__ for k, v in leaks.items()},
                "bpc of two lines": {"package": got, "test side": want}}


def _c9_readouts(results):
    """The calibration read-outs P6.7 and P6.11 to P6.13 with their words (P6.14). They do
    not enter the verdict of C9."""
    def word(ok):
        return "WITHIN_RANGE" if ok else "OUTSIDE_RANGE"

    def row(name):
        return {k: results[name][k] for k in ("T_obs", "count_ge", "p")}
    t = {f: results[n]["T_obs"] for f, n in (("1/1", "C9.3"), ("1/2", "P6.11 f=1/2"),
                                             ("1/4", "P6.11 f=1/4"))}
    p611 = {"f=1/2": row("P6.11 f=1/2"), "f=1/4": row("P6.11 f=1/4"),
            "ordering T_obs(1/1) > T_obs(1/2) > T_obs(1/4)": t["1/1"] > t["1/2"] > t["1/4"],
            "words": {
                "f=1/2: T_obs > 0 and p <= 0.01": word(results["P6.11 f=1/2"]["T_obs"] > 0
                                                       and results["P6.11 f=1/2"]["p"] <= 0.01),
                "f=1/4: T_obs > 0 and p <= 0.01": word(results["P6.11 f=1/4"]["T_obs"] > 0
                                                       and results["P6.11 f=1/4"]["p"] <= 0.01),
                "the ordering holds": word(t["1/1"] > t["1/2"] > t["1/4"])},
            "a-priori probability": "no a-priori probability was computed"}
    p612 = dict(row("P6.12"), words={"p > 0.01": word(results["P6.12"]["p"] > 0.01)},
                **{"a-priori probability": "about 99.0%"})
    null = [results["P6.13 d=%d" % d] for d in range(60)]
    at10 = sum(1 for r in null if r["p"] <= 0.10)
    at50 = sum(1 for r in null if r["p"] <= 0.50)
    p613 = {"tests": [dict({k: r[k] for k in ("T_obs", "count_ge", "p")}, d=d)
                      for d, r in enumerate(null)],
            "p <= 0.10": at10, "p <= 0.50": at50,
            "words": {"at most 12 of the 60 at or below 0.10": word(at10 <= 12),
                      "18 to 42 of the 60 at or below 0.50": word(18 <= at50 <= 42)},
            "a-priori probability": "about 99.3% within both ranges"}
    p67 = dict(row("P6.7"), word="NO_RANGE")
    outside = ["P6.11 " + k for k, v in p611["words"].items() if v == "OUTSIDE_RANGE"]
    outside += ["P6.12 " + k for k, v in p612["words"].items() if v == "OUTSIDE_RANGE"]
    outside += ["P6.13 " + k for k, v in p613["words"].items() if v == "OUTSIDE_RANGE"]
    return {"P6.7": p67, "P6.11": p611, "P6.12": p612, "P6.13": p613}, outside


def c9(base=DEV_SEED):
    """C9: the voice measure (PREREG C9; BUILD_SPEC S17, S11.10). Parts C9.1, C9.2, C9.3,
    C9.6 and C9.7. The calibration read-outs P6.7 and P6.11 to P6.13 are computed here, in
    every run, because C9.6 and C9.7 test every fit of them; their words do not enter the
    verdict (P6.14, P7.5)."""
    fx14 = fixtures()["groups"]["misc"]["items"]["normalised_characters_example"]
    blocks, file_order = _c9_blocks()
    ordered = rng.shuffle(file_order, rng.Stream.labelled(base, C9_ORDER_LABEL))
    seed_texts = corpus.load_seed().texts()
    ok1, ev1 = _c9_1(seed_texts, fx14)
    ok2, ev2 = _c9_2(seed_texts, blocks, ordered)
    # C9.7 part 5 first: it is cheap, and a call that raises there ends the check at once
    tie_blocks, tie_labels, tie_train, tie_test = copy.deepcopy(C9_TIE)
    tie = voice.permutation_test(tie_blocks, tie_labels, tie_train, tie_test, C9_TIE_B, base,
                                 C9_TIE_LABEL)
    part5 = tie["T_obs"] != 0 and tie["count_ge"] == 99 and tie["p"] == 1.0
    tally = _C9Tally()
    results = {}
    for spec in C9_TESTS:
        results[spec[0]] = _c9_test(base, spec, blocks, ordered, tally)
    c9_3 = results["C9.3"]
    part1 = bool(tally.part1) and all(
        v["T_obs within 1e-9"] and v["count_ge equals the count of check code"]
        and v["p == (1 + count) / (1 + B)"] for v in tally.part1.values())
    part7 = {"1 the whole test, repeated": part1,
             "2 the p-value is the stated formula": bool(tally.part2) and all(tally.part2.values()),
             "3 the permuted labellings keep the group sizes":
                 tally.labellings_ok == tally.labellings,
             "4 the statistic is the vendored model's": tally.part4_ok == tally.part4 > 0,
             "5 a case where every permutation ties": part5}
    parts = {"C9.1": ok1, "C9.2": ok2,
             "C9.3": c9_3["T_obs"] > 0 and c9_3["p"] <= 0.01,
             "C9.6": tally.fits > 0 and tally.fits_ok == tally.fits,
             "C9.7": all(part7.values())}
    readouts, outside = _c9_readouts(results)
    return _check(
        all(parts.values()),
        check="C9",
        base=base,
        parts=parts,
        waiting=[],
        evidence={
            "C9.1": ev1, "C9.2": ev2,
            "C9.3": {k: c9_3[k] for k in ("T_obs", "B", "count_ge", "p")},
            "C9.6": {"fits": tally.fits, "fits that hold": tally.fits_ok,
                     "failed": tally.fit_faults},
            "C9.7": {"parts": part7, "part 1": tally.part1,
                     "part 1 largest |T_obs difference|": tally.part1_worst,
                     "part 2 tests": len(tally.part2),
                     "part 2 failing": [k for k, v in tally.part2.items() if not v],
                     "part 3 labellings": tally.labellings,
                     "part 3 labellings that hold": tally.labellings_ok,
                     "part 3 failed": tally.labelling_faults,
                     "part 4 fits": tally.part4, "part 4 fits that hold": tally.part4_ok,
                     "part 4 largest difference": tally.part4_worst,
                     "part 4 failed": tally.part4_faults,
                     "part 5": tie},
            "tests": results},
        inputs={"blocks": len(file_order), "lines": sum(len(v) for v in blocks.values()),
                "permutation tests": len(results), "fits (C9.6)": tally.fits,
                "labellings (C9.7 part 3)": tally.labellings,
                "tests repeated (C9.7 part 1)": len(tally.part1),
                "fits of part 4": tally.part4, "S lines": len(seed_texts)},
        calibration_readouts=readouts,
        outside_range=outside,
        readout_P6_8={"largest remaining gap": tally.largest_gap,
                      "largest gap as a share of its target": tally.largest_gap_share},
        statistical_part={"C9.3": "the one statistical part: chance can fail it; no a-priori "
                                  "false-fail rate was computed (P7.5)"},
        fixture_items={"misc": ["normalised_characters_example"]},
        readings=C9_READINGS,
        input_fidelity_guards=[],
        lead_added_conditions=[],
        true_by_construction=[],
    )


# ---------------------------------------------------------------------------- C10
C10_PARTS = ("C10.1", "C10.2", "C10.3", "C10.4", "C10.5", "C10.6", "C10.7")
C10_VOID_PARTS = ("C10.1", "C10.2", "C10.3", "C10.4")   # a failure makes the run VOID (P8)
C10_FAIL_PARTS = ("C10.5", "C10.6", "C10.7")            # a failure is a plain FAIL
C10_PYTEST_SENTENCE = "module audit skipped under pytest"  # PREREG C10, "Under pytest"
C10_OUTSIDE = ("write_open_outside", "file_change_outside", "socket")      # C10.1
C10_READINGS = [
    "C10.2 reads the hook's subprocess.Popen records: each must carry the arguments "
    "[pinned interpreter, -I, -B, -X, utf8, scripts/child_determinism.py, ...]; on Windows "
    "the event holds one command line, split back at spaces outside double quotes; the two "
    "arguments after the script (the child's run seed and run folder) are not judged",
    "C10.4: 'built-in or frozen' is a name in sys.builtin_module_names or a spec origin of "
    "'built-in' or 'frozen'",
    "C10.5 part 2 lists, beside the five names, the network modules of the standard library "
    "(tests/isolation.py NETWORK); any of them already fails part 1",
    "C10.6 reads the direct imports of the two files",
    "C10.7: the insert is a call sys.path.insert(0, ...); an import from the folder is an "
    "import of a top-level name that is a .py file or a package of the folder root"]


def _c10_counts(audit):
    return {name: audit[name]["count"] for name in
            ("write_open_outside", "file_change_outside", "socket", "process", "hook_errors")}


def _c10_split(line):
    """The arguments of a Windows command line as subprocess.list2cmdline writes one: split
    at spaces and tabs outside double quotes; the quotes themselves are dropped."""
    out, cur, quoted, seen = [], [], False, False
    for ch in line:
        if ch == '"':
            quoted, seen = not quoted, True
        elif ch in " \t" and not quoted:
            if cur or seen:
                out.append("".join(cur))
            cur, seen = [], False
        else:
            cur.append(ch)
    if cur or seen:
        out.append("".join(cur))
    return out


def _c10_launch_ok(detail):
    """One process record of the main hook is a launch of C6.7: subprocess.Popen of the
    pinned interpreter with the house flags and scripts/child_determinism.py (C10.2). On
    Windows the event carries the command line as one string (the hook keeps it as it
    comes); it is split back into arguments here."""
    if not (isinstance(detail, list) and len(detail) == 3 and detail[0] == "subprocess.Popen"):
        return False
    argv = detail[2]
    if isinstance(argv, str):
        argv = _c10_split(argv)
    if not isinstance(argv, list) or len(argv) < 6:
        return False
    norm = isolation._norm
    return (norm(argv[0]) == norm(isolation.EXECUTABLE) and argv[1:5] == list(C6_7_FLAGS)
            and norm(argv[5]) == norm(paths.HERE / C6_7_SCRIPT))


def c10(run, audit, first_modules=None):
    """C10: isolation (PREREG C10; BUILD_SPEC S1.3, S11.9, S16.1, S20.8 to S20.10).

    `audit` is the state of the main process's audit hook (AUDIT of scripts/run_checks.py,
    or of tests/conftest.py under pytest). `first_modules` is the first-statement record of
    scripts/run_checks.py; it is None under pytest, where C10.3 and C10.4 are skipped and
    the evidence says "module audit skipped under pytest". The children's reports are
    those C6.7 kept on run.children; C10.2 is judged only when C6.7 ran. A part that is not
    judged is None and is listed under "not judged". Which failures make a run VOID (C10.1
    to C10.4) and which are a plain FAIL (C10.5 to C10.7) is decided by run_checks.py."""
    under_pytest = first_modules is None
    children = run.children
    reports = {} if children is None else {
        name: child["report"] for name, child in children.items()}
    child_ok = {name: isinstance(rep, dict) and isinstance(rep.get("audit"), dict)
                for name, rep in reports.items()}
    all_children = children is not None and sorted(reports) == sorted(
        name for name, _s in C6_7_CHILDREN) and all(child_ok.values())
    ev = {"under pytest": under_pytest, "children reported": child_ok,
          "main audit": copy.deepcopy(audit),
          "children audit": {name: rep["audit"] for name, rep in reports.items() if child_ok[name]}}
    parts, not_judged = {}, []

    # C10.1: 0 write-opens and 0 other file changes outside the roots, 0 socket events
    main_clean = all(audit[kind]["count"] == 0 for kind in C10_OUTSIDE)
    kids_clean = {name: all(reports[name]["audit"][kind]["count"] == 0 for kind in C10_OUTSIDE)
                  for name in reports if child_ok[name]}
    ev["C10.1"] = {"main": main_clean, "children": kids_clean}
    if children is None and under_pytest:
        parts["C10.1"] = main_clean                    # no child ran in this pytest session
    else:
        parts["C10.1"] = main_clean and all_children and all(kids_clean.values())

    # C10.2: exactly three Popen events in the main process, each a launch of C6.7; none in
    # the children; no other process event anywhere
    launches = [_c10_launch_ok(d) for d in audit["process"]["first"]]
    main_three = audit["process"]["count"] == 3 and len(launches) == 3 and all(launches)
    kids_none = {name: reports[name]["audit"]["process"]["count"] == 0
                 for name in reports if child_ok[name]}
    ev["C10.2"] = {"main process events": audit["process"]["count"],
                   "launches of C6.7": launches, "children with no process event": kids_none}
    if children is None and under_pytest:
        parts["C10.2"] = None
        not_judged.append("C10.2: judged only in a pytest run that also ran C6.7")
    else:
        parts["C10.2"] = main_three and all_children and all(kids_none.values())

    # C10.3 and C10.4: the module audit, main process and each child
    if under_pytest:
        parts["C10.3"] = parts["C10.4"] = None
        not_judged += ["C10.3: " + C10_PYTEST_SENTENCE, "C10.4: " + C10_PYTEST_SENTENCE]
        ev["module audit"] = C10_PYTEST_SENTENCE
    else:
        want = sorted(isolation.STARTUP_FROM_SITE)
        startup = {"main": isolation.startup_from_site(first_modules)}
        later = {"main": isolation.later_judged(
            isolation.module_records(skip=[row[0] for row in first_modules]), paths.HERE)}
        for name, rep in reports.items():
            if isinstance(rep, dict) and "first_modules" in rep and "later_modules" in rep:
                startup[name] = isolation.startup_from_site(rep["first_modules"])
                later[name] = isolation.later_judged(rep["later_modules"], paths.HERE)
        every = all_children and all(name in startup for name, _s in C6_7_CHILDREN)
        parts["C10.3"] = every and all(got == want for got in startup.values())
        parts["C10.4"] = every and all("outside" not in judged.values()
                                       for judged in later.values())
        ev["C10.3"] = {"from site-packages": startup, "frozen list (P3.7)": want}
        ev["C10.4"] = {"later modules": later,
                       "outside": {who: sorted(n for n, k in judged.items() if k == "outside")
                                   for who, judged in later.items()}}
        ev["first-statement record"] = {"main": first_modules}

    # C10.5 to C10.7: the source scans (test code, tests/isolation.py)
    scan5 = isolation.scan_package(str(paths.HERE))
    scan6 = isolation.scan_independence(str(paths.HERE))
    scan7 = isolation.scan_scripts(str(paths.HERE))
    parts["C10.5"] = scan5["part 1"] and scan5["part 2"] and scan5["part 3"]
    parts["C10.6"] = scan6["ok"]
    parts["C10.7"] = scan7["ok"]
    ev["C10.5"], ev["C10.6"], ev["C10.7"] = scan5, scan6, scan7
    judged = [value for value in parts.values() if value is not None]
    return _check(
        all(judged) and len(parts) == len(C10_PARTS),
        check="C10",
        base=run.base,
        parts=parts,
        not_judged=not_judged,
        void_parts=list(C10_VOID_PARTS),
        fail_parts=list(C10_FAIL_PARTS),
        evidence=ev,
        readings=C10_READINGS,
        fixture_items={},
        true_by_construction=[],
        input_fidelity_guards=[],
        lead_added_conditions=[],
    )
