"""The seed with no author (identity prior, step 1, plan section 3).

    python -B derive_seed.py                 -> seed/  (refuses if seed/seed_own.json exists: written ONCE)
    python -B derive_seed.py --out <dir>     (tests / determinism checks only)

Source, read only: personal_mercy_daily/transcripts/*.md (35 files; `User:` / `Mercy:` pairs in the
"## Conversation" section or under "## Turn N" headings; "## Assessment" is excluded).  For each file in date order, with ONE fresh isolated store for the whole
corpus (a new LoopEngine; no store is ever loaded), each `User:` line is the partner line fed to the
ASSISTANT-LOOP-1 pick engine's candidate generator in PICK mode, imported read-only (loop/pick_engine.py,
loop/engine.py are not edited).  Search is replay-only over mercy_search's sim2 cache with no stand-in cards;
a miss takes the existing guess ladder.  EVERY offered (displayed) line of every turn is recorded with
{text, move, file, turn, source=offered}.

The store advances by a deterministic STAND-IN picker (`pick_engine.standin_pick`: the option sharing the
most content words with the partner's own earlier lines in the same file, else 0).  STAND-IN picks go to
seed/standin_trace.jsonl ONLY: they are never picks and never train anything.

seed_own <- every offered line (each occurrence) + the 60 distinct historic `Mercy:` lines (source=historic).
world    <- every `User:` line.
Writes seed_lines.jsonl, seed_own.json, world.json, SEED_HASH.json, SEED_COUNTS.json, standin_trace.jsonl,
VOID_CHECK.json.  During the derivation socket connections and store loading are blocked (either raises).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import socket
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                                            # IdenityExperiments
TRANSCRIPTS = ROOT / "personal_mercy_daily" / "transcripts"
LOOP = HERE.parent / "assistant_loop_20261030" / "loop"
RUNNER = HERE.parent / "assistant_loop_20261030" / "partner" / "run_partner.py"
sys.path.insert(0, str(HERE))
from alphabet import normalize                                     # noqa: E402
from letter_prior import LetterPrior                               # noqa: E402

SEED_DIR = HERE / "seed"
LOOP_SEED = "identity-seed"
SPEAKER = "casey"                       # the transcripts' partner persona; a fresh store under user:casey


def sha_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def parse_transcript(path: Path) -> list:
    """-> [{"turn": n, "header_turn": N or None, "user": text, "mercy": text}] from the Conversation section."""
    lines = path.read_text(encoding="utf-8").splitlines()
    in_conv, header, cur, out = False, None, None, []
    for ln in lines:
        m = re.match(r"^#{2,3} Turn (\d+)", ln)          # files use "## Turn N" or "### Turn N"
        if m:
            in_conv, header = True, int(m.group(1))
            continue
        if ln.startswith("## "):                          # "## Conversation" opens, any other "## " closes
            in_conv = ln.strip().lower() == "## conversation"
            continue
        if not in_conv:
            continue
        if ln.startswith("User:"):
            cur = {"turn": len(out) + 1, "header_turn": header, "user": ln[5:].strip(), "mercy": None}
            out.append(cur)
        elif ln.startswith("Mercy:") and cur is not None:
            cur["mercy"] = ln[6:].strip()
        # every other line is ignored: each User/Mercy utterance is one line in this corpus (421 + 421), and
        # the "## Turn N" files carry an un-headed assessment after the last turn
    return out


def corpus() -> list:
    files = sorted(TRANSCRIPTS.glob("*.md"))
    return [(f, parse_transcript(f)) for f in files]


class _Blocked(RuntimeError):
    pass


def derive(out: Path) -> dict:
    if (out / "seed_own.json").exists():
        raise SystemExit(f"refused: {out / 'seed_own.json'} exists (seed_own is written once)")
    out.mkdir(parents=True, exist_ok=True)
    guarded = {"pick_engine.py": LOOP / "pick_engine.py", "engine.py": LOOP / "engine.py", "run_partner.py": RUNNER}
    before = {k: sha_file(p) for k, p in guarded.items()}

    def no_net(*a, **k):
        raise _Blocked("network attempted during the seed derivation")

    real_connect = socket.socket.connect
    socket.socket.connect = no_net
    if str(LOOP) not in sys.path:
        sys.path.insert(0, str(LOOP))
    import engine as E                                             # noqa: E402  (read only)
    import pick_engine as PE                                       # noqa: E402  (read only)
    store_loads = []
    real_load = E.load

    def no_store(*a, **k):
        store_loads.append(str(a[:1]))
        raise _Blocked("a store load was attempted during the seed derivation")

    E.load = no_store
    try:
        search = E.SearchBackend(out / "search_events.jsonl", fresh=True, mode="replay", standin=False)
        loop = PE.PickLoop(seed=LOOP_SEED, search=search, speaker=SPEAKER, presentation="pick")
        seed_lines, trace, historic, users = [], [], {}, []
        files = corpus()
        for fi, (f, turns) in enumerate(files, 1):
            loop.eng.session_no = fi                               # one session per transcript file
            own_words = set()
            for t in turns:
                user = t["user"]
                users.append({"file": f.name, "turn": t["turn"], "text": user})
                if loop.menu is not None:
                    texts = [loop.menu["options"][i]["text"] for i in loop.menu["shown_order"]]
                    pick = PE.standin_pick(texts, own_words)
                    msg = f"{pick} {user}"
                else:
                    pick, msg = None, user
                row = loop.turn(msg)
                res = row.get("resolved") or {}
                trace.append({"label": "STAND-IN", "file": f.name, "turn": t["turn"], "standin_pick": pick,
                              "parse": res.get("parse"), "picked_move": res.get("picked_move"),
                              "executed": (row.get("executed") or {}).get("move")})
                menu = row.get("menu")
                if menu:
                    for n, i in enumerate(menu["shown_order"], 1):
                        o = menu["options"][i]
                        seed_lines.append({"text": o["text"], "move": o["move"], "file": f.name, "turn": t["turn"],
                                           "position": n, "search_path": o.get("search_path"), "source": "offered"})
                if t["mercy"] and t["mercy"] not in historic:
                    historic[t["mercy"]] = {"text": t["mercy"], "move": "historic", "file": f.name,
                                            "turn": t["turn"], "source": "historic"}
                own_words |= set(E.content_words(user))
            loop.close_session()                                   # an open menu expires unpicked
    finally:
        socket.socket.connect = real_connect
        E.load = real_load
    seed_lines += list(historic.values())
    seed_own, world = LetterPrior("seed_own"), LetterPrior("world")
    for r in seed_lines:
        seed_own.update(r["text"])
    for u in users:
        world.update(u["text"])
    with open(out / "seed_lines.jsonl", "w", encoding="utf-8") as fh:
        for r in seed_lines:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out / "standin_trace.jsonl", "w", encoding="utf-8") as fh:
        for r in trace:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out / "seed_own.json").write_text(seed_own.to_json(), encoding="utf-8")
    (out / "world.json").write_text(world.to_json(), encoding="utf-8")
    after = {k: sha_file(p) for k, p in guarded.items()}
    offered = [r for r in seed_lines if r["source"] == "offered"]
    norm = [normalize(r["text"]) for r in seed_lines]
    counts = {
        "label": "seed derived by the pick engine's own generator over transcript partner lines; STAND-IN picks only advanced the store",
        "files": len(files), "turns": len(users), "user_lines": len(users),
        "seed_lines": len(seed_lines), "seed_distinct_lines": len(set(r["text"] for r in seed_lines)),
        "seed_distinct_normalised": len(set(norm)), "seed_chars_normalised": sum(len(x) for x in norm),
        "offered_lines": len(offered), "offered_distinct": len(set(r["text"] for r in offered)),
        "offered_chars_normalised": sum(len(normalize(r["text"])) for r in offered),
        "historic_distinct": len(historic),
        "per_move": dict(Counter(r["move"] for r in offered)),
        "per_move_distinct": {m: len({r["text"] for r in offered if r["move"] == m}) for m in sorted({r["move"] for r in offered})},
        "per_source": dict(Counter(r["source"] for r in seed_lines)),
        "search_paths": dict(Counter(r["search_path"] for r in offered if r["move"] == "search")),
        "world_chars_normalised": world.chars,
        "standin_trace": {"label": "STAND-IN (never picks)", "parse": dict(Counter(str(t["parse"]) for t in trace)),
                          "executed": dict(Counter(str(t["executed"]) for t in trace))},
    }
    (out / "SEED_COUNTS.json").write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8")
    seed_hash = {"seed_own_sha256": sha_file(out / "seed_own.json"), "world_sha256": sha_file(out / "world.json"),
                 "seed_lines_sha256": sha_file(out / "seed_lines.jsonl"),
                 "transcripts": {f.name: sha_file(f) for f, _ in files},
                 "engine_sources_sha256": after, "loop_seed": LOOP_SEED, "speaker": SPEAKER,
                 "note": "seed_own is written once; never updated after"}
    (out / "SEED_HASH.json").write_text(json.dumps(seed_hash, indent=1) + "\n", encoding="utf-8")
    void = {"engine_or_runner_edited": before != after, "sources_sha256_before": before,
            "sources_sha256_after": after, "store_loads_attempted": store_loads,
            "network_attempts": 0, "network_guard": "socket.socket.connect raises during the derivation",
            "distinct_offered_lines": counts["offered_distinct"],
            "fewer_than_300_distinct_offered": counts["offered_distinct"] < 300,
            "determinism": "checked by tests/test_identity_prior.py (second derivation, byte-identical seed_own)"}
    (out / "VOID_CHECK.json").write_text(json.dumps(void, indent=1) + "\n", encoding="utf-8")
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(SEED_DIR))
    a = ap.parse_args(argv)
    c = derive(Path(a.out))
    print(json.dumps(c, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
