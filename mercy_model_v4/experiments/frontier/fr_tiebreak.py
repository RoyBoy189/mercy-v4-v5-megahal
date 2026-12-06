"""TIEBREAK — is the tie real, or did the GAP instrument manufacture it?

Design frozen in PREREGISTRATION_TIEBREAK.md before this file existed and before any
strength-honouring number on this corpus had been computed.

    py -3 experiments/frontier/fr_tiebreak.py

ZERO metered calls; this module must never import urllib.request.
NO `src/` change; the tiebreak is delivered as a BeliefStore SUBCLASS (the WP3/CB5 device).

WHAT WENT WRONG IN THE PREVIOUS INSTRUMENT. `fr_gap.py:99-102` forces every observe through
`WEIGHT["confirmed"]`, discarding the `strength` the extractor recorded:

    confirmed 266    correction 66    weak 14        (62 of 78 questions carry a correction)

`WEIGHT["correction"]` is 6.0 against `confirmed` 3.0, so those 66 ops STRICTLY EXCEED the
incumbent and cannot tie. GAP's flat 0.000 distribution, its 19 stale winners and the
39% -> 87% recency simulation built on them are therefore at least partly an artifact of
flattening the label. S1 is the control that should have run first.

THIS TESTS ARBITRATION, NOT MERCY, exactly as GAP did: feeding ops bypasses the parser.
"""
from __future__ import annotations

import glob
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for _p in (REPO / "src", HERE):
    sys.path.insert(0, str(_p))

from mercy_v4 import genesis                                            # noqa: E402
from mercy_v4.agent import WEIGHT                                       # noqa: E402
from mercy_v4.beliefs import Belief, LIVE, PROVISIONAL, VALIDATED       # noqa: E402
from mercy_v4.store import BeliefStore                                  # noqa: E402
from mercy_v4.subject import SELF                                       # noqa: E402
from mercy_v4.transitions import (                                      # noqa: E402
    COMMIT_ACTIVE_NEW, CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, NO_WRITE,
    REMAIN_NEEDS_CHECK, RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE,
)
from mercy_v4.budget import boost                                       # noqa: E402
from mercy_v4.truth import Truth, revise                                # noqa: E402

from fr_gap import matches_gold, OPS, QS                                # noqa: E402
from fr_inquiry_outcome import turns                                    # noqa: E402

#: FROZEN. Float hygiene, not a tuned parameter: today's `_STOP` bug was `c/(1-c)`
#: returning 1.9999999999999998. Small enough that it can never override a real
#: evidence difference -- the smallest real gap in this corpus is ~1e-2.
TIE_EPS = 1e-9

#: Arm L corpora -- the two runs CONSOLIDATE used, 600 turns each.
LIVE_RUNS = ("fl-ask-20260920T121914Z", "fl-ask-20260920T141245Z")


# --------------------------------------------------------------------------- arms

