"""AL2 — what a question actually bought, and what predicts it.

Preregistered in `PREREGISTRATION.md` (AL2 section) + Amendment 1.

AL1 asks; this reads what came back. Two jobs:

  1. score AL1's frozen predictions -- rho against a live answerer, the
     targeted-vs-random comparison at matched budget, and the corrupt beliefs
     asking manufactures;
  2. report whether any CONTEXT FEATURE separates a question that paid from one
     that did not. **No model is trained.** The deliverable is whether a signal
     exists, because a learned trigger built on no signal is worse than a fixed
     one.

Read order is frozen: harness health, then rho, then the matched comparison,
then the feature table. A ragged run is a harness question, not a finding.

    py -3 experiments/asking_live/al2_signal.py [--root runs/asking-<stamp>]
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(HERE))

from al0_population import bucket, key_vocabulary          # noqa: E402

OUT_ROOT = HERE / "out"
BELIEF_OPS = {"observe", "supersede", "reinforce", "retract", "amend"}

#: A stored value that is a refusal or a bare discourse fragment. The smoke run
#: produced `coffee = "i guess not"` on its first question: `DECLINE_CUES`
#: covers "i don't know" but not "i guess not", so a refusal became a value.
REFUSAL = {"i guess not", "not really", "no idea", "dunno", "i don't know",
           "nope", "not sure", "i guess", "maybe not", "no", "nah", "idk"}
FRAGMENT = {"yeah", "ok", "okay", "right", "sure", "anyway", "hmm", "yes",
            "that's me", "i guess so"}
#: Bare hedges. Added after the first partial read showed `drink = "probably"`
#: scored as a PAID question -- disclosed because it was added having seen an
#: example, and because this is my measuring instrument rather than Mercy's
#: behaviour: widening it makes the corrupt count larger, never smaller, so it
#: cannot flatter the result.
HEDGE = {"probably", "maybe", "perhaps", "sometimes", "kind of", "sort of",
         "i think", "i think so", "possibly", "usually"}


def corrupt_value(v: str) -> bool:
    t = str(v).lower().strip(" .!?,")
    return t in REFUSAL or t in FRAGMENT or t in HEDGE or len(t.split()) > 12


def discover(root: Path) -> dict:
    """Rebuild a manifest from the directory tree.

    `al1_sweep.py` writes `manifest.json` only when the whole sweep finishes, so
    without this a run that is still going -- or that died -- is unreadable, and
    the analyzer cannot be tested until the last cell lands. Reading partial
    results is also how a bad run gets caught early rather than after nine hours.
    """
    cells, arms = [], []
    for arm_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        arms.append({"name": arm_dir.name, "alpha": None,
                     "policy": None, "budget": None})
        for rep_dir in sorted(p for p in arm_dir.iterdir() if p.is_dir()):
            opened = sorted(glob.glob(os.path.join(str(rep_dir), "day_*.jsonl")))
            if not opened:
                continue
            first = json.loads(open(opened[0], encoding="utf-8").readline())
            arms[-1].update({k: first.get(k) for k in
                             ("ask_alpha", "ask_policy", "ask_budget")
                             if first.get(k) is not None})
            cells.append({"arm": arm_dir.name,
                          "rep": int(rep_dir.name.replace("rep", "") or 0),
                          "dir": str(rep_dir), "complete": None})
    return {"partner": "(from tree)", "days": None, "reps": None,
            "arms": arms, "cells": cells, "partial": True}


def load_cells(root: Path):
    mf = root / "manifest.json"
    manifest = (json.loads(mf.read_text(encoding="utf-8")) if mf.exists()
                else discover(root))
    cells = defaultdict(list)
    for c in manifest["cells"]:
        turns = []
        for p in sorted(glob.glob(os.path.join(c["dir"], "day_*.jsonl"))):
            day_turns, planned = [], None
            for line in open(p, encoding="utf-8"):
                r = json.loads(line)
                if r.get("kind") == "day_open":
                    planned = r.get("turns_planned")
                elif "them" in r:
                    day_turns.append(r)
            turns.append({"turns": day_turns, "planned": planned,
                          "day": int(os.path.basename(p).split("_")[1][:2])})
        cells[c["arm"]].append({"rep": c["rep"], "days": turns, "meta": c})
    return manifest, cells


def outcome(asked_rec, nxt):
    """What a question bought. Four mutually exclusive outcomes.

    The pending slot lives exactly one turn by design, so the answer either
    lands on the very next turn or the question is lost.
    """
    if nxt is None:
        return "dropped"
    if nxt.get("act") == "clarify_declined":
        return "declined"
    ops = nxt.get("ops") or {}
    if ops.get("op") in BELIEF_OPS:
        want = (asked_rec.get("asked") or {}).get("key")
        if want and ops.get("key") == want:
            return "paid"
        return "wrong-key"
    return "dropped"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args()
    root = Path(args.root or sorted(glob.glob(str(MERCY / "runs" / "asking-*")))[-1])
    manifest, cells = load_cells(root)
    vocab = key_vocabulary()

    print("=" * 78)
    print("AL2 - WHAT THE QUESTIONS BOUGHT")
    print("=" * 78)
    print("run %s   partner %s   days %s   reps %s%s"
          % (root.name, manifest["partner"], manifest["days"], manifest["reps"],
             "   [PARTIAL - sweep still running]" if manifest.get("partial") else ""))

    # -- 1. harness health, read FIRST -------------------------------------
    short = gave = daycells = 0
    for arm, reps in cells.items():
        for c in reps:
            for d in c["days"]:
                daycells += 1
                if d["planned"] and len(d["turns"]) < d["planned"]:
                    short += 1
                if any("partner_gave_up" in t for t in d["turns"]):
                    gave += 1
    print()
    print("1. HARNESS HEALTH (a ragged run is not a finding)")
    print("-" * 78)
    print("   day-cells %d   short days %d   gave up %d" % (daycells, short, gave))

    # -- 2. per-arm totals --------------------------------------------------
    rows, questions = {}, []
    for arm, reps in cells.items():
        n = asked = 0
        out = Counter()
        induced = corrupt = mercy_questions = 0
        for c in reps:
            for d in c["days"]:
                ts = d["turns"]
                for i, t in enumerate(ts):
                    n += 1
                    if (t.get("mercy") or "").rstrip().endswith("?"):
                        mercy_questions += 1
                    ops = t.get("ops") or {}
                    if ops.get("induced"):
                        induced += 1
                    if ops.get("op") in BELIEF_OPS and corrupt_value(ops.get("value", "")):
                        corrupt += 1
                    if not t.get("asked"):
                        continue
                    asked += 1
                    nxt = ts[i + 1] if i + 1 < len(ts) else None
                    o = outcome(t, nxt)
                    out[o] += 1
                    questions.append({
                        "arm": arm, "outcome": o,
                        "bucket": bucket(t["them"], vocab),
                        "key_found": bool((t.get("asked") or {}).get("key")),
                        "words": len(t["them"].split()),
                        "turn": t.get("turn", 0),
                        "prev_abstain": (i > 0 and ts[i - 1].get("act") == "abstain"),
                        "them": t["them"][:80],
                        "answer": (nxt or {}).get("them", "")[:60]})
        answered = out["paid"] + out["wrong-key"] + out["declined"]
        rows[arm] = {
            "turns": n, "asked": asked,
            "rho": round(answered / asked, 4) if asked else None,
            "paid": out["paid"], "wrong_key": out["wrong-key"],
            "declined": out["declined"], "dropped": out["dropped"],
            "payoff": round(out["paid"] / asked, 4) if asked else None,
            "rules_induced": induced, "corrupt_beliefs": corrupt,
            "mercy_question_share": round(mercy_questions / n, 4) if n else None}

    print()
    print("2. PER ARM  (rho = a question the partner engaged with at all)")
    print("-" * 78)
    print("   %-9s %6s %6s %6s %6s %7s %7s %6s %6s %7s"
          % ("arm", "turns", "asked", "rho", "paid", "payoff", "wrongK",
             "declin", "rules", "corrupt"))
    for arm in [a["name"] for a in manifest["arms"]]:
        if arm not in rows:
            continue
        r = rows[arm]
        print("   %-9s %6d %6d %6s %6d %7s %7d %6d %6d %7d"
              % (arm, r["turns"], r["asked"], r["rho"], r["paid"], r["payoff"],
                 r["wrong_key"], r["declined"], r["rules_induced"],
                 r["corrupt_beliefs"]))

    # -- 3. the matched comparison ------------------------------------------
    print()
    print("3. TARGETED vs a15  (budget-matched: the comparison AL0 forced)")
    print("-" * 78)
    a15, tg = rows.get("a15"), rows.get("targeted")
    if a15 and tg:
        print("   questions spent : a15 %d  vs targeted %d  (matched? %s)"
              % (a15["asked"], tg["asked"],
                 "yes" if abs(a15["asked"] - tg["asked"]) <= 0.25 * max(a15["asked"], 1)
                 else "NO - comparison is not clean"))
        print("   paid off        : a15 %s  vs targeted %s" % (a15["payoff"], tg["payoff"]))
        print("   corrupt beliefs : a15 %d  vs targeted %d"
              % (a15["corrupt_beliefs"], tg["corrupt_beliefs"]))
    else:
        print("   (both arms not present yet)")

    # -- 4. the feature table, AL2's actual deliverable ---------------------
    print()
    print("4. WHAT PREDICTS A QUESTION PAYING OFF  (no model trained)")
    print("-" * 78)

    def rate(sel):
        g = [q for q in questions if sel(q)]
        if not g:
            return "  n=0", 0
        p = sum(1 for q in g if q["outcome"] == "paid") / len(g)
        return "%5.1f%% (n=%d)" % (100 * p, len(g)), len(g)

    feats = []
    for b in ("fact-strict", "fact-loose", "question-to-mercy", "social", "noise"):
        s, n = rate(lambda q, b=b: q["bucket"] == b)
        feats.append(("bucket = %s" % b, s, n))
    for lbl, f in (("key found", lambda q: q["key_found"]),
                   ("no key", lambda q: not q["key_found"]),
                   ("<= 8 words", lambda q: q["words"] <= 8),
                   ("> 8 words", lambda q: q["words"] > 8),
                   ("first half of day", lambda q: q["turn"] < 20),
                   ("second half of day", lambda q: q["turn"] >= 20),
                   ("prev turn abstained", lambda q: q["prev_abstain"]),
                   ("prev turn did not", lambda q: not q["prev_abstain"])):
        s, n = rate(f)
        feats.append((lbl, s, n))
    for lbl, s, n in feats:
        print("   %-26s %s" % (lbl, s))

    strict, _ = rate(lambda q: q["bucket"] == "fact-strict")
    noise, _ = rate(lambda q: q["bucket"] == "noise")
    print()
    print("   AL2a - the AL0 bucket is the strongest separator:")
    print("     fact-strict %s   vs   noise %s" % (strict.strip(), noise.strip()))

    print()
    print("5. QUESTIONS THAT PAID, AND ONES THAT DID NOT  (read these)")
    print("-" * 78)
    for want in ("paid", "declined", "wrong-key"):
        ex = [q for q in questions if q["outcome"] == want][:3]
        for q in ex:
            print("   [%s] asked about %r" % (want, q["them"][:52]))
            print("        answer: %r" % q["answer"][:52])

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("al2-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "AL2_question_outcomes", "run": root.name,
        "harness": {"day_cells": daycells, "short_days": short, "gave_up": gave},
        "arms": rows,
        "features": [{"feature": f, "paid_rate": s.strip(), "n": n}
                     for f, s, n in feats],
        "questions": questions,
    }, indent=2), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
