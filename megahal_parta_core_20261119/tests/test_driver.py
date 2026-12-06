"""Tests of parta/driver.py: corpus intake (BUILD_SPEC S16.6, S16.7, S16.8, S19.2, S19.5),
RunConfig and the scripted step (S16.2 to S16.5, S15, S3.9, S18.1, S18.4, S18.12).
Development only (PREREG P2.6).

The corpus logs of S and Q are those of the session's run (conftest fixtures run_s, run_sq).
"""

import ast
import hashlib
import json

import pytest

from parta import corpus
from parta import driver
from parta import paths
from parta import rng
from parta import tables
from parta import walk
from parta.log import LineLog
from tests.test_tables import plain


def test_corpus_intake_appends_with_learn_now_and_applies_each_line(tmp_path):
    items = [("Hello there.", "seed", "s", 0, None),
             ("...", "seed", "s", 1, None),
             ("hello you", "partner:human", "s", 2, {"source": "f", "sha256": "0", "row": 2})]
    log, replayer = LineLog(tmp_path / "log.jsonl"), tables.Replayer()
    assert driver.intake_corpus(log, replayer, items) is None
    events = log.events()
    assert [(e.payload["text"], e.payload["class"], e.session, e.turn, dict(e.provenance))
            for e in events] == [(t, c, s, n, p or {}) for t, c, s, n, p in items]
    assert all(e.payload["learn"] == "now" and e.payload["answers"] is None
               and e.payload["status"] is None for e in events)       # no walk, no reply
    assert replayer.tables.learned == ["E00000000", "E00000002"] and replayer.pending == {}
    assert tables.canonical_bytes(replayer.tables) == tables.canonical_bytes(
        tables.build_tables(events))
    driver.intake_corpus(log, replayer, [])
    assert len(log) == 3


