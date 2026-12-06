"""Tests of parta/log.py: LineLog over the vendored EventLog (BUILD_SPEC S3.1 to S3.8,
S3.12 to S3.15; S20.2 row `log`). Development only (PREREG P2.6).

Every log is written under tmp_path, which lies under the local data folder (S3.14).
Log files that must be refused are written by this file's own `write`, never by LineLog.
"""

import ast
import itertools
import json
import os

import pytest

from parta import log as log_mod
from parta import paths
from parta.log import LineLog
from parta.vendor import load as vendor_load

FIELDS = {"schema_version", "event_id", "kind", "session", "turn", "actor", "observed_at",
          "payload", "provenance", "authorization"}                         # S3.2
PAYLOAD = {"text", "class", "learn", "answers", "status"}                   # S3.3
CLASSES = ("seed", "self", "partner:human", "partner:llm")
ALLOWED = {("seed", "now"), ("partner:human", "now"), ("partner:human", "on_answer"),
           ("partner:llm", "never"), ("self", "never")}                     # S3.7
ACTOR = {"seed": "operator", "partner:human": "partner", "partner:llm": "partner",
         "self": "system"}                                                  # S3.2, G3
ALLOWED_IMPORTS = {  # PREREG C10.5, part 1
    "__future__", "abc", "bisect", "collections", "contextlib", "copy", "dataclasses", "enum",
    "fractions", "functools", "hashlib", "heapq", "importlib", "io", "itertools", "json",
    "math", "numbers", "operator", "os", "pathlib", "re", "string", "struct", "sys", "types",
    "typing", "unicodedata", "parta"}


def record(place, cls="seed", learn="now", answers=None, status=None, text="a b", **top):
    """One record as S3.2 lays it out, written by hand."""
    rec = {"schema_version": 1, "event_id": "E%08d" % place, "kind": "line", "session": "t",
           "turn": place, "actor": ACTOR.get(cls, "partner"), "observed_at": float(place),
           "payload": {"text": text, "class": cls, "learn": learn, "answers": answers,
                       "status": status},
           "provenance": {}, "authorization": None}
    rec.update(top)
    return rec


