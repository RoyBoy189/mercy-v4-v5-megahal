"""The per-word ledger (BUILD_SPEC S12; S20.1 and S20.2 row `ledger`), and the writing of a
reply record (S15.1).

    ledger_for_path(tables, words, seed_pos, tau, cut_fwd=False, cut_bwd=False) -> list[dict]
    footprint(rows) -> int;  depth1_total(rows) -> int                     S12.7
    whole_line_flags(tables, words) -> dict                                S12.8
    append_record(path, record) -> None                                    S15.1

S12.1  One row for every sampled symbol (words, a sampled START, a sampled END) and one for
       the seed word if there is one, in the order of the scored sequence z (S10.9).
S12.2  Row fields: i (index in z), sym, dir (fwd, bwd or seed), table ("voice"), depth, ctx
       (the context in the reading order of its table; [] for the seed row), support
       ([[lid, position], ...]), p ([W, T] of S8.3, or null for the seed row), draw (S11.7),
       first_fwd.
S12.3  depth 2 when ctx has two symbols and c_2(ctx, w) > 0 in the table w was drawn from;
       otherwise 1.
S12.4  support: the whole list src_2(ctx, w) at depth 2, src_1((last symbol of ctx), w) at
       depth 1, from that table, in stored order; backward positions are original positions.
S12.5  The seed row: depth 0, ctx [], p null, draw 0, support src_0((), v) of the voice
       forward table, never narrowed.
S12.6  Only the first forward step has one context symbol; it carries first_fwd. The first
       backward step has the context (f_1, v) and is depth 2 whenever c_2((f_1, v), w) > 0.
S12.7  depth1_total: rows at depth 1. footprint: rows at depth 1 with first_fwd false.
S12.8  whole_line: {"seed", "self", "heard"}, each true when the word sequence equals that of
       a learned seed line, an earlier own line in `said`, a learned partner:human line; a
       reply with no word matches no line. Cut flags play no part.
S12.10 ledger_for_path rebuilds the rows from the finished path alone (seed_pos counts from
       1; None is a walk from START). A step the walk cannot take raises ValueError.
S12.11 Rows: len(z) for a seeded walk, len(z) - 1 for a walk from START.

ledger_for_path is written apart from the walk's own rows (parta/walk.py): it rebuilds
each step from G (S8) and the source lists, so that the identity of S12.10 compares two
code paths (PREREG C4.2). Tables are only read, with .get (S5.12). No float enters a row.

    build_record(tables, result, cfg, *, reply_id, answers, text, fallbacks, from_heard,
                 rng, events_before, tables_hash=None) -> dict              S15.2 to S15.8

S15.2  The record has exactly the 23 fields of S15.2. It is built before the reply is
       applied, so `tables` are the tables the walk read (S16.3 step 3): the rows are the
       walk's own, X is taken over the learned seed lines with open_start = cut_bwd and
       open_end = cut_fwd (S13.2, S13.6), the whole-line flags and H on the same tables.
S15.3  tables_sha256 is the hash of those tables; a caller may pass a cached hash.
S15.4  For status no_voice the same code gives every value S15.4 lists: no word, no row,
       X undefined with reason empty_source_set (the seed source set is empty), all flags
       false; H is null (S7.9).
S15.5  The only floats are H.bits and H.bits_per_word (S7.6).
"""

import copy
import json

from parta import estimator
from parta import switches
from parta import symbols
from parta import tables as _tables
from parta import walk as _walk

RECORD_FIELDS = ("format", "reply_id", "answers", "status", "words", "text", "seed_mode",
                 "seed", "tau", "beta", "K", "maxlen", "rng", "cut", "rows", "footprint",
                 "depth1_total", "X", "whole_line", "H", "surface", "tables_sha256",
                 "events_before")                                              # S15.2
RNG_FIELDS = ("run_seed", "turn", "walk", "key_sha256", "draws")              # S15.8
STATUSES = ("ok", "no_voice")                                                 # S3.3, S10.2

_SENTINELS = (symbols.START, symbols.END)