class RecencyStore(BeliefStore):
    """`BeliefStore` with one change: on an EXACT expectation tie, the later
    `last_step` wins instead of the incumbent (sites 311/325) or dict insertion
    order (`_recompute`'s `max()`).

    All three sites, not two. `_recompute` runs from `_repair_actives`, retract
    cascades and forgetting, so leaving it alone lets a slot be re-decided by a
    different rule than the one that wrote it.
    """

    def _outranks(self, challenger_e: float, challenger_step: int,
                  incumbent: Belief) -> bool:
        d = challenger_e - incumbent.truth.expectation()
        if abs(d) > TIE_EPS:
            return d > 0                       # real evidence difference: unchanged
        return challenger_step > incumbent.last_step

    def _select_apply(self, key: str, value: str, incoming: Truth,
                      provenance: str = "input", subject: str = SELF) -> str:
        # Verbatim `BeliefStore._select_apply` with the two comparisons routed through
        # `_outranks`. Copied rather than wrapped so the diff is one line each and
        # readable against src/mercy_v4/store.py:295-333.
        active = self.active_for(key, subject)
        same = self.live_for_key_value(key, value, subject)

        if same is not None:
            same.truth = revise(same.truth, incoming)
            same.priority = boost(same.priority, same.truth.confidence)
            self._engage(same.bid, "revise")
            same.confirmations += 1
            same.last_step = self._step
            if same.status == VALIDATED:
                return NO_WRITE
            if active is None or self._outranks(              # <-- site 311
                    same.truth.expectation(), same.last_step, active):
                if active is not None:
                    if self.constitution.is_protected(active):
                        return self._hold_conflict(active, value, incoming)
                    active.status = "SUPERSEDED"
                    active.superseded_by = same.bid
                same.status = VALIDATED
                return RESOLVE_NEEDS_CHECK_TO_ACTIVE
            return REMAIN_NEEDS_CHECK

        if active is None:
            self._new_belief(key, value, incoming, VALIDATED, provenance, subject)
            return COMMIT_ACTIVE_NEW
        # the incoming belief does not exist yet, so its step is NOW
        if self._outranks(incoming.expectation(), self._step, active):    # <-- site 325
            if self.constitution.is_protected(active):
                return self._hold_conflict(active, value, incoming)
            winner = self._new_belief(key, value, incoming, VALIDATED, provenance, subject)
            active.status = "SUPERSEDED"
            active.superseded_by = winner.bid
            return SUPERSEDE_ACTIVE
        self._new_belief(key, value, incoming, PROVISIONAL, provenance, subject)
        return CREATE_NEEDS_CHECK_PRESERVE_ACTIVE

    def _recompute(self, key: str, subject: str = SELF) -> None:
        live = [b for b in self.by_id.values()
                if b.subject == subject and b.key == key and b.status in LIVE]
        if not live:
            return
        incumbent = next((b for b in live if b.status == VALIDATED), None)
        if self.constitution.is_protected_pair(key, subject) and incumbent is not None:
            winner = incumbent
        else:
            winner = live[0]                                   # <-- site 352
            for b in live[1:]:
                if self._outranks(b.truth.expectation(), b.last_step, winner):
                    winner = b
        for b in live:
            b.status = VALIDATED if b is winner else PROVISIONAL

    #: re-alias: the base class binds this to the BASE function object, which would
    #: silently bypass the override above.
    _recompute_key = _recompute


def make_store(recency: bool) -> BeliefStore:
    s = (RecencyStore if recency else BeliefStore)(capacity=512)
    genesis(s)
    return s


# --------------------------------------------------------------------------- S0-S3

def load_gold():
    gold = {}
    for line in QS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            gold[r["question_id"]] = r.get("answer", "")
    return gold


def population(gold):
    """The scored slots, determined by the INPUT OPS and therefore identical in every arm.

    THE FIRST VERSION OF THIS SCORER WAS WRONG and the error is worth keeping. It
    scored only slots that were still CONTESTED at end of replay -- i.e. that still
    held two LIVE beliefs. But a stronger update SUPERSEDES its rival out of LIVE, so
    the slot stops being contested precisely WHEN THE MECHANISM WORKS. Contested
    counts ran 74 -> 20 -> 1 -> 0 across the arms, and every "loss" the paired diff
    reported was a slot that had resolved cleanly and left the denominator.

    That is a denominator that moves with the intervention. The population below is
    fixed before any arm runs: every (question, key) where the ops supplied at least
    two distinct values AND at least one of those values matches gold.
    """
    pop = {}
    for line in OPS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        qid = row["question_id"]
        ans = gold.get(qid, "")
        seen = defaultdict(list)
        for o in (row.get("history_ops") or []):
            if o.get("op") != "observe" or not o.get("key"):
                continue
            v = str(o.get("value", ""))
            if v not in seen[str(o["key"])]:
                seen[str(o["key"])].append(v)
        for k, vs in seen.items():
            if len(vs) < 2:
                continue
            hits = [v for v in vs if matches_gold(v, ans)]
            if hits:
                pop[(qid, k)] = {"values": vs, "gold": hits, "answer": ans}
    return pop