def dump(rec):
    return json.dumps(rec, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")) + "\n"


def write(path, records):
    path.write_bytes("".join(dump(rec) for rec in records).encode("utf-8"))
    return path


def raw_records(path):
    data = path.read_bytes().decode("utf-8")
    assert data.endswith("\n") and "\r" not in data
    return [json.loads(line) for line in data.split("\n")[:-1]]


def four_classes(path):
    """A log with one line of each class: seed, partner:human, partner:llm, self."""
    log = LineLog(path)
    log.append_line("Hello, World!", "seed", "s1", 7, learn="now",
                    provenance={"source": "corpus/x.txt", "sha256": "ab", "row": 3})
    log.append_line("how are you?", "partner:human", "s2", 0, learn="on_answer")
    log.append_line("tell me more", "partner:llm", "s2", 1, learn="never")
    log.append_line("Fine.", "self", "s2", 0, learn="never", answers="E00000001", status="ok")
    return log


# ---------------------------------------------------------------- S3.1 to S3.5: the record
def test_each_record_has_the_ten_fields_and_the_five_payload_keys(tmp_path):
    log = four_classes(tmp_path / "log.jsonl")
    recs = raw_records(log.path)
    assert len(recs) == len(log) == 4
    for place, rec in enumerate(recs):
        assert set(rec) == FIELDS and set(rec["payload"]) == PAYLOAD
        assert rec["schema_version"] == 1 and rec["kind"] == "line"
        assert rec["event_id"] == "E%08d" % place                     # S3.5
        assert rec["observed_at"] == float(place) and type(rec["observed_at"]) is float
        assert rec["authorization"] is None
        assert rec["actor"] == ACTOR[rec["payload"]["class"]]
    assert recs[0] == {
        "schema_version": 1, "event_id": "E00000000", "kind": "line", "session": "s1",
        "turn": 7, "actor": "operator", "observed_at": 0.0, "authorization": None,
        "payload": {"text": "Hello, World!", "class": "seed", "learn": "now", "answers": None,
                    "status": None},
        "provenance": {"source": "corpus/x.txt", "sha256": "ab", "row": 3}}
    assert recs[3] == {
        "schema_version": 1, "event_id": "E00000003", "kind": "line", "session": "s2",
        "turn": 0, "actor": "system", "observed_at": 3.0, "authorization": None,
        "payload": {"text": "Fine.", "class": "self", "learn": "never",
                    "answers": "E00000001", "status": "ok"},
        "provenance": {}}
    assert [rec["actor"] for rec in recs] == ["operator", "partner", "partner", "system"]
    assert [rec["provenance"] for rec in recs[1:]] == [{}, {}, {}]


def test_the_file_is_utf8_compact_json_with_sorted_keys_and_lf(tmp_path):
    log = LineLog(tmp_path / "log.jsonl")
    log.append_line("café — naïve", "seed", "s", 0, learn="now")
    log.append_line("x", "seed", "s", 1, learn="now")
    data = log.path.read_bytes()
    first = record(0, text="café — naïve", session="s")
    assert data == (dump(first) + dump(record(1, text="x", session="s"))).encode("utf-8")
    assert "café —".encode("utf-8") in data and b"\\u" not in data
    assert data.count(b"\n") == 2 and b"\r" not in data and b'"observed_at":0.0' in data
    assert data.startswith(b'{"actor":"operator","authorization":null,"event_id":"E00000000"')


def test_append_returns_the_vendored_event_and_events_reads_the_file(tmp_path):
    events_mod = vendor_load.load("events")
    log = LineLog(tmp_path / "log.jsonl")
    assert log.events() == [] and len(log) == 0 and not log.path.exists()
    first = log.append_line("one", "seed", "s", 0, learn="now")
    second = log.append_line("two", "partner:human", "s", 1, learn="on_answer")
    assert type(first) is events_mod.Event
    assert (first.event_id, second.event_id) == ("E00000000", "E00000001")
    assert first.payload["text"] == "one" and first.observed_at == 0.0
    with pytest.raises(TypeError):
        first.payload["text"] = "changed"
    read = log.events()
    assert [e.to_dict() for e in read] == [first.to_dict(), second.to_dict()]
    assert read[0] is not first and read == LineLog(log.path).events()
    # a fresh read: a line added through another LineLog on the same file is seen
    LineLog(log.path).append_line("three", "seed", "s", 2, learn="now")
    assert [e.payload["text"] for e in log.events()] == ["one", "two", "three"]


def test_every_append_is_synced(tmp_path, monkeypatch):
    calls = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (calls.append(fd), real(fd))[1])
    log = LineLog(tmp_path / "log.jsonl")
    for turn in range(5):
        log.append_line("line %d" % turn, "seed", "s", turn, learn="now")
    assert len(calls) == 5


def test_no_wall_clock_the_same_lines_give_the_same_bytes(tmp_path):
    a, b = four_classes(tmp_path / "a.jsonl"), four_classes(tmp_path / "b.jsonl")
    assert a.path.read_bytes() == b.path.read_bytes()
    assert [rec["observed_at"] for rec in raw_records(a.path)] == [0.0, 1.0, 2.0, 3.0]


@pytest.mark.parametrize("module", ["log", "tables", "driver", "rng", "estimator", "walk",
                                    "ledger", "switches", "surface", "voice"])
