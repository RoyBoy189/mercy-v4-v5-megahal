"""Step-1 measures M1-M5 (identity prior, plan section 6) -> MEASURES_20261101.json + MEASURES_20261101.md.

    python -B measure.py

Reads seed/ (written once by derive_seed.py) and the transcripts (read only).  Hold-out = by file in date
order, 5 blocks of 7 files, leave-one-block-out; for every fold the tables are trained from the OTHER four
blocks only, from empty.  Nothing is tuned: orders 0..5 fixed, escape C fixed, segmentation orders 3..6 all
reported, edit rate fixed by the plan (one per 8 characters).

M1 learning curves: held-out bits/char, seed_own on Mercy lines (the transcripts' `Mercy:` turns of the
   held-out block) and world on User lines, at cumulative training sizes 1e3, 3e3, 1e4, 3e4, full
   (normalised characters, a date-order prefix cut at a line boundary), with uniform and order-0 baselines.
M2 voice gap at full size: fraction of held-out Mercy lines with own < world (bits/char), and of held-out
   User lines with world < own.  own = seed_own + life_own (life_own is empty in step 1, so own = seed_own).
M3 retrieval under edits: every partner line, normalised, with seeded random single-symbol edits (one per
   8 symbols, at least one; substitute / delete / insert with equal odds), queried against the index of all
   421 episodes; top-1 = its own episode.  4-gram cues vs word overlap.
M4 segmentation: boundary F per order 3..6 (rule "or" primary, "and" beside it) on the User lines.
M5 replace vs accumulate, MECHANICS ONLY on STAND-IN picks: the picked option lines of
   assistant_loop_20261030/partner/out/dry_006..dry_009* (identical repeat/resume/parity copies kept once);
   table A = picks only, table B = seed_own(fold) + picks; distinct character 4-grams of A / B, and
   held-out Mercy-line bits/char of each.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import derive_seed as DS                                           # noqa: E402
import segment as SEG                                              # noqa: E402
from alphabet import SYMBOLS, UNIFORM_BITS, normalize              # noqa: E402
from episode_index import EpisodeIndex                             # noqa: E402
from letter_prior import LetterPrior                               # noqa: E402

SEED = HERE / "seed"
SIZES = [1000, 3000, 10000, 30000, "full"]
PARTNER_OUT = HERE.parent / "assistant_loop_20261030" / "partner" / "out"
OUT_JSON = HERE / "MEASURES_20261101.json"
OUT_MD = HERE / "MEASURES_20261101.md"


def load_jsonl(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


def data():
    files = DS.corpus()
    names = [f.name for f, _ in files]
    blocks = [names[i:i + 7] for i in range(0, len(names), 7)]
    seed_lines = load_jsonl(SEED / "seed_lines.jsonl")
    turns = [{"file": f.name, **t} for f, ts in files for t in ts]
    return names, blocks, seed_lines, turns


def seed_train_lines(seed_lines, train_files):
    """The seed rule restricted to the training files: every offered line of those files, plus each distinct
    historic Mercy line that occurs in them, in date order."""
    fset, seen, out = set(train_files), set(), []
    for r in seed_lines:
        if r["source"] == "offered" and r["file"] in fset:
            out.append(r["text"])
    return out, fset, seen


def historic_in(turns, fset):
    seen, out = set(), []
    for t in turns:
        if t["file"] in fset and t["mercy"] and t["mercy"] not in seen:
            seen.add(t["mercy"])
            out.append(t["mercy"])
    return out


def train(lines, budget, name, max_order=5):
    t = LetterPrior(name, max_order)
    used = 0
    for ln in lines:
        n = len(normalize(ln))
        if budget != "full" and used + n > budget and used > 0:
            break
        t.update(ln)
        used += n
    return t, used


def bpc(table, lines):
    b = c = 0.0
    for ln in lines:
        r = table.bits(ln)
        b += r["bits"]
        c += r["chars"]
    return (b / c) if c else None, int(c)


def fold_lines(seed_lines, turns, block, names):
    train_files = [n for n in names if n not in block]
    offered, fset, _ = seed_train_lines(seed_lines, train_files)
    seed_seq = []
    by_file_turn = {}
    for r in seed_lines:
        if r["source"] == "offered" and r["file"] in fset:
            by_file_turn.setdefault((r["file"], r["turn"]), []).append(r["text"])
    seen = set()
    for t in turns:                                    # date order: a turn's offered lines, then its new historic line
        if t["file"] not in fset:
            continue
        seed_seq += by_file_turn.get((t["file"], t["turn"]), [])
        if t["mercy"] and t["mercy"] not in seen:
            seen.add(t["mercy"])
            seed_seq.append(t["mercy"])
    world_seq = [t["user"] for t in turns if t["file"] in fset]
    test_mercy = [t["mercy"] for t in turns if t["file"] in block and t["mercy"]]
    test_user = [t["user"] for t in turns if t["file"] in block]
    return seed_seq, world_seq, test_mercy, test_user


def m1_m2(seed_lines, turns, blocks, names):
    curves = {str(s): {"seed_own_on_mercy": [], "world_on_user": [], "order0_seed_on_mercy": [],
                       "order0_world_on_user": [], "train_chars_seed": [], "train_chars_world": []} for s in SIZES}
    gap = {"mercy_own_lt_world": 0, "mercy_n": 0, "user_world_lt_own": 0, "user_n": 0,
           "diag_templates_only": {"mercy_own_lt_world": 0, "user_world_lt_own": 0}}
    for block in blocks:
        seed_seq, world_seq, test_mercy, test_user = fold_lines(seed_lines, turns, block, names)
        for s in SIZES:
            ts, us = train(seed_seq, s, "seed_own_fold")
            tw, uw = train(world_seq, s, "world_fold")
            o0s, _ = train(seed_seq, s, "order0_seed", 0)
            o0w, _ = train(world_seq, s, "order0_world", 0)
            c = curves[str(s)]
            c["seed_own_on_mercy"].append(bpc(ts, test_mercy))
            c["world_on_user"].append(bpc(tw, test_user))
            c["order0_seed_on_mercy"].append(bpc(o0s, test_mercy))
            c["order0_world_on_user"].append(bpc(o0w, test_user))
            c["train_chars_seed"].append(us)
            c["train_chars_world"].append(uw)
            if s == "full":
                own, world = ts, tw              # own = seed_own + life_own; life_own is empty in step 1
                # post-hoc DIAGNOSTIC, not a prediction: own without the search-miss lines (templates only)
                tmpl = LetterPrior("templates_only")
                for ln in seed_seq:
                    if not ln.startswith("I looked for '"):
                        tmpl.update(ln)
                for ln in test_mercy:
                    bo, bw = own.bits(ln)["bpc"], world.bits(ln)["bpc"]
                    gap["mercy_n"] += 1
                    gap["mercy_own_lt_world"] += bo < bw
                    gap["diag_templates_only"]["mercy_own_lt_world"] += tmpl.bits(ln)["bpc"] < bw
                for ln in test_user:
                    bo, bw = own.bits(ln)["bpc"], world.bits(ln)["bpc"]
                    gap["user_n"] += 1
                    gap["user_world_lt_own"] += bw < bo
                    gap["diag_templates_only"]["user_world_lt_own"] += bw < tmpl.bits(ln)["bpc"]

    def pooled(pairs):
        b = sum((x[0] or 0) * x[1] for x in pairs)
        c = sum(x[1] for x in pairs)
        return round(b / c, 6) if c else None
    m1 = {}
    for s, c in curves.items():
        m1[s] = {"seed_own_on_mercy_bpc": pooled(c["seed_own_on_mercy"]),
                 "world_on_user_bpc": pooled(c["world_on_user"]),
                 "order0_seed_on_mercy_bpc": pooled(c["order0_seed_on_mercy"]),
                 "order0_world_on_user_bpc": pooled(c["order0_world_on_user"]),
                 "uniform_bpc": round(UNIFORM_BITS, 6),
                 "per_fold_seed_own_on_mercy": [round(x[0], 6) if x[0] else None for x in c["seed_own_on_mercy"]],
                 "per_fold_world_on_user": [round(x[0], 6) if x[0] else None for x in c["world_on_user"]],
                 "train_chars_seed_per_fold": c["train_chars_seed"],
                 "train_chars_world_per_fold": c["train_chars_world"],
                 "note": ("budget exceeds the fold's training data; equals full" if s != "full" and
                          max(c["train_chars_seed"] + c["train_chars_world"]) < int(s) else None)}
    m2 = {"mercy_lines": gap["mercy_n"],
          "fraction_own_lt_world_on_mercy": round(gap["mercy_own_lt_world"] / gap["mercy_n"], 6),
          "user_lines": gap["user_n"],
          "fraction_world_lt_own_on_user": round(gap["user_world_lt_own"] / gap["user_n"], 6),
          "own_is": "seed_own + life_own (life_own empty in step 1)",
          "diagnostic_post_hoc_templates_only": {
              "note": "NOT a prediction: own trained without the search-miss lines (which quote the partner line)",
              "fraction_own_lt_world_on_mercy": round(gap["diag_templates_only"]["mercy_own_lt_world"] / gap["mercy_n"], 6),
              "fraction_world_lt_own_on_user": round(gap["diag_templates_only"]["user_world_lt_own"] / gap["user_n"], 6)}}
    return m1, m2


def edit(s: str, rng: random.Random) -> str:
    k = max(1, len(s) // 8)
    chars = list(s)
    alphabet = SYMBOLS[:27]                                   # a-z and space
    for _ in range(k):
        op = rng.choice(("sub", "del", "ins"))
        if op != "ins" and not chars:
            op = "ins"
        i = rng.randrange(len(chars) + (1 if op == "ins" else 0)) if (chars or op == "ins") else 0
        if op == "sub":
            chars[i] = rng.choice(alphabet)
        elif op == "del":
            del chars[i]
        else:
            chars.insert(i, rng.choice(alphabet))
    return "".join(chars)


def m3(turns) -> dict:
    idx = EpisodeIndex("identity-episode-index")
    for t in turns:
        idx.add(f"{t['file']}#t{t['turn']}", t["user"], {"file": t["file"], "turn": t["turn"]})
    text_of = {f"{t['file']}#t{t['turn']}": normalize(t["user"]) for t in turns}
    hits = Counter()
    rows = []
    for t in turns:
        eid = f"{t['file']}#t{t['turn']}"
        rng = random.Random(int(hashlib.sha256(f"edit|{eid}".encode()).hexdigest()[:12], 16))
        q = edit(normalize(t["user"]), rng)
        g = idx.query(q, 1, "4gram")[0][1]
        w = idx.query(q, 1, "word")[0][1]
        hits["4gram"] += g == eid
        hits["word"] += w == eid
        hits["4gram_text_equivalent"] += text_of[g] == text_of[eid]
        hits["word_text_equivalent"] += text_of[w] == text_of[eid]
        rows.append({"episode": eid, "query": q, "top1_4gram": g, "top1_word": w})
    n = len(turns)
    dup = sum(c - 1 for c in Counter(text_of.values()).values() if c > 1)
    return {"queries": n, "episodes": n, "edits_per_query": "max(1, len // 8)",
            "top1_4gram": round(hits["4gram"] / n, 6), "top1_word": round(hits["word"] / n, 6),
            "top1_4gram_text_equivalent": round(hits["4gram_text_equivalent"] / n, 6),
            "top1_word_text_equivalent": round(hits["word_text_equivalent"] / n, 6),
            "duplicate_partner_lines": dup, "rows_file": "M3_ROWS.jsonl"}, rows


def m4(turns) -> dict:
    users = [t["user"] for t in turns]
    out = {"primary_rule": "or", "orders": {}}
    for n in (3, 4, 5, 6):
        out["orders"][str(n)] = {"or": SEG.score(users, n, "or"), "and": SEG.score(users, n, "and")}
    out["best_boundary_F_or"] = max(v["or"]["boundary_F"] for v in out["orders"].values())
    out["mdl_threshold"] = "left out of step 1"
    return out


def standin_picks() -> dict:
    """Picked option lines from dry_006..dry_009* (STAND-IN).  Identical copies (repeat / resume / parity runs)
    are kept once: a run's pick sequence is hashed and a sequence already seen is skipped."""
    runs = sorted(d for d in PARTNER_OUT.glob("dry_00[6-9]*") if (d / "units").is_dir())
    seen, kept, per_run = set(), [], {}
    for d in runs:
        seq = []
        for u in sorted((d / "units").glob("*.json")):
            turns = json.loads(u.read_text(encoding="utf-8"))["turns"]
            for k in range(1, len(turns)):
                r = turns[k].get("resolved") or {}
                prev = turns[k - 1].get("menu")
                if r.get("parse") == "pick" and prev:
                    seq.append(prev["options"][r["picked_option"]]["text"])
        h = hashlib.sha256(json.dumps(seq).encode()).hexdigest()
        per_run[d.name] = {"picks": len(seq), "kept": h not in seen}
        if h not in seen:
            seen.add(h)
            kept += seq
    return {"label": "STAND-IN picks (dry runs, scripted stand-in partner); mechanics only, never picks",
            "runs": per_run, "picked_lines_kept": len(kept), "lines": kept}


