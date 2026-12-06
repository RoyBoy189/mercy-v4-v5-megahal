"""Read-only replay over the frozen probe set (identity prior, step 1, plan section 7).

    python -B probe_replay.py                       v2 run: in-process reload (P8), true process restart (T1),
                                                    noise floor with its screen ids (writes the *_v2 / _PROCESS JSONs)
    python -B probe_replay.py predict STATE OUT     top prediction per screen for a saved loop state
    python -B probe_replay.py --predict-from-disk TABLES_DIR STATE PROBE_SET OUT   the same, in a fresh process
    python -B probe_replay.py t2 WITH WITHOUT       ablation: fraction of k>=2 screens whose top changes
    python -B probe_replay.py t3 A B FLOOR_JSON common|different   divergence vs the floor, same screens, same ties
    python -B probe_replay.py t4 TABLE_A TABLE_B LINES_A   DESCRIPTIVE bits/char of picked lines (not T4)
    python -B probe_replay.py t4v2 TABLE_A TABLE_B MENUS_A ownership swap, T4 as preregistered (menu choices)
    python -B probe_replay.py t5 PICKED SEED_LINES  seed share of picked lines

v2 corrections (2026-11-01, after Codex's review): T4 now scores choices among the competing options
(t4_ownership_v2); T2/T3 use only screens with k >= 2 and T3 refuses a screen set different from the
floor's; the in-process reload is relabelled P8 and T1 is a real two-process restart.

`predict` loads a ranker state as the loop saved it (PickLoop.save: store + MoveStats + TTB + freq; the
ASSISTANT-LOOP-1 engine imported read-only), ranks every screen's options with the five rankers from the
screen's LOGGED cue readings, and adds the prior's bits/char per option (own = seed_own + life_own; world).
Nothing learns during replay; the state files are hash-checked before and after.  The prior is NOT a cue
into any ranker in step 1 (that is step 2): `prior_top_own` is reported beside the rankers, never mixed in.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LOOP = HERE.parent / "assistant_loop_20261030" / "loop"
PARTNER_OUT = HERE.parent / "assistant_loop_20261030" / "partner" / "out"
sys.path.insert(0, str(HERE))
from letter_prior import LetterPrior                                # noqa: E402
from alphabet import normalize                                      # noqa: E402

RANKERS = ("learner", "fixed", "random", "movestats", "freq")


def _engine():
    if str(LOOP) not in sys.path:
        sys.path.insert(0, str(LOOP))
    import pick_engine as PE                                        # noqa: E402  (read only)
    return PE


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_probe() -> list:
    return json.loads((HERE / "PROBE_SET.json").read_text(encoding="utf-8"))


def load_tables(seed_dir: Path = HERE / "seed") -> dict:
    seed_own = LetterPrior.from_json((seed_dir / "seed_own.json").read_text(encoding="utf-8"))
    world = LetterPrior.from_json((seed_dir / "world.json").read_text(encoding="utf-8"))
    life_own = LetterPrior("life_own")                              # EMPTY in step 1 (no real picks exist)
    return {"own": LetterPrior.merged("own", seed_own, life_own), "seed_own": seed_own, "world": world}


def feats_of(readings: dict) -> list:
    return ["all" if k == "all" else f"{k}:{v}" for k, v in (readings or {}).items()]


def predict(state: Path, screens: list, tables: dict, loop_seed: str, tie_seed: str | None = None) -> dict:
    """tie_seed (v2): when given, every ranker's seeded tie-break uses it instead of the loop's own seed, so
    two states can be compared under a COMMON tie seed (the loop's own seeds differ by persona)."""
    PE = _engine()
    files = [Path(str(state) + s) for s in ("", ".loop.json", ".pick.json")]
    before = {f.name: sha(f) for f in files}
    loop = PE.PickLoop(seed=loop_seed, search=None, presentation="pick")
    loop.load(state)
    if tie_seed is not None:
        loop.seed = tie_seed
    rows = []
    for n, s in enumerate(screens):
        opts = [{"move": o["move"], "key": o.get("key"), "value": o.get("value")} for o in s["options"]]
        readings = [o.get("readings") or {} for o in s["options"]]
        loop.eng.turn_no = n                                        # per-screen seeds for the rankers' ties
        ranks = loop._ranks([PE.onehot_row(r) for r in readings], opts, [feats_of(r) for r in readings])
        own = [tables["own"].bits(o["text"])["bpc"] for o in s["options"]]
        world = [tables["world"].bits(o["text"])["bpc"] for o in s["options"]]
        rows.append({"screen_id": s["screen_id"], "k": len(opts),
                     "top": {r: ranks[r][0] for r in RANKERS},
                     "own_bpc": own, "world_bpc": world,
                     "prior_top_own": min(range(len(own)), key=lambda i: (own[i] if own[i] is not None else 99, i))})
    after = {f.name: sha(f) for f in files}
    return {"state": str(state), "loop_seed": loop_seed, "tie_seed": tie_seed or loop_seed, "screens": len(rows),
            "rows": rows, "state_unchanged": before == after, "read_only": True}


# ---------------------------------------------------------------------------- T1 and the noise floor
def t1_restart(screens: list, tables: dict, state: Path, loop_seed: str) -> dict:
    lines = [s["input"] or "" for s in screens] + [o["text"] for s in screens for o in s["options"]]
    reloaded = {k: LetterPrior.from_json(v.to_json()) for k, v in tables.items()}
    same_json = all(reloaded[k].to_json() == tables[k].to_json() for k in tables)
    mismatch = sum(tables[k].bits(ln)["bits"] != reloaded[k].bits(ln)["bits"] for k in tables for ln in lines)
    p1 = predict(state, screens, tables, loop_seed)
    p2 = predict(state, screens, reloaded, loop_seed)
    same_choice = [a["top"] == b["top"] and a["prior_top_own"] == b["prior_top_own"] for a, b in zip(p1["rows"], p2["rows"])]
    return {"lines_scored": len(lines) * len(tables), "tables": sorted(tables), "json_identical_after_reload": same_json,
            "bits_mismatches": mismatch, "P8_serialization_reload_identical": mismatch == 0 and same_json,
            "choices_identical_after_in_process_reload": all(same_choice), "screens": len(same_choice),
            "note": "from_json(to_json()) inside ONE process; the true restart is t1_process_restart (v2)",
            "state": str(state), "state_unchanged": p1["state_unchanged"] and p2["state_unchanged"]}


def standin_sequence(run: str = "dry_006") -> list:
    """(rows, s) for every resolved pick menu in one run's units, in unit order (STAND-IN picks)."""
    PE = _engine()
    seq = []
    for u in sorted((PARTNER_OUT / run / "units").glob("*.json")):
        turns = json.loads(u.read_text(encoding="utf-8"))["turns"]
        for k in range(1, len(turns)):
            r, prev = turns[k].get("resolved") or {}, turns[k - 1].get("menu")
            if r.get("parse") == "pick" and prev:
                rows = [PE.onehot_row(x) for x in prev["readings"]]
                s = [int(i == r["picked_option"]) for i in range(len(rows))]
                seq.append((rows, s))
    return seq


def noise_floor(screens: list, run: str = "dry_006") -> dict:
    PE = _engine()
    seq = standin_sequence(run)

    def learner(order_seed: int):
        t = PE.LoopTTB()
        items = list(seq)
        random.Random(order_seed).shuffle(items)
        for rows, s in items:
            t.update(rows, s)
        return t

    l1, l2 = learner(1), learner(2)
    multi = [s for s in screens if len(s["options"]) >= 2]

    def tops(t, tie_seed):
        out = []
        for s in multi:
            rows = [PE.onehot_row(o.get("readings") or {}) for o in s["options"]]
            out.append(t.rank(rows, PE.MSL.card_rng(f"pickrank|{tie_seed}|{s['screen_id']}"))[0])
        return out

    a_order, b_order = tops(l1, "noise"), tops(l2, "noise")          # different training order, same tie seed
    a_full, b_full = tops(l1, "noise-1"), tops(l2, "noise-2")        # different order AND tie seed
    dis_order = sum(x != y for x, y in zip(a_order, b_order)) / len(multi)
    dis_full = sum(x != y for x, y in zip(a_full, b_full)) / len(multi)
    return {"label": "STAND-IN pick sequence (dry run); two LoopTTB learners", "run": run,
            "training_menus": len(seq), "probe_screens_k2plus": len(multi),
            "learners_identical_after_training": l1.to_dict() == l2.to_dict(),
            "disagreement_order_only": round(dis_order, 6),
            "disagreement_order_and_tie_seed": round(dis_full, 6),
            "P9_measured": round(dis_full, 6), "P9_true": dis_full <= 0.15,
            "screen_ids": sorted(s["screen_id"] for s in multi),
            "tie_handling": {"disagreement_order_only": "common tie seed ('noise') for both learners",
                             "disagreement_order_and_tie_seed": "different tie seeds ('noise-1', 'noise-2')"},
            "note": ("mercy_search's TTB.update sums pairwise counts, so training order cannot change the learner "
                     "(order-only disagreement is 0 by construction); the measured floor is the seeded tie-break")}


# ---------------------------------------------------------------------------- T2-T5 (runnable; data later)
def _tops(pred: dict, ranker: str, min_k: int) -> dict:
    return {r["screen_id"]: r["top"][ranker] for r in pred["rows"] if r.get("k", 0) >= min_k}


def t2_ablation(with_prior: dict, without_prior: dict, ranker: str = "learner", min_k: int = 2) -> dict:
    """v2: only screens with k >= min_k (default 2) count; a single-option screen cannot change its top."""
    a, b = _tops(with_prior, ranker, min_k), _tops(without_prior, ranker, min_k)
    ids = sorted(set(a) & set(b))
    ch = sum(a[i] != b[i] for i in ids)
    return {"screens": len(ids), "min_k": min_k, "changed": ch,
            "fraction": round(ch / len(ids), 6) if ids else None,
            "T2_true": (ch / len(ids) >= 0.20) if ids else None, "screen_ids": ids}


def t3_divergence(pa: dict, pb: dict, floor: dict, ties: str = "different", ranker: str = "learner") -> dict:
    """v2: the divergence is computed on EXACTLY the screens the floor was computed on (raises otherwise), and
    against the floor value with the SAME tie handling: ties='common' (both predictions made with one common
    tie seed) is compared with the floor's common-tie-seed value, ties='different' with its different-seed value."""
    if ties not in ("common", "different"):
        raise ValueError("ties must be 'common' or 'different'")
    r = t2_ablation(pa, pb, ranker)
    want = sorted(floor["screen_ids"])
    if r["screen_ids"] != want:
        raise ValueError(f"T3 screen set ({len(r['screen_ids'])}) differs from the noise floor's ({len(want)})")
    fv = floor["disagreement_order_only" if ties == "common" else "disagreement_order_and_tie_seed"]
    return {"screens": r["screens"], "changed": r["changed"], "fraction": r["fraction"], "ties": ties,
            "noise_floor": fv, "noise_floor_key": ("disagreement_order_only" if ties == "common"
                                                   else "disagreement_order_and_tie_seed"),
            "T3_true": (r["fraction"] > fv) if r["fraction"] is not None else None}


def t4_ownership(table_a: LetterPrior, table_b: LetterPrior, heldout_a: list) -> dict:
    """DESCRIPTIVE only (v2 relabel): bits/char of A's picked lines under the two priors.  It never looks at the
    competing options, so it is NOT the preregistered T4 (see t4_ownership_v2)."""
    def bpc(t):
        b = sum(t.bits(x)["bits"] for x in heldout_a)
        c = sum(len(normalize(x)) for x in heldout_a)
        return b / c if c else None
    a, b = bpc(table_a), bpc(table_b)
    return {"bpc_grown_with_A": a, "bpc_grown_with_B": b,
            "descriptive_bpc_of_picked_lines": (a < b) if a is not None else None}


def t4_ownership_v2(table_a, table_b, heldout_menus_a: list) -> dict:
    """T4 as preregistered, rule declared 2026-11-01 before any real data: for each held-out menu of partner A
    ({"options": [text, ...], "picked": int}) and each prior, score every option's bits/char; the prior's top
    choice = argmin bits/char, ties broken by the LOWEST option index.  Metric = fraction of menus whose top
    choice equals the picked index; also the mean rank (1 = best) of the picked option.  Single-option menus are
    excluded and counted.  T4_true = agreement under the prior grown with A > agreement under the prior grown
    with B, on A's held-out menus."""
    menus = [m for m in heldout_menus_a if len(m["options"]) >= 2]
    excluded = len(heldout_menus_a) - len(menus)

    def read(t):
        hits, ranks = 0, []
        for m in menus:
            sc = [t.bits(o)["bpc"] for o in m["options"]]
            sc = [x if x is not None else float("inf") for x in sc]
            order = sorted(range(len(sc)), key=lambda i: (sc[i], i))
            hits += order[0] == m["picked"]
            ranks.append(order.index(m["picked"]) + 1)
        return (hits / len(menus) if menus else None), (sum(ranks) / len(ranks) if ranks else None)
    aa, ra = read(table_a)
    ab, rb = read(table_b)
    return {"menus": len(menus), "single_option_menus_excluded": excluded,
            "agreement_prior_A": aa, "agreement_prior_B": ab,
            "mean_rank_of_pick_prior_A": ra, "mean_rank_of_pick_prior_B": rb,
            "T4_true": (aa > ab) if menus else None,
            "rule": "argmin bits/char, ties by lowest option index; agreement = top == picked"}


def tables_to_dir(tables: dict, d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / "seed_own.json").write_text(tables["seed_own"].to_json(), encoding="utf-8")
    (d / "world.json").write_text(tables["world"].to_json(), encoding="utf-8")


def _dump(obj) -> str:
    return json.dumps(obj, indent=1, sort_keys=True) + "\n"


def t1_process_restart(screens_path: Path, tables: dict, state: Path, loop_seed: str, work: Path) -> dict:
    """T1 (v2): the tables are written to disk, then `--predict-from-disk` runs in a FRESH subprocess twice; the
    two output files must be byte-identical and equal to the in-process prediction.  State files hash-checked."""
    import subprocess
    work.mkdir(parents=True, exist_ok=True)
    tdir = work / "tables"
    tables_to_dir(tables, tdir)
    files = [Path(str(state) + s) for s in ("", ".loop.json", ".pick.json")]
    before = {f.name: sha(f) for f in files}
    outs = []
    for n in (1, 2):
        out = work / f"predict_process_{n}.json"
        if out.exists():
            out.unlink()
        r = subprocess.run([sys.executable, "-B", str(HERE / "probe_replay.py"), "--predict-from-disk", str(tdir),
                            str(state), str(screens_path), str(out)], capture_output=True, text=True,
                           encoding="utf-8", cwd=HERE)
        if r.returncode:
            raise RuntimeError(r.stdout + r.stderr)
        outs.append(out)
    screens = json.loads(Path(screens_path).read_text(encoding="utf-8"))
    inproc = _dump(predict(state, screens, load_tables(tdir), loop_seed))
    (work / "predict_in_process.json").write_text(inproc, encoding="utf-8")
    h = [sha(o) for o in outs] + [sha(work / "predict_in_process.json")]
    after = {f.name: sha(f) for f in files}
    return {"process_1_sha256": h[0], "process_2_sha256": h[1], "in_process_sha256": h[2],
            "processes_byte_identical": h[0] == h[1], "equal_to_in_process": h[0] == h[2],
            "T1_identical_choices_after_process_restart": h[0] == h[1] == h[2],
            "screens": len(screens), "state": str(state), "state_unchanged": before == after,
            "work_dir": str(work.relative_to(HERE))}


def t5_seed_share(picked: list, seed_lines: list) -> dict:
    seed = {normalize(x) for x in seed_lines}
    n = sum(normalize(x) in seed for x in picked)
    return {"picked": len(picked), "from_seed": n, "share": round(n / len(picked), 6) if picked else None,
            "T5_true": (n / len(picked) < 0.5) if picked else None}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    rd = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))   # noqa: E731
    if argv and argv[0] == "predict":
        state, out = Path(argv[1]), Path(argv[2])
        persona = state.name.split(".")[0]
        res = predict(state, load_probe(), load_tables(), f"pick|{persona}")
        out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({k: v for k, v in res.items() if k != "rows"}))
        return 0
    if argv and argv[0] == "t2":
        print(json.dumps(t2_ablation(rd(argv[1]), rd(argv[2]))))
        return 0
    if argv and argv[0] == "--predict-from-disk":
        tdir, state, probe, out = Path(argv[1]), Path(argv[2]), Path(argv[3]), Path(argv[4])
        persona = state.name.split(".")[0]
        res = predict(state, json.loads(probe.read_text(encoding="utf-8")), load_tables(tdir), f"pick|{persona}")
        out.write_text(_dump(res), encoding="utf-8")
        return 0
    if argv and argv[0] == "t3":
        print(json.dumps(t3_divergence(rd(argv[1]), rd(argv[2]), rd(argv[3]), argv[4] if len(argv) > 4 else "different")))
        return 0
    if argv and argv[0] == "t4v2":
        ta = LetterPrior.from_json(Path(argv[1]).read_text(encoding="utf-8"))
        tb = LetterPrior.from_json(Path(argv[2]).read_text(encoding="utf-8"))
        print(json.dumps(t4_ownership_v2(ta, tb, rd(argv[3]))))
        return 0
    if argv and argv[0] == "t4":
        ta = LetterPrior.from_json(Path(argv[1]).read_text(encoding="utf-8"))
        tb = LetterPrior.from_json(Path(argv[2]).read_text(encoding="utf-8"))
        print(json.dumps(t4_ownership(ta, tb, [x for x in Path(argv[3]).read_text(encoding="utf-8").splitlines() if x])))
        return 0
    if argv and argv[0] == "t5":
        rl = lambda p: [x for x in Path(p).read_text(encoding="utf-8").splitlines() if x]  # noqa: E731
        print(json.dumps(t5_seed_share(rl(argv[1]), rl(argv[2]))))
        return 0
    # v2 run: never overwrites the step-1 outputs (PROBE_REPLAY_T1.json, NOISE_FLOOR.json, PREDICTIONS_*.json)
    screens, tables = load_probe(), load_tables()
    state = PARTNER_OUT / "dry_006" / "state" / "dana.menu.json"
    p8 = t1_restart(screens, tables, state, "pick|dana")
    (HERE / "PROBE_REPLAY_P8_RELOAD_v2.json").write_text(json.dumps(p8, indent=1) + "\n", encoding="utf-8")
    t1 = t1_process_restart(HERE / "PROBE_SET.json", tables, state, "pick|dana", HERE / "out" / "t1_process")
    (HERE / "PROBE_REPLAY_T1_PROCESS.json").write_text(json.dumps(t1, indent=1) + "\n", encoding="utf-8")
    nf = noise_floor(screens)
    (HERE / "NOISE_FLOOR_v2.json").write_text(json.dumps(nf, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"P8": {k: p8[k] for k in ("P8_serialization_reload_identical", "bits_mismatches")},
                      "T1": t1, "noise_floor": {k: v for k, v in nf.items() if k != "screen_ids"},
                      "noise_floor_screen_ids": len(nf["screen_ids"])}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
