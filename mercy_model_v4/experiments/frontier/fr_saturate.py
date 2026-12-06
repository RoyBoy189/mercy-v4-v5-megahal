"""SAT — are the downstream mechanisms broken, or just starved?

Design frozen in PREREGISTRATION_SAT.md before this file was written.
ZERO metered API calls. This module must never import urllib.request.

Three lines closed this week with three stated reasons that are the same reason:

    NAL-W              0 usable premise pairs / 165 beliefs   "no term universe"
    RESULT_FR_WEIGHT   weight arms BYTE-IDENTICAL             "nothing ever competes"
    REFERENT (today)   1 real missed contradiction / 12 cells "no workload"

Each is a mechanism with nothing to work on, in a store holding 2 of ~17 propositions.
This seeds a store with the propositions that ARE in the corpus -- Kimi's 22, adjudicated
blind to Mercy's verdicts -- and re-runs all three measurements against it.

If they light up: intake is the sole bottleneck and everything downstream is
sound-but-starved. If they stay dark: three mechanisms are individually defective and the
week's closures were right for the wrong reasons.

    py -3 experiments/frontier/fr_saturate.py

READ-ONLY w.r.t. src/ and w.r.t. Kimi's lane. Seeding goes through the PUBLIC
store.observe(), so constitution, JTMS and forgetting all apply unchanged.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(HERE))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import WEIGHT  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

# the NAL-W audit, imported unchanged -- the same filter that found 0 usable pairs
from fr_premises import shape_c, audit_c, m_overlap, m_exact  # noqa: E402

OUT_ROOT = HERE / "out"
SHEET = (REPO / "experiments" / "truth" / "out" /
         "census-20260919T024734Z" / "census_sheet.filled.jsonl")

#: Frozen baselines, from the three closed lines. Not re-measured here.
BASE = {"premise_pairs_audited": 0, "coreferent_pairs": 5, "missed_contradictions": 1}


def propositions_by_corpus():
    """Kimi's adjudicated (key,value) pairs, IN TURN ORDER, split per corpus.

    Per-corpus and never pooled: `city=leeds` is the llama partner and `city=york`
    the cloud partner. Pooling would manufacture a contradiction that does not exist.
    """
    out = defaultdict(list)
    for line in SHEET.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if not r.get("speaker_fact"):
            continue
        for pr in (r.get("pairs") or []):
            if isinstance(pr, (list, tuple)) and len(pr) == 2:
                k, v = str(pr[0]).strip().lower(), str(pr[1]).strip().lower()
                if k and v:
                    out[r.get("corpus", "?")].append((r.get("turn", 0), k, v))
    for c in out:
        out[c].sort(key=lambda t: t[0])       # the corpus's own turn order
    return out


def seed(pairs):
    """Seed at OBSERVED FREQUENCY through the public observe(). Returns
    (store, transitions) -- repetition is what builds mass, and mass is what a
    contest needs, so seeding once would guarantee S2 fails by construction."""
    s = BeliefStore(capacity=512)
    genesis(s)
    trans = Counter()
    for _turn, k, v in pairs:
        t, _ = s.observe(k, v, WEIGHT["confirmed"], subject="user:roy")
        trans[t] += 1
    return s, trans


def referent_scan(store):
    """Today's referent measurement, promoted to a function. Coreference is LEARNED:
    two keys corefer if they ever held the same canonical value."""
    byval = defaultdict(set)
    live = {}
    for b in store.by_id.values():
        if not b.subject.startswith("user:"):
            continue
        cv = perception.canonical_key(str(b.value))
        if cv and len(cv) > 2:
            byval[cv].add(b.key)
        if b.status in ("VALIDATED", "PROVISIONAL"):
            live[b.key] = cv
    pairs, conflicts = set(), []
    for _v, ks in byval.items():
        for k1 in ks:
            for k2 in ks:
                if k1 < k2:
                    pairs.add((k1, k2))
    for k1, k2 in pairs:
        if k1 in live and k2 in live and live[k1] != live[k2]:
            conflicts.append((k1, live[k1], k2, live[k2]))
    return pairs, conflicts


def main() -> int:
    if not SHEET.exists():
        print("Kimi's adjudication sheet not found: %s" % SHEET)
        return 1
    by_corpus = propositions_by_corpus()

    print("=" * 84)
    print("SAT — saturated store: do the starved mechanisms have work?")
    print("PREREGISTRATION_SAT.md, frozen before this ran. Zero API calls.")
    print("=" * 84)

    totals = Counter()
    report = {}
    for corpus, pairs in sorted(by_corpus.items()):
        distinct = {(k, v) for _t, k, v in pairs}
        store, trans = seed(pairs)
        live = [b for b in store.by_id.values()
                if b.subject.startswith("user:")
                and b.status in ("VALIDATED", "PROVISIONAL")]

        raw = shape_c(live, m_overlap)
        aud = audit_c(raw)
        raw_x = shape_c(live, m_exact)
        aud_x = audit_c(raw_x)
        cor, conf = referent_scan(store)

        contested = sum(n for t, n in trans.items() if t != "commit_active_new")
        report[corpus] = {
            "observations": len(pairs), "distinct_propositions": len(distinct),
            "live_beliefs": len(live), "transitions": dict(trans),
            "contested": contested,
            "premise_raw_overlap": len(raw), "premise_audited_overlap": len(aud["genuine"]),
            "premise_audited_exact": len(aud_x["genuine"]),
            "coreferent_pairs": len(cor), "missed_contradictions": len(conf),
            "conflicts": conf,
        }
        totals["contested"] += contested
        totals["premise_audited"] += len(aud["genuine"])
        totals["coreferent"] += len(cor)
        totals["conflicts"] += len(conf)

        print()
        print("  %s" % corpus)
        print("     observations seeded        %4d  (distinct propositions %d)"
              % (len(pairs), len(distinct)))
        print("     live beliefs held          %4d   [replayed store held ~2 propositions]"
              % len(live))
        print("     transitions: %s" % dict(trans))
        print("     CONTESTED writes           %4d   (S2)" % contested)
        print("     premise pairs raw/audited  %4d / %d   (S1)" % (len(raw), len(aud["genuine"])))
        print("     coreferent key-pairs       %4d   (S3)" % len(cor))
        print("     missed contradictions      %4d   (S3)" % len(conf))
        for c in conf[:6]:
            print("        %s=%r  vs  %s=%r" % c)

    s1 = totals["premise_audited"] > BASE["premise_pairs_audited"]
    s2 = totals["contested"] > 0
    s3 = (totals["coreferent"] > BASE["coreferent_pairs"]
          or totals["conflicts"] > BASE["missed_contradictions"])

    print()
    print("=" * 84)
    print("SCORED against PREREGISTRATION_SAT.md, frozen before this ran")
    print("=" * 84)
    print("  %-52s %-7s %s" % ("prediction", "verdict", "saturated vs starved"))
    print("  " + "-" * 80)
    print("  %-52s %-7s %d vs %d" % ("S1  audited premise pairs > 0",
          "HELD" if s1 else "BROKEN", totals["premise_audited"], BASE["premise_pairs_audited"]))
    print("  %-52s %-7s %d vs ~0" % ("S2  contested writes appear",
          "HELD" if s2 else "BROKEN", totals["contested"]))
    print("  %-52s %-7s %d/%d vs %d/%d" % ("S3  coreferents / contradictions rise",
          "HELD" if s3 else "BROKEN", totals["coreferent"], totals["conflicts"],
          BASE["coreferent_pairs"], BASE["missed_contradictions"]))
    print()
    print("  S4  PREDICTED TO FAIL — S1-S3 rising shows the mechanisms have WORKLOAD,")
    print("      not that they are correct. Whether they then produce true beliefs is a")
    print("      separate question this probe does not answer.")
    print()
    if s1 and s2 and s3:
        print("  ALL THREE LIGHT UP -> intake is the sole bottleneck; everything")
        print("  downstream is sound-but-starved. That redirects the program to one place.")
    elif not (s1 or s2 or s3):
        print("  NOTHING LIGHTS UP -> starvation is NOT the explanation. Three mechanisms")
        print("  are individually defective and this week's closures were right for the")
        print("  wrong reasons. This is the more consequential outcome.")
    else:
        print("  MIXED -> report per-mechanism; the starvation story holds for some and")
        print("  not others, which is more informative than either clean outcome.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-sat-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "SAT_saturated_store_workload",
        "baselines": BASE, "per_corpus": report, "totals": dict(totals),
        "scored": {"S1": s1, "S2": s2, "S3": s3},
    }, indent=2, default=str), encoding="utf-8")
    print("\nreceipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
