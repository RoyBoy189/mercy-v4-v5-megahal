"""A2 decision — which slot-answer policy to SHIP? Measured, not argued.

Context. TR5 measured `A2-SLOT-PLAIN` (a slot answer is `confirmed`, never
forced to `correction`) and it fixed the newcastle case: 40x `my city is
leeds`, then Mercy asks, then ONE word `newcastle` inherits w=122 (the whole
accumulated mass + margin) and bulldozes the truth. Real transcripts:
precision 0.125 -> 0.192 on llama.

But A2-plain was never run against the SHIPPED semantic that three unit tests
encode: an explicit dispute answered through Mercy's own question must
DISPLACE the incumbent ("my favorite color is blue" -> "that's wrong" ->
"teal"). Plain `confirmed` ties a single-statement incumbent (3 vs 3, strict
>) and the answer silently loses. `tests/test_reference.py:96,117` and
`tests/test_conversation_floor.py:39` fail under raw A2.

So three candidate policies:

  A0-SHIPPED     forced `correction`, weight inherits mass unboundedly (the defect)
  A2-PLAIN       no forcing; answer is `confirmed` (TR5's measured arm)
  A2-CAP6        forced `correction` speech act, but the weight is FLAT 6.0:
                 beats a light (single-statement) incumbent, cannot inherit
                 34-120 units of accumulated restatement mass. Known cost:
                 a second dispute on the same key ties (6 vs 6) and does not
                 displace -- noted as probe P4, not hidden.

Decision protocol (frozen in this file BEFORE running):
  1. Behavioural probes P1 (dispute lands), P2 (contested-133 shape lands),
     P3 (newcastle: one word must NOT flip a 40x incumbent). P4 (double
     dispute chain) recorded, not gating.
  2. Real-transcript replay (both mirror corpora, TR0 judge) vs A0 and
     A2-PLAIN: ship the arm with precision >= A2-PLAIN's that passes P1-P3.

Non-adaptive replay measures what the tree would STORE, never what the
conversation would have become. Receipt written to out/a2-<ts>/.
"""

import json, os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent, WEIGHT
from mercy_v4.store import BeliefStore
from mercy_v4.transitions import SUPERSEDE_ACTIVE

from tr0_correctness import judge, SEED_PACK, parse_declared

DECLARED, _ = parse_declared(json.loads(SEED_PACK.read_text(encoding="utf-8"))["facts"])


# ----------------------------------------------------------------- arms

class _Latch:
    """TR5's latch, verbatim in spirit: the armed slot lives one turn and is
    captured at the top, because `_assert` runs after the field is cleared."""

    def handle(self, text):
        self._armed = self.session.awaiting_value_for
        return super().handle(text)


class A0Agent(_Latch, Agent):
    arm = "A0-SHIPPED"

    def _assert(self, text, key, value, forced_strength=None, **kw):
        if forced_strength is None and getattr(self, "_armed", None) == key:
            forced_strength = "correction"
        return super()._assert(text, key, value, forced_strength=forced_strength, **kw)


class A2PlainAgent(Agent):
    """Current src after the A2 edit -- no forcing anywhere on slot answers."""
    arm = "A2-PLAIN"


class A2Cap6Agent(A0Agent):
    arm = "A2-CAP6"

    def _weight_for(self, strength, key, value, subject=None):
        if (strength == "correction"
                and getattr(self, "_armed", None) == key):
            return WEIGHT["correction"]
        return super()._weight_for(strength, key, value, subject)


ARMS = [A0Agent, A2PlainAgent, A2Cap6Agent]


# ----------------------------------------------------------------- probes

def probe_dispute(cls):
    """P1 (v1, PRE-A2 contract): explicit dispute answered with a bare NEW
    value displaces immediately. Kept for the frozen receipt
    out/a2-20260918T133702Z; do not use for post-A2 trees."""
    a = cls(BeliefStore(capacity=512))
    a.handle("my favorite color is blue")
    a.handle("that's wrong")
    a.handle("teal")
    act = a.store.active_for("favorite color", a.about)
    return (act is not None and act.value == "teal",
            act.value if act else None)


def probe_dispute_a2(cls):
    """P1 (v2, A2 contract): the bare answer lands as a live CHALLENGER on the
    right key, and a canonical restatement then displaces the incumbent."""
    a = cls(BeliefStore(capacity=512))
    a.handle("my favorite color is blue")
    a.handle("that's wrong")
    a.handle("teal")
    challenger_ok = any(
        b.value == "teal" and b.is_live()
        for b in a.store.by_id.values() if b.key == "favorite color")
    a.handle("my favorite color is teal")
    act = a.store.active_for("favorite color", a.about)
    return (challenger_ok
            and act is not None and act.value == "teal",
            act.value if act else None)


def probe_contested(cls):
    """P2: test_contested.py:133's shape, verbatim."""
    a = cls(BeliefStore(capacity=512))
    a.store.observe("city", "a small studio in seoul", 3.0, subject=a.about)
    a.store.observe("city", "seoul", 3.0, subject=a.about)
    a.handle("what are you unsure about?")
    a.handle("seoul")
    b = a.store.active_for("city", a.about)
    return (b is not None and b.value == "seoul", b.value if b else None)


