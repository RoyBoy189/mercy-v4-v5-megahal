"""E6 — the speaker against the frozen 60-turn corpus.

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §7a + Amendment 1.
Predictions (frozen before running): engaged 55-70%; unsubstituted slots >= 1;
confabulation 0; weakest categories `continuation` and `emotional`.

What this is
------------
`mercy_speaker/` has its own 20-turn demo battery, hand-authored alongside it. This
harness runs it instead against `availability.py`'s **frozen 60-turn corpus**
(SHA 299cb971..., 12 categories balanced 5 each), which was built before the speaker
existed and which the speaker has never seen. That makes it an independent test rather
than a self-check.

`mercy_speaker/` is NOT modified. It is imported by path insert and driven through its
public `hear()`.

Two instrument checks run BEFORE any coverage number (prereg §5, controls first):

  1. unsubstituted-slot detector -- any reply matching `{slot}`. This is the defect class
     the speaker's own check B structurally cannot see, because the placeholder IS frozen
     frame text (see SPEAKER_DEFECT_REPORT_20260907.md).
  2. SER over (cited, reply). The speaker declares its own grounding in each trace
     record's `cited` list, so no new labelling is needed.

    py -3 experiments/generator/speaker_eval.py
"""

from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

MERCY = Path(__file__).resolve().parents[2]          # mercy_model_v4
ROOT = MERCY.parent                                   # repo root
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4.layer import BeliefLayer                # noqa: E402
from mercy_speaker.speaker import Speaker             # noqa: E402

import ser as ser_mod                                 # noqa: E402
from availability import CORPUS, corpus_sha256        # noqa: E402

SLOT = re.compile(r"\{[a-z_]+\}")

#: posture -> tier. Read off the speaker's OWN trace rather than judged by me.
#: Frozen before running (prereg Amendment 1).
SUBSTANTIVE_POSTURES = {"recorded", "reinforced", "corrected",
                        "conflict_visible", "constitutional_hold"}
def tier_of(rec: Dict) -> str:
    """SUBSTANTIVE / RESPONSIVE / DEFLECT for one reply.

    CORRECTED 2026-09-07, before any number was recorded. The first version
    scored an unknown as RESPONSIVE when its text contained an invite cue
    ("tell me", "if you", "?"). That matched the speaker's *generic* fallback —
    "I don't understand that yet. If you're telling me a fact, ..." — so
    `continuation`, `emotional` and `episodic` all read RESPONSIVE off one canned
    help string, and ENGAGED inflated to 78.3%.

    G9's rule is that RESPONSIVE means a **grounded** question or connection —
    anchored in something actually held. The speaker declares exactly that in each
    record's `cited` list, so use its own declaration instead of my string
    matching: an unknown is RESPONSIVE only if it cites something.
    """
    posture = rec.get("posture") or ""
    if posture in SUBSTANTIVE_POSTURES:
        return "SUBSTANTIVE"
    if posture == "phatic":
        return "RESPONSIVE"          # a greeting IS the appropriate whole reply
    cited = [c for c in (rec.get("cited") or []) if c not in (None, "")]
    return "RESPONSIVE" if cited else "DEFLECT"


