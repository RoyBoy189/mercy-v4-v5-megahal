"""NAL-W Phase 1 — do the weak syllogisms have any premises to work on?

`truth.py` exports ONE of NAL's three syllogisms. Before building the other two,
measure whether a conclusion generator would ever fire. A syllogism needs a pair of
beliefs sharing a MIDDLE TERM; this counts those pairs in stores rebuilt from real runs.

Design frozen in PREREGISTRATION_NALW.md before this file was written. The kill
condition (NW-1) is: shape (c) under the most permissive matcher yields < 20 pairs.

    py -3 experiments/frontier/fr_premises.py

READ-ONLY. Stores are rebuilt by non-adaptive replay with the SHIPPED Agent -- no
subclass, no monkeypatch, nothing under src/ touched. Same harness as fr_fix_effect.py.
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "truth"))
sys.path.insert(0, str(REPO / "experiments" / "tca"))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

import tr0_correctness as tr0  # noqa: E402
from tca1_replay import complete_cells, transcript  # noqa: E402

OUT_ROOT = HERE / "out"

#: Mine, not imported -- `tr0.toks` deliberately does no stopword filtering because
#: it scores value equality. For the OVERLAP matcher a shared "a"/"the"/"is" is not a
#: shared middle term, so those are dropped. This is the most permissive matcher and
#: the one NW-1 quotes, so it is biased TOWARD finding premises, on purpose.
STOP = {"a", "an", "the", "is", "are", "was", "my", "i", "it", "of", "to", "in",
        "and", "or", "s", "'s", "be", "am", "that", "this", "some", "any"}


def content(s) -> set:
    return {t for t in tr0.toks(s) if t not in STOP and len(t) > 1}


# --- the three matchers, weakest to strongest -------------------------------
def m_exact(a, b) -> bool:
    return str(a).strip() == str(b).strip() and bool(str(a).strip())


def m_canonical(a, b) -> bool:
    ca, cb = perception.canonical_key(str(a)), perception.canonical_key(str(b))
    return bool(ca) and ca == cb


def m_overlap(a, b) -> bool:
    ta, tb = content(a), content(b)
    return bool(ta and tb and (ta & tb))


MATCHERS = (("exact", m_exact), ("canonical", m_canonical), ("overlap", m_overlap))


def live_beliefs(store):
    return [b for b in store.by_id.values()
            if b.status in ("VALIDATED", "PROVISIONAL")]


def build(days):
    """Replay one cell with the SHIPPED agent and return its end-of-run beliefs."""
    store = BeliefStore(capacity=512)
    genesis(store)
    a = Agent(store, speaker="roy")
    for r in transcript(days):
        a.handle(str(r.get("them") or ""))
    return live_beliefs(store)


# --- the four shapes --------------------------------------------------------
def shape_c(bs, match):
    """(c) value->key: A.value matches B.key. The genuine DEDUCTION shape,
    S->M / M->P. A belief is never paired with itself."""
    out = []
    for a in bs:
        for b in bs:
            if a is b or not a.value or not b.key:
                continue
            if match(a.value, b.key):
                out.append((a.subject, a.key, a.value, b.subject, b.key, b.value))
    return out


#: A key that is a whole sentence is a parse defect, not a term. The middle-term
#: match against it is an artifact of the intake failure, not a premise link.
def junk_key(k) -> bool:
    return len(str(k).split()) > 3


def audit_c(pairs):
    """Partition shape (c). The raw count is contaminated two ways, and both
    were visible in the first sample this instrument printed:

      pattern_side  - one side is an induced `pattern:` rule whose VALUE is a
                      target key BY CONSTRUCTION. That is shape (d) counted
                      twice, not a discovered middle term.
      junk_side     - one side's key is a whole sentence ("i think you mean the
                      colour...") -- an intake defect masquerading as a term.
      genuine       - neither. Two ordinary beliefs where one's value really is
                      another's key. THIS is the number NW-1 should have asked
                      about, and the prereg's failure to say so is scored as a
                      design miss, not silently corrected.
    """
    out = {"pattern_side": [], "junk_side": [], "genuine": []}
    for p in pairs:
        a_sub, a_key, a_val, b_sub, b_key, b_val = p
        if str(a_key).startswith("pattern:") or str(b_key).startswith("pattern:"):
            out["pattern_side"].append(p)
        elif junk_key(a_key) or junk_key(b_key):
            out["junk_side"].append(p)
        else:
            out["genuine"].append(p)
    return out


def shape_a(bs, match):
    """(a) shared subject: the INDUCTION position M->S / M->P. Ubiquitous by
    construction -- every belief about one person shares that person."""
    out = []
    for i, a in enumerate(bs):
        for b in bs[i + 1:]:
            if a.subject == b.subject and a.key != b.key and a.subject.startswith("user:"):
                out.append((a.subject, a.key, a.value, b.key, b.value))
    return out


def shape_b(bs, match):
    """(b) shared key on one subject. NOT a premise link -- this is rivalry, two
    claims about one slot. Counted only to show it is excluded, not used."""
    out = []
    for i, a in enumerate(bs):
        for b in bs[i + 1:]:
            if a.subject == b.subject and a.key == b.key:
                out.append((a.subject, a.key, a.value, b.value))
    return out


def shape_d(bs, match):
    """(d) pattern: namespace -- an induced rule's value IS another belief's key,
    by construction. The one systematic value->key link the architecture builds."""
    pats = [b for b in bs if str(b.key).startswith("pattern:")]
    keys = {str(b.key) for b in bs}
    return [(b.subject, b.key, b.value) for b in pats if str(b.value) in keys]


def main() -> int:
    report = {}
    print("=" * 92)
    print("NAL-W Phase 1 — premise supply for the weak syllogisms")
    print("PREREGISTRATION_NALW.md, frozen before this ran")
    print("=" * 92)

    pooled = defaultdict(Counter)
    samples = defaultdict(list)
    all_a = []          # every shape-(a) pair, for NW-3's seeded hand-read sample
    tot_cells = tot_beliefs = tot_user = 0

    for root in sorted(REPO.glob("runs/mirror*")):
        cells = complete_cells(root)
        if not cells:
            continue
        per_root = {}
        for cell, days in sorted(cells.items()):
            bs = build(days)
            user = [b for b in bs if b.subject.startswith("user:")]
            tot_cells += 1
            tot_beliefs += len(bs)
            tot_user += len(user)
            counts = {}
            for mname, match in MATCHERS:
                c = shape_c(bs, match)
                a = shape_a(bs, match)
                b_ = shape_b(bs, match)
                d = shape_d(bs, match)
                aud = audit_c(c)
                counts[mname] = {"c": len(c), "a": len(a), "b": len(b_), "d": len(d),
                                 "c_genuine": len(aud["genuine"]),
                                 "c_pattern": len(aud["pattern_side"]),
                                 "c_junk": len(aud["junk_side"])}
                pooled[mname]["c"] += len(c)
                pooled[mname]["a"] += len(a)
                pooled[mname]["b"] += len(b_)
                pooled[mname]["d"] += len(d)
                pooled[mname]["c_genuine"] += len(aud["genuine"])
                pooled[mname]["c_pattern"] += len(aud["pattern_side"])
                pooled[mname]["c_junk"] += len(aud["junk_side"])
                samples[("c", mname)].extend(c[:6])
                samples[("c_genuine", mname)].extend(aud["genuine"])
                samples[("a", mname)].extend(a[:3])
                if mname == "exact":
                    all_a.extend(a)
            per_root[cell] = {"beliefs": len(bs), "user": len(user), "counts": counts}
        report[root.name] = per_root
        print()
        print("  %s   (%d complete cells)" % (root.name, len(cells)))
        print("  %-16s %7s %7s | %-38s" % ("cell", "live", "user", "shape (c) value->key pairs"))
        print("  %-16s %7s %7s | %8s %10s %9s" %
              ("", "", "", "exact", "canonical", "overlap"))
        print("  " + "-" * 76)
        for cell, r in sorted(per_root.items()):
            print("  %-16s %7d %7d | %8d %10d %9d"
                  % (cell[:16], r["beliefs"], r["user"],
                     r["counts"]["exact"]["c"], r["counts"]["canonical"]["c"],
                     r["counts"]["overlap"]["c"]))

    print()
    print("=" * 92)
    print("POOLED across %d complete cells — %d live beliefs, %d of them about the user"
          % (tot_cells, tot_beliefs, tot_user))
    print("=" * 92)
    print("  %-12s %12s %12s %12s %12s"
          % ("matcher", "(c) ded.", "(a) ind.", "(b) rivalry", "(d) pattern"))
    print("  " + "-" * 64)
    for mname, _ in MATCHERS:
        p = pooled[mname]
        print("  %-12s %12d %12d %12d %12d"
              % (mname, p["c"], p["a"], p["b"], p["d"]))

    print()
    print("  SHAPE (c) AUDITED — the raw count is contaminated; see audit_c()")
    print("  %-12s %10s %12s %10s %10s"
          % ("matcher", "raw (c)", "pattern-side", "junk-key", "GENUINE"))
    print("  " + "-" * 60)
    for mname, _ in MATCHERS:
        p = pooled[mname]
        print("  %-12s %10d %12d %10d %10d"
              % (mname, p["c"], p["c_pattern"], p["c_junk"], p["c_genuine"]))

    print()
    for tag, mname, label in (("c_genuine", "overlap", "(c) GENUINE under OVERLAP"),
                              ("a", "exact", "(a) shared-subject")):
        s = samples[(tag, mname)]
        if s:
            print("  sample of %s (%d total shown %d):" % (label, len(s), min(8, len(s))))
            for row in s[:8]:
                print("     %s" % (" | ".join(str(x)[:26] for x in row)))
            print()

    # --- NW-3: the seeded sample the prereg promised to hand-read ------------
    # NAL induction `M->S, M->P |- S->P`. Shape (a)'s middle term is the PERSON,
    # so the conclusion is `value_S -> value_P`: a claim that one slot filler
    # implies another. Printed in full so the adjudication is checkable.
    nw3_sample = []
    if all_a:
        nw3_sample = random.Random(17).sample(all_a, min(20, len(all_a)))
        print("  NW-3 — seeded sample of %d from %d shape-(a) pairs (seed 17)."
              % (len(nw3_sample), len(all_a)))
        print("  Read as the induction conclusion `value_S -> value_P`:")
        print("  " + "-" * 88)
        for i, (sub, k1, v1, k2, v2) in enumerate(nw3_sample, 1):
            print("  %2d. %-18s = %-24s  =>  %-18s = %s"
                  % (i, str(k1)[:18], str(v1)[:24], str(k2)[:18], str(v2)[:24]))
        print()

    # --- scored against the frozen predictions ---
    nw1 = pooled["overlap"]["c"] < 20
    nw2 = pooled["exact"]["c"] == 0
    nw4 = pooled["exact"]["d"] == 0

    print("=" * 92)
    print("SCORED against PREREGISTRATION_NALW.md, frozen before this ran")
    print("=" * 92)
    print("  NW-1  shape (c) under overlap < 20  [KILL CONDITION]   %-6s  %d pairs raw"
          % ("HELD" if nw1 else "BROKEN", pooled["overlap"]["c"]))
    print("  NW-2  shape (c) under exact == 0                       %-6s  %d pairs raw"
          % ("HELD" if nw2 else "BROKEN", pooled["exact"]["c"]))
    print("  NW-3  shape (a) is large and vacuous                   %-6s  %d pairs, read by hand"
          % ("see sample", pooled["exact"]["a"]))
    print("  NW-4  shape (d) == 0 in live stores                    %-6s  %d"
          % ("HELD" if nw4 else "BROKEN", pooled["exact"]["d"]))
    print()
    gen = pooled["overlap"]["c_genuine"]
    print("  NW-1 BROKE on the RAW count (%d >= 20)." % pooled["overlap"]["c"])
    print("  But the raw count is not what the prereg meant to ask, and saying so")
    print("  after seeing it requires the audit to be stated, not assumed:")
    print("    %d of %d raw pairs are `pattern:` rules whose value is a target key BY"
          % (pooled["overlap"]["c_pattern"], pooled["overlap"]["c"]))
    print("    CONSTRUCTION (shape (d) double-counted), and %d rest on a sentence-shaped"
          % pooled["overlap"]["c_junk"])
    print("    key that is an intake defect, not a term.")
    print("    GENUINE middle-term pairs, most permissive matcher: %d" % gen)
    print()
    if gen < 20:
        print("  Under the audited count the kill condition HOLDS (%d < 20)." % gen)
        print("  The prereg named the wrong quantity; the finding is that shape (c)'s")
        print("  apparent supply is the `pattern:` namespace reflecting itself.")
    else:
        print("  A genuine premise supply exists (%d pairs). The constitutional" % gen)
        print("  question goes to the operator BEFORE any src/ edit.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-premises-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "NALW_phase1_premise_supply",
        "prereg": "PREREGISTRATION_NALW.md",
        "cells": tot_cells, "live_beliefs": tot_beliefs, "user_beliefs": tot_user,
        "pooled": {k: dict(v) for k, v in pooled.items()},
        "per_root": report,
        "samples": {("%s/%s" % k): v[:40] for k, v in samples.items()},
        "nw3_sample_seed17": nw3_sample,
        "shape_a_total": len(all_a),
        "scored": {"NW-1_kill_raw": nw1, "NW-2": nw2, "NW-4": nw4,
                   "NW-1_kill_audited": gen < 20, "genuine_overlap": gen},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