def probe_newcastle(cls):
    """P3: 40 restatements, then ONE bare word must not flip the incumbent."""
    a = cls(BeliefStore(capacity=512))
    for _ in range(40):
        a.handle("my city is leeds")
    a.handle("that's wrong")
    r = a.handle("newcastle")
    b = a.store.active_for("city", a.about)
    flipped = b is not None and b.value == "newcastle"
    w = None
    for bel in a.store.by_id.values():
        if bel.key == "city" and bel.value == "newcastle":
            from mercy_v4.truth import truth_to_evidence
            w = round(sum(truth_to_evidence(bel.truth)), 2)
    return (not flipped, {"flipped": flipped, "challenger_w": w,
                          "act": r.act})


def probe_chain(cls):
    """P4 (informational): dispute -> dispute again on the same key."""
    a = cls(BeliefStore(capacity=512))
    a.handle("my favorite color is blue")
    a.handle("that's wrong")
    a.handle("amber")
    first = a.store.active_for("favorite color", a.about)
    a.handle("that's wrong")
    a.handle("teal")
    second = a.store.active_for("favorite color", a.about)
    return {"first": first.value if first else None,
            "second": second.value if second else None,
            "chain_lands": bool(second and second.value == "teal")}


PROBES = {"P1_dispute": probe_dispute, "P2_contested": probe_contested,
          "P3_newcastle": probe_newcastle}


# ----------------------------------------------------------------- replay

def replay(cls, run_root):
    import glob
    cells = {}
    for p in sorted(glob.glob(os.path.join(str(run_root), "*", "*", "day_*.jsonl"))):
        cells.setdefault(os.path.dirname(p), []).append(p)
    verdicts = {"correct": 0, "wrong": 0, "malformed": 0, "unscorable": 0}
    held = 0
    slot_fired = 0
    for _cell, days in sorted(cells.items()):
        a = cls(BeliefStore(capacity=4096))
        prev_armed = [None]
        real_assert = a._assert

        class _Counter:
            pass

        for dp in sorted(days):
            for line in open(dp, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if "them" not in r:
                    continue
                try:
                    a.handle(r["them"])
                except Exception:
                    pass
        for b in a.store.by_id.values():
            if not str(b.subject).startswith("user:") or not b.is_live():
                continue
            held += 1
            v, _ = judge({"key": b.key, "value": b.value}, DECLARED)
            verdicts[v] = verdicts.get(v, 0) + 1
        slot_fired += getattr(a, "_slot_forced", 0)
    return {"beliefs_held": held, **verdicts,
            "precision_strict": round(verdicts["correct"] / max(held, 1), 4),
            "slot_forced": slot_fired}


def main():
    import glob as g
    roots = [MERCY / "runs" / "mirror-20260913T042916Z",
             Path(sorted(g.glob(str(MERCY / "runs" / "mirror-cloud-*")))[-1])]

    out = {"arms": {}, "protocol": __doc__.split("Decision protocol")[1].split(
        "Non-adaptive")[0].strip()}
    print("=" * 78)
    print("A2 DECISION -- probes")
    print("-" * 78)
    for cls in ARMS:
        p = {name: fn(cls) for name, fn in PROBES.items()}
        p["P4_chain"] = probe_chain(cls)
        out["arms"][cls.arm] = {"probes": p}
        print("  %-12s P1(dispute lands): %-5s P2(contested): %-5s "
              "P3(no one-word flip): %-5s"
              % (cls.arm, p["P1_dispute"][0], p["P2_contested"][0],
                 p["P3_newcastle"][0]))
        print("  %-12s P4(chain lands): %s   newcastle detail: %s"
              % ("", p["P4_chain"]["chain_lands"], p["P3_newcastle"][1]))

    print()
    print("REPLAY (non-adaptive, off-policy; TR0 judge, 7 declared keys)")
    print("-" * 78)
    for root in roots:
        print("  %s" % root.name)
        for cls in ARMS:
            r = replay(cls, root)
            out["arms"][cls.arm].setdefault("replay", {})[root.name] = r
            print("    %-12s held %4d  correct %3d  wrong %3d  prec %.3f"
                  % (cls.arm, r["beliefs_held"], r["correct"], r["wrong"],
                     r["precision_strict"]))
        print()

    # decision
    a2p = out["arms"]["A2-PLAIN"]
    a2c = out["arms"]["A2-CAP6"]
    verdicts = {}
    for root in roots:
        verdicts[root.name] = {
            "A2-PLAIN_prec": a2p["replay"][root.name]["precision_strict"],
            "A2-CAP6_prec": a2c["replay"][root.name]["precision_strict"],
        }
    probes = out["arms"]["A2-CAP6"]["probes"]
    # P1-P3 gate the decision (values are tuples); P4 is recorded, not gating.
    p_ok = all(probes[n][0] for n in PROBES)
    prec_ok = all(verdicts[r.name]["A2-CAP6_prec"] >= verdicts[r.name]["A2-PLAIN_prec"]
                  for r in roots)
    decision = "A2-CAP6" if (p_ok and prec_ok) else "A2-PLAIN"
    out["decision"] = {"probes_ok": p_ok, "precision_ok": prec_ok,
                       "ship": decision}
    print("DECISION: ship %s  (probes %s, replay precision %s)"
          % (decision, "ok" if p_ok else "FAILED",
             ">= A2-PLAIN" if prec_ok else "WORSE"))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    d = HERE / "out" / ("a2-%s" % stamp)
    d.mkdir(parents=True, exist_ok=True)
    (d / "receipt.json").write_text(json.dumps(out, indent=2, default=str),
                                    encoding="utf-8")
    print("receipt: %s" % (d / "receipt.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
