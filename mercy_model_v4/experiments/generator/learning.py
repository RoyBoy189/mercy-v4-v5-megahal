"""L-series — can it learn to speak, and bounce back?

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §7b.

  L1  GATE  does the language budget remove E1's harm?   (-80pp -> 0)
  L2        does learned language survive a restart?
  L3        does bounce-back hold for LANGUAGE, not just facts?
  L4        does variety grow without costing knowledge?

Everything measured before this was a snapshot of correctness. This asks whether the
being IMPROVES, and whether it RECOVERS — which is the actual goal.

Controls first (prereg §7b): E1's harm must reproduce with the budget OFF before the
budget-ON number means anything. The before/after on one harness is the evidence.

    py -3 experiments/generator/learning.py
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4 import persistence, view                # noqa: E402
from mercy_v4.beliefs import VALIDATED                # noqa: E402
from mercy_v4.genesis import GENESIS, genesis         # noqa: E402
from mercy_v4.store import BeliefStore                # noqa: E402
from mercy_v4.subject import SELF, user               # noqa: E402

USER = user("roy")

#: The caller-supplied policy. The store knows nothing about these namespaces.
LANGUAGE_PREFIXES = ("pattern:", "say:")


def is_language(b) -> bool:
    return b.key.startswith(LANGUAGE_PREFIXES)


# E1's fixture, reused verbatim so the before/after is on one harness.
STRONG_FACTS = [("name", "roy"), ("city", "oslo"), ("job", "research"),
                ("favorite color", "green"), ("favorite food", "injera")]
WEAK_FACTS = [(f"detail{i}", f"value{i}") for i in range(15)]


# ------------------------------------------------------ real harvested frames

def harvest(limit: int = 178) -> List[Tuple[str, str]]:
    """(surface, key) frames from the real corpus — G8's method, stopping early.

    G8's full harvest round-trips every frame through the parser (~4,400 calls).
    Here only the extraction is needed, so it stops at `limit` distinct general
    frames. Real corpus text at the volume E1 measured harm on.
    """
    path = MERCY / "parser_corpus" / "v1" / "train.jsonl"
    seen: Dict[str, str] = {}
    if not path.is_file():
        return [(f"generic frame {i} {{value}}", f"key{i}") for i in range(limit)]
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if len(seen) >= limit:
                break
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("gold_op") != "observe":
                continue
            g = row.get("gold_fields") or {}
            key, value = g.get("key"), g.get("value")
            text = (row.get("text") or "").strip().lower()
            if not (key and value and text):
                continue
            m = re.search(rf"(?<![a-z0-9]){re.escape(str(value).lower())}(?![a-z0-9])",
                          text)
            if not m:
                continue
            frame = text[:m.start()] + "{value}" + text[m.end():]
            k2 = re.sub(rf"(?<![a-z0-9]){re.escape(str(key).lower())}(?![a-z0-9])",
                        "{key}", frame)
            if k2 != frame and k2 not in seen:
                seen[k2] = str(key)
    return list(seen.items())[:limit]


# ------------------------------------------------------------------ fixtures

def build(frames: List[Tuple[str, str]], capacity, lang_cap=None) -> BeliefStore:
    kw = {}
    if lang_cap is not None:
        kw = {"language_capacity": lang_cap,
              "language_prefixes": LANGUAGE_PREFIXES}
    s = BeliefStore(capacity=capacity, **kw)
    genesis(s)
    for k, v in STRONG_FACTS:
        s.observe(k, v, 6.0, subject=USER)
    for k, v in WEAK_FACTS:
        s.observe(k, v, 1.0, subject=USER)
    for surface, key in frames:
        s.observe(f"pattern:{surface}", key, 3.0, provenance="taught", subject=SELF)
    return s


def survival(s: BeliefStore) -> Dict[str, float]:
    live = {(b.subject, b.key) for b in s.by_id.values() if b.status == VALIDATED}
    return {
        "core": sum(1 for k, _v in GENESIS if (SELF, k) in live) / len(GENESIS),
        "strong": sum(1 for k, _v in STRONG_FACTS if (USER, k) in live) / len(STRONG_FACTS),
        "weak": sum(1 for k, _v in WEAK_FACTS if (USER, k) in live) / len(WEAK_FACTS),
        "frames": sum(1 for sub, k in live if sub == SELF and k.startswith("pattern:")),
    }


# ===========================================================================

def l1_gate(frames) -> bool:
    print("=" * 74)
    print("L1 · GATE — does the language budget remove E1's harm?")
    print("=" * 74)
    print(f"  frames: {len(frames)} real harvested surfaces")
    print(f"  {'capacity':>9} | {'weak knowledge survival':^34} |")
    print(f"  {'':>9} | {'control':>9} {'+frames OFF':>12} {'+frames ON':>11} |  harm")
    ok = True
    reproduced = False
    for cap in (512, 64, 32, 16):
        ctrl = survival(build([], cap))
        off = survival(build(frames, cap))
        on = survival(build(frames, cap, lang_cap=64))
        harm_off = ctrl["weak"] - off["weak"]
        harm_on = ctrl["weak"] - on["weak"]
        if harm_off > 0.5:
            reproduced = True
        flag = "" if harm_on <= 0 else "   <-- STILL HARMED"
        if harm_on > 0:
            ok = False
        print(f"  {cap:>9} | {ctrl['weak']:9.0%} {off['weak']:12.0%} "
              f"{on['weak']:11.0%} |  off {harm_off:+.0%}  on {harm_on:+.0%}{flag}")
        if on["core"] != 1.0:
            print("      CONSTITUTION LOST — hard failure")
            ok = False
    print()
    print(f"  E1 harm reproduced with budget OFF : "
          f"{'PASS' if reproduced else 'FAIL — control did not reproduce, results void'}")
    print(f"  harm removed with budget ON        : {'PASS' if ok else 'FAIL'}")
    return ok and reproduced


def l2_retention(frames) -> None:
    print()
    print("=" * 74)
    print("L2 · RETENTION — does learned language survive a restart?")
    print("=" * 74)
    s = build(frames, 512, lang_cap=64)
    before = sum(1 for b in s.by_id.values()
                 if is_language(b) and b.status == VALIDATED)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "being.state.json"
        persistence.save(s, p)
        restored = persistence.load(p)
    after = sum(1 for b in restored.by_id.values()
                if is_language(b) and b.status == VALIDATED)
    print(f"  language beliefs before save : {before}")
    print(f"  language beliefs after load  : {after}   "
          f"{'PASS' if after == before else 'FAIL'}")
    print(f"  language_capacity restored?  : {restored.language_capacity!r}")
    print(f"  language_prefixes restored?  : {restored.language_prefixes!r}")
    budget_live = (restored.language_capacity is not None
                   and bool(restored.language_prefixes))
    print(f"  budget still ACTIVE after load: {'PASS' if budget_live else 'FAIL'}")
    print()
    print("  (A1 fix: the L2 hazard is closed. With the old callable form neither")
    print("   field survived, so a being saved WITH language protection loaded")
    print("   with it inert and silently restored E1's harm. A prefix tuple")
    print("   serializes, so the budget cannot be lost by round-tripping.)")
    # and the frames are still usable as generation frames (G8 inversion)
    sample = [b for b in restored.by_id.values()
              if b.key.startswith("pattern:") and b.status == VALIDATED][:3]
    for b in sample:
        surface = b.key[len("pattern:"):]
        print(f"     usable frame: {surface!r} -> key {b.value!r}")


def l3_bounce_back() -> None:
    print()
    print("=" * 74)
    print("L3 · BOUNCE-BACK — does recovery hold for LANGUAGE?")
    print("=" * 74)
    s = BeliefStore(capacity=512, language_capacity=64,
                     language_prefixes=LANGUAGE_PREFIXES)
    surface = "pattern:i am into {value}"
    s.observe(surface, "preference", 3.0, provenance="taught", subject=SELF)
    a = s.active_for(surface, SELF)
    print(f"  taught A : {a.value!r}  status={a.status}  conf={a.truth.confidence:.2f}")
    s.observe(surface, "hobby", 6.0, provenance="taught", subject=SELF)
    b = s.active_for(surface, SELF)
    print(f"  taught B : {b.value!r}  status={b.status}  (A now "
          f"{s.by_id[a.bid].status})")
    restored = s.retract(b.bid, reason="wrong phrasing")
    now = s.active_for(surface, SELF)
    print(f"  retract B -> restored {[s.by_id[r].value for r in restored]}")
    print(f"  active now: {now.value!r}  status={now.status}  "
          f"confirmations={now.confirmations}")
    good = (now.value == "preference" and now.status == VALIDATED
            and now.bid == a.bid)
    print(f"\n  A returned, same belief object, VALIDATED : "
          f"{'PASS' if good else 'FAIL'}")
    print("  (restored, not relearned — the displaced frame keeps its evidence)")


def l4_curve(frames) -> None:
    print()
    print("=" * 74)
    print("L4 · LEARNING CURVE — does variety grow without costing knowledge?")
    print("=" * 74)
    s = BeliefStore(capacity=64, language_capacity=48,
                    language_prefixes=LANGUAGE_PREFIXES)
    genesis(s)
    for k, v in STRONG_FACTS:
        s.observe(k, v, 6.0, subject=USER)
    for k, v in WEAK_FACTS:
        s.observe(k, v, 1.0, subject=USER)
    base = survival(s)
    print(f"  {'frames taught':>14} {'lang held':>10} {'weak knowledge':>15}")
    print(f"  {0:>14} {base['frames']:>10} {base['weak']:>14.0%}")
    for i, (surface, key) in enumerate(frames, 1):
        s.observe(f"pattern:{surface}", key, 3.0, provenance="taught", subject=SELF)
        if i % 40 == 0 or i == len(frames):
            cur = survival(s)
            print(f"  {i:>14} {cur['frames']:>10} {cur['weak']:>14.0%}")
    end = survival(s)
    flat = end["weak"] >= base["weak"]
    print()
    print(f"  knowledge survival flat across the curve : "
          f"{'PASS' if flat else 'FAIL'}  ({base['weak']:.0%} -> {end['weak']:.0%})")
    print(f"  language capped and evicting internally  : "
          f"{end['frames']} held of {len(frames)} taught")


def l5_churn_or_consolidation(frames) -> None:
    """L5 — is the forgetting CHURN or CONSOLIDATION?

    L4 taught 178 frames and kept 48, but 48 was the configured cap, so it says
    nothing about WHICH 48. It also taught each frame exactly once, so it never
    tested whether reuse protects anything.

    Two very different systems produce the same L4 table:
      churn          survivors are simply the most RECENT — nothing is learned,
                     the store is a sliding window;
      consolidation  survivors are the ones actually USED — reuse raises
                     confidence (NARS revision), which raises `evidence_floor`
                     (= confidence x 0.5), which is where decay stops.

    PREDICTION, frozen before running: consolidation. A frame reused 5x should
    reach a materially higher evidence floor than a once-taught frame (0.30) and
    so survive eviction, giving reused-frame survival >= 80% against a ~27%
    base rate (48/178). If reused and unused frames survive at the same rate,
    the mechanism is recency-only and the being cannot consolidate language.
    """
    print()
    print("=" * 74)
    print("L5 · CHURN OR CONSOLIDATION — does REUSE protect a frame?")
    print("=" * 74)
    s = BeliefStore(capacity=64, language_capacity=48,
                    language_prefixes=LANGUAGE_PREFIXES)
    genesis(s)
    for k, v in STRONG_FACTS:
        s.observe(k, v, 6.0, subject=USER)

    reused = [f for i, f in enumerate(frames) if i % 9 == 0][:20]
    reused_keys = {f"pattern:{surface}" for surface, _k in reused}

    for i, (surface, key) in enumerate(frames):
        s.observe(f"pattern:{surface}", key, 3.0, provenance="taught", subject=SELF)
        # every 9th frame is "used" again a few times, as a live speaker would
        if (surface, key) in reused:
            for _ in range(4):
                s.observe(f"pattern:{surface}", key, 3.0,
                          provenance="taught", subject=SELF)

    live = {b.key for b in s.by_id.values()
            if is_language(b) and b.status == VALIDATED}
    taught_once = [f"pattern:{sfc}" for sfc, _k in frames
                   if f"pattern:{sfc}" not in reused_keys]
    r_live = sum(1 for k in reused_keys if k in live)
    o_live = sum(1 for k in taught_once if k in live)

    # position check: are survivors just the most recently taught?
    order = [f"pattern:{sfc}" for sfc, _k in frames]
    surviving_pos = [order.index(k) for k in live if k in order]
    tail = sum(1 for p in surviving_pos if p >= len(order) - 48)

    print(f"  frames taught         : {len(frames)}  (of which reused 5x: {len(reused_keys)})")
    print(f"  language cap          : 48")
    print()
    print(f"  REUSED frames alive   : {r_live}/{len(reused_keys)}  "
          f"{r_live / max(len(reused_keys), 1):.0%}")
    print(f"  taught-once alive     : {o_live}/{len(taught_once)}  "
          f"{o_live / max(len(taught_once), 1):.0%}")
    print(f"  survivors in last 48 taught : {tail}/{len(surviving_pos)}  "
          f"{tail / max(len(surviving_pos), 1):.0%}   (100% => pure recency)")
    print()
    rate_r = r_live / max(len(reused_keys), 1)
    rate_o = o_live / max(len(taught_once), 1)
    if rate_r >= 0.8 and rate_r > rate_o * 1.5:
        print("  VERDICT: CONSOLIDATION — reuse protects. The being keeps the")
        print("           phrasings it actually uses and lets the rest fade.")
    elif abs(rate_r - rate_o) < 0.1:
        print("  VERDICT: CHURN — reuse confers no advantage. Survival is")
        print("           recency-only; language does not consolidate.")
    else:
        print("  VERDICT: PARTIAL — reuse helps but does not dominate.")


def main() -> None:
    frames = harvest(178)
    if l1_gate(frames):
        l2_retention(frames)
        l3_bounce_back()
        l4_curve(frames)
        l5_churn_or_consolidation(frames)
    else:
        print("\nGATE FAILED — L2-L4 not run (prereg §7b).")


if __name__ == "__main__":
    main()
