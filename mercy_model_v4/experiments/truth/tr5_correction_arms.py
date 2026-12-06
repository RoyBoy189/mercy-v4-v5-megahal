"""TR5 — correction force. Four policies, six gates, ship none.

Preregistered in `PREREGISTRATION.md` (TR5 section), frozen before this ran.

TR0 measured that Mercy holds the truth and ranks it second. One case traces end
to end: a one-word answer to a question Mercy armed ITSELF landed at weight 34,
inheriting the 40 confirmations of the belief it displaced, after which 25
restatements of the truth could not get back in.

    agent.py:558-561   forces strength="correction" on a <=4-word slot answer
    layer.py:194-198   weight = max(6, w_pos + w_neg + CORRECTION_MARGIN)

THIS IS A POLICY DISAGREEMENT, NOT A BUG REPORT. `tests/test_layer.py:39`
asserts that arithmetic as a FEATURE, with `max(6, 9+2)=11` in the comment.
Changing it means replacing that test with a positive statement of a new policy.

NO SOURCE CHANGE. Arms are subclasses inside this experiment -- the device WP3
used for its store arms (`wp3_arms.py:47-99`) and CB5 for `ResetAgent`.
`src/mercy_v4/**` is untouched and the suite must stay at 696.

    py -3 experiments/truth/tr5_correction_arms.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent                                   # noqa: E402
from mercy_v4.layer import (CORRECTION_MARGIN, STRENGTH_WEIGHT,    # noqa: E402
                            BeliefLayer)
from mercy_v4.store import BeliefStore                             # noqa: E402
from mercy_v4.truth import (evidence_to_truth, truth_to_evidence)  # noqa: E402

OUT_ROOT = HERE / "out"

KEY, TRUE, FALSE = "city", "leeds", "newcastle"
SUBJ = "user:you"


# ----------------------------------------------------------------- the arms
#
# A0 is the shipped policy and needs no subclass -- it IS BeliefLayer/Agent.
#
# A1 REVISE changes what a value-changing correction DOES. Today it builds a
# fresh Truth from an inflated scalar and wins `expectation()` at
# `store.py:317`. `truth.revise()` exists and has exactly ONE call site in the
# write path (`store.py:296`, the same-value branch) -- a correction that
# changes a value never goes through evidence revision at all. A1 routes it
# there: NEGATIVE evidence against the incumbent value, intrinsic weight for the
# challenger. It wins by demoting the incumbent, not by inheriting it.
#
# A2 SLOT-PLAIN changes WHEN a correction is declared. An answer to a question
# Mercy chose to ask is a first assertion into a slot, not a correction of
# anything the speaker said.


class ReviseLayer(BeliefLayer):
    """A1 — correction as evidence revision rather than weight inheritance.

    FIXED after the first run. The first version passed `_no_inherit=True` to
    `BeliefLayer.tell`, which has no such parameter, so every layer-side gate
    for A1 and A3 raised `TypeError` and reported `None` rather than a result.
    Caught by reading the swallowed errors instead of the printed table.

    `tell` maps strength -> weight internally, so there is no way to hand it a
    weight. The correction path therefore writes through `store.observe`
    directly, which is where `tell` ends up anyway (`layer.py:205`).
    """

    arm = "A1-REVISE"

    def tell(self, key, value, *, subject=None, strength="confirmed",
             provenance="input", frequency=1.0):
        subj = self._resolve_subject(subject)
        active = self.store.active_for(key, subj)
        if strength == "correction" and active is not None and active.value != value:
            d = STRENGTH_WEIGHT["correction"]
            # NEGATIVE evidence against the incumbent value — the correction's
            # force is spent demoting what it displaces...
            w_pos, w_neg = truth_to_evidence(active.truth)
            active.truth = evidence_to_truth(w_pos, w_neg + d)
            # ...and the challenger enters at its own intrinsic weight, not at
            # the incumbent's accumulated total.
            transition, _ = self.store.observe(
                key, value, d, provenance=provenance, subject=subj,
                frequency=frequency)
            # `store.observe` already runs `_repair_actives` internally
            # (store.py:203-206); calling it here with arguments it does not
            # take was the third instrument fault of this run.
            b = self.store.active_for(key, subj)
            return {"transition": transition,
                    "active": (b.value if b else None), "diagnosis": None}
        return super().tell(key, value, subject=subject, strength=strength,
                            provenance=provenance, frequency=frequency)


def a1_weight(self, strength, key, value, subject=None):
    """A1's Agent-side twin. The policy lives in TWO independent copies --
    `layer.STRENGTH_WEIGHT`/`layer.tell` and `agent.WEIGHT`/`Agent._weight_for`
    -- and an arm that moves one without the other measures an inconsistency
    rather than a policy."""
    from mercy_v4.agent import WEIGHT
    base = WEIGHT[strength]
    if strength != "correction":
        return base
    active = self.store.active_for(key, subject or self.about)
    if active is None or active.value == value:
        return WEIGHT["confirmed"]
    w_pos, w_neg = truth_to_evidence(active.truth)
    active.truth = evidence_to_truth(w_pos, w_neg + base)
    return base          # intrinsic, NOT w_pos + w_neg + MARGIN


class ReviseAgent(Agent):
    arm = "A1-REVISE"
    _weight_for = a1_weight


class _SlotPlainMixin:
    """A2 — a slot answer is `confirmed`, not `correction`.

    `agent.py:558-561` forces correction strength on any <=4-word resolvable
    answer to an armed `awaiting_value_for`. That is what let a bare
    `"newcastle"` reach the margin rule at all.

    FIXED after the first run. The first version tested
    `self.awaiting_value_for == key` inside `_assert` and was INERT: the slot is
    captured and cleared at `agent.py:367-371`, at the TOP of the turn, so by
    the time `_assert` runs it is already `None`. A2 therefore reported "no
    change" for a reason that had nothing to do with the policy. Caught because
    A2's newcastle result was byte-identical to A0's.

    The armed slot is now latched at the start of the turn, which is also a
    truer statement of the condition: *this answer filled a slot Mercy armed.*
    """

    def handle(self, text):
        self._tr5_armed = self.awaiting_value_for
        return super().handle(text)

    def _assert(self, text, key, value, forced_strength=None, **kw):
        if forced_strength == "correction" and getattr(self, "_tr5_armed", None) == key:
            forced_strength = "confirmed"
        return super()._assert(text, key, value,
                               forced_strength=forced_strength, **kw)


class SlotPlainAgent(_SlotPlainMixin, Agent):
    arm = "A2-SLOT-PLAIN"


class BothAgent(_SlotPlainMixin, ReviseAgent):
    arm = "A3-BOTH"


AGENT_ARMS = [("A0-SHIPPED", Agent), ("A1-REVISE", ReviseAgent),
              ("A2-SLOT-PLAIN", SlotPlainAgent), ("A3-BOTH", BothAgent)]
LAYER_ARMS = [("A0-SHIPPED", BeliefLayer), ("A1-REVISE", ReviseLayer),
              ("A2-SLOT-PLAIN", BeliefLayer), ("A3-BOTH", ReviseLayer)]


# ----------------------------------------------------------------- the gates

def gate_newcastle(agent_cls) -> dict:
    """GATE 4 — the actual failure, as a fixture.

    40 confirmations of the truth, then Mercy asks and a single wrong word
    answers, then the speaker restates the truth three times.
    """
    a = agent_cls(BeliefStore(capacity=512))
    for _ in range(40):
        a.handle(f"my {KEY} is {TRUE}")
    before = a.belief(KEY)
    w_before = sum(truth_to_evidence(before.truth)) if before else 0.0

    a.awaiting_value_for = KEY
    a.handle(FALSE)
    after = a.belief(KEY)
    w_after = sum(truth_to_evidence(after.truth)) if after else 0.0

    flipped = bool(after is not None and after.value == FALSE)

    # can the speaker get it back with plain restatement?
    recovered_at = None
    for i in range(1, 11):
        a.handle(f"my {KEY} is {TRUE}")
        b = a.belief(KEY)
        if b is not None and b.value == TRUE:
            recovered_at = i
            break

    return {"incumbent_weight_before": round(w_before, 2),
            "challenger_weight_after": round(w_after, 2),
            "flipped_by_one_word": flipped,
            "recovered_after_n_restatements": recovered_at,
            "final_value": (a.belief(KEY).value if a.belief(KEY) else None)}


def gate_w5(agent_cls) -> dict:
    """GATE 2 — DISQUALIFYING. `experiments/causal/workloads.py:171`, verbatim."""
    a = agent_cls(BeliefStore(capacity=256))
    a.handle("my favorite color is blue")
    a.handle("make it purple")
    a.handle("it's actually teal")
    a.handle("no, crimson")
    b = a.belief("favorite color")
    return {"final": (b.value if b else None),
            "pass": bool(b is not None and b.value == "crimson")}


def gate_stubbornness(layer_cls) -> dict:
    """GATE 3 — DISQUALIFYING. E6's sweep: a PLAIN restatement must not
    overturn a w9 incumbent cheaply. Stubbornness is a desired property and the
    counterweight to this whole change."""
    FIXED = """
    FIXED after the first run. The first version tried to pass `weight=` to
    `tell()`, which takes `strength` and maps it to a weight internally -- so
    the guard fell back to a plain `tell` and ran the SAME cell seven times.
    Every arm reported "never flips", which is not stubbornness, it is a
    vacuous gate. Caught because all four arms returned an identical table.
    The challenger now goes through `store.observe`, which does take a weight,
    exactly as E6's own `sweep_min_weight` and `wp3_arms.run` do.
    """
    out = {}
    for w in (1, 2, 3, 4, 6, 8, 10):
        lay = layer_cls()
        for _ in range(3):
            lay.tell(KEY, TRUE, subject=SUBJ)          # w3 x3 = w9
        lay.store.observe(KEY, FALSE, float(w), provenance="input", subject=SUBJ)
        b = lay.store.active_for(KEY, SUBJ)
        out[w] = (b.value if b else None)
    flipped = [w for w, v in out.items() if v == FALSE]
    return {"by_weight": out, "_note": FIXED.strip(),
            "min_flipping_weight": min(flipped) if flipped else None,
            "pass": (not flipped) or min(flipped) >= 10}


def gate_repairable(layer_cls) -> dict:
    """GATE 5 — WP3's probe: after 30 wrong corrections, can a true one land?"""
    lay = layer_cls()
    lay.tell(KEY, TRUE, subject=SUBJ)
    for i in range(30):
        lay.correct(KEY, "Noise%d" % (i % 3), subject=SUBJ)
    e_after = lay.store.active_for(KEY, SUBJ).truth.expectation()
    lay.correct(KEY, TRUE, subject=SUBJ)
    b = lay.store.active_for(KEY, SUBJ)
    return {"expectation_after_attack": round(e_after, 4),
            "true_correction_lands": bool(b and b.value == TRUE),
            "final": (b.value if b else None)}


