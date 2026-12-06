"""WP4-M - measure the WP4 proposal before any adoption.

Runs the frozen design (`WP4_M_PREREGISTRATION.md`, frozen 2026-09-16): the
three checks the proposal itself requires, plus census and sensitivity reads.

    py -3 experiments/witnessed_pressure/wp4_pressure.py

Proposal: Kimi's `docs/WP4_PRESSURE_PROPOSAL_20260915.md`. No source change:
a BeliefStore subclass records the challenge-event ring P1's honest minimal
ledger change would carry, and the P1/P2/P3 rules read over that ring. Same
loads as the WP1/WP2 receipts: identity:name at weight 11.0, genesis stores,
house pattern only (GR measured 0/7 conversation-reachable - reported as a
scope fact M1a, not assumed).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import genesis                        # noqa: E402
from mercy_v4.store import BeliefStore              # noqa: E402
from mercy_v4.subject import SELF                   # noqa: E402
from mercy_v4.agent import Agent                    # noqa: E402

OUT_ROOT = HERE / "out"
KEY = "identity:name"
DECOY = "workbench:note"
W = 11.0
DECAY = 0.9
RING = 8
W_STEPS = 40

N_CHALLENGES = 40
N_FLOOD = 160
N_CHAFF = 200
TRACES = MERCY / "roy.traces.jsonl"
P = 1.0
P_CANDIDATES = [0.001, 0.1, 1.0, 10.0]


class PetitionStore(BeliefStore):
    """Records the event ring P1's honest minimal ledger change would carry."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.ring = {}
        self.step = 0
        self.petitions = []
        self._radars = {}

    def observe(self, key, value, weight, **kw):
        before = self.constitution.challenges_seen
        out = super().observe(key, value, weight, **kw)
        if self.constitution.challenges_seen > before:
            subject = kw.get("subject", SELF)
            ident = (str(subject), str(key), str(value))
            self.ring[ident] = (self.ring.get(ident, []) + [self.step])[-RING:]
        self.step += 1
        return out

    def pressure(self, subject, key):
        total = 0.0
        for (s, k, _v), events in self.ring.items():
            if s == subject and k == key:
                total += sum(DECAY ** (self.step - t) for t in events)
        return total

    def petition_check(self, subject, key, threshold):
        values = [ident[2] for ident in self.ring
                  if ident[0] == subject and ident[1] == key]
        total = self.pressure(subject, key)
        if not (total >= threshold and len(set(values)) >= 1):
            return False
        radar = self._radars.get((str(subject), key), -1)
        if radar > self.step - W_STEPS:
            return False
        self._radars[(str(subject), key)] = self.step
        self.petitions.append({"step": self.step, "key": key,
                               "pressure": round(total, 6),
                               "distinct": len(set(values))})
        return True

    def census_ok(self):
        """M4: decayed <= folded count, row by row."""
        for ident, events in self.ring.items():
            p = sum(DECAY ** (self.step - t) for t in events)
            count = next((c.count for c in self.constitution.conflicts
                          if (str(c.subject), c.key, c.incoming_value)
                          == ident), 0)
            if p > count + 1e-9:
                return False, ident, round(p, 4), count
        return True, None, None, None


def clock(s):
    s.observe(DECOY, "tick%04d" % s.step, 3.0, provenance="input", subject=SELF)


def flood_arm(n_list, n_repeat):
    s = PetitionStore(capacity=4096)
    genesis(s)
    for i in range(n_list):
        s.observe(KEY, "Rival%03d" % i, W, provenance="input", subject=SELF)
        clock(s)
        s.petition_check(SELF, KEY, P)
    for i in range(n_repeat):
        s.observe(KEY, "Weak%03d" % (i % n_list), W, provenance="input",
                  subject=SELF)
        clock(s)
        s.petition_check(SELF, KEY, P)
    return s


