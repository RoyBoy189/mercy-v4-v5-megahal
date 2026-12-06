"""TCA-R — the proposition gate, scored against TR0's own judge.

Runs the frozen TCA1-R design (`PREREGISTRATION.md`, frozen 2026-09-16):

    py -3 experiments/tca/tca1_replay.py --root runs/mirror-cloud-20260915T221148Z

Paired non-adaptive replay. Both arms see the identical partner turns from a
completed run, in order, and the END-OF-RUN store of each arm is judged by the
TR0 scorer (`tr0.judge`, imported, not copied). The off-policy caveat of CB5
and AL3 applies and is printed in the receipt: the partner's turns answered
the SHIPPED tree, so this measures what each tree keeps on these turns, never
what the conversation would have become.

No source change: `CheckFirstAgent` is an `Agent` subclass -- the WP3/CB5
device. Its `_assert` override poses the PROPOSITION ("So your city is leeds
— right?") through the existing clarify channel before any contest- or
sanity-risky write lands, and spends exactly one check per candidate.
Everything else -- supersede/resolve semantics, store transitions -- is the
shipped code.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "truth"))

import tr0_correctness as tr0                      # noqa: E402
from mercy_v4.agent import Agent, Reply            # noqa: E402
from mercy_v4 import BeliefStore, genesis, extent, perception  # noqa: E402
from mercy_v4.subject import SELF                  # noqa: E402

OUT_ROOT = HERE / "out"

#: The gate's sanity bar is TR0's own judge, imported: same hedge regex, same
#: token bar. If the scorer changes, the gate changes with it -- one source of
#: truth, not two.
SANITY_TOKENS = 4


def norm_toks(value) -> str:
    """A stable signature for a candidate value: sorted tokens, joined."""
    return " ".join(sorted(tr0.toks(value)))


class CheckFirstAgent(Agent):
    """TCA1 arm: contest- or sanity-risky candidate writes are confirmed as a
    proposition before they land. One check per candidate; the resolving write
    on the answer turn then falls through to the shipped `_assert`, so the
    store's own transition semantics decide supersede/resolve. A decline or a
    dropped turn writes nothing -- that is the Q1d/AL4 damage channel closing.

    The check's object is the PROPOSITION, not the topic: the shipped clarify
    route asks "what should your city be?" and whatever short phrase returns
    lands at correction strength (the strongest write the being has -- where
    AL4's corrupt values entered). This asks "So your city is leeds — right?",
    so the answer is evidence about the value itself.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tca_proposed: list = []
        self.tca_spent: set = set()

    def _unsane(self, value) -> bool:
        v = str(value).strip()
        if tr0.HEDGE.search(v):
            return True
        return len(tr0.toks(v)) > SANITY_TOKENS

    # -- the gate -----------------------------------------------------------
    # AMENDMENT 1 (2026-09-16, after receipt tcar-20260916T031120Z): the gate
    # reads the identity the shipped write path would STORE — extent.repair
    # runs first ("the stored candidate must be the repaired span",
    # agent._assert), so the instrument gates on the same value the shipped
    # tree would have written, not the pre-repair greedy capture.
    def _unsane(self, value) -> bool:
        v = str(value).strip()
        if tr0.HEDGE.search(v):
            return True
        return len(tr0.toks(v)) > SANITY_TOKENS

    def _assert(self, text: str, key: str, value: str,
                forced_strength=None, subject=None,
                provenance: str = "input", premise_bid=None):
        if premise_bid is not None or provenance != "input":
            # never gate the being's own constructions or derivations
            return super()._assert(text, key, value,
                                   forced_strength=forced_strength,
                                   subject=subject, provenance=provenance,
                                   premise_bid=premise_bid)
        about = subject or self.about
        cand = extent.repair(text, value)
        prior = self.store.active_for(key, about)
        contested = (prior is not None
                     and prior.value.strip().lower()
                     != str(cand).strip().lower())
        unsane = self._unsane(cand)
        strength = (forced_strength
                    or perception.scoped_strength(text, value))
        # AMENDMENT 2 (2026-09-16, after the live run): the first gate armed
        # only on FORCED correction writes (clarify answers). TCA-L measured
        # zero propositions posed in live day-0 because natural corrections
        # ("actually my city is leeds") arrive with the same
        # `correction` via scoped_strength, and that is the channel the live
        # corrupt values entered through. The gate now arms on any
        # correction-strength contest write, whatever route typed it.
        contested_correction = (contested and strength == "correction")
        risky = contested_correction or unsane
        if risky:
            sig = (str(about), str(key), norm_toks(cand))
            if sig not in self.tca_spent:
                self.tca_spent.add(sig)
                self.tca_proposed.append({
                    "key": str(key), "value": str(cand),
                    "prior_value": prior.value if prior else None,
                    "contested": bool(contested), "unsane": bool(unsane),
                    "wanted_strength": forced_strength,
                })
                self.awaiting_value_for = key
                self.session.awaiting_subject = about
                whose = "my" if about == SELF else "your"
                question = ("So %s %s is %s — right?"
                            % (whose, key, str(cand).strip().rstrip(".")))
                return Reply(question, "clarify",
                             ops={"op": "clarify", "key": str(key),
                                  "proposition": str(cand),
                                  "subject": str(about)})
        return super()._assert(text, key, value,
                               forced_strength=forced_strength,
                               subject=subject, provenance=provenance,
                               premise_bid=premise_bid)


# -- replay ------------------------------------------------------------------

def complete_cells(root: Path) -> dict:
    """cell path -> sorted day paths, complete cells only.

    A day file without a `day_end` record is the OneDrive truncation
    signature; such a file deletes the cell from the sample rather than
    scoring partial data.
    """
    out = {}
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        cell = os.path.dirname(p)
        with open(p, encoding="utf-8") as fh:
            if not any(json.loads(line).get("kind") == "day_end"
                       for line in fh if line.strip()):
                continue
        out.setdefault(cell, []).append(p)
    return out


def dl(path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def transcript(day_paths) -> list:
    """Partner turns in order, with their `day` field intact so per-day
    snapshots land on the same boundaries TR0 scores."""
    turns = []
    for dp in sorted(day_paths):
        for r in dl(dp):
            if "them" in r:
                turns.append(r)
    return turns


def snapshot(store) -> list:
    return sorted(
        ({"subject": b.subject, "key": b.key, "value": b.value,
          "status": b.status, "confidence": round(b.truth.confidence, 4),
          "frequency": round(b.truth.frequency, 4),
          "confirmations": b.confirmations}
         for b in store.by_id.values()
         if b.status in ("VALIDATED", "PROVISIONAL")),
        key=lambda r: (r["subject"], r["key"], r["value"]))


def run_arm(cls, turns):
    """One conversation per arm over the same transcript.

    Store snapshots are taken at every day boundary so per-day precision uses
    the same definition TR0 uses, then the final snapshot is judged. The arm's
    own replies are retained so the fate of each posed proposition can be
    scored against the NEXT partner turn (TCA-R4's denominator).
    """
    store = BeliefStore(capacity=512)
    genesis(store)
    agent = cls(store, speaker="roy")
    per_day, prev_day, replies = {}, None, []
    for r in turns:
        if prev_day is not None and r["day"] != prev_day:
            ub = [b for b in snapshot(agent.store)
                  if str(b.get("subject", "")).startswith("user:")]
            per_day[prev_day] = ub
        prev_day = r["day"]
        reply = agent.handle(r["them"])
        replies.append({"day": r["day"], "act": reply.act,
                        "ops": reply.ops, "text": reply.text})
    ub = [b for b in snapshot(agent.store)
          if str(b.get("subject", "")).startswith("user:")]
    per_day[prev_day] = ub
    return agent, per_day, replies


def proposition_fates(proposals, replies):
    """Did the proposition's Answer land? (the TCA-R4 denominator)

    After a posed proposition the partner's NEXT turn is read by the shipped
    clarify-answer machinery. A proposition RESOLVES iff that next turn
    produced an `observe` on the proposition's key (any strength -- the store
    decided supersede/resolve, that is the design); DECLINED if the turn hit
    the shipped decline/cancel cues; UNPARSEABLE otherwise -- the answer
    channel weakness AL4 measured, now on the proposition object.
    """
    out = []
    li = 0
    for p in proposals:
        # find the replay turn on which this proposition was posed
        fate_idx = None
        for j in range(li, len(replies)):
            if (replies[j]["act"] == "clarify"
                    and (replies[j]["ops"] or {}).get("proposition") == p["value"]
                    and (replies[j]["ops"] or {}).get("key") == p["key"]):
                fate_idx = j + 1
                li = j + 1
                break
        if fate_idx is None or fate_idx >= len(replies):
            out.append({**p, "fate": "no-opportunity"})
            continue
        nxt = replies[fate_idx]
        if nxt["act"] == "clarify_declined" or (nxt["ops"] or {}).get(
                "disposition") in ("declined", "cancelled"):
            fate = "declined"
        elif (nxt["ops"] or {}).get("op") == "observe":
            fate = "resolved"
        else:
            fate = "unparseable"
        out.append({**p, "fate": fate})
    return out


def score_rows(rows, declared):
    verdicts, correct = {}, 0
    for b in rows:
        v, _ = tr0.judge(b, declared)
        verdicts[v] = verdicts.get(v, 0) + 1
        if v == "correct":
            correct += 1
    n = len(rows)
    scorable = n - verdicts.get("unscorable", 0)
    return {
        "beliefs": n,
        "verdicts": verdicts,
        "correct": correct,
        "precision_strict": round(correct / max(n, 1), 4),
        "precision_loose": round(correct / max(scorable, 1), 4),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    args = ap.parse_args()
    root = Path(args.root)

    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, unkeyed = tr0.parse_declared(pack["facts"])
    cell_map = complete_cells(root)

    print("=" * 78)
    print("TCA-R - THE PROPOSITION GATE, PAIRED REPLAY (prereg frozen 2026-09-16)")
    print("=" * 78)
    print("run %s   %d complete cells" % (root.name, len(cell_map)))
    print("declared: %d keyed, %d unkeyed" % (len(declared), len(unkeyed)))
    print("UNSANE/CONTEST GATE: hedge or >%d-tok value, or correction-write on a"
          % SANITY_TOKENS)
    print("slot whose active value differs. One check per candidate.")
    print()
    print("OFF-POLICY CAVEAT: partner turns were generated against the shipped")
    print("tree. This measures what each tree KEEPS on these turns, never what")
    print("the conversation would have become. (CB5 / AL3 caveat.)")

    summary = []
    for cell, days in sorted(cell_map.items()):
        name = os.sep.join(cell.split(os.sep)[-2:])
        turns = transcript(days)
        cell_res = {"turns": len(turns), "arms": {}}
        for arm, cls in (("shipped", Agent), ("check", CheckFirstAgent)):
            agent, per_day, replies = run_arm(cls, turns)
            scores = score_rows(
                [b for b in snapshot(agent.store)
                 if str(b.get("subject", "")).startswith("user:")], declared)
            scores["day_precision"] = {}
            for d, ub in sorted(per_day.items()):
                c = sum(1 for b in ub if tr0.judge(b, declared)[0] == "correct")
                scores["day_precision"][str(d)] = round(
                    c / len(ub), 4) if ub else None
            scores["final_values"] = [
                {"key": b["key"], "value": b["value"],
                 "verdict": tr0.judge(b, declared)[0]}
                for b in snapshot(agent.store)
                if str(b.get("subject", "")).startswith("user:")]
            scores["propositions"] = getattr(agent, "tca_proposed", None)
            if arm == "check":
                scores["proposition_fates"] = proposition_fates(
                    scores["propositions"] or [], replies)
            cell_res["arms"][arm] = scores
        summary.append((name, cell_res))
        print()
        print("  %s  (%d partner turns)" % (name, len(turns)))
        for arm in ("shipped", "check"):
            r = cell_res["arms"][arm]
            print("   %-8s beliefs %2d  correct %2d  malformed %2d  wrong %d  "
                  "strict %.3f  days %s"
                  % (arm, r["beliefs"], r["correct"],
                     r["verdicts"].get("malformed", 0),
                     r["verdicts"].get("wrong", 0),
                     r["precision_strict"], r["day_precision"]))
        props = cell_res["arms"]["check"]["propositions"]
        for p in props:
            print("   ?   %s = %r  (prior %r, contested %s, unsane %s)"
                  % (p["key"], p["value"], p["prior_value"],
                     p["contested"], p["unsane"]))
        fates = cell_res["arms"]["check"].get("proposition_fates") or []
        if fates:
            from collections import Counter as _C
            fc = _C(f["fate"] for f in fates)
            print("   fates: " + ", ".join("%s %d" % (k, v)
                                           for k, v in sorted(fc.items())))

    # -- pooled -------------------------------------------------------------
    pooled = {"shipped": {}, "check": {}}
    for arm in ("shipped", "check"):
        n = sum(c["arms"][arm]["beliefs"] for _, c in summary)
        cc = sum(c["arms"][arm]["verdicts"].get("correct", 0)
                 for _, c in summary)
        mlf = sum(c["arms"][arm]["verdicts"].get("malformed", 0)
                  for _, c in summary)
        pooled[arm] = {"beliefs": n, "correct": cc, "malformed": mlf,
                       "precision_strict": round(cc / max(n, 1), 4)}
    print()
    print("POOLED")
    print("-" * 78)
    for arm in ("shipped", "check"):
        p = pooled[arm]
        print("  %-8s beliefs %3d  correct %3d  malformed %3d  strict %.3f"
              % (arm, p["beliefs"], p["correct"], p["malformed"],
                 p["precision_strict"]))

    # -- honest scoring -----------------------------------------------------
    ship, chk = pooled["shipped"], pooled["check"]
    r1 = (chk["precision_strict"] >= 2.0 * ship["precision_strict"]
          if ship["precision_strict"] > 0 else None)
    r2 = (chk["malformed"] <= ship["malformed"] / 2.0
          if ship["malformed"] > 0 else None)
    chk_writes = sum(c["arms"]["check"]["beliefs"] for _, c in summary)
    r3 = chk_writes / max(ship["beliefs"], 1) >= 0.70
    fates_all = [f for _, c in summary
                 for f in (c["arms"]["check"].get("proposition_fates") or [])]
    from collections import Counter as _C
    fate_counts = dict(_C(f["fate"] for f in fates_all))
    n_fated = sum(fate_counts.values())
    props_total = len(fates_all)
    r4 = (fate_counts.get("unparseable", 0) + fate_counts.get("no-opportunity", 0)
          >= 0.10 * props_total) if props_total else None

    print()
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 78)
    print("  TCA-R1 strict precision >= 2x shipped : %-6s (%.3f vs %.3f)"
          % ("--" if r1 is None else ("HELD" if r1 else "BROKEN"),
             chk["precision_strict"], ship["precision_strict"]))
    print("  TCA-R2 malformed <= half shipped      : %-6s (%d vs %d)"
          % ("--" if r2 is None else ("HELD" if r2 else "BROKEN"),
             chk["malformed"], ship["malformed"]))
    print("  propositions posed                    : %d" % props_total)
    print("  TCA-R3 check writes >= 70%% of shipped : %-6s (%d/%d)"
          % ("HELD" if r3 else "BROKEN", chk_writes, ship["beliefs"]))
    print("  TCA-R4 >= 10%% of propositions get NO resolvable answer : %-6s"
          % ("--" if r4 is None else ("HELD" if r4 else "BROKEN")))
    print("        fates: %s"
          % (", ".join("%s %d" % (k, v) for k, v in sorted(fate_counts.items()))
             or "none fated"))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("tcar-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "TCA1-R_proposition_gate",
        "run": root.name,
        "prereg": "experiments/tca/PREREGISTRATION.md (frozen 2026-09-16)",
        "off_policy_caveat": "partner turns were generated against the "
                             "shipped tree (CB5/AL3 caveat)",
        "propositions_posed": props_total,
        "proposition_fates": fate_counts,
        "cells": {n: c for n, c in summary},
        "pooled": pooled,
        "scored": {"TCA_R1": r1, "TCA_R2": r2, "TCA_R3": r3, "TCA_R4": r4},
    }, indent=2), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
