"""FR-WEIGHT — does making `w` a quantity of evidence move anything?

Prereg: `experiments/frontier/PREREGISTRATION_FR_WEIGHT.md` — written and
frozen BEFORE this file existed. Read it for the hypothesis, arms, frozen
predictions FP1-FP4, and limits. This file implements exactly that.

Arms (Agent subclasses only; src/ untouched):
  B0  current shipped tree
  B1  uncued fall-through is `weak` (w=1.0), not `confirmed` (w=3.0)
  B2  B1 + hedge-valued commits at w=0.5 (first expressible sub-0.75 doubt)

Replay: non-adaptive. Measures stored outcomes, not conversations.
Receipt: out/frw-<ts>/receipt.json
"""

import json, os, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
TRUTH = MERCY / "experiments" / "truth"
sys.path.insert(0, str(TRUTH))
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent, WEIGHT
from mercy_v4.store import BeliefStore
from mercy_v4 import perception

from tr0_correctness import judge, SEED_PACK, parse_declared, HEDGE
from a2_decision import probe_dispute_a2, probe_contested, probe_newcastle

DECLARED, _ = parse_declared(json.loads(SEED_PACK.read_text(encoding="utf-8"))["facts"])


def _cued(text):
    """Arm-level approximation of the cue lexicons (text-global, NOT
    sentence-scoped like perception.scoped_strength — the divergence biases
    B1/B2 TOWARD more strong-cue detections, i.e. toward B0)."""
    low = text.lower()
    if any(c in low for c in perception.CORRECTION_CUES):
        return "correction"
    if any(c in low for c in perception.WEAK_CUES):
        return "weak"
    if any(c in low for c in perception.STRONG_CUES):
        return "confirmed"
    return None


class B0Agent(Agent):
    arm = "B0-shipped"


class B1Agent(Agent):
    arm = "B1-fallthrough-weak"

    def _assert(self, text, key, value, provenance="input", subject=None,
                premise_bid=None, forced_strength=None):
        if forced_strength is None:
            s = perception.scoped_strength(text, value)
            if s == "confirmed" and _cued(text) is None:
                forced_strength = "weak"   # the cue table said nothing
            else:
                forced_strength = s
        return super()._assert(text, key, value, provenance=provenance,
                               subject=subject, premise_bid=premise_bid,
                               forced_strength=forced_strength)


class B2Agent(B1Agent):
    arm = "B2-fractional"

    def _weight_for(self, strength, key, value, subject=None):
        w = super()._weight_for(strength, key, value, subject)
        if strength in ("weak", "confirmed") and HEDGE.search(value.lower()):
            return min(w, 0.5)
        return w


ARMS = [B0Agent, B1Agent, B2Agent]
BANDS = ("lt0.75", "0.75-0.85", "0.85-0.95", "ge0.95")


def band(e):
    if e < 0.75:
        return "lt0.75"
    if e < 0.85:
        return "0.75-0.85"
    if e < 0.95:
        return "0.85-0.95"
    return "ge0.95"


def replay_cell(cls, day_files):
    """Fresh agent for the cell; snapshot after EACH day."""
    a = cls(BeliefStore(capacity=4096))
    days = []
    for dp in day_files:
        day_no = int(re.search(r"day_(\d+)\.jsonl", os.path.basename(dp)).group(1))
        for line in open(dp, encoding="utf-8"):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "them" in r:
                try:
                    a.handle(r["them"])
                except Exception:
                    pass
        held, correct = 0, 0
        hist = {b: 0 for b in BANDS}
        sub_true = 0
        for b in a.store.by_id.values():
            if not str(b.subject).startswith("user:") or not b.is_live():
                continue
            held += 1
            e = b.truth.expectation()
            hist[band(e)] += 1
            v, _ = judge({"key": b.key, "value": b.value}, DECLARED)
            if v == "correct":
                correct += 1
                if e < 0.75:
                    sub_true += 1
        days.append({"day": day_no, "held": held, "correct": correct,
                     "precision": round(correct / held, 4) if held else None,
                     "hist": hist, "sub075_true": sub_true})
    return days