def test_the_driver_has_no_learning_code_of_its_own():
    """S16.8, S3.10, S16.1: the driver imports no tables code, never calls learn_line, never
    touches a table attribute, and reads no input, stdin, socket or prompt."""
    tree = ast.parse((paths.HERE / "parta" / "driver.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.update(node.module + "." + alias.name for alias in node.names)
    assert imported == {"parta.ledger", "parta.rng", "parta.surface", "parta.walk",
                        "parta.intake.intake", "parta.log.line_id"}
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {
        n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert "apply" in names
    assert not names & {"learn_line", "input", "stdin", "socket", "said", "learned", "by_class",
                        "pending", "N", "df", "argv"}


# ------------------------------------------------------------------ S16.2 to S16.5, S15, S18
TINY = ["i love my dog", "i love my cat", "my name is hal", "i like green tea"]
BASE = "dev-20261119|test"


def _session(tmp_path, corpus=TINY, name="s"):
    log, replayer = LineLog(tmp_path / (name + ".jsonl")), tables.Replayer()
    driver.intake_corpus(log, replayer, [(t, "seed", "c", i, None) for i, t in enumerate(corpus)])
    return log, replayer, tmp_path / (name + "_ledger.jsonl")


def _payloads(log, start=0):
    return [(e.event_id, e.payload["class"], e.payload["learn"], e.payload["answers"],
             e.payload["status"], e.payload["text"], e.session, e.turn)
            for e in log.events()[start:]]


def test_run_config_holds_and_checks_its_settings():
    cfg = driver.RunConfig("x", (1, 2), "none")
    assert (cfg.run_seed, cfg.tau, cfg.seed_mode, cfg.maxlen) == ("x", (1, 2), "none", 40)
    for args in ((1, (1, 2), "none"), ("x", (2, 4), "none"), ("x", 0.5, "none"),
                 ("x", (1, 2), "keyword"), ("x", (1, 2), "none", 0), ("x", (1, 2), "none", -1)):
        with pytest.raises(ValueError):
            driver.RunConfig(*args)


def test_a_scripted_step_logs_walks_replies_then_learns(tmp_path):
    """S16.3: the partner line (on_answer), the reply (self, never, answers, status, the
    restored text, the same session and turn), then the partner line is learned; the record
    is appended and is the one returned."""
    log, replayer, ledger_path = _session(tmp_path)
    cfg = driver.RunConfig(BASE, (0, 1), "input_word")
    before = tables.canonical_bytes(replayer.tables)
    rec = driver.scripted_step(log, replayer, ("Do you like dogs?", "partner:human", "sess", 7),
                               cfg, ledger_path)
    assert _payloads(log, 4) == [
        ("E00000004", "partner:human", "on_answer", None, None, "Do you like dogs?", "sess", 7),
        ("E00000005", "self", "never", "E00000004", "ok", "i like green tea", "sess", 7)]
    assert rec["words"] == ["i", "like", "green", "tea"] and rec["text"] == "i like green tea"
    assert (rec["reply_id"], rec["answers"], rec["events_before"]) == ("E00000005", "E00000004", 5)
    assert rec["rng"]["turn"] == 4 == rec["events_before"] - 1 and rec["rng"]["walk"] == 0
    assert rec["rng"]["key_sha256"] == rng.Stream.for_walk(BASE, 4, 0).key_hex
    assert rec["rng"]["draws"] == len(rec["rows"]) and rec["rng"]["run_seed"] == BASE
    # the walk read the tables before the partner line was learned (S15.3)
    assert rec["tables_sha256"] == hashlib.sha256(before).hexdigest()
    assert rec["seed"]["N"] == 4 and rec["seed"]["candidates"] == [["like", 3935438727, 1]]
    assert replayer.tables.learned[-1] == "E00000004" and replayer.tables.N == 5
    assert replayer.tables.said == [("E00000005", ("i", "like", "green", "tea"))]
    assert ledger_path.read_bytes() == json.dumps(
        rec, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n"


def test_the_partner_line_is_learned_only_at_its_reply(tmp_path, monkeypatch):
    """S3.6 learn on_answer, S16.3 step 5: while the walk runs, the partner line is pending
    and not in the tables, so the reply cannot use it."""
    log, replayer, ledger_path = _session(tmp_path)
    seen = []
    real = walk.walk

    def spy(tabs, words, **kw):
        seen.append((list(tabs.learned), dict(replayer.pending), tabs.N))
        return real(tabs, words, **kw)
    monkeypatch.setattr(walk, "walk", spy)
    driver.scripted_step(log, replayer, ("zebra crossing", "partner:human", "s", 0),
                         driver.RunConfig(BASE, (1, 2), "input_word"), ledger_path)
    assert seen == [(["E00000000", "E00000001", "E00000002", "E00000003"],
                     {"E00000004": ("partner:human", "zebra crossing")}, 4)]
    assert replayer.pending == {} and replayer.tables.learned[-1] == "E00000004"
    assert ("zebra", "crossing") in replayer.tables.by_class["partner:human"].lines.values()


def test_llm_lines_and_own_replies_are_never_learned(tmp_path):
    """S16.5, S18.12, S1.2: a partner:llm line is logged (learn never) and answered; neither
    it nor any reply enters a table except `said`."""
    log, replayer, ledger_path = _session(tmp_path)
    before = json.loads(tables.canonical_bytes(replayer.tables))
    recs = driver.run_script(log, replayer, [("do you like dogs", "partner:llm", "s", 0),
                                             ("my cat", "partner:llm", "s", 1)],
                             driver.RunConfig(BASE, (0, 1), "input_word"), ledger_path)
    after = json.loads(tables.canonical_bytes(replayer.tables))
    assert [k for k in after if after[k] != before[k]] == ["said"]
    assert [e[2] for e in _payloads(log, 4)] == ["never"] * 4
    assert len(recs) == 2 and replayer.tables.N == 4 and replayer.pending == {}
    assert [lid for lid, _w in replayer.tables.said] == ["E00000005", "E00000007"]


def test_each_on_answer_line_is_learned_exactly_once_in_order(tmp_path):
    log, replayer, ledger_path = _session(tmp_path)
    driver.run_script(log, replayer, [("one two", "partner:human", "s", 0),
                                      ("three", "partner:llm", "s", 1),
                                      ("four five", "partner:human", "s", 2)],
                      driver.RunConfig(BASE, (1, 1), "none"), ledger_path)
    assert replayer.tables.learned[4:] == ["E00000004", "E00000008"]
    assert replayer.tables.N == 6 and len(replayer.tables.by_class["partner:human"].lines) == 2


def test_the_empty_voice_gives_no_text_and_a_status_flag(tmp_path):
    """S10.2, S15.4, S16.4, S18.1: no seed line: no walk, empty text, status no_voice, a
    reply line is still logged and the partner:human line is still learned."""
    log, replayer, ledger_path = _session(tmp_path, corpus=[])
    rec = driver.scripted_step(log, replayer, ("hello there", "partner:human", "s", 0),
                               driver.RunConfig(BASE, (1, 1), "input_word"), ledger_path)
    assert _payloads(log) == [
        ("E00000000", "partner:human", "on_answer", None, None, "hello there", "s", 0),
        ("E00000001", "self", "never", "E00000000", "no_voice", "", "s", 0)]
    assert rec["status"] == "no_voice" and rec["text"] == "" and rec["words"] == []
    assert rec["H"] is None and rec["rows"] == [] and rec["rng"]["draws"] == 0
    assert rec["X"]["seed"]["reason"] == "empty_source_set"
    assert rec["seed"] == {"word": None, "reason": "no_voice", "candidates": [], "N": 0}
    assert replayer.tables.N == 1 and replayer.tables.learned == ["E00000000"]
    assert replayer.tables.said == []           # S3.9 step 3a: a wordless reply is not said


def test_a_wordless_partner_line_walks_from_start(tmp_path):
    """S9.6, S18.4: no seed, reason wordless_partner, no backward row; its learning changes
    nothing."""
    log, replayer, ledger_path = _session(tmp_path)
    before = json.loads(tables.canonical_bytes(replayer.tables))
    rec = driver.scripted_step(log, replayer, ("?!", "partner:human", "s", 0),
                               driver.RunConfig(BASE, (1, 2), "input_word"), ledger_path)
    assert rec["seed"]["reason"] == "wordless_partner" and rec["seed"]["word"] is None
    assert not [r for r in rec["rows"] if r["dir"] != "fwd"]
    after = json.loads(tables.canonical_bytes(replayer.tables))
    assert [k for k in after if after[k] != before[k]] == ["said"]


def test_the_live_tables_equal_those_rebuilt_from_the_log(tmp_path):
    """S3.11, S16: after any number of steps, and at every prefix, replay of the log read
    afresh from disk gives the live tables byte for byte; the deep structure is equal too,
    so no step created an entry on a read (S5.12; fault F10)."""
    log, replayer, ledger_path = _session(tmp_path)
    cfg = driver.RunConfig(BASE, (1, 2), "input_word", maxlen=3)
    live = {len(log): tables.canonical_bytes(replayer.tables)}
    for k, (text, cls) in enumerate([("i love tea", "partner:human"), ("", "partner:human"),
                                     ("my dog", "partner:llm"), ("Zebra!", "partner:human"),
                                     ("hal name", "partner:human")]):
        driver.scripted_step(log, replayer, (text, cls, "s", k), cfg, ledger_path)
        live[len(log)] = tables.canonical_bytes(replayer.tables)
    events = LineLog(log.path).events()
    for n, data in live.items():
        assert tables.canonical_bytes(tables.build_tables(events[:n])) == data
    assert plain(replayer.tables) == plain(tables.build_tables(events))


def test_a_record_can_be_recomputed_from_the_log_prefix(tmp_path):
    """S15.6: the walk, ledger, X, flags, H and restoration over the first events_before
    events give the same ledger line byte for byte."""
    log, replayer, ledger_path = _session(tmp_path)
    cfg = driver.RunConfig(BASE, (1, 1), "input_word", maxlen=2)
    driver.run_script(log, replayer, [("my cat", "partner:human", "s", 0),
                                      ("i love", "partner:human", "s", 1)], cfg, ledger_path)
    lines = ledger_path.read_bytes().split(b"\n")[:-1]
    events = LineLog(log.path).events()
    for line in lines:
        rec = json.loads(line)
        tabs = tables.build_tables(events[:rec["events_before"]])
        again_log = LineLog(tmp_path / ("again_%d.jsonl" % rec["events_before"]))
        for e in events[:rec["events_before"] - 1]:
            again_log.append_line(e.payload["text"], e.payload["class"], e.session, e.turn,
                                  learn=e.payload["learn"], answers=e.payload["answers"],
                                  status=e.payload["status"])
        rep = tables.Replayer()
        for e in again_log.events():
            rep.apply(e)
        partner = events[rec["events_before"] - 1]
        driver.scripted_step(again_log, rep, (partner.payload["text"], partner.payload["class"],
                                              partner.session, partner.turn), cfg,
                             tmp_path / ("again_%d_ledger.jsonl" % rec["events_before"]))
        assert (tmp_path / ("again_%d_ledger.jsonl" % rec["events_before"])).read_bytes() == line + b"\n"
        assert tables.tables_sha256(tabs) == rec["tables_sha256"]


def test_a_script_entry_must_be_a_partner_line(tmp_path):
    log, replayer, ledger_path = _session(tmp_path)
    for cls in ("seed", "self", "user"):
        with pytest.raises(ValueError):
            driver.scripted_step(log, replayer, ("x", cls, "s", 0),
                                 driver.RunConfig(BASE, (1, 1), "none"), ledger_path)
    with pytest.raises(ValueError):
        driver.scripted_step(log, replayer, ("x", "partner:human", "s", 0), None, ledger_path)
    assert len(log) == 4 and not ledger_path.exists()


def test_the_log_of_s_follows_s19_2(run_s):
    built = run_s.corpus("S")
    seed = corpus.load_seed()
    events = LineLog(built["path"]).events()
    assert len(events) == 349 == len(seed.rows)
    for i, event in enumerate(events):
        assert event.event_id == "E%08d" % i and event.actor == "operator"
        assert event.session == "seed:megahal_personality" and event.turn == i
        assert dict(event.payload) == {"text": seed.rows[i], "class": "seed", "learn": "now",
                                       "answers": None, "status": None}
        assert dict(event.provenance) == {
            "source": "corpus/personality_default.txt",
            "sha256": "0eba71383012cab3031349cefda2c01b833ec6037eed954a5b3ff4f0a25d5c53", "row": i}
    first = json.loads(built["path"].read_bytes().split(b"\n")[0])
    assert first["observed_at"] == 0.0 and first["kind"] == "line" and first["authorization"] is None


def test_the_log_of_q_follows_s19_5(run_sq):
    built = run_sq.corpus("Q")
    pool = corpus.load_pool_sample()
    events = LineLog(built["path"]).events()
    assert len(events) == 7780 == len(pool.rows) == built["events"]
    assert sorted(built["live"]) == [0, 1, 1000, 4000, 7780]
    actors = {"seed": "operator", "partner:human": "partner"}
    for i, (event, row) in enumerate(zip(events, pool.rows)):
        assert event.event_id == "E%08d" % i and event.actor == actors[row["class"]]
        assert event.session == "pool:" + row["corpus"] + ":" + row["dialogue_id"]
        assert event.turn == row["utt"]
        assert dict(event.payload) == {"text": row["text"], "class": row["class"], "learn": "now",
                                       "answers": None, "status": None}
        assert dict(event.provenance) == {"source": "corpus/pool_sample_v1.jsonl",
                                          "sha256": pool.sha256, "row": i}
    assert sum(e.payload["class"] == "seed" for e in events) == 3890