def run_arm(pop, *, honour_strength: bool, recency: bool):
    """Score every slot in the FIXED population: is the final active value gold?"""
    counts = defaultdict(int)
    slots = {}
    for line in OPS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        qid = row["question_id"]
        s = make_store(recency)
        for o in (row.get("history_ops") or []):
            if o.get("op") != "observe" or not o.get("key"):
                continue
            w = WEIGHT[o.get("strength", "confirmed")] if honour_strength \
                else WEIGHT["confirmed"]
            s.observe(str(o["key"]), str(o.get("value", "")), w, subject="user:roy")
        byslot = defaultdict(list)
        for b in s.by_id.values():
            if b.subject == "user:roy" and b.status in LIVE:
                byslot[b.key].append(b)
        for (q, k), info in pop.items():
            if q != qid:
                continue
            bs = byslot.get(k, [])
            counts["scored"] += 1
            if len(bs) > 1:
                counts["still contested"] += 1
            win = next((b for b in bs if b.status == VALIDATED), None)
            ok = win is not None and matches_gold(win.value, info["answer"])
            counts["ACTIVE is gold" if ok else "ACTIVE is not gold"] += 1
            rest = sorted((b for b in bs if b is not win),
                          key=lambda b: -b.truth.expectation())
            slots[(q, k)] = {
                "qid": q, "key": k, "ok": ok,
                "winner": str(win.value) if win is not None else "<none>",
                "runner_up": str(rest[0].value) if rest else "",
                "gap": (win.truth.expectation() - rest[0].truth.expectation())
                       if (win is not None and rest) else float("nan"),
                "gold": info["gold"][0]}
    return counts, slots


def gap_replica(gold):
    """`fr_gap.py`'s ORIGINAL contested-only counts, reproduced exactly, so the harness
    identity check is against the metric that produced STATE_GAP.md's published split.
    Used for that check ONLY -- it is the metric whose denominator moves with the arm."""
    c = defaultdict(int)
    for line in OPS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        ans = gold.get(row["question_id"], "")
        s = make_store(False)
        for o in (row.get("history_ops") or []):
            if o.get("op") != "observe" or not o.get("key"):
                continue
            s.observe(str(o["key"]), str(o.get("value", "")),
                      WEIGHT["confirmed"], subject="user:roy")
        byslot = defaultdict(list)
        for b in s.by_id.values():
            if b.subject == "user:roy" and b.status in LIVE:
                byslot[b.key].append(b)
        for _k, bs in byslot.items():
            if len(bs) < 2:
                continue
            c["contested"] += 1
            bs.sort(key=lambda b: -b.truth.expectation())
            if not any(matches_gold(b.value, ans) for b in bs):
                c["no value matches gold"] += 1
            elif matches_gold(bs[0].value, ans):
                c["gold IS the winner"] += 1
            else:
                c["gold is a RUNNER-UP"] += 1
    return c


def table(name, counts):
    n = counts["scored"]
    print("  %-26s scored %3d   ACTIVE is gold %3d  (%3.0f%%)   still contested %3d"
          % (name, n, counts["ACTIVE is gold"],
             100.0 * counts["ACTIVE is gold"] / n if n else 0.0,
             counts["still contested"]))


def paired(a_slots, b_slots, a_name, b_name):
    """GAINED and LOST, always together, never a net. Same denominator both sides."""
    gained = sorted(k for k, v in b_slots.items() if v["ok"] and not a_slots[k]["ok"])
    lost = sorted(k for k, v in a_slots.items() if v["ok"] and not b_slots[k]["ok"])
    print("     %s -> %s   GAINED %d   LOST %d" % (a_name, b_name, len(gained), len(lost)))
    for q, k in gained[:12]:
        print("        + %-28s  %s -> %s" % (k[:28], a_slots[(q, k)]["winner"][:18],
                                             b_slots[(q, k)]["winner"][:18]))
    for q, k in lost[:12]:
        print("        - %-28s  %s -> %s" % (k[:28], a_slots[(q, k)]["winner"][:18],
                                             b_slots[(q, k)]["winner"][:18]))
    return gained, lost