def _support(entries):
    """A source list as a row holds it: a new list of [lid, position] (S12.4, S12.5)."""
    return [[lid, pos] for lid, pos in entries]


def _flag(value, name):
    if not isinstance(value, bool):
        raise ValueError("%s is a bool (S12.10): %r" % (name, value))
    return value


def _half(tab, ctx, steps, tau, direction, first_draw):
    """The rows of one direction of a finished path: each symbol of `steps` drawn in turn
    from `ctx` by G (S8.3), as S10.4 / S10.5 take them. ValueError at a step the walk cannot
    take (S12.10)."""
    rows = []
    ctx = tuple(ctx)
    for n, w in enumerate(steps):
        step = _walk.G(tab, ctx, tau)
        if step is None:
            raise ValueError("G is undefined at %r: the walk cannot take this path (S12.10)"
                             % (ctx,))
        candidates, total = step
        weight = dict(candidates).get(w, 0)
        if weight <= 0:
            raise ValueError("%r is not a candidate of G at %r: the walk cannot take this "
                             "path (S12.10)" % (w, ctx))
        if len(ctx) == 2 and tab.c[2].get(ctx, {}).get(w, 0) > 0:          # S12.3
            depth, src = 2, tab.src[2].get(ctx, {}).get(w, ())
        else:
            depth, src = 1, tab.src[1].get(ctx[-1:], {}).get(w, ())         # S12.4
        rows.append({"i": None, "sym": w, "dir": direction, "table": "voice", "depth": depth,
                     "ctx": list(ctx), "support": _support(src), "p": [weight, total],
                     "draw": first_draw + n,
                     "first_fwd": direction == "fwd" and n == 0})         # S12.6
        ctx = (ctx[-1], w)
    return rows


def ledger_for_path(tables, words, seed_pos, tau, cut_fwd=False, cut_bwd=False):
    """The rows of S12.2 of the finished path `words` (S12.10). `seed_pos` counts from 1, or
    is None for a walk from START. The rows are in the order of z (S12.1)."""
    _walk.dial(tau)                                    # S8.2: refused before anything else
    _flag(cut_fwd, "cut_fwd")
    _flag(cut_bwd, "cut_bwd")
    words = tuple(words)
    if not all(isinstance(w, str) for w in words) or any(w in _SENTINELS for w in words):
        raise ValueError("the words of a reply are words, never START or END (S2, S12.10)")
    voice = tables.by_class["seed"]
    if seed_pos is None:
        if cut_bwd:
            raise ValueError("a walk from START has no backward half, so it is never cut "
                             "there (S10.8)")
        steps = words if cut_fwd else words + (symbols.END,)
        rows = _half(voice.fwd, (symbols.START,), steps, tau, "fwd", 0)
        offset = 1                                     # START is z_0 and has no row (S12.11)
    else:
        if (not isinstance(seed_pos, int) or isinstance(seed_pos, bool)
                or not 1 <= seed_pos <= len(words)):
            raise ValueError("seed_pos counts from 1 within the words (S12.10): %r" % (seed_pos,))
        v = words[seed_pos - 1]
        held = voice.fwd.src[0].get((), {}).get(v, ())
        if not held:
            raise ValueError("the seed word %r is in no seed line: the walk cannot take this "
                             "path (S9.1, S12.10)" % (v,))
        after, before = words[seed_pos:], words[:seed_pos - 1]
        seed_row = {"i": None, "sym": v, "dir": "seed", "table": "voice", "depth": 0,
                    "ctx": [], "support": _support(held), "p": None, "draw": 0,
                    "first_fwd": False}                # S12.5
        steps = after if cut_fwd else after + (symbols.END,)
        fwd_rows = _half(voice.fwd, (v,), steps, tau, "fwd", 1)
        f1 = after[0] if after else symbols.END        # S10.5
        steps = tuple(reversed(before))
        if not cut_bwd:
            steps += (symbols.START,)
        bwd_rows = _half(voice.bwd, (f1, v), steps, tau, "bwd", 1 + len(fwd_rows))
        rows = list(reversed(bwd_rows)) + [seed_row] + fwd_rows
        offset = 0                                     # every symbol of z has a row (S12.11)
    for i, row in enumerate(rows):
        row["i"] = offset + i                          # S12.2: an index into z (L T13)
    return rows


