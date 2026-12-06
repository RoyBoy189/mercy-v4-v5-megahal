"""GARBAGE — six ways to stop storing junk keys, scored against each other.

Design frozen in PREREGISTRATION_GARBAGE.md before this file existed.

    py -3 experiments/frontier/fr_garbage.py <run_dir> [--judge]

G1-G5 are FREE (offline or local). `--judge` adds G6, which spends metered calls on
`gemma4:31b-cloud`, hard-capped, one call per DISTINCT KEY and never per turn.

WHY A BAKE-OFF AND NOT A FILTER. The mechanism producing this junk was written by the same
author, and three hand-written filters in it already failed against live data: the span
picker took five successive fixes, and `preferences.read` v1 fired on 1 of 400 real turns.
Writing a fourth list by eye and shipping it is the failure mode. So every candidate is
scored by the SAME gold-free rule, on a run collected before any of them existed.

THE LABEL IS THE PARTNER, NOT ME. `fr_inquiry_outcome.outcome()` unchanged:

    CORRECTED   the partner contradicted this binding  -> a filter SHOULD remove it
    REAFFIRMED  the partner restated it                -> a filter MUST NOT remove it
    UNTESTED    never revisited                        -> excluded, never a pass

Both metrics are always printed together. An arm that rejects everything scores 1.000 on
removal and is worthless; a bake-off quoting removal alone would rank it first.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for p in (REPO / "src", HERE, REPO / "experiments" / "dream_state"):
    sys.path.insert(0, str(p))

from mercy_v4 import inquiry, perception  # noqa: E402

from fr_inquiry_outcome import turns, bindings, outcome  # noqa: E402
from fr_premises import junk_key  # noqa: E402

CORPUS = REPO / "parser_corpus" / "v1"
KEY_VOCAB = REPO / "experiments" / "asking_live" / "key_vocab.json"
_W = re.compile(r"[a-z0-9']+")


def wilson(k, n, z=1.96):
    """Interval on the collateral rate. At n~10 it is wide, and saying so is the point:
    the guard metric is the one that decides whether an arm is safe and it has the least
    data (prereg, Limits)."""
    if not n:
        return (None, None)
    p = k / float(n)
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


# ---------------------------------------------------------------- the oracles
def corpus_keys():
    """Every key a HUMAN adjudicated in the parser corpus. 17k+ rows already on disk --
    the only offline oracle in the repo for what a legitimate key looks like, and it
    costs nothing. Returns (full keys, head words)."""
    keys = Counter()
    for p in glob.glob(str(CORPUS / "paraphrases_*.jsonl")):
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                g = (json.loads(line).get("gold") or {})
            except json.JSONDecodeError:
                continue
            if g.get("op") == "observe" and g.get("key"):
                keys[str(g["key"]).lower()] += 1
    heads = {w for k in keys for w in _W.findall(k)}
    return keys, heads


def noun_vocab():
    try:
        return {w.lower() for w in json.loads(KEY_VOCAB.read_text(encoding="utf-8"))}
    except Exception:
        return set()


# ---------------------------------------------------------------- the arms
def g1_stoplist(key, ctx):
    """The stoplist that already exists, applied to the side it was never applied to.
    `inquiry._STOP` is the richest junk list in the repo and gates VALUES only."""
    ws = _W.findall(key.lower())
    if not ws or junk_key(key):
        return True
    return any(w in inquiry._STOP or w in inquiry._EDGE for w in ws)


def g2_corpus(key, ctx):
    """A key whose head words a human never adjudicated as a key is probably not one."""
    ws = _W.findall(key.lower())
    if not ws:
        return True
    return not any(w in ctx["heads"] for w in ws)


def g2b_nouns(key, ctx):
    ws = _W.findall(key.lower())
    if not ws:
        return True
    return not any(w in ctx["nouns"] for w in ws)


def g3_mass(key, ctx, floor=2):
    """Deferred admission: reject a key that never accumulated mass. The staging layer
    (`dream_state`) is permissive by design and `resolver.decide` commits any singleton
    at ANY mass -- `fr_pipeline` plugs that externally with a floor, and this is the same
    floor applied to keys."""
    return ctx["key_mass"].get(key, 0) < floor


def g4_retire(key, ctx, floor=2):
    """Key retirement by correction -- the RETIREMENT_FREQUENCY analogue one level up,
    and the only arm that removes junk ALREADY STORED. Post-hoc by construction: the
    belief was written, cue-reinforced, and may already have induced a rule."""
    return ctx["key_corrected"].get(key, 0) >= floor


def g6_judge(key, ctx):
    return ctx["judge"].get(key, False)


ARMS = [
    ("G1 stoplist (free)", g1_stoplist),
    ("G2 parser corpus (free)", g2_corpus),
    ("G2b noun vocab (free)", g2b_nouns),
    ("G3 mass floor (free)", g3_mass),
    ("G4 retire-on-correction (free)", g4_retire),
]


def score(rows, reject, ctx):
    """REMOVAL over CORRECTED, COLLATERAL over REAFFIRMED. Always both."""
    hit = Counter()
    tot = Counter()
    for i, k, v in bindings(rows):
        o = outcome(rows, i, k, v)
        if o == "UNTESTED":
            tot["UNTESTED"] += 1
            continue
        tot[o] += 1
        if reject(k, ctx):
            hit[o] += 1
    return hit, tot


def build_ctx(rows, judge=None):
    keys_c, heads = corpus_keys()
    mass = Counter()
    corrected = Counter()
    for i, k, v in bindings(rows):
        mass[k] += 1
        if outcome(rows, i, k, v) == "CORRECTED":
            corrected[k] += 1
    return {"heads": heads, "corpus": keys_c, "nouns": noun_vocab(),
            "key_mass": mass, "key_corrected": corrected, "judge": judge or {}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--judge", action="store_true",
                    help="add G6, the metered cloud key-judge (capped)")
    ap.add_argument("--max-calls", type=int, default=100)
    args = ap.parse_args()

    rows = []
    for p in sorted(glob.glob(str(Path(args.run_dir) / "*.jsonl"))):
        rows.extend(turns(p))
    if not rows:
        print("no transcripts in %s" % args.run_dir)
        return 1

    ctx = build_ctx(rows)
    keys = sorted({k for _i, k, _v in bindings(rows)})
    print("=" * 78)
    print("GARBAGE — PREREGISTRATION_GARBAGE.md, frozen before this instrument")
    print("run %s   %d turns   %d distinct keys" % (args.run_dir, len(rows), len(keys)))
    print("offline oracle: %d adjudicated keys, %d head words"
          % (len(ctx["corpus"]), len(ctx["heads"])))
    print("=" * 78)

    arms = list(ARMS)
    if args.judge:
        from fr_garbage_judge import judge_keys        # metered, separate module
        arms.append(("G6 cloud judge (METERED)",
                     lambda k, c: g6_judge(k, c)))
        ctx["judge"] = judge_keys(keys, cap=args.max_calls)

    print()
    print("  %-32s %-22s %s" % ("arm", "REMOVAL (of CORRECTED)", "COLLATERAL (of REAFFIRMED)"))
    print("  " + "-" * 74)
    for name, fn in arms:
        hit, tot = score(rows, fn, ctx)
        nc, nr = tot["CORRECTED"], tot["REAFFIRMED"]
        rem = hit["CORRECTED"] / float(nc) if nc else None
        col = hit["REAFFIRMED"] / float(nr) if nr else None
        lo, hi = wilson(hit["REAFFIRMED"], nr)
        print("  %-32s %6s  (%3d/%3d)      %6s  (%d/%d)  95%% [%s]"
              % (name,
                 "  n/a" if rem is None else "%.3f" % rem, hit["CORRECTED"], nc,
                 "  n/a" if col is None else "%.3f" % col, hit["REAFFIRMED"], nr,
                 "n/a" if lo is None else "%.2f-%.2f" % (lo, hi)))

    print()
    print("  UNTESTED (excluded, never a pass): %d" % score(rows, lambda k, c: False, ctx)[1]["UNTESTED"])
    print()
    print("  Collateral is the metric that decides whether an arm is SAFE and it has the")
    print("  least data. Read the interval, not the point estimate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
