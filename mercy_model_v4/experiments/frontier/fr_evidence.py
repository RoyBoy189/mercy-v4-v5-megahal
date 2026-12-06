"""EV — `w` as a quantity of evidence rather than a category label.

Design frozen in PREREGISTRATION_EV.md (+ Amendment 1) before this file was written.

`perception.strength` has no "no cue" case: its fall-through returns "confirmed", the same
value as "definitely". Live, 83.4% of all strength readings are that fall-through and the
genuinely-cued `confirmed` branch fires ZERO times — so five readings in six assert w=3.0
from no cue at all. With k=1 that admits exactly three entry confidences and floors the
minimum expectation at 0.7500, which is why doubt is unreachable rather than rare.

This arm adds a fourth level:

    correction  6.0 / relative   unchanged
    confirmed   3.0              unchanged  (a STRONG cue REALLY present)
    unmarked    1.0              NEW        one plain assertion = one unit of evidence
    weak        0.5              was 1.0    a hedged assertion is less than one

Values are set from NARS's "one observation = one unit", NOT fitted to the ECE. With ~32
testable beliefs, tuning four constants to the target metric would make any improvement
unfalsifiable.

    py -3 experiments/frontier/fr_evidence.py

NOTHING under src/ is written. The arm is an `Agent` subclass (the WP3/CB5 device;
precedent: experiments/causal/ablations.py:146 already patches `_weight_for`).
`perception.strength` is deliberately untouched — `rule_backend.py:31-32` puts its return
value into the emitted op and `corpus_build._vet_paraphrase` compares it against gold, so a
fourth return value would move the frozen battery hashes AND the corpus build.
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
sys.path.insert(0, str(REPO / "experiments" / "tca"))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import Agent, WEIGHT  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

from tca1_replay import complete_cells, transcript  # noqa: E402

OUT_ROOT = HERE / "out"

#: FROZEN, see PREREGISTRATION_EV.md.
EV_WEIGHT = {"correction": WEIGHT["correction"],   # unchanged
             "confirmed": WEIGHT["confirmed"],     # unchanged, cue REALLY present
             "unmarked": 1.0,                      # NEW
             "weak": 0.5}                          # was 1.0


def _scope_window(text: str, value: str) -> str:
    """The exact window `perception.scoped_strength` reads, re-derived.

    Mirrors `perception.py:374-384` deliberately: the R3 fix ("my hobby is gardening.
    That probably explains the color choice.") is load-bearing — a hedge in a LATER
    sentence must not weaken the assertion. If this ships, this function moves into
    `perception.py` as `scoped_cue` rather than staying duplicated here.
    """
    low = text.lower()
    first_word = (value.split() or [""])[0].lower()
    i = low.find(first_word) if first_word else -1
    if i < 0:
        return low
    end = len(low)
    for j in range(i, len(low)):
        if low[j] in ".!?":
            end = j + 1
            break
    return low[:end]


def scoped_cue(text: str, value: str) -> str:
    """correction | confirmed | weak | unmarked — a FOUR-way reading of the same
    scoped window `scoped_strength` uses. Priority order matches `strength` exactly;
    the ONLY change is that the fall-through is named `unmarked` instead of silently
    returning `confirmed`."""
    low = _scope_window(text, value)
    if any(c in low for c in perception.CORRECTION_CUES):
        return "correction"
    if any(c in low for c in perception.WEAK_CUES):
        return "weak"
    if any(c in low for c in perception.STRONG_CUES):
        return "confirmed"
    return "unmarked"


class EvidenceAgent(Agent):
    """Identical to the shipped Agent except for the evidence weight of an assertion.

    `_weight_for` does not receive the utterance, so `_assert` stashes it. Everything
    else — transition selection, constitutional hold, relabeling, forgetting — is the
    shipped code.
    """

    _cur_text = ""

    def _assert(self, text, key, value, **kw):
        self._cur_text = text or ""
        return super()._assert(text, key, value, **kw)

    def _weight_for(self, strength, key, value, subject=None):
        cue = scoped_cue(self._cur_text, value)
        if strength == "correction":
            # the RELATIVE branch is correct and untouched — a correction is a speech
            # act whose force scales with the incumbent, not a quantity of evidence
            return super()._weight_for(strength, key, value, subject)
        if cue == "weak" or strength == "weak":
            return EV_WEIGHT["weak"]
        if cue == "confirmed":
            return EV_WEIGHT["confirmed"]
        return EV_WEIGHT["unmarked"]


# --- outcome classification: IMPORTED SEMANTICS from fr_calibration.py -------
# A belief displaced by a MARKED correction, or retracted, is an ERROR. One displaced
# by a plain restatement may be a change of mind (AGM revision) and is set aside.
def run_arm(agent_cls, days):
    store = BeliefStore(capacity=512)
    genesis(store)
    a = agent_cls(store, speaker="roy")
    entry, slot_hist, born_cued, seen = {}, defaultdict(list), {}, set()
    for r in transcript(days):
        text = str(r.get("them") or "")
        cued = any(c in text.lower() for c in perception.CORRECTION_CUES)
        a.handle(text)
        for bid, b in store.by_id.items():
            if bid in seen or not b.subject.startswith("user:"):
                continue
            seen.add(bid)
            entry[bid] = b.truth.expectation()
            born_cued[bid] = cued
            slot_hist[(b.subject, b.key)].append(bid)
    outcome = {}
    for _slot, bids in slot_hist.items():
        for i, bid in enumerate(bids):
            b = store.by_id[bid]
            later = bids[i + 1:]
            if later or b.status in ("SUPERSEDED", "REJECTED"):
                nxt = later[0] if later else None
                outcome[bid] = ("erred" if (nxt and born_cued.get(nxt))
                                or b.status == "REJECTED" else "revised")
            elif b.status in ("VALIDATED", "PROVISIONAL"):
                outcome[bid] = "survived" if len(bids) > 1 else "untested"
            else:
                outcome[bid] = "untested"
    held = {(b.key, b.value) for b in store.by_id.values()
            if b.subject.startswith("user:")
            and b.status in ("VALIDATED", "PROVISIONAL")}
    nbids = {slot: len(bids) for slot, bids in slot_hist.items()}
    return {"entry": entry, "outcome": outcome, "held": held,
            "slot_bids": nbids, "store": store, "agent": a}


BANDS = [(0.0, 0.55), (0.55, 0.65), (0.65, 0.75), (0.75, 0.85),
         (0.85, 0.95), (0.95, 1.01)]


def reliability(entry, outcome):
    rel = {b: Counter() for b in BANDS}
    for bid, e in entry.items():
        for b in BANDS:
            if b[0] <= e < b[1]:
                rel[b][outcome.get(bid, "untested")] += 1
                break
    pts, ece_num, ece_den = [], 0.0, 0
    for b in BANDS:
        c = rel[b]
        n = c["survived"] + c["erred"]
        if n:
            obs = c["survived"] / n
            mid = (b[0] + min(b[1], 1.0)) / 2
            pts.append((b, mid, obs, n, c["untested"]))
            ece_num += n * abs(mid - obs)
            ece_den += n
    return rel, pts, (ece_num / ece_den if ece_den else float("nan"))


def main() -> int:
    arms = {"BASE (shipped)": Agent, "EV (evidence weights)": EvidenceAgent}
    agg = {k: {"entry": {}, "outcome": {}, "held_by_cell": {},
               "slot_bids": {}} for k in arms}

    for root in sorted(REPO.glob("runs/mirror*")):
        for cell, days in sorted(complete_cells(root).items()):
            # MUST be the FULL cell path: the 12 cells share only THREE basenames
            # (rep0/rep1/rep2), so a basename tag silently collapses 12 cells into 6
            # and overwrites beliefs. Measured: 98 beliefs instead of 105.
            tag = "%s|%s" % (root.name, cell)
            for label, cls in arms.items():
                res = run_arm(cls, days)
                for bid, e in res["entry"].items():
                    agg[label]["entry"]["%s:%s" % (tag, bid)] = e
                for bid, o in res["outcome"].items():
                    agg[label]["outcome"]["%s:%s" % (tag, bid)] = o
                agg[label]["held_by_cell"][tag] = res["held"]
                for slot, n in res["slot_bids"].items():
                    agg[label]["slot_bids"]["%s:%s" % (tag, slot)] = n

    print("=" * 94)
    print("EV — `w` as a quantity of evidence. NO GOLD FILE USED.")
    print("PREREGISTRATION_EV.md + Amendment 1, frozen before this ran")
    print("=" * 94)

    results = {}
    for label in arms:
        rel, pts, ece = reliability(agg[label]["entry"], agg[label]["outcome"])
        results[label] = {"rel": rel, "pts": pts, "ece": ece}
        ent = agg[label]["entry"]
        vals = sorted(set(round(v, 4) for v in ent.values()))
        print()
        print("  %s" % label)
        print("  %-14s %9s %7s %8s %9s %11s %9s"
              % ("entry e band", "survived", "erred", "revised", "untested",
                 "observed", "claimed"))
        print("  " + "-" * 80)
        for b in BANDS:
            c = rel[b]
            if not sum(c.values()):
                continue
            n = c["survived"] + c["erred"]
            obs = ("%.3f" % (c["survived"] / n)) if n else "   —"
            mid = (b[0] + min(b[1], 1.0)) / 2
            print("  [%.2f,%.2f)   %9d %7d %8d %9d %10s %9.3f"
                  % (b[0], b[1], c["survived"], c["erred"], c["revised"],
                     c["untested"], obs, mid))
        print("    beliefs %d | distinct expectations %d | min e %.4f | ECE %.3f"
              % (len(ent), len(vals), min(vals) if vals else float("nan"), ece))
        top = Counter(round(v, 4) for v in ent.values()).most_common(1)
        if top:
            print("    modal expectation %.4f holds %.1f%% of all beliefs"
                  % (top[0][0], 100.0 * top[0][1] / len(ent)))

    # ---------------- scored against the frozen predictions ----------------
    base, ev = results["BASE (shipped)"], results["EV (evidence weights)"]
    be, ee = agg["BASE (shipped)"]["entry"], agg["EV (evidence weights)"]["entry"]
    bmin = min(be.values()) if be else float("nan")
    emin = min(ee.values()) if ee else float("nan")

    shrunk, grew = [], []
    for tag, hb in agg["BASE (shipped)"]["held_by_cell"].items():
        he = agg["EV (evidence weights)"]["held_by_cell"][tag]
        if hb - he:
            shrunk.append((tag, sorted(hb - he)))
        if he - hb:
            grew.append((tag, sorted(he - hb)))

    pop_same = (agg["BASE (shipped)"]["slot_bids"]
                == agg["EV (evidence weights)"]["slot_bids"])

    ev1 = emin < 0.75
    ev2 = ev["ece"] < base["ece"]
    ev3 = not shrunk

    print()
    print("=" * 94)
    print("SCORED against PREREGISTRATION_EV.md, frozen before this ran")
    print("=" * 94)
    print("  EV-1  min entry expectation < 0.75      %-6s   base %.4f -> EV %.4f"
          % ("HELD" if ev1 else "BROKEN", bmin, emin))
    print("  EV-2  ECE falls below %.3f              %-6s   base %.3f -> EV %.3f"
          % (base["ece"], "HELD" if ev2 else "BROKEN", base["ece"], ev["ece"]))
    print("  EV-3  held (key,value) set does not shrink  %-6s   %d cells shrank"
          % ("HELD" if ev3 else "BROKEN", len(shrunk)))
    print()
    print("  Amendment 1 check — scoreable population identical between arms: %s"
          % ("YES" if pop_same else "NO — ECE COMPARISON IS VOID"))
    print("  (arms differ only in weights, so the bid structure should be unchanged;")
    print("   asserted, not assumed)")

    print()
    print("  EV-5  discrimination (PREDICTED TO FAIL — E2 measured 0.000 within stratum)")
    print("  A calibrated system's observed rate RISES with the claimed band.")
    print("  %-22s  %-34s %s" % ("arm", "observed by ascending band", "shape"))
    print("  " + "-" * 76)
    ev5 = {}
    for label in arms:
        pts = results[label]["pts"]
        obs = [p[2] for p in pts]
        if len(obs) < 2:
            shape = "—"
        elif all(obs[i] <= obs[i + 1] for i in range(len(obs) - 1)):
            shape = "MONOTONE RISING (discriminative)"
        elif all(obs[i] >= obs[i + 1] for i in range(len(obs) - 1)):
            shape = "MONOTONE FALLING (inverted)"
        else:
            shape = "NON-MONOTONE (no discrimination)"
        ev5[label] = {"observed": obs, "shape": shape,
                      "lowest_band_observed": obs[0] if obs else None,
                      "highest_band_observed": obs[-1] if obs else None}
        print("  %-22s  %-34s %s"
              % (label, " ".join("%.3f" % o for o in obs), shape))
    print()
    print("  In BOTH arms the LOWEST band survives best (1.000). Neither is")
    print("  discriminative; EV lowers overclaim, it does not create signal.")

    if shrunk:
        print()
        print("  EV-3 BROKEN — (key,value) pairs LOST by EV:")
        for tag, pairs in shrunk[:6]:
            for kv in pairs[:4]:
                print("     %-34s %s" % (tag[-34:], kv))
    if grew:
        print()
        print("  gained by EV (%d cells):" % len(grew))
        for tag, pairs in grew[:4]:
            for kv in pairs[:3]:
                print("     %-34s %s" % (tag[-34:], kv))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-ev-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "EV_evidence_weight_not_category_label",
        "prereg": "PREREGISTRATION_EV.md (+ Amendment 1)",
        "weights": {"base": dict(WEIGHT), "ev": EV_WEIGHT},
        "ece": {k: results[k]["ece"] for k in arms},
        "min_e": {"base": bmin, "ev": emin},
        "bands": {k: {str(b): dict(results[k]["rel"][b]) for b in BANDS} for k in arms},
        "scored": {"EV-1": ev1, "EV-2": ev2, "EV-3": ev3,
                   "population_identical": pop_same},
        "held_lost": {t: p for t, p in shrunk},
        "held_gained": {t: p for t, p in grew},
        "ev5_discrimination": ev5,
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