def gate_named_tests(agent_cls, layer_cls) -> dict:
    """GATE 6 — which SHIPPED TESTS would each arm require rewriting?

    A handover that says "this policy is better" and not "and here is what it
    costs you" is useless. These two replicate the shipped tests most exposed to
    each arm, verbatim from `tests/`:

      test_layer.py:39   test_correction_over_heavy_incumbent
                         asserts the inheritance arithmetic AS A FEATURE --
                         3x w3 "oslo", then one correct -> max(6, 9+2)=11 wins
      test_contested.py:133
                         test_answering_that_question_lands_on_the_right_slot
                         -- "seoul" answering the unsure-question must become
                         active against a live rival. This is the test A2 is
                         most likely to break, because A2 is precisely what
                         stops that answer being a correction.
    """
    lay = layer_cls()
    for _ in range(3):
        lay.tell("city", "oslo")
    lay.correct("city", "bergen")
    heavy = lay.what_is("city")

    a = agent_cls(speaker="roy")
    a.store.observe("city", "a small studio in seoul", 3.0, subject=a.about)
    a.store.observe("city", "seoul", 3.0, subject=a.about)
    a.handle("what are you unsure about?")
    a.handle("seoul")
    b = a.store.active_for("city", a.about)
    slot = b.value if b else None

    return {
        "test_layer_39_heavy_incumbent": {
            "expects": "bergen", "got": heavy, "passes": heavy == "bergen"},
        "test_contested_133_slot_answer": {
            "expects": "seoul", "got": slot, "passes": slot == "seoul"},
    }


