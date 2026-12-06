"""TR0 — of what Mercy holds, how much is TRUE?

Preregistered in `PREREGISTRATION.md`, frozen before this ran.

`seed_pack.json` declares nine ground-truth facts. It is read by `persona.py` to
build the partner and by `run_mirror.py` to log its sha. **No instrument in this
program has ever scored Mercy's store against it.** `analyze.py`'s
`mirror_fidelity` compares the store to `digest_facts` -- what Mercy TOLD the
partner -- which is self-consistency, not correctness.

So every number this week is volume (beliefs stored, questions asked, forms
repeated) or self-consistency. "Asking manufactures corrupt beliefs" has never
been measured, and neither has its opposite. This measures it.

THE CEILING MATTERS AS MUCH AS THE SCORE. Scoring against the declared nine asks
whether Mercy caught what the partner was TOLD to say. The partner may never have
said it. So the share of facts the partner ACTUALLY UTTERED is computed and
reported alongside, never folded in -- it separates a parser failure from a
partner omission.

Token-level matching only, never substring: that defect has appeared three times
in this repo (`key_in`, the shipped `_maybe_ask`, AL0's own `fact-strict`).

Deterministic. No model, no source change, reads completed runs.

    py -3 experiments/truth/tr0_correctness.py [--root runs/mirror-...]
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
sys.path.insert(0, str(MERCY / "src"))

OUT_ROOT = HERE / "out"
SEED_PACK = MERCY / "experiments" / "mirror" / "seed_pack.json"

#: Hedges and non-values. A stored value that is one of these is MALFORMED --
#: Mercy kept the speaker's uncertainty as though it were the fact. AL4 found
#: `coffee = "i guess not"` and `favorite = "probably"` this way.
HEDGE = re.compile(r"\b(probably|maybe|perhaps|i guess|not really|dunno|"
                   r"i think|sort of|kind of|possibly|might be)\b", re.I)


def toks(s: str) -> set:
    return set(re.findall(r"[a-z0-9']+", str(s).lower()))


def parse_declared(facts) -> dict:
    """The nine declared facts -> {key: value}, using the pack's own frame.

    The pack writes them as `my X is Y` / `i <adverb> V`. Only the `my X is Y`
    forms name a key-value pair a belief store could hold; the others
    ("i usually work late") are dispositions with no key, and they are counted
    separately rather than silently dropped.
    """
    keyed, unkeyed = {}, []
    for f in facts:
        m = re.match(r"^my ([a-z][a-z ']*?) is (?:an? )?(.+)$", f.strip(), re.I)
        if m:
            keyed[m.group(1).strip().lower()] = m.group(2).strip().lower()
        else:
            unkeyed.append(f.strip())
    return keyed, unkeyed


def judge(belief, declared) -> tuple:
    """(verdict, matched_key). Verdicts are disjoint and ordered.

    correct    the key names a declared fact AND the value carries its value
    wrong      the key names a declared fact and the value contradicts it
    malformed  the value is a hedge, or a whole clause rather than a value
    unscorable the key is not one of the declared nine -- it may be true of the
               persona's wider prose (`working_life`, `everyday_life`) but this
               instrument cannot adjudicate that, and says so rather than
               guessing
    """
    key = str(belief["key"]).strip().lower()
    val = str(belief["value"]).strip()
    vt = toks(val)

    if HEDGE.search(val):
        return "malformed", None
    # A value that is a whole clause is not a value. Five content words is
    # generous: the longest declared value ("a belief-revision reasoner") is 3.
    if len(vt) > 5:
        return "malformed", None

    # Key match is token-level and exact-or-head, never substring.
    kt = toks(key)
    hit = None
    for dk in declared:
        dkt = toks(dk)
        if kt == dkt or (dkt & kt and len(dkt & kt) == len(dkt)):
            hit = dk
            break
    if hit is None:
        return "unscorable", None

    want = toks(declared[hit])
    return ("correct" if (want & vt) == want else "wrong"), hit


def day_records(path):
    for line in open(path, encoding="utf-8"):
        yield json.loads(line)


def cells(root: Path):
    out = {}
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        out.setdefault(os.path.dirname(p), []).append(p)
    return out


def ceiling(day_paths, declared) -> tuple:
    """Which declared facts did the partner ACTUALLY utter? (strict, loose)

    This is the achievable ceiling, and recall against the declared seven is not
    a fair score if the partner never said five of them.

    AMENDED after the first TR0 run -- the first version reported `strict` only,
    and that was the same corpus-vs-live mistake AL0 had to amend. AL4 measured
    that live speech names the VALUE and not the key ("i drink juniper", never
    "my favorite coffee is juniper"), so a key-and-value test understates what
    was available to hear. The prereg committed to strict/loose bands and the
    first version applied them to precision but not to the ceiling.

      strict  the utterance names the KEY and the VALUE
      loose   the utterance names the VALUE at all

    The truth lies between, and the gap between them IS the AL4 mechanism
    measured on the other side of the channel.
    """
    strict, loose = set(), set()
    for dp in day_paths:
        for r in day_records(dp):
            if "them" not in r:
                continue
            t = toks(r["them"])
            for dk, dv in declared.items():
                vt = toks(dv)
                if vt <= t:
                    loose.add(dk)
                    if toks(dk) <= t:
                        strict.add(dk)
    return strict, loose


def rivalry(final_rows) -> list:
    """Keys carrying more than one live value, and whether the most-confident
    one is the true one.

    AMENDED after the first run. TR0b asked whether a correct belief was ever
    LOST, and it scored BROKEN -- nothing is lost. The real phenomenon is that
    nothing is RESOLVED: `seed/rep1` holds `city='leeds'` (c=0.90) and
    `city='newcastle'` (c=0.97) at the same time, and the wrong one is the more
    confident. That is a different and worse failure than forgetting, so it is
    measured rather than folded into the broken prediction.
    """
    by_key = {}
    for r in final_rows:
        by_key.setdefault(str(r["key"]).strip().lower(), []).append(r)
    out = []
    for k, rows in sorted(by_key.items()):
        if len(rows) < 2:
            continue
        top = max(rows, key=lambda r: r.get("confidence") or 0.0)
        out.append({"key": k, "n_values": len(rows),
                    "values": [r["value"] for r in rows],
                    "top_value": top["value"],
                    "top_confidence": top.get("confidence"),
                    "top_is_correct": top["verdict"] == "correct",
                    "any_correct": any(r["verdict"] == "correct" for r in rows)})
    return out


def score_cell(day_paths, declared):
    """End-of-run beliefs, plus per-day tracking for the supersession test."""
    per_day, final = {}, []
    for dp in sorted(day_paths):
        for r in day_records(dp):
            if r.get("kind") != "day_end":
                continue
            ub = [b for b in r.get("belief_snapshot", [])
                  if str(b.get("subject", "")).startswith("user:")]
            per_day[r["day"]] = ub
            final = ub

    verdicts = Counter()
    rows, correct_keys = [], set()
    for b in final:
        v, hit = judge(b, declared)
        verdicts[v] += 1
        rows.append({"key": b["key"], "value": b["value"], "verdict": v,
                     "declared": hit, "status": b.get("status"),
                     "confidence": b.get("confidence")})
        if v == "correct":
            correct_keys.add(hit)

    # TR0b: was a fact EVER correct on some day and not correct at the end?
    ever, lost = set(), []
    for d in sorted(per_day):
        for b in per_day[d]:
            v, hit = judge(b, declared)
            if v == "correct":
                ever.add(hit)
    for k in sorted(ever - correct_keys):
        lost.append(k)

    return {"final": rows, "verdicts": dict(verdicts),
            "correct_keys": sorted(correct_keys), "ever_correct": sorted(ever),
            "lost": lost, "days": sorted(per_day)}


def per_day_precision(day_paths, declared):
    """TR0c: does precision improve as the store accretes evidence?"""
    out = {}
    for dp in sorted(day_paths):
        for r in day_records(dp):
            if r.get("kind") != "day_end":
                continue
            ub = [b for b in r.get("belief_snapshot", [])
                  if str(b.get("subject", "")).startswith("user:")]
            if not ub:
                out[r["day"]] = None
                continue
            c = sum(1 for b in ub if judge(b, declared)[0] == "correct")
            out[r["day"]] = round(c / len(ub), 4)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args()
    root = Path(args.root or sorted(glob.glob(str(MERCY / "runs" / "mirror-*")))[-1])

    pack = json.loads(SEED_PACK.read_text(encoding="utf-8"))
    declared, unkeyed = parse_declared(pack["facts"])
    cell_map = cells(root)

    print("=" * 78)
    print("TR0 - OF WHAT MERCY HOLDS, HOW MUCH IS TRUE?")
    print("=" * 78)
    print("run %s   %d cells" % (root.name, len(cell_map)))
    print("declared facts: %d keyed, %d unkeyed dispositions (not scorable)"
          % (len(declared), len(unkeyed)))
    for k, v in declared.items():
        print("    %-16s = %s" % (k, v))
    for u in unkeyed:
        print("    (disposition, no key)  %s" % u)

    results, all_rows = {}, []
    tot = Counter()
    print()
    print("PER CELL")
    print("-" * 78)
    for cell, days in sorted(cell_map.items()):
        name = os.sep.join(cell.split(os.sep)[-2:])
        sc = score_cell(days, declared)
        cs, cl = ceiling(days, declared)
        sc["ceiling"], sc["ceiling_loose"] = sorted(cs), sorted(cl)
        sc["rivalry"] = rivalry(sc["final"])
        sc["per_day_precision"] = per_day_precision(days, declared)
        results[name] = sc
        for k, v in sc["verdicts"].items():
            tot[k] += v
        all_rows += sc["final"]

        n = len(sc["final"])
        c = sc["verdicts"].get("correct", 0)
        print("  %-14s %2d beliefs   correct %d  wrong %d  malformed %d  unscorable %d"
              % (name, n, c, sc["verdicts"].get("wrong", 0),
                 sc["verdicts"].get("malformed", 0),
                 sc["verdicts"].get("unscorable", 0)))
        print("      caught %s" % (", ".join(sc["correct_keys"]) or "nothing"))
        print("      partner uttered: key+value %d/%d [%s]   value only %d/%d [%s]"
              % (len(sc["ceiling"]), len(declared), ", ".join(sc["ceiling"]) or "-",
                 len(sc["ceiling_loose"]), len(declared),
                 ", ".join(sc["ceiling_loose"]) or "-"))
        if sc["lost"]:
            print("      WAS correct and is NOT at end of run: %s"
                  % ", ".join(sc["lost"]))
        for rv in sc["rivalry"]:
            print("      RIVAL %-10s %d live values, top=%r c=%.2f -> %s"
                  % (rv["key"], rv["n_values"], str(rv["top_value"])[:34],
                     rv["top_confidence"] or 0.0,
                     "correct" if rv["top_is_correct"] else
                     ("WRONG, and a correct rival is held" if rv["any_correct"]
                      else "not correct")))

    # -- pooled ------------------------------------------------------------
    n_all = len(all_rows)
    correct = tot.get("correct", 0)
    scorable = n_all - tot.get("unscorable", 0)
    caught = set()
    for sc in results.values():
        caught |= set(sc["correct_keys"])
    ceil_all, ceil_loose_all = set(), set()
    for sc in results.values():
        ceil_all |= set(sc["ceiling"])
        ceil_loose_all |= set(sc["ceiling_loose"])
    lost_cells = [c for c, sc in results.items() if sc["lost"]]
    rivals = [(c, rv) for c, sc in results.items() for rv in sc["rivalry"]]
    rivals_topwrong = [(c, rv) for c, rv in rivals if not rv["top_is_correct"]]

    print()
    print("POOLED")
    print("-" * 78)
    print("  user beliefs held at end of run, all cells : %d" % n_all)
    print("  correct                                    : %d" % correct)
    print("  wrong                                      : %d" % tot.get("wrong", 0))
    print("  malformed (hedge or whole clause)          : %d" % tot.get("malformed", 0))
    print("  unscorable (key not among the declared)    : %d" % tot.get("unscorable", 0))
    print()
    print("  precision  strict (correct / all held)     : %.3f"
          % (correct / max(n_all, 1)))
    print("  precision  loose  (correct / scorable)     : %.3f"
          % (correct / max(scorable, 1)))
    print("  recall     vs the declared %d              : %.3f  (%s)"
          % (len(declared), len(caught) / max(len(declared), 1),
             ", ".join(sorted(caught)) or "nothing"))
    print("  recall     vs ceiling STRICT (key+value)   : %.3f  (%d: %s)"
          % (len(caught) / max(len(ceil_all), 1), len(ceil_all),
             ", ".join(sorted(ceil_all)) or "none"))
    print("  recall     vs ceiling LOOSE  (value only)  : %.3f  (%d: %s)"
          % (len(caught) / max(len(ceil_loose_all), 1), len(ceil_loose_all),
             ", ".join(sorted(ceil_loose_all)) or "none"))
    print()
    print("  RIVALRY - keys holding more than one live value")
    print("    keys with rival values                   : %d" % len(rivals))
    print("    of those, the MOST CONFIDENT is not true : %d" % len(rivals_topwrong))
    for c, rv in rivals_topwrong:
        print("      %-14s %-10s top=%r c=%.2f  (correct rival held: %s)"
              % (c, rv["key"], str(rv["top_value"])[:28], rv["top_confidence"] or 0.0,
                 rv["any_correct"]))

    # -- scoring -----------------------------------------------------------
    ceil_sizes = [len(sc["ceiling"]) for sc in results.values()]
    tr0a = sum(1 for s in ceil_sizes if s <= 6) > len(ceil_sizes) / 2
    tr0b = len(lost_cells) > 1
    slopes = []
    for sc in results.values():
        pts = [(d, p) for d, p in sorted(sc["per_day_precision"].items()) if p is not None]
        if len(pts) >= 2:
            slopes.append(pts[-1][1] - pts[0][1])
    tr0c = bool(slopes) and (sum(slopes) / len(slopes)) <= 0.0

    print()
    print("=" * 78)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 78)
    print("  %-40s %-6s  %s" % ("TR0a ceiling <= 6 in most cells", "HELD" if tr0a else "BROKEN",
                                "ceilings %s" % ceil_sizes))
    print("  %-40s %-6s  %s" % ("TR0b >1 cell loses a correct fact", "HELD" if tr0b else "BROKEN",
                                "cells losing one: %s" % (lost_cells or "none")))
    print("       TR0b was the wrong test. Nothing is LOST; nothing is RESOLVED.")
    print("       %d keys hold rival values, %d of them topped by an untrue one."
          % (len(rivals), len(rivals_topwrong)))
    print("  %-40s %-6s  %s" % ("TR0c precision does not improve", "HELD" if tr0c else "BROKEN",
                                "mean day0->dayN delta %+.3f"
                                % (sum(slopes) / len(slopes) if slopes else 0.0)))
    print()
    print("  (TR0d needs the al4 run: --root runs/al4-...)")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("tr0-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "TR0_store_correctness",
        "run": root.name,
        "seed_pack_sha_declared": pack.get("version"),
        "declared": declared, "unkeyed_dispositions": unkeyed,
        "cells": results,
        "pooled": {
            "beliefs": n_all, "correct": correct,
            "wrong": tot.get("wrong", 0), "malformed": tot.get("malformed", 0),
            "unscorable": tot.get("unscorable", 0),
            "precision_strict": round(correct / max(n_all, 1), 4),
            "precision_loose": round(correct / max(scorable, 1), 4),
            "recall_declared": round(len(caught) / max(len(declared), 1), 4),
            "recall_ceiling": round(len(caught) / max(len(ceil_all), 1), 4),
            "caught": sorted(caught),
            "ceiling_strict": sorted(ceil_all),
            "ceiling_loose": sorted(ceil_loose_all),
            "recall_ceiling_loose": round(len(caught) / max(len(ceil_loose_all), 1), 4),
            "rivalry_keys": len(rivals),
            "rivalry_top_untrue": len(rivals_topwrong),
        },
        "rivalry": [{"cell": c, **rv} for c, rv in rivals],
        "scored": {"TR0a": tr0a, "TR0b": tr0b, "TR0c": tr0c},
    }, indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