# --------------------------------------------------------------------------- arm L

def arm_l():
    """Blast radius on live receipts. A COST measure: these runs carry no gold, and
    using later partner corrections as labels is the mistake that invalidated eta."""
    out = []
    for run in LIVE_RUNS:
        rows = []
        for p in sorted(glob.glob(str(HERE / "out" / run / "*.jsonl"))):
            rows.extend(turns(p))
        finals, acts = {}, {}
        for recency in (False, True):
            s = make_store(recency)
            seq = []
            for r in rows:
                o = r.get("ops") or {}
                if not isinstance(o, dict) or o.get("op") != "observe" or not o.get("key"):
                    continue
                w = WEIGHT.get(o.get("strength", "confirmed"), WEIGHT["confirmed"])
                act = s.observe(str(o["key"]), str(o.get("value", "")), w,
                                subject=str(o.get("subject", "user:roy")))
                seq.append(act if isinstance(act, str) else getattr(act, "act", str(act)))
            finals[recency] = {(b.subject, b.key): str(b.value)
                               for b in s.by_id.values() if b.status == VALIDATED}
            acts[recency] = seq
        base, rec = finals[False], finals[True]
        changed = sorted(k for k in set(base) | set(rec) if base.get(k) != rec.get(k))
        act_diff = sum(1 for x, y in zip(acts[False], acts[True]) if x != y)
        out.append((run, len(rows), len(base), changed, act_diff, base, rec))
    return out


# --------------------------------------------------------------------------- main