def test_the_module_imports_only_what_c10_5_allows(module):
    tree = ast.parse((paths.HERE / "parta" / (module + ".py")).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            names.add(node.module.split(".")[0])
    assert names <= ALLOWED_IMPORTS, names - ALLOWED_IMPORTS
    assert not names & {"time", "datetime", "random", "socket", "platform"}


def test_a_wordless_line_is_logged_with_its_exact_text(tmp_path):
    texts = ["", "...", "   ", "?!", "— —"]
    log = LineLog(tmp_path / "log.jsonl")
    for turn, text in enumerate(texts):
        log.append_line(text, "seed", "s", turn, learn="now")
    assert [e.payload["text"] for e in log.events()] == texts            # S3.13


@pytest.mark.parametrize("text", [
    "\r\n\t", "a\nb", "a\rb", "line sep par", "nul\x00byte", "nel\x85here", "\x0c\x1c\x1e",
    "\U0001F642 ok \U0001F642", "İstanbul", "quote \" backslash \\ slash /", "{\"a\": 1}",
    " leading and trailing ", "﻿bom", "퟿"])
def test_any_utf8_text_is_stored_exactly(tmp_path, text):
    log = LineLog(tmp_path / "log.jsonl")
    log.append_line(text, "seed", "s", 0, learn="now")
    log.append_line("after", "seed", "s", 1, learn="now")
    assert [e.payload["text"] for e in LineLog(log.path).events()] == [text, "after"]
    assert log.path.read_bytes().count(b"\n") == 2


# ---------------------------------------------------------------- S3.7, S3.8: append
def test_exactly_the_combinations_of_s3_7_are_accepted(tmp_path):
    base = LineLog(tmp_path / "base.jsonl")
    base.append_line("hello", "partner:human", "s", 0, learn="on_answer")   # E00000000
    base_bytes = base.path.read_bytes()
    grid = itertools.product(CLASSES + ("user", "", None, "SEED"),
                             ("now", "on_answer", "never", "later", None),
                             (None, "E00000000"), (None, "ok", "no_voice", "bad", ""))
    accepted = set()
    for number, (cls, learn, answers, status) in enumerate(grid):
        path = tmp_path / ("case_%03d.jsonl" % number)
        path.write_bytes(base_bytes)
        log = LineLog(path)
        if cls == "self":
            allowed = learn == "never" and answers == "E00000000" and status in ("ok", "no_voice")
        else:
            allowed = (cls, learn) in ALLOWED and answers is None and status is None
        if allowed:
            event = log.append_line("x", cls, "s", 1, learn=learn, answers=answers, status=status)
            assert event.event_id == "E00000001" and len(log) == 2
            accepted.add((cls, learn))
        else:
            with pytest.raises(ValueError):
                log.append_line("x", cls, "s", 1, learn=learn, answers=answers, status=status)
            assert path.read_bytes() == base_bytes and len(log) == 1
    assert accepted == ALLOWED


def test_answers_names_an_earlier_unanswered_partner_line(tmp_path):
    log = LineLog(tmp_path / "log.jsonl")
    log.append_line("a seed line", "seed", "s", 0, learn="now")               # E00000000
    log.append_line("first", "partner:human", "s", 1, learn="on_answer")      # E00000001
    log.append_line("second", "partner:llm", "s", 2, learn="never")           # E00000002
    log.append_line("third", "partner:human", "s", 3, learn="now")            # E00000003

    def reply(answers, text="reply"):
        return log.append_line(text, "self", "s", 9, learn="never", answers=answers, status="ok")

    before = log.path.read_bytes()
    for bad in ("E00000000",    # a seed line
                "E00000004",    # the reply's own id
                "E00000009",    # no such event
                "e00000001", "E1", "", 1, ["E00000001"], None):
        with pytest.raises(ValueError):
            reply(bad)
    assert log.path.read_bytes() == before and len(log) == 4
    assert reply("E00000002").event_id == "E00000004"      # a partner:llm line, not the last line
    with pytest.raises(ValueError):
        reply("E00000002")                                  # answered already
    with pytest.raises(ValueError):
        reply("E00000004")                                  # a self line
    assert reply("E00000003").event_id == "E00000005"      # a partner line with learn now
    assert reply("E00000001").event_id == "E00000006"      # an answer need not be next to its line
    with pytest.raises(ValueError):
        reply("E00000001")
    assert [e.payload["answers"] for e in log.events()][4:] == ["E00000002", "E00000003",
                                                                "E00000001"]


def test_a_refused_append_writes_nothing_and_the_log_goes_on(tmp_path):
    path = tmp_path / "new" / "log.jsonl"
    log = LineLog(path)
    for kwargs in ({"text": "x", "cls": "user", "session": "s", "turn": 0, "learn": "now"},
                   {"text": "\ud800", "cls": "seed", "session": "s", "turn": 0, "learn": "now"},
                   {"text": "x", "cls": "seed", "session": "", "turn": 0, "learn": "now"},
                   {"text": "x", "cls": "seed", "session": "s", "turn": -1, "learn": "now"}):
        with pytest.raises(ValueError):
            log.append_line(**kwargs)
    assert not path.exists() and len(log) == 0
    assert log.append_line("x", "seed", "s", 0, learn="now").event_id == "E00000000"
    with pytest.raises(ValueError):
        log.append_line("y", "seed", "s", 1, learn="later")
    assert log.append_line("y", "seed", "s", 1, learn="now").event_id == "E00000001"
    assert [e.event_id for e in LineLog(path).events()] == ["E00000000", "E00000001"]


@pytest.mark.parametrize("field, value", [
    ("text", None), ("text", 5), ("text", b"bytes"), ("text", "lone \ud800 surrogate"),
    ("text", "\udfff"), ("session", ""), ("session", None), ("session", 7),
    ("session", "bad \ud800"), ("turn", -1), ("turn", 1.0), ("turn", True), ("turn", "1"),
    ("turn", None), ("provenance", {"source": "x"}), ("provenance", {"a": 1, "b": 2, "c": 3}),
    ("provenance", {"source": "x", "sha256": "y", "row": 1, "extra": 0}),
    ("provenance", [("source", "x")]), ("provenance", "x"),
    ("provenance", {"source": "x", "sha256": "\ud800", "row": 1}),
    ("provenance", {"source": "x", "sha256": "y", "row": float("nan")}),
    ("provenance", {"source": "x", "sha256": "y", "row": {1, 2}})])
def test_other_refused_fields(tmp_path, field, value):
    log = LineLog(tmp_path / "log.jsonl")
    log.append_line("first", "seed", "s", 0, learn="now")
    before = log.path.read_bytes()
    kwargs = {"text": "x", "cls": "seed", "session": "s", "turn": 1, "learn": "now",
              "provenance": None}
    kwargs[field] = value
    with pytest.raises(ValueError):                                         # S3.15, S3.2
        log.append_line(**kwargs)
    assert log.path.read_bytes() == before and len(log) == 1


def test_provenance_is_empty_or_the_three_keys(tmp_path):
    log = LineLog(tmp_path / "log.jsonl")
    prov = {"source": "corpus/pool_sample_v1.jsonl", "sha256": "0" * 64, "row": 12}
    log.append_line("a", "seed", "s", 0, learn="now", provenance=prov)
    log.append_line("b", "seed", "s", 1, learn="now", provenance={})
    log.append_line("c", "seed", "s", 2, learn="now")
    assert [dict(e.provenance) for e in log.events()] == [prov, {}, {}]


def test_a_log_holds_at_most_the_limit_of_s3_5(tmp_path, monkeypatch):
    assert log_mod.MAX_EVENTS == 10 ** 8
    assert log_mod.line_id(10 ** 8 - 1) == "E99999999" and log_mod.line_id(0) == "E00000000"
    monkeypatch.setattr(log_mod, "MAX_EVENTS", 3)   # the real limit cannot be reached in a test
    log = LineLog(tmp_path / "log.jsonl")
    for turn in range(3):
        log.append_line("x", "seed", "s", turn, learn="now")
    before = log.path.read_bytes()
    with pytest.raises(ValueError):
        log.append_line("x", "seed", "s", 3, learn="now")
    assert log.path.read_bytes() == before and len(log) == 3


# ---------------------------------------------------------------- S3.12: opening a log
GOOD = [record(0), record(1, "partner:human", "on_answer"), record(2, "partner:llm", "never"),
        record(3, "self", "never", "E00000001", "ok"), record(4, "partner:human", "now"),
        record(5, "self", "never", "E00000002", "no_voice", text="")]


def changed(place, **changes):
    """GOOD with one record replaced; `payload_` keys change that record's payload."""
    recs = json.loads(json.dumps(GOOD))
    for key, value in changes.items():
        if key.startswith("payload_"):
            recs[place]["payload"][key[len("payload_"):]] = value
        else:
            recs[place][key] = value
    return recs


def without(place, key, top=False):
    recs = json.loads(json.dumps(GOOD))
    del (recs[place] if top else recs[place]["payload"])[key]
    return recs


BAD_LOGS = {
    "first id is not E00000000": changed(0, event_id="E00000001"),
    "second id is E00000005": changed(1, event_id="E00000005"),
    "lower-case id": changed(2, event_id="e00000002"),
    "short id": changed(2, event_id="E2"),
    "a record is missing": GOOD[:1] + GOOD[2:],
    "kind is note": changed(1, kind="note"),
    "kind of the last record": changed(5, kind="reply"),
    "payload lacks text": without(0, "text"),
    "payload lacks class": without(0, "class"),
    "payload lacks learn": without(1, "learn"),
    "payload lacks answers": without(2, "answers"),
    "payload lacks status": without(3, "status"),
    "payload has a sixth key": changed(4, payload_extra=None),
    "payload is empty": changed(0, payload={}),
    "text is not a string": changed(0, payload_text=5),
    "text is null": changed(0, payload_text=None),
    "unknown class": changed(0, payload_class="user"),
    "class is null": changed(0, payload_class=None),
    "unknown learn": changed(0, payload_learn="later"),
    "seed with on_answer": changed(0, payload_learn="on_answer"),
    "seed with never": changed(0, payload_learn="never"),
    "partner:human with never": changed(1, payload_learn="never"),
    "partner:llm with now": changed(2, payload_learn="now"),
    "self with now": changed(3, payload_learn="now"),
    "self with no answers": changed(3, payload_answers=None),
    "self with status null": changed(3, payload_status=None),
    "self with an unknown status": changed(3, payload_status="fine"),
    "partner with answers": changed(4, payload_answers="E00000002"),
    "seed with status": changed(0, payload_status="ok"),
    "answers names no event": changed(3, payload_answers="E00000099"),
    "answers names a seed line": changed(3, payload_answers="E00000000"),
    "answers names itself": changed(3, payload_answers="E00000003"),
    "answers names a later line": changed(3, payload_answers="E00000004"),
    "answers names a self line": changed(5, payload_answers="E00000003"),
    "answered twice": changed(5, payload_answers="E00000001"),
    "answers is a number": changed(3, payload_answers=1),
    "a top-level field is missing": without(2, "authorization", top=True),
    "an eleventh field": changed(2, wall_time="2026-11-20"),
    "the same record twice": GOOD + GOOD[-1:],
}


def test_the_good_log_opens_and_goes_on(tmp_path):
    path = write(tmp_path / "log.jsonl", GOOD)
    log = LineLog(path)
    assert len(log) == 6 and [e.event_id for e in log.events()] == ["E%08d" % i for i in range(6)]
    for answered in ("E00000001", "E00000002"):          # what S3.8 needs is rebuilt on opening
        with pytest.raises(ValueError):
            log.append_line("r", "self", "t", 6, learn="never", answers=answered, status="ok")
    event = log.append_line("r", "self", "t", 6, learn="never", answers="E00000004", status="ok")
    assert event.event_id == "E00000006"
    assert path.read_bytes() == "".join(
        dump(rec) for rec in GOOD + [record(6, "self", "never", "E00000004", "ok", text="r")]
    ).encode("utf-8")


@pytest.mark.parametrize("name", sorted(BAD_LOGS))
def test_a_log_that_breaks_s3_12_is_refused(tmp_path, name):
    path = write(tmp_path / "log.jsonl", BAD_LOGS[name])
    before = path.read_bytes()
    with pytest.raises(ValueError):
        LineLog(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("damage", [
    lambda data: data[:-20],                               # a torn last line
    lambda data: data + b"\n",                             # a blank line
    lambda data: data.replace(b"\n", b"\n\n", 1),
    lambda data: data + b"not json\n",
    lambda data: data + b"[1, 2]\n",
    lambda data: data.replace(b'"turn":1', b'"turn":-1'),
    lambda data: data.replace(b'"schema_version":1', b'"schema_version":2', 1)])
def test_a_damaged_file_is_refused(tmp_path, damage):
    path = write(tmp_path / "log.jsonl", GOOD)
    damaged = damage(path.read_bytes())
    path.write_bytes(damaged)
    with pytest.raises(ValueError):
        LineLog(path)
    assert path.read_bytes() == damaged


def test_events_checks_the_file_again(tmp_path):
    path = write(tmp_path / "log.jsonl", GOOD)
    log = LineLog(path)
    write(path, BAD_LOGS["kind is note"])
    with pytest.raises(ValueError):
        log.events()


# ---------------------------------------------------------------- S3.14: where a log may be
def test_a_log_outside_the_local_data_folder_is_refused():
    target = paths.HERE / "results" / "no_such_folder_slice3" / "log.jsonl"
    with pytest.raises(ValueError):
        LineLog(target)
    assert not target.parent.exists()      # nothing was made in the folder
    with pytest.raises(ValueError):
        LineLog(paths.LOCAL_ROOT.parent / "elsewhere_slice3" / "log.jsonl")
    assert not (paths.LOCAL_ROOT.parent / "elsewhere_slice3").exists()


def test_a_copy_of_a_log_is_opened_and_appended_to(tmp_path):
    """S16.7: a session works on its own copy of a corpus log in a fresh run folder."""
    source = four_classes(tmp_path / "source.jsonl")
    folder = paths.new_run_dir("session", root=tmp_path)
    copy_path = folder / "log.jsonl"
    copy_path.write_bytes(source.path.read_bytes())
    log = LineLog(copy_path)
    assert log.append_line("more", "partner:human", "s3", 0, learn="on_answer").event_id == "E00000004"
    assert len(source.events()) == 4 and len(log.events()) == 5
    with pytest.raises(FileExistsError):
        paths.new_run_dir("session", root=tmp_path)