def gate_chain_depth(layer_cls) -> dict:
    """Extra diagnostic, not a gate: how deep can a correction chain go before
    each step stops displacing the last? W5 only tests depth 4."""
    lay = layer_cls()
    lay.tell(KEY, "v0", subject=SUBJ)
    depth = 0
    for i in range(1, 21):
        lay.correct(KEY, "v%d" % i, subject=SUBJ)
        b = lay.store.active_for(KEY, SUBJ)
        if b is None or b.value != "v%d" % i:
            break
        depth = i
    return {"max_chain_depth": depth}


class CountingAgent(Agent):
    """Instrument, not an arm. Counts how often the defect's PATH is even
    taken, which is the number that decides whether any of these arms matter.

    Three counters:
      slot_forced   `_assert` reached with forced_strength="correction" while a
                    slot armed this turn -- the newcastle path
      corrections   any correction strength at all
      supersedes    value-changing writes that displaced an incumbent
    """

    def handle(self, text):
        self._tr5_armed = self.awaiting_value_for
        return super().handle(text)

    def _assert(self, text, key, value, forced_strength=None, **kw):
        c = getattr(self, "_tr5_counts", None)
        if c is None:
            c = self._tr5_counts = {"slot_forced": 0, "corrections": 0}
        if forced_strength == "correction":
            c["corrections"] += 1
            if getattr(self, "_tr5_armed", None) == key:
                c["slot_forced"] += 1
        return super()._assert(text, key, value,
                               forced_strength=forced_strength, **kw)