def depth1_total(rows):
    """The number of rows at depth 1 (S12.7)."""
    return sum(1 for row in rows if row["depth"] == 1)


def footprint(rows):
    """The number of rows at depth 1 that are not the first forward step (S12.7)."""
    return sum(1 for row in rows if row["depth"] == 1 and not row["first_fwd"])


def whole_line_flags(tables, words):
    """{"seed", "self", "heard"} of S12.8 for the word sequence `words`, against the tables
    as they are (the reply itself is not yet in `said`)."""
    words = tuple(words)
    if not words:
        return {"seed": False, "self": False, "heard": False}
    return {"seed": words in tables.by_class["seed"].lines.values(),
            "self": any(said == words for _lid, said in tables.said),
            "heard": words in tables.by_class["partner:human"].lines.values()}


def build_record(tables, result, cfg, *, reply_id, answers, text, fallbacks, from_heard,
                 rng, events_before, tables_hash=None):
    """The record of S15.2 for one walk `result` (a walk.WalkResult) on `tables`, the tables
    the walk read (called before the reply is applied, S16.3 step 3). `cfg` is the run's
    RunConfig; `text`, `fallbacks` and `from_heard` are what restore gave (S14); `rng` is
    the object of S15.8; `tables_hash` may pass a cached hash of `tables` (S15.3)."""
    if result.status not in STATUSES:
        raise ValueError("a reply's status is ok or no_voice (S3.3): %r" % (result.status,))
    if not isinstance(rng, dict) or sorted(rng) != sorted(RNG_FIELDS):
        raise ValueError("rng is the object of S15.8 with the keys %s" % (RNG_FIELDS,))
    a, b = _walk.dial(cfg.tau)
    words = tuple(result.words)
    voice = tables.by_class["seed"]
    lines = dict(voice.lines)                          # S13.2: the learned seed lines
    index = switches.SourceIndex(lines, {lid: "seed" for lid in lines})
    rows = copy.deepcopy(list(result.rows))
    h = None
    if result.status == "ok":                          # S7.9: H is null only for no_voice
        h = estimator.H(voice.fwd, words, result.cut_fwd, result.cut_bwd)
    record = {
        "format": symbols.RECORD_FORMAT,
        "reply_id": reply_id,
        "answers": answers,
        "status": result.status,
        "words": list(words),
        "text": text,
        "seed_mode": cfg.seed_mode,
        "seed": {"word": result.seed_word, "reason": result.seed_reason,
                 "candidates": [[w, w_int, df] for w, w_int, df in result.seed_candidates],
                 "N": result.N},
        "tau": [a, b],
        "beta": [0, 1],                                # S1.2: constant
        "K": 1,                                        # S10.1: constant
        "maxlen": cfg.maxlen,
        "rng": {key: rng[key] for key in RNG_FIELDS},
        "cut": {"fwd": result.cut_fwd, "bwd": result.cut_bwd},
        "rows": rows,
        "footprint": footprint(rows),
        "depth1_total": depth1_total(rows),
        "X": {"seed": switches.min_switches(words, index, open_start=result.cut_bwd,
                                            open_end=result.cut_fwd)},       # S13.6
        "whole_line": whole_line_flags(tables, words),
        "H": h,
        "surface": {"fallbacks": [list(f) for f in fallbacks],
                    "from_heard": [list(f) for f in from_heard]},
        "tables_sha256": _tables.tables_sha256(tables) if tables_hash is None else tables_hash,
        "events_before": events_before,
    }
    return record


def append_record(path, record):
    """Append one record to ledger.jsonl (S15.1): the JSON of S15.1 in UTF-8 and one LF, in
    binary append mode, so never CRLF."""
    data = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8") + b"\n"
    with open(path, "ab") as handle:
        handle.write(data)