def main() -> int:
    if not OPS.exists():
        print("missing %s" % OPS)
        return 1
    gold = load_gold()

    print("=" * 78)
    print("TIEBREAK — PREREGISTRATION_TIEBREAK.md, frozen before this instrument and")
    print("before any strength-honouring number on this corpus was computed.")
    print("TIE_EPS = %g (frozen)   matching rule IMPORTED from fr_gap.matches_gold" % TIE_EPS)
    print("no src/ change: the tiebreak is a BeliefStore subclass")
    print("=" * 78)

    # -- verification 3: harness identity, printed FIRST and before any new number
    want = {"contested": 74, "gold IS the winner": 12, "gold is a RUNNER-UP": 19,
            "no value matches gold": 43}
    rep = gap_replica(gold)
    got = {k: rep[k] for k in want}
    print()
    print("  HARNESS IDENTITY — the fr_gap.py metric, reproduced exactly")
    print("     fr_gap published : %s" % want)
    print("     replica here     : %s" % got)
    if got != want:
        print()
        print("  ABORT — the replica does not reproduce the published split. Every arm is")
        print("  VOID until this is reconciled: the harness differs from the one that")
        print("  produced the numbers in STATE_GAP.md.")
        return 2
    print("     MATCH — the harness is the one that produced STATE_GAP.md")

    pop = population(gold)
    print()
    print("  POPULATION (fixed by the input ops, identical in every arm): %d slots" % len(pop))
    print("     every (question, key) where the ops supplied >=2 distinct values AND at")
    print("     least one observed value matches gold. See population.__doc__ for why the")
    print("     first version of this scorer -- contested-only -- was wrong.")

    arms = {}
    arms["S0 flat, no tiebreak"] = run_arm(pop, honour_strength=False, recency=False)
    arms["S1 strength, no tiebreak"] = run_arm(pop, honour_strength=True, recency=False)
    arms["S2 strength + tiebreak"] = run_arm(pop, honour_strength=True, recency=True)
    arms["S3 flat + tiebreak"] = run_arm(pop, honour_strength=False, recency=True)

    print()
    print("  arms (fixed denominator, matching rule imported from fr_gap):")
    for name, (c, _s) in arms.items():
        table(name, c)

    print()
    print("  paired changes (GAINED and LOST, never a net):")
    paired(arms["S0 flat, no tiebreak"][1], arms["S1 strength, no tiebreak"][1], "S0", "S1")
    paired(arms["S1 strength, no tiebreak"][1], arms["S2 strength + tiebreak"][1], "S1", "S2")
    paired(arms["S0 flat, no tiebreak"][1], arms["S3 flat + tiebreak"][1], "S0", "S3")

    # -- the residual: slots still wrong under the control
    s1c, s1s = arms["S1 strength, no tiebreak"]
    s2c, s2s = arms["S2 strength + tiebreak"]
    res_keys = {k for k, v in s1s.items() if not v["ok"]}
    res_fixed = sum(1 for k in res_keys if s2s[k]["ok"])

    print()
    print("  RESIDUAL — slots still wrong under the control S1: %d of %d"
          % (len(res_keys), len(pop)))
    print("     of those, fixed by the tiebreak (S2): %d" % res_fixed)
    print("     (NOT held-out: this corpus has been seen. Tuned-on-seen-data.)")

    print()
    print("  full per-slot table, S1 (the control) — read it, do not trust the rate:")
    print("     %-3s %-28s %-20s %-20s %-20s" % ("ok", "key", "ACTIVE", "runner-up", "gold"))
    for k in sorted(s1s, key=lambda x: (s1s[x]["ok"], x[1])):
        s = s1s[k]
        print("     %-3s %-28s %-20s %-20s %-20s"
              % ("OK" if s["ok"] else "..", s["key"][:28], s["winner"][:20],
                 s["runner_up"][:20], s["gold"][:20]))

    n0, n1, n2, n3 = (arms[k][0]["ACTIVE is gold"] for k in arms)
    N = len(pop)
    print()
    print("=" * 78)
    print("  T1  strength alone beats the flat arm   %s   (S1 %d vs S0 %d of %d)"
          % ("HELD  " if n1 > n0 else "BROKEN", n1, n0, N))
    print("  T2  residual >= 8 slots under S1        %s   (%d)"
          % ("HELD  " if len(res_keys) >= 8 else "BROKEN", len(res_keys)))
    print("  T3  S2 >= S1, and > on the residual     %s   (S2 %d vs S1 %d; residual +%d)"
          % ("HELD  " if n2 >= n1 and res_fixed > 0 else "BROKEN", n2, n1, res_fixed))
    print()
    print("  T4 was PREDICTED TO FAIL: that the 87%% headline survives the control.")
    print("     S3 flat+tiebreak (the published simulation) = %d/%d  (%.0f%%)"
          % (n3, N, 100.0 * n3 / N))
    print("     S1 strength, NO mechanism at all            = %d/%d  (%.0f%%)"
          % (n1, N, 100.0 * n1 / N))
    print("     If S1 alone matches or beats S3, recency is solving a defect the")
    print("     instrument manufactured, and STATE_GAP.md needs a correction filed.")

    # -- arm L
    print()
    print("=" * 78)
    print("  ARM L — blast radius on live receipts. A COST measure: no gold on these")
    print("  runs, and later partner corrections are not labels (that invalidated eta).")
    for run, nrows, nslots, changed, act_diff, base, rec in arm_l():
        print()
        print("     %s  (%d turns, %d active slots)" % (run, nrows, nslots))
        print("        active slots CHANGED by the tiebreak : %d" % len(changed))
        print("        observe acts that differ             : %d" % act_diff)
        for k in changed[:20]:
            print("           %-28s %-20s -> %s"
                  % (k[1][:28], str(base.get(k, "-"))[:20], str(rec.get(k, "-"))[:20]))
    print()
    print("  T5 counter-prediction: recency promotes JUNK faster on Mercy's own intake,")
    print("     where `cat`/`dog`/`log` are values used as keys. A large L is a reason")
    print("     NOT to ship even if T3 holds.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