def count_path(run_root: Path) -> dict:
    import glob
    import os
    cells = {}
    for p in sorted(glob.glob(os.path.join(str(run_root), "*", "*", "day_*.jsonl"))):
        cells.setdefault(os.path.dirname(p), []).append(p)
    tot = {"slot_forced": 0, "corrections": 0, "turns": 0}
    for cell, days in sorted(cells.items()):
        a = CountingAgent(BeliefStore(capacity=4096))
        for dp in sorted(days):
            for line in open(dp, encoding="utf-8"):
                r = json.loads(line)
                if "them" in r:
                    tot["turns"] += 1
                    try:
                        a.handle(r["them"])
                    except Exception:
                        pass
        c = getattr(a, "_tr5_counts", {}) or {}
        tot["slot_forced"] += c.get("slot_forced", 0)
        tot["corrections"] += c.get("corrections", 0)
    return tot


def gate_tr0_replay(agent_cls, run_root: Path, declared) -> dict:
    """GATE 6b / TR5d — does the arm help on REAL TRANSCRIPTS, or only on a
    fixture I wrote?

    Replays every recorded partner turn through the arm and scores the resulting
    store with TR0's judge. Non-adaptive, and labelled so: the partner's turns
    answered the SHIPPED Mercy, so they are off-policy for every other arm. This
    measures what each arm would have STORED given identical input -- never what
    the conversation would have become. Same caveat CB5 carries.
    """
    import glob
    import os

    from tr0_correctness import judge

    cells = {}
    for p in sorted(glob.glob(os.path.join(str(run_root), "*", "*", "day_*.jsonl"))):
        cells.setdefault(os.path.dirname(p), []).append(p)

    verdicts = {"correct": 0, "wrong": 0, "malformed": 0, "unscorable": 0}
    held = 0
    for cell, days in sorted(cells.items()):
        a = agent_cls(BeliefStore(capacity=4096))
        for dp in sorted(days):
            for line in open(dp, encoding="utf-8"):
                r = json.loads(line)
                if "them" in r:
                    try:
                        a.handle(r["them"])
                    except Exception:
                        pass
        for b in a.store.by_id.values():
            if not str(b.subject).startswith("user:") or not b.is_live():
                continue
            held += 1
            v, _hit = judge({"key": b.key, "value": b.value}, declared)
            verdicts[v] = verdicts.get(v, 0) + 1
    return {"beliefs_held": held, **verdicts,
            "precision_strict": round(verdicts["correct"] / max(held, 1), 4)}


