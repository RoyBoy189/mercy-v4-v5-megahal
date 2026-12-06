"""TR6 — is `unscorable` a failure of Mercy, or of TR0's scorer?

Preregistered below and in `PREREGISTRATION.md`; frozen before this ran.

TR0 scored the store against the **seven declared facts** in `seed_pack.json` and
filed everything else as `unscorable` — 10 of 19 beliefs on the llama run, **32
of 45** on the cloud run. I reported that as the dominant term and called the
keys "invented".

Reading the actual list says otherwise:

    color    = 'teal'              declared: favorite color = teal
    location = 'leeds'             declared: city = leeds
    garden   = 'windowsill herbs'  pack: "more just herbs on a windowsill"
    setup    = 'a windows box'     pack: "i run everything on a windows box"
    cat      = 'on my keyboard'    pack: "she sits on the keyboard"

Those are TRUE. `perception.assertion`'s own docstring says the key is "whatever
noun the speaker used — open-vocabulary by construction, so there is no closed
ontology", so a seven-key scorer was always going to under-count it.

TR6 scores against the WHOLE pack — facts, working_life, everyday_life,
dispositions, corrections_to_offer — and splits the result by arm.

DISCLOSURE: I read the full end-of-run belief list for all six cloud cells
before writing this, so "some unscorable beliefs are true" is an observation and
is NOT scored. The predictions below are about rates and about the arm split,
which I have not measured.

Deterministic, no model, no source change.

    py -3 experiments/truth/tr6_open_keys.py [--root runs/...]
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
sys.path.insert(0, str(HERE))

from tr0_correctness import (HEDGE, SEED_PACK, judge,   # noqa: E402
                             parse_declared, toks)

OUT_ROOT = HERE / "out"

#: Words that carry no propositional content about the person. A value made only
#: of these is discourse, not a fact.
DISCOURSE = {
    "think", "thing", "done", "past", "moved", "on", "with", "that", "it",
    "again", "bit", "really", "just", "anyway", "okay", "sure", "yeah", "well",
    "mean", "meant", "say", "said", "talk", "talking", "about", "point",
}

#: Value text that is the speaker talking ABOUT the parser's frame rather than
#: stating a fact. Seen live: `thing = 'value" bit'`, `x = 'y" thing again'`.
METALANGUAGE = re.compile(r'"|\bvalue\b|\bthing is\b|<|>', re.I)


def pack_lines(pack: dict) -> list:
    """Every prose line in the pack that asserts something about the person."""
    out = []
    for field in ("facts", "working_life", "everyday_life", "dispositions",
                  "corrections_to_offer", "open_questions"):
        for line in pack.get(field, []) or []:
            out.append((field, str(line)))
    return out


def supported(key: str, value: str, lines) -> tuple:
    """(strict, loose, source_field).

    loose   every content token of the VALUE appears in one pack line
    strict  loose, and the KEY's head token appears in that same line

    Strict is the honest one for "Mercy filed this correctly"; loose is the
    honest one for "Mercy heard something true". Reported as a band, as AL0 and
    TR0 both do, rather than as a point estimate.
    """
    vt = {w for w in toks(value) if w not in DISCOURSE and len(w) > 2}
    if not vt:
        return False, False, None
    head = (key.strip().lower().split() or [""])[-1]
    best = None
    for field, line in lines:
        lt = toks(line)
        if vt <= lt:
            if head in lt:
                return True, True, field
            best = best or field
    return False, bool(best), best


def classify(key: str, value: str, declared, lines) -> str:
    """Disjoint, in a fixed order."""
    v = str(value).strip()
    verdict, _hit = judge({"key": key, "value": v}, declared)
    if verdict in ("correct", "wrong"):
        return "declared-" + verdict
    if METALANGUAGE.search(v):
        return "metalanguage"
    vt = {w for w in toks(v) if len(w) > 2}
    if vt and vt <= DISCOURSE:
        return "discourse"
    if HEDGE.search(v):
        return "hedge"
    s, l, _f = supported(key, v, lines)
    if s:
        return "open-key-true-strict"
    if l:
        return "open-key-true-loose"
    return "unsupported"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args()
    root = Path(args.root or sorted(glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])

    pack = json.loads(SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = parse_declared(pack["facts"])
    lines = pack_lines(pack)

    print("=" * 78)
    print("TR6 - IS `unscorable` MERCY'S FAILURE OR TR0'S SCORER'S?")
    print("=" * 78)
    print("run %s" % root.name)
    print("pack prose lines scored against: %d (facts + working/everyday life +" % len(lines))
    print("  dispositions + offered corrections + open questions)")

    by_arm, rows = {}, []
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        cell = os.sep.join(os.path.dirname(p).split(os.sep)[-2:])
        arm = cell.split(os.sep)[0]
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            if r.get("kind") != "day_end":
                continue
            if r["day"] != max(int(os.path.basename(x).split("_")[1].split(".")[0])
                               for x in glob.glob(os.path.join(os.path.dirname(p), "day_*.jsonl"))):
                continue
            for b in r.get("belief_snapshot", []):
                if not str(b.get("subject", "")).startswith("user:"):
                    continue
                c = classify(b["key"], b["value"], declared, lines)
                rows.append({"arm": arm, "cell": cell, "key": b["key"],
                             "value": b["value"], "class": c})
                by_arm.setdefault(arm, Counter())[c] += 1

    ORDER = ["declared-correct", "open-key-true-strict", "open-key-true-loose",
             "declared-wrong", "discourse", "metalanguage", "hedge", "unsupported"]
    total = Counter()
    for a in by_arm.values():
        total.update(a)
    n = sum(total.values())

    print()
    print("POOLED  (%d beliefs)" % n)
    print("-" * 78)
    for c in ORDER:
        if total[c]:
            print("  %-24s %4d  %5.1f%%" % (c, total[c], 100 * total[c] / max(n, 1)))

    true_strict = total["declared-correct"] + total["open-key-true-strict"]
    true_loose = true_strict + total["open-key-true-loose"]
    print()
    print("  TRUE, strict (key AND value supported) : %d  (%.3f)"
          % (true_strict, true_strict / max(n, 1)))
    print("  TRUE, loose  (value supported)         : %d  (%.3f)"
          % (true_loose, true_loose / max(n, 1)))
    print("  TR0 reported precision                 : %.3f  (declared keys only)"
          % (total["declared-correct"] / max(n, 1)))

    print()
    print("BY ARM - the mirror arm regenerates the persona from Mercy's OWN beliefs;")
    print("the seed arm restates the pack every day. Same model, same turns.")
    print("-" * 78)
    print("  %-8s %6s %9s %9s %10s %8s" % ("arm", "held", "true-str", "true-loose",
                                           "discourse", "meta"))
    for arm in sorted(by_arm):
        a = by_arm[arm]
        h = sum(a.values())
        ts = a["declared-correct"] + a["open-key-true-strict"]
        tl = ts + a["open-key-true-loose"]
        print("  %-8s %6d %9d %9d %10d %8d"
              % (arm, h, ts, tl, a["discourse"], a["metalanguage"]))

    print()
    print("WHAT THE SCORER WAS THROWING AWAY (a sample of open-key-true)")
    print("-" * 78)
    shown = 0
    for r in rows:
        if r["class"].startswith("open-key-true") and shown < 8:
            print("  %-14s = %-34r  [%s]" % (r["key"], str(r["value"])[:32], r["class"][-6:]))
            shown += 1
    print()
    print("AND WHAT IS GENUINELY BAD")
    print("-" * 78)
    for r in rows:
        if r["class"] in ("discourse", "metalanguage"):
            print("  %-8s %-14s = %r" % (r["arm"], r["key"], str(r["value"])[:44]))

    # -- scoring -----------------------------------------------------------
    unscorable_like = n - total["declared-correct"] - total["declared-wrong"]
    open_true = total["open-key-true-strict"] + total["open-key-true-loose"]
    tr6a = bool(unscorable_like) and open_true / unscorable_like >= 0.50
    seed_t = sum(by_arm.get("seed", Counter())[c]
                 for c in ("declared-correct", "open-key-true-strict",
                           "open-key-true-loose"))
    mir_t = sum(by_arm.get("mirror", Counter())[c]
                for c in ("declared-correct", "open-key-true-strict",
                          "open-key-true-loose"))
    tr6b = seed_t >= 3 * max(mir_t, 1)
    mir_d = by_arm.get("mirror", Counter())["discourse"]
    seed_d = by_arm.get("seed", Counter())["discourse"]
    tr6c = mir_d > seed_d

    print()
    print("=" * 78)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 78)
    print("  TR6a >=50%% of non-declared beliefs are TRUE   %-6s  %d of %d"
          % ("HELD" if tr6a else "BROKEN", open_true, unscorable_like))
    print("  TR6b seed arm holds >=3x the true beliefs      %-6s  seed %d vs mirror %d"
          % ("HELD" if tr6b else "BROKEN", seed_t, mir_t))
    print("  TR6c discourse-as-value concentrates in mirror %-6s  mirror %d vs seed %d"
          % ("HELD" if tr6c else "BROKEN", mir_d, seed_d))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("tr6-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "TR6_open_vocabulary_keys",
        "run": root.name, "pack_lines": len(lines),
        "pooled": dict(total), "by_arm": {k: dict(v) for k, v in by_arm.items()},
        "beliefs": rows,
        "true_strict": true_strict, "true_loose": true_loose,
        "tr0_precision_declared_only": round(total["declared-correct"] / max(n, 1), 4),
        "scored": {"TR6a": tr6a, "TR6b": tr6b, "TR6c": tr6c},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