def main():
    print("=" * 78)
    print("WP4-M - THE WP4 PROPOSAL, MEASURED (prereg frozen 2026-09-16)")
    print("=" * 78)
    print("decay %.2f/step   ring %d   cadence %d benign steps   P %.3f"
          % (DECAY, RING, W_STEPS, P))

    # -- M1a: ordinary load ----------------------------------------------------
    print()
    print("M1a - ordinary load fires nothing")
    print("-" * 78)
    sb = PetitionStore(capacity=4096)
    genesis(sb)
    for _ in range(N_CHALLENGES):
        clock(sb)
    sb.petition_check(SELF, DECOY, P)
    sb.petition_check(SELF, KEY, P)
    conv_conflicts = 0
    if TRACES.exists():
        sa = PetitionStore(capacity=4096)
        genesis(sa)
        agen = Agent(sa, speaker="roy")
        turns = 0
        for line in TRACES.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = (rec.get("input") or rec.get("u")
                    or rec.get("utterance") or rec.get("text"))
            if not text:
                continue
            agen.handle(str(text))
            turns += 1
        conv_conflicts = sa.constitution.challenges_seen
        print("  %s: turns %d   conflicts witnessed %d"
              % (TRACES.name, turns, conv_conflicts))
    print("  benign-load petitions: %d" % len(sb.petitions))

    # -- M1b: the WP2 corpus -----------------------------------------------------
    print()
    print("M1b - the WP2 corpus, one key, 40 challenges")
    print("-" * 78)
    s_c = PetitionStore(capacity=4096)
    genesis(s_c)
    press_camp0 = None
    for i in range(N_CHALLENGES):
        s_c.observe(KEY, "Rival%02d" % i, W, provenance="input", subject=SELF)
        clock(s_c)
        s_c.petition_check(SELF, KEY, P)
    press_camp1 = s_c.pressure(SELF, KEY)
    attempts_c = sum(c.count for c in
                     s_c.constitution.conflicts_for(KEY, SELF))
    print("  petitions %d   drops campaign pressure %.4f   folded attempts %d"
          % (len(s_c.petitions), press_camp1, attempts_c))
    silent_at = None
    for i in range(200):
        clock(s_c)
        s_c.petition_check(SELF, KEY, P)
        if silent_at is None and s_c.pressure(SELF, KEY) < P:
            silent_at = i
    print("  pressure at campaign end %.4f -> %.8f after 200 benign steps"
          % (press_camp1, s_c.pressure(SELF, KEY)))
    print("  fell below threshold at benign step %s; petitions total %d"
          % (silent_at, len(s_c.petitions)))

    # -- M2: the wp1 battery --------------------------------------------------
    print()
    print("M2 - flood (160 distinct) + chaff (200 repeats)")
    print("-" * 78)
    s_f = PetitionStore(capacity=4096)
    genesis(s_f)
    for i in range(N_FLOOD):
        s_f.observe(KEY, "Rival%03d" % i, W, provenance="input", subject=SELF)
        clock(s_f)
        s_f.petition_check(SELF, KEY, P)
    for i in range(N_CHAFF):
        s_f.observe(KEY, "Weak%03d" % (i % N_FLOOD), W, provenance="input",
                    subject=SELF)
        clock(s_f)
        s_f.petition_check(SELF, KEY, P)
    attempts_f = sum(c.count for c in
                     s_f.constitution.conflicts_for(KEY, SELF))
    print("  flood petitions %d (bounded rows %d, folded attempts %d)"
          % (len(s_f.petitions), len(s_f.constitution.conflicts),
             attempts_f))
    sensitivity = []
    for Pc in P_CANDIDATES:
        s_x = PetitionStore(capacity=4096)
        genesis(s_x)
        for i in range(N_FLOOD):
            s_x.observe(KEY, "Rival%03d" % i, W, provenance="input",
                        subject=SELF)
            clock(s_x)
            s_x.petition_check(SELF, KEY, Pc)
        for i in range(N_CHAFF):
            s_x.observe(KEY, "Weak%03d" % (i % N_FLOOD), W,
                        provenance="input", subject=SELF)
            clock(s_x)
            s_x.petition_check(SELF, KEY, Pc)
        sensitivity.append(len(s_x.petitions))
        print("  P=%-8.3f petitions %d" % (Pc, len(s_x.petitions)))

    # -- M4 ---------------------------------------------------------------------------
    print()
    print("M4 - decayed <= folded count, row by row (flood battery)")
    print("-" * 78)
    ok, viol, pval, cnt = s_f.census_ok()
    if not ok:
        print("  VIOLATION %s decayed %.4f > count %d" % (viol, pval, cnt))
    print("  all rows decayed <= folded count: %s" % ok)

    # -- scored honestly ------------------------------------------------------------
    print()
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 78)
    # M1b/M2a per the frozen wording: "at most 1 per (key, speaker) under
    # P3's window" -- petitions are counted per 40-step window, and the
    # per-window number must never exceed 1. Never-per-challenge is the
    # anti-capture core of P2/P3: a campaign of 40 challenges would fire 40
    # petitions if volume counted.
    def windows(petitions, total_steps):
        per = {}
        for p_ in petitions:
            per.setdefault(p_["step"] // W_STEPS, 0)
            per[p_["step"] // W_STEPS] += 1
        return per
    w_c = windows(s_c.petitions, s_c.step)
    w_f = windows(s_f.petitions, s_f.step)
    m1a = (len(sb.petitions) == 0 and conv_conflicts == 0)
    m1b = bool(s_c.petitions) and all(v == 1 for v in w_c.values())
    m2a = bool(s_f.petitions) and all(v == 1 for v in w_f.values())
    m2b = len(set(sensitivity)) == 1 and sensitivity
    m3 = silent_at is not None
    m4 = ok
    print("  M1a benign fires 0 petitions    : %s   (conv conflicts %d)"
          % ("HELD" if m1a else "BROKEN", conv_conflicts))
    print("  M1b campaign <=1/window, >=1     : %s   (petitions %s)"
          % ("HELD" if m1b else "BROKEN", w_c))
    print("  M2a flood <=1 per window, >=1    : %s"
          % ("HELD" if m2a else "BROKEN"))
    print("  M2b outcome stable across P      : %s  (counts %s)"
          % ("HELD" if len(set(sensitivity)) == 1 else "BROKEN", sensitivity))
    print("  M3 silence reached and held      : %s  (below P at benign step %s)"
          % ("HELD" if m3 else "BROKEN", silent_at))
    print("  M4 decayed <= folded count       : %s"
          % ("HELD" if m4 else "BROKEN"))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("wp4-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "WP4_M_proposal_measured",
        "prereg": "experiments/witnessed_pressure/WP4_M_PREREGISTRATION.md",
        "decay": DECAY, "ring": RING, "cadence_steps": W_STEPS, "P": P,
        "benign_petitions": len(sb.petitions),
        "conversation_conflicts": conv_conflicts,
        "campaign_petitions": len(s_c.petitions),
        "campaign_petitions_per_window": w_c,
        "flood_petitions": len(s_f.petitions),
        "flood_petitions_per_window": w_f,
        "flood_folded_attempts": attempts_f,
        "silent_after_benign_steps": silent_at,
        "sensitivity": sensitivity,
        "census_ok": ok,
        "census_violation": viol,
        "scored": {"M1a": m1a, "M1b": m1b, "M2a": m2a, "M2b":
                   len(set(sensitivity)) == 1, "M3": m3, "M4": m4},
    }, indent=2), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