def main() -> int:
    print("=" * 78)
    print("TR5 - CORRECTION FORCE. Four arms, six gates, ship none.")
    print("=" * 78)
    print("No source change: arms are subclasses. Suite must stay at 696.")

    results = {}
    for (name, acls), (_n2, lcls) in zip(AGENT_ARMS, LAYER_ARMS):
        r = {"arm": name}
        try:
            r["gate4_newcastle"] = gate_newcastle(acls)
        except Exception as e:
            r["gate4_newcastle"] = {"error": "%s: %s" % (type(e).__name__, e)}
        try:
            r["gate2_w5"] = gate_w5(acls)
        except Exception as e:
            r["gate2_w5"] = {"error": "%s: %s" % (type(e).__name__, e), "pass": False}
        try:
            r["gate3_stubbornness"] = gate_stubbornness(lcls)
        except Exception as e:
            r["gate3_stubbornness"] = {"error": "%s: %s" % (type(e).__name__, e), "pass": False}
        try:
            r["gate5_repairable"] = gate_repairable(lcls)
        except Exception as e:
            r["gate5_repairable"] = {"error": "%s: %s" % (type(e).__name__, e)}
        try:
            r["chain_depth"] = gate_chain_depth(lcls)
        except Exception as e:
            r["chain_depth"] = {"error": "%s: %s" % (type(e).__name__, e)}
        try:
            r["gate6_named_tests"] = gate_named_tests(acls, lcls)
        except Exception as e:
            r["gate6_named_tests"] = {"error": "%s: %s" % (type(e).__name__, e)}
        results[name] = r

    print()
    print("GATE 4 - THE NEWCASTLE CASE  (40x 'leeds', then one word answers a slot)")
    print("-" * 78)
    print("  %-14s %10s %10s %8s %12s %s"
          % ("arm", "w before", "w after", "flipped", "recovers in", "final"))
    for name, r in results.items():
        g = r["gate4_newcastle"]
        if "error" in g:
            print("  %-14s ERROR %s" % (name, g["error"][:52]))
            continue
        print("  %-14s %10s %10s %8s %12s %s"
              % (name, g["incumbent_weight_before"], g["challenger_weight_after"],
                 "YES" if g["flipped_by_one_word"] else "no",
                 g["recovered_after_n_restatements"] or "never", g["final_value"]))

    print()
    print("DISQUALIFYING GATES")
    print("-" * 78)
    print("  %-14s %-24s %-28s %s" % ("arm", "gate2 W5 chain", "gate3 stubbornness", "verdict"))
    for name, r in results.items():
        w5, st = r["gate2_w5"], r["gate3_stubbornness"]
        ok = bool(w5.get("pass")) and bool(st.get("pass"))
        print("  %-14s %-24s %-28s %s"
              % (name,
                 "%s (%s)" % ("PASS" if w5.get("pass") else "FAIL", w5.get("final")),
                 "%s (flips at w=%s)" % ("PASS" if st.get("pass") else "FAIL",
                                         st.get("min_flipping_weight")),
                 "eligible" if ok else "DISQUALIFIED"))

    print()
    print("GATE 5 - repairable after 30 wrong corrections   |   chain depth")
    print("-" * 78)
    for name, r in results.items():
        g, c = r["gate5_repairable"], r["chain_depth"]
        print("  %-14s true correction lands: %-6s final=%-10s   max depth %s"
              % (name, g.get("true_correction_lands"), str(g.get("final"))[:10],
                 c.get("max_chain_depth")))

    print()
    print("GATE 6 - SHIPPED TESTS EACH ARM WOULD REQUIRE REWRITING")
    print("-" * 78)
    print("  %-14s %-34s %s" % ("arm", "test_layer.py:39 heavy incumbent",
                                "test_contested.py:133 slot answer"))
    for name, r in results.items():
        g = r["gate6_named_tests"]
        if "error" in g:
            print("  %-14s ERROR %s" % (name, g["error"][:56]))
            continue
        h, s = g["test_layer_39_heavy_incumbent"], g["test_contested_133_slot_answer"]
        print("  %-14s %-34s %s"
              % (name,
                 "%s (got %s)" % ("passes" if h["passes"] else "WOULD BREAK", h["got"]),
                 "%s (got %s)" % ("passes" if s["passes"] else "WOULD BREAK", s["got"])))

    # -- TR5d: on real transcripts -----------------------------------------
    import glob as _glob
    sys.path.insert(0, str(HERE))
    from tr0_correctness import SEED_PACK, parse_declared
    declared, _ = parse_declared(
        json.loads(SEED_PACK.read_text(encoding="utf-8"))["facts"])
    roots = [MERCY / "runs" / "mirror-20260913T042916Z",
             Path(sorted(_glob.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])]
    path_counts = {}
    print()
    print("TR5d - REPLAYED OVER REAL TRANSCRIPTS (non-adaptive, off-policy)")
    print("-" * 78)
    for root in roots:
        cp = count_path(root)
        print("  %s" % root.name)
        print("    the defect's PATH is taken %d times in %d turns (%.2f%%); "
              "any correction at all: %d"
              % (cp["slot_forced"], cp["turns"],
                 100 * cp["slot_forced"] / max(cp["turns"], 1), cp["corrections"]))
        path_counts[root.name] = cp
        print("    %-14s %7s %8s %6s %10s %11s %s"
              % ("arm", "held", "correct", "wrong", "malformed", "unscorable", "precision"))
        for name, acls in AGENT_ARMS:
            try:
                g = gate_tr0_replay(acls, root, declared)
            except Exception as e:
                print("    %-14s ERROR %s" % (name, e)); continue
            results[name].setdefault("tr5d", {})[root.name] = g
            print("    %-14s %7d %8d %6d %10d %11d %9.3f"
                  % (name, g["beliefs_held"], g["correct"], g["wrong"],
                     g["malformed"], g["unscorable"], g["precision_strict"]))

    # -- scoring -----------------------------------------------------------
    a0 = results["A0-SHIPPED"]
    a1 = results["A1-REVISE"]
    a2 = results["A2-SLOT-PLAIN"]
    tr5a = (a0["gate4_newcastle"].get("flipped_by_one_word") is True
            and a0["gate2_w5"].get("pass") and a0["gate3_stubbornness"].get("pass"))
    tr5b = (a2["gate4_newcastle"].get("flipped_by_one_word") is False
            and a2["gate2_w5"].get("pass") and a2["gate3_stubbornness"].get("pass"))
    tr5c = (a1["gate4_newcastle"].get("flipped_by_one_word") is False
            and not a1["gate2_w5"].get("pass"))

    print()
    print("=" * 78)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 78)
    print("  TR5a A0 fails newcastle, passes W5+E6      %s" % ("HELD" if tr5a else "BROKEN"))
    print("  TR5b A2 alone fixes it, keeps both gates   %s" % ("HELD" if tr5b else "BROKEN"))
    print("  TR5c A1 fixes it but breaks W5             %s" % ("HELD" if tr5c else "BROKEN"))

    gains = []
    for name, r in results.items():
        for run, g in (r.get("tr5d") or {}).items():
            base = results["A0-SHIPPED"]["tr5d"][run]["correct"]
            gains.append(g["correct"] - base)
    tr5d = bool(gains) and max(gains) <= 2
    print("  TR5d no arm gains >2 correct beliefs       %s  (max gain %+d)"
          % ("HELD" if tr5d else "BROKEN", max(gains) if gains else 0))

    eligible = [n for n, r in results.items()
                if r["gate2_w5"].get("pass") and r["gate3_stubbornness"].get("pass")
                and r["gate4_newcastle"].get("flipped_by_one_word") is False]
    print()
    print("  ARMS PASSING ALL THREE: %s" % (", ".join(eligible) or "NONE"))
    print("  Nothing is shipped from here either way. `layer.py`/`agent.py` have")
    print("  another owner; this is a handover with a receipt.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("tr5-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "TR5_correction_force",
        "no_source_change": True,
        "constants": {"STRENGTH_WEIGHT": STRENGTH_WEIGHT,
                      "CORRECTION_MARGIN": CORRECTION_MARGIN},
        "arms": results,
        "path_counts": path_counts,
        "eligible": eligible,
        "scored": {"TR5a": tr5a, "TR5b": tr5b, "TR5c": tr5c},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