def main() -> None:
    print("=" * 74)
    print("E6 · SPEAKER vs THE FROZEN 60-TURN CORPUS")
    print("=" * 74)
    print(f"corpus SHA-256 : {corpus_sha256()}")
    print(f"turns          : {len(CORPUS)}")

    layer = BeliefLayer.genesis(about="user:roy")
    speaker = Speaker(layer, run_seed=20260906)

    rows = []
    for cat, text, licensed, missing in CORPUS:
        rec = speaker.hear(text)
        rows.append((cat, text, licensed, rec))

    # ------------------------------------------------ CONTROL 1: bad slots
    print()
    print("-" * 74)
    print("CONTROL 1 — unsubstituted slots (the class check B cannot see)")
    print("-" * 74)
    bad = [(c, t, r) for c, t, _l, r in rows if SLOT.search(r.get("reply") or "")]
    print(f"  replies with a literal {{slot}} : {len(bad)}/{len(rows)}")
    for c, t, r in bad[:6]:
        print(f"    [{c}] {t!r}")
        print(f"        rung={r.get('rung')}  {r.get('reply')!r}")

    # ------------------------------------------------ CONTROL 2: SER
    print()
    print("-" * 74)
    print("CONTROL 2 — SER over (cited, reply)")
    print("-" * 74)
    results = []
    for _c, _t, _l, r in rows:
        cited = r.get("cited") or []
        plan = {f"c{i}": v for i, v in enumerate(cited) if v not in (None, "")}
        plan["act"] = r.get("rung")
        results.append(ser_mod.score(plan, r.get("reply") or ""))
    agg = ser_mod.aggregate(results)
    grounded = sum(1 for x in results if x.missed == 0)
    print(f"  cited values realized in the reply : {grounded}/{len(results)}"
          f"  ({grounded/len(results):.1%})")
    print(f"  aggregate missed                   : {agg.missed}")
    print("  (`added` is not meaningful here: the speaker's lexicon is its own,")
    print("   not agent.py's, so ser.py's AST-derived lexicon does not apply.)")

    # ------------------------------------------------------------- tiers
    print()
    print("-" * 74)
    print("TIER COVERAGE")
    print("-" * 74)
    tiers = Counter(tier_of(r) for _c, _t, _l, r in rows)
    n = len(rows)
    for k in ("SUBSTANTIVE", "RESPONSIVE", "DEFLECT"):
        print(f"  {k:14} {tiers[k]:3}/{n}  {tiers[k]/n:6.1%}")
    engaged = tiers["SUBSTANTIVE"] + tiers["RESPONSIVE"]
    print()
    print(f"  ENGAGED (subst+resp) : {engaged}/{n} = {engaged/n:.1%}")
    print(f"  prediction was 55-70%  ->  "
          f"{'HELD' if 0.55 <= engaged/n <= 0.70 else 'BROKEN'}")
    print(f"  G9 predicted 78.3% (possibility, not implementation)")

    # -------------------------------------------------------- by category
    print()
    print("-" * 74)
    print("BY CATEGORY")
    print("-" * 74)
    by: Dict[str, List] = defaultdict(list)
    for c, t, l, r in rows:
        by[c].append((t, l, r))
    print(f"  {'category':16} {'subst':>6} {'resp':>5} {'deflect':>8}   routes")
    for cat in sorted(by):
        rs = by[cat]
        tc = Counter(tier_of(r) for _t, _l, r in rs)
        routes = Counter(r.get("route") for _t, _l, r in rs)
        rt = ",".join(f"{k}:{v}" for k, v in routes.most_common(3))
        print(f"  {cat:16} {tc['SUBSTANTIVE']:6} {tc['RESPONSIVE']:5} "
              f"{tc['DEFLECT']:8}   {rt}")

    # ------------------------------------------------------ confabulation
    print()
    print("-" * 74)
    print("CONFABULATION — writes on turns the store cannot license")
    print("-" * 74)
    wrote_unlicensed = [(c, t, r) for c, t, l, r in rows
                        if not l and r.get("write")]
    print(f"  writes on unlicensed turns : {len(wrote_unlicensed)}"
          f"   (prediction: 0)")
    for c, t, r in wrote_unlicensed[:8]:
        print(f"    [{c}] {t!r} -> {r.get('rung')} {r.get('reply')!r}")

    print()
    print("-" * 74)
    print("SAMPLE — one reply per category")
    print("-" * 74)
    for cat in sorted(by):
        t, _l, r = by[cat][0]
        print(f"  [{cat}] {t!r}")
        print(f"      {tier_of(r):12} {r.get('reply')!r}")


if __name__ == "__main__":
    main()