def grams_plain(lines) -> set:
    out = set()
    for ln in lines:
        s = normalize(ln)
        for i in range(len(s) - 3):
            out.add(s[i:i + 4])
    return out


def m5(seed_lines, turns, blocks, names) -> dict:
    sp = standin_picks()
    picks = sp["lines"]
    seed_full = [r["text"] for r in seed_lines]
    ga, gb = grams_plain(picks), grams_plain(seed_full + picks)
    folds = {"A_picks_only": [], "B_seed_plus_picks": []}
    for block in blocks:
        seed_seq, _, test_mercy, _ = fold_lines(seed_lines, turns, block, names)
        ta, _ = train(picks, "full", "A")
        tb, _ = train(seed_seq + picks, "full", "B")
        folds["A_picks_only"].append(bpc(ta, test_mercy))
        folds["B_seed_plus_picks"].append(bpc(tb, test_mercy))

    def pooled(pairs):
        return round(sum(x[0] * x[1] for x in pairs) / sum(x[1] for x in pairs), 6)
    return {"label": sp["label"], "runs": sp["runs"], "picked_lines": len(picks),
            "distinct_picked_lines": len(set(picks)),
            "distinct_4grams_A": len(ga), "distinct_4grams_B": len(gb),
            "A_over_B_distinct_4grams": round(len(ga) / len(gb), 6),
            "heldout_mercy_bpc_A_picks_only": pooled(folds["A_picks_only"]),
            "heldout_mercy_bpc_B_seed_plus_picks": pooled(folds["B_seed_plus_picks"])}