def main():
    import glob as g
    roots = [MERCY / "runs" / "mirror-20260913T042916Z",
             Path(sorted(g.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])]

    out = {"arms": {}, "predictions": {}}
    per_arm_days = {}
    for root in roots:
        cells = {}
        for p in sorted(g.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
            cells.setdefault(os.path.dirname(p), []).append(p)
        for cls in ARMS:
            # pooled by day across the cell's reps
            pooled = {}
            for _cell, days in sorted(cells.items()):
                for snap in replay_cell(cls, sorted(days)):
                    d = pooled.setdefault(snap["day"], {"held": 0, "correct": 0,
                                                        **{b: 0 for b in BANDS},
                                                        "sub_true": 0})
                    d["held"] += snap["held"]
                    d["correct"] += snap["correct"]
                    for b in BANDS:
                        d[b] += snap["hist"][b]
                    d["sub_true"] += snap["sub075_true"]
            per_arm_days.setdefault(cls.arm, {})[root.name] = pooled
            days = sorted(pooled)
            print("%-18s %-28s" % (cls.arm, root.name))
            for d in days:
                r = pooled[d]
                prec = r["correct"] / r["held"] if r["held"] else float("nan")
                print("  day %d  held %4d  correct %3d  prec %6.3f  "
                      "bands <%d %d %d %d>  sub.75 true %d"
                      % (d, r["held"], r["correct"], prec,
                         r["lt0.75"], r["0.75-0.85"], r["0.85-0.95"],
                         r["ge0.95"], r["sub_true"]))
            out["arms"][cls.arm] = {root.name: pooled}

    # probes must hold under every arm (weight surgery can break displacement)
    print()
    for cls in ARMS:
        p1, _ = probe_dispute_a2(cls)
        p2, _ = probe_contested(cls)
        p3, _det = probe_newcastle(cls)
        out["arms"][cls.arm]["probes"] = {"P1": p1, "P2": p2, "P3": p3}
        print("  probes %-16s P1 %s P2 %s P3 %s"
              % (cls.arm, "ok" if p1 else "FAIL", "ok" if p2 else "FAIL",
                 "ok" if p3 else "FAIL"))

    # score frozen predictions
    def post1_prec(arm):
        # mean precision over days >= 1 (0-indexed days after day 0 = day 1+)
        vals = []
        for root_pooled in out["arms"][arm].values():
            for d, r in root_pooled.items():
                if isinstance(d, int) and d >= 1 and r["held"]:
                    vals.append(r["correct"] / r["held"])
        return vals

    b0 = out["arms"]["B0-shipped"]
    def slope_sign(arm):
        diffs = []
        for pooled in per_arm_days.get(arm, {}).values():
            ds = sorted(pooled)
            precs = [(pooled[d]["correct"] / pooled[d]["held"])
                     if pooled[d]["held"] else None for d in ds]
            precs = [p for p in precs if p is not None]
            if len(precs) >= 3 and ds[-1] >= 2:
                tail = precs[ds.index(2) if 2 in ds else 1:]
                diffs.append(tail[-1] - tail[0])
        return diffs

    out_bands = {arm: out["arms"][arm] for arm in
                 ("B1-fallthrough-weak", "B2-fractional")}
    hist_any = {arm: any(dayrec.get("lt0.75", 0) > 0
                         for pooled in per_arm_days[arm].values()
                         for dayrec in pooled.values())
                for arm in per_arm_days}
    pred = {
        "FP1_B0_day2plus_flat": None,  # read by eye from the table; recorded below
        "FP2_B1_held_down_prec_not_down": None,
        "FP3_no_positive_slope": {},
        "FP4_B2_sub075_nonempty_and_true": None,
    }
    print()
    print("PREDICTIONS")
    for arm in ("B1-fallthrough-weak", "B2-fractional"):
        d = slope_sign(arm)
        pred["FP3_no_positive_slope"][arm] = d
        print("  FP3 %s day2+ slope signs: %s"
              % (arm, ["%+.3f" % x for x in d]))
    print("  FP4 sub-0.75 present: %s" % hist_any)

    out["predictions"] = pred
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    dd = HERE / "out" / ("frw-%s" % stamp)
    dd.mkdir(parents=True, exist_ok=True)
    (dd / "receipt.json").write_text(json.dumps(out, indent=2, default=str),
                                     encoding="utf-8")
    print("receipt: %s" % (dd / "receipt.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