def main() -> int:
    names, blocks, seed_lines, turns = data()
    m1, m2 = m1_m2(seed_lines, turns, blocks, names)
    m3r, rows3 = m3(turns)
    m4r = m4(turns)
    m5r = m5(seed_lines, turns, blocks, names)
    counts = json.loads((SEED / "SEED_COUNTS.json").read_text(encoding="utf-8"))
    preds = {
        "P1": {"stated": ">= 1,000 distinct offered lines and >= 40,000 normalised characters", "p": 0.6,
               "measured": {"distinct_offered": counts["offered_distinct"],
                            "offered_chars_normalised": counts["offered_chars_normalised"]},
               "true": counts["offered_distinct"] >= 1000 and counts["offered_chars_normalised"] >= 40000},
        "P2": {"stated": "seed_own held-out bpc on Mercy lines at full seed <= 2.0", "p": 0.7,
               "measured": m1["full"]["seed_own_on_mercy_bpc"], "true": m1["full"]["seed_own_on_mercy_bpc"] <= 2.0},
        "P3": {"stated": "world held-out bpc on User lines at full size in [2.6, 3.6]", "p": 0.7,
               "measured": m1["full"]["world_on_user_bpc"],
               "true": 2.6 <= m1["full"]["world_on_user_bpc"] <= 3.6},
        "P4a": {"stated": "own < world on >= 90% of held-out Mercy lines", "p": 0.85,
                "measured": m2["fraction_own_lt_world_on_mercy"], "true": m2["fraction_own_lt_world_on_mercy"] >= 0.9},
        "P4b": {"stated": "world < own on >= 75% of held-out User lines", "p": 0.7,
                "measured": m2["fraction_world_lt_own_on_user"], "true": m2["fraction_world_lt_own_on_user"] >= 0.75},
        "P5a": {"stated": "4-gram top-1 >= word-overlap top-1", "p": 0.7,
                "measured": {"4gram": m3r["top1_4gram"], "word": m3r["top1_word"]},
                "true": m3r["top1_4gram"] >= m3r["top1_word"]},
        "P5b": {"stated": "4-gram top-1 >= 0.80", "p": 0.6, "measured": m3r["top1_4gram"],
                "true": m3r["top1_4gram"] >= 0.8},
        "P6": {"stated": "boundary F >= 0.75 at the best reported order", "p": 0.55,
               "measured": m4r["best_boundary_F_or"], "true": m4r["best_boundary_F_or"] >= 0.75},
        "P7": {"stated": "picks-only table holds < 50% of the accumulate table's distinct 4-grams (STAND-IN)",
               "p": 0.8, "measured": m5r["A_over_B_distinct_4grams"], "true": m5r["A_over_B_distinct_4grams"] < 0.5},
    }
    out = {"study": "IDENTITY-PRIOR step 1", "date": "2026-11-01",
           "seed_sha256": json.loads((SEED / "SEED_HASH.json").read_text(encoding="utf-8"))["seed_own_sha256"],
           "holdout": {"blocks": blocks, "rule": "leave-one-block-out, 5 blocks of 7 files in date order"},
           "M1_learning_curves": m1, "M2_voice_gap": m2, "M3_retrieval_under_edits": m3r,
           "M4_segmentation": m4r, "M5_replace_vs_accumulate_STANDIN": m5r, "predictions_P1_P7": preds,
           "P8_P9": "see probe_replay outputs PROBE_REPLAY_T1.json and NOISE_FLOOR.json"}
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    with open(HERE / "M3_ROWS.jsonl", "w", encoding="utf-8") as fh:
        for r in rows3:
            fh.write(json.dumps(r) + "\n")
    L = ["# MEASURES 2026-11-01 (identity prior, step 1)", "", "Every number is from `MEASURES_20261101.json`.", "",
         "## M1 held-out bits/char (pooled over 5 folds)", "",
         "| train size | seed_own on Mercy | order-0 seed | world on User | order-0 world | uniform |", "|---|---|---|---|---|---|"]
    for s in SIZES:
        r = m1[str(s)]
        L.append(f"| {s} | {r['seed_own_on_mercy_bpc']} | {r['order0_seed_on_mercy_bpc']} | {r['world_on_user_bpc']} | "
                 f"{r['order0_world_on_user_bpc']} | {r['uniform_bpc']} |")
    L += ["", "## M2 voice gap", "", f"- Mercy lines own < world: {m2['fraction_own_lt_world_on_mercy']} of {m2['mercy_lines']}",
          f"- User lines world < own: {m2['fraction_world_lt_own_on_user']} of {m2['user_lines']}",
          f"- post-hoc diagnostic (templates-only own, not a prediction): {m2['diagnostic_post_hoc_templates_only']}",
          "", "## M3 retrieval under edits", "",
          f"- 4-gram top-1 {m3r['top1_4gram']}; word top-1 {m3r['top1_word']} (text-equivalent: "
          f"{m3r['top1_4gram_text_equivalent']} / {m3r['top1_word_text_equivalent']}); {m3r['queries']} queries",
          "", "## M4 segmentation (boundary F)", "", "| order | or: P | R | F | token F | and: F |", "|---|---|---|---|---|---|"]
    for n, v in m4r["orders"].items():
        L.append(f"| {n} | {v['or']['boundary_precision']} | {v['or']['boundary_recall']} | {v['or']['boundary_F']} | "
                 f"{v['or']['token_F']} | {v['and']['boundary_F']} |")
    L += ["", "## M5 replace vs accumulate (STAND-IN picks; mechanics only)", "",
          f"- picked lines {m5r['picked_lines']} ({m5r['distinct_picked_lines']} distinct); distinct 4-grams A "
          f"{m5r['distinct_4grams_A']}, B {m5r['distinct_4grams_B']}, A/B {m5r['A_over_B_distinct_4grams']}",
          f"- held-out Mercy bpc: A {m5r['heldout_mercy_bpc_A_picks_only']}, B {m5r['heldout_mercy_bpc_B_seed_plus_picks']}",
          "", "## Predictions P1-P7", "", "| id | stated | p | measured | true |", "|---|---|---|---|---|"]
    for k, v in preds.items():
        L.append(f"| {k} | {v['stated']} | {v['p']} | {v['measured']} | {v['true']} |")
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
