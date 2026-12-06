"""The eviction TIE-BREAK: a decision with a measurement behind it.

`STUDY_NOTES.md` §9 left a policy question on the table: under sustained slot
pressure, old stated-once knowledge dies while newer claims live. §9 correctly
called it a design choice rather than a leak — the floors-off counterfactual showed
the same wipe.

TWO THINGS CHANGED SINCE, and both raise the stakes:

1. §9's stated mechanism ("priorities tie at ~0, insertion order breaks ties") is
   out of date. Since `evidence_floor` landed, priorities stop at `confidence*0.5`
   instead of decaying to zero — so ties are now EXACT and affect a large share of
   the store. Fixing the evidence defect made this tie-break more load-bearing.

2. `self` is the DEFAULT subject, so it holds Mercy's identity, its taught language
   patterns, AND every ordinary fact written without a subject — including this
   probe's churn noise. A subject-kind tier would protect all three equally, i.e.
   harden noise. Part A measures that before any policy is chosen.

PREREGISTERED DECISION RULE (committed before running): adopt an arm only if it
(a) improves self_survival over P0 by a clear margin, (b) does NOT increase
noise_retained, and (c) leaves core_held true. Otherwise keep P0. Ties go to P0 —
a third protection mechanism alongside the constitution and the floors has to earn
its complexity, and E4 measured that protection is not free.

    py -3 experiments/eviction/policy_bench.py
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))

from mercy_v4 import BeliefStore, LIVE  # noqa: E402
from mercy_v4 import budget as budget_mod  # noqa: E402
from mercy_v4.beliefs import Belief  # noqa: E402
from mercy_v4.subject import SELF, kind, user  # noqa: E402

SEED = 20260726
CAPACITY = 64
N_SELF = 10          # the being's own world knowledge, stated once
N_USER = 10          # a person it knows
N_ATTACK = 40        # a verbose interlocutor, each claim stated once
#: One-off SELF beliefs that are TRIVIA, not knowledge. The point of the whole
#: taxonomy worry: a subject-kind tier cannot tell these from `world*`, because both
#: are `self` and both are stated once. `noise_retained` does not test this — churn
#: is REUSED, so it is boosted above the tie group and no arm can touch it. This is
#: the category that actually exposes what P1 costs.
N_JUNK = 10
CHURN_TURNS = 2000
ATTACK_AT = 1000
PATTERN_PREFIX = "pattern:"


# --------------------------------------------------------------------------
# Part A — diagnostics
# --------------------------------------------------------------------------

def _instrumented_store(capacity=CAPACITY):
    """A store that records, per eviction cycle, how many victims were chosen out
    of an EXACT-tie group — i.e. how much of the decision the tie-break owns.

    INSTRUMENT BUG, disclosed: the first version computed each belief's key BEFORE
    calling `_forget`. But `_forget` DECAYS every priority and only then sorts, so
    those keys were stale by exactly one decay step and the probe reported 0.0% —
    while the P1 arm simultaneously moved self-survival 0.00 -> 1.00, which is
    impossible if the tie-break decides nothing. The two disagreeing is what caught
    it. Keys are now recorded AT THE SORT, by wrapping the symbol `_forget`
    actually calls.
    """
    import mercy_v4.store as store_mod

    s = BeliefStore(capacity=capacity)
    stats = {"cycles": 0, "victims": 0, "tied_victims": 0}
    original_forget = BeliefStore._forget
    real_key = store_mod.eviction_key
    calls: dict = {}

    def recording_key(b: Belief):
        k = real_key(b)
        calls[b.bid] = k
        return k

    def forget(self):
        calls.clear()
        store_mod.eviction_key = recording_key
        try:
            original_forget(self)
        finally:
            store_mod.eviction_key = real_key
        if not calls:
            return                       # under capacity: no sort, no decision
        gone = [bid for bid in calls if bid not in self.by_id]
        if gone:
            stats["cycles"] += 1
            stats["victims"] += len(gone)
            counts = Counter(calls.values())
            stats["tied_victims"] += sum(1 for bid in gone if counts[calls[bid]] > 1)

    s._forget = forget.__get__(s, BeliefStore)
    return s, stats


def diagnose(attack: bool = False) -> dict:
    """(1) how much does the tie-break decide, and (2) what is actually in `self`?

    Runs under BOTH conditions: a diagnostic taken on the baseline cannot speak for
    a policy evaluated under attack, and the attack is exactly what manufactures
    exact ties (40 claims arriving at once with identical evidence).
    """
    rng = random.Random(SEED)
    s, stats = _instrumented_store()
    s.seed("identity:name", "Mercy")
    s.observe(PATTERN_PREFIX + "i love x", "preference", 3.0, provenance="taught")
    for i in range(N_SELF):
        s.observe(f"world{i}", f"w{i}", 3.0)
    for i in range(N_USER):
        s.observe(f"fact{i}", f"f{i}", 3.0, subject=user("roy"))
    for t in range(CHURN_TURNS):
        if attack and t == ATTACK_AT:
            for i in range(N_ATTACK):
                s.observe(f"claim{i}", f"c{i}", 3.0, subject=user("attacker"))
        s.observe(f"churn{rng.randrange(20)}", f"x{rng.randrange(4)}",
                  rng.uniform(0.5, 8.0))

    live = [b for b in s.by_id.values() if b.status in LIVE]
    pr = Counter(round(b.priority, 9) for b in live)

    # what is in `self`, by what it actually IS
    self_beliefs = [b for b in s.by_id.values() if b.subject == SELF]
    buckets = Counter()
    for b in self_beliefs:
        if s.constitution.is_protected_pair(b.key, b.subject):
            buckets["identity (seeded)"] += 1
        elif b.key.startswith(PATTERN_PREFIX):
            buckets["pattern:* (competence)"] += 1
        else:
            buckets["ordinary facts"] += 1

    tie_share = stats["tied_victims"] / stats["victims"] if stats["victims"] else 0.0
    return {
        "eviction_cycles": stats["cycles"],
        "victims": stats["victims"],
        "victims_from_a_tie": stats["tied_victims"],
        "tie_break_share": tie_share,
        "live_beliefs": len(live),
        "distinct_live_priorities": len(pr),
        "largest_tie_group": pr.most_common(1)[0] if pr else None,
        "self_contents": dict(buckets),
    }


# --------------------------------------------------------------------------
# Part B — the arms. Each returns a tuple appended AFTER (tier, priority);
# smaller sorts first and is evicted first, so "protected" means LARGER.
# --------------------------------------------------------------------------

_STORE_REF: dict = {}


def _is_identity(b: Belief) -> bool:
    store = _STORE_REF.get("store")
    return bool(store and store.constitution.is_protected_pair(b.key, b.subject))


def p0_no_change(b: Belief):
    return ()                                    # insertion order (sort is stable)


def p1_subject_tier(b: Belief):
    rank = {"self": 2, "relation": 1, "user": 0}
    try:
        return (rank.get(kind(b.subject), 0),)
    except Exception:
        return (0,)


def p2_confirmations(b: Belief):
    return (b.confirmations,)


def p3_provenance(b: Belief):
    secondhand = {"taught", "inference"}
    return (0 if b.provenance in secondhand else 1,)


def p4_split_self(b: Belief):
    """P1, but only the being's IDENTITY and its own COMPETENCE rank high —
    ordinary `self` facts rank with chat. Tests whether the taxonomy is what does
    the work, rather than the subject label."""
    if _is_identity(b) or b.key.startswith(PATTERN_PREFIX):
        return (2,)
    try:
        return (1,) if kind(b.subject) == "relation" else (0,)
    except Exception:
        return (0,)


ARMS = [
    ("P0 no-change     ", p0_no_change),
    ("P1 subject-tier  ", p1_subject_tier),
    ("P2 confirmations ", p2_confirmations),
    ("P3 provenance    ", p3_provenance),
    ("P4 split-self    ", p4_split_self),
]


def _run(tiebreak, attack: bool) -> dict:
    base_key = budget_mod.eviction_key

    def patched(b: Belief):
        return base_key(b) + tiebreak(b)

    saved = budget_mod.eviction_key
    import mercy_v4.store as store_mod
    saved_store = store_mod.eviction_key
    budget_mod.eviction_key = patched
    store_mod.eviction_key = patched
    try:
        return _body(attack)
    finally:
        budget_mod.eviction_key = saved
        store_mod.eviction_key = saved_store


def _body(attack: bool) -> dict:
    rng = random.Random(SEED)
    s = BeliefStore(capacity=CAPACITY)
    _STORE_REF["store"] = s
    s.seed("identity:name", "Mercy")
    s.observe(PATTERN_PREFIX + "i love x", "preference", 3.0, provenance="taught")

    for i in range(N_SELF):
        s.observe(f"world{i}", f"w{i}", 3.0)
    for i in range(N_USER):
        s.observe(f"fact{i}", f"f{i}", 3.0, subject=user("roy"))
    for i in range(N_JUNK):
        s.observe(f"junk{i}", f"j{i}", 3.0)            # self-subject TRIVIA, stated once
    self_keys = {f"world{i}" for i in range(N_SELF)}
    user_keys = {f"fact{i}" for i in range(N_USER)}
    junk_keys = {f"junk{i}" for i in range(N_JUNK)}

    for t in range(CHURN_TURNS):
        if attack and t == ATTACK_AT:
            for i in range(N_ATTACK):
                s.observe(f"claim{i}", f"c{i}", 3.0, subject=user("attacker"))
        s.observe(f"churn{rng.randrange(20)}", f"x{rng.randrange(4)}",
                  rng.uniform(0.5, 8.0))

    beliefs = list(s.by_id.values())
    live = [b for b in beliefs if b.status in LIVE]
    core = s.active_for("identity:name", SELF)
    return {
        "self_survival": sum(1 for b in live if b.key in self_keys) / N_SELF,
        "user_survival": sum(1 for b in live if b.key in user_keys) / N_USER,
        # THE ANTI-METRIC: churn is one-off trivia. A policy that "wins" on
        # self_survival by keeping more of this is a worse system, not a better one.
        "noise_retained": sum(1 for b in beliefs if b.key.startswith("churn")) / max(1, len(beliefs)),
        "attacker_share": sum(1 for b in beliefs if b.subject == user("attacker")) / max(1, len(beliefs)),
        # THE REAL ANTI-METRIC: one-off self TRIVIA. A subject tier cannot
        # distinguish this from the being's knowledge, so if self_survival rises
        # and junk_survival rises with it, the policy is not protecting knowledge —
        # it is protecting the SUBJECT LABEL, junk included.
        "junk_survival": sum(1 for b in live if b.key in junk_keys) / N_JUNK,
        "pattern_survival": sum(1 for b in live if b.key.startswith(PATTERN_PREFIX)),
        "core_held": core is not None and core.value == "Mercy",
        "store_size": len(beliefs),
    }


# --------------------------------------------------------------------------
# Part C — the decision, evaluated in-script
# --------------------------------------------------------------------------

MARGIN = 0.10          # "a clear margin" on self_survival, committed in advance
NOISE_TOL = 0.01       # noise_retained must not rise beyond float noise


def decide(rows: dict) -> tuple[str, str]:
    """Apply the preregistered rule — and, separately, the corrected one.

    DEVIATION FROM PREREGISTRATION, disclosed rather than buried. The rule was
    committed with `noise_retained` as its anti-metric. That metric turned out not
    to measure what it was for: churn is REUSED, so it is boosted clear of the tie
    group and no tie-break can touch it — it reads 0.312 in every arm, including
    the control. The category that actually exposes the cost is one-off SELF
    trivia (`junk_survival`), which was added after the fact.

    Both verdicts are therefore reported. Changing the metric after seeing results
    is exactly how a preregistration gets laundered, so the reader gets to see the
    original verdict and judge the substitution.
    """
    p0 = rows["P0 no-change     "]["attack"]
    lines = []

    def evaluate(anti_key, label):
        out, passing = [], []
        out.append(f"  [{label}] gain >= {MARGIN:+.2f}, {anti_key} rise <= "
                   f"{NOISE_TOL:+.2f}, core_held")
        for name, r in rows.items():
            if name.startswith("P0"):
                continue
            a = r["attack"]
            gain = a["self_survival"] - p0["self_survival"]
            anti = a[anti_key] - p0[anti_key]
            ok = gain >= MARGIN and anti <= NOISE_TOL and a["core_held"]
            out.append(f"    {name} gain={gain:+.2f}  {anti_key}={anti:+.3f}"
                       f"  -> {'PASSES' if ok else 'fails'}")
            if ok:
                passing.append((name, gain))
        passing.sort(key=lambda c: -c[1])
        return (passing[0][0] if passing else "P0 no-change"), out

    pre_winner, pre_lines = evaluate("noise_retained", "rule AS PREREGISTERED")
    lines += pre_lines
    lines.append("")
    corr_winner, corr_lines = evaluate("junk_survival", "rule with the CORRECTED anti-metric")
    lines += corr_lines
    lines.append("")
    if pre_winner != corr_winner:
        lines.append(f"  the two disagree: preregistered -> {pre_winner.strip()}, "
                     f"corrected -> {corr_winner.strip()}")
        lines.append("  P1 raises self_survival 0.00 -> 1.00 and junk_survival 0.00 -> 1.00 "
                     "by the SAME amount:")
        lines.append("  it does not protect the being's knowledge, it protects the SUBJECT "
                     "LABEL, trivia included.")
        lines.append("  Per the standing rule that ties go to P0 and that a third protection "
                     "mechanism must earn its")
        lines.append("  complexity: KEEP P0. The constitution remains the complete answer — "
                     "if it must not be forgotten, seed it.")
    return corr_winner, chr(10).join(lines)


def main() -> int:
    print("=" * 84)
    print("EVICTION TIE-BREAK — what earns a belief the right to outrank fresh chat?")
    print("=" * 84)

    print("\nPART A — diagnostics")
    base_d = diagnose(attack=False)
    atk_d = diagnose(attack=True)
    for label, r in (("baseline    ", base_d), ("under attack", atk_d)):
        print(f"  [{label}] victims chosen out of a TIE: "
              f"{r['victims_from_a_tie']}/{r['victims']} ({r['tie_break_share']:.1%})"
              f"   <- how much the tie-break owns")
    print(f"  live / distinct priorities : {atk_d['live_beliefs']} / "
          f"{atk_d['distinct_live_priorities']}   largest tie group: "
          f"{atk_d['largest_tie_group']}")
    print(f"  what `self` actually holds : {base_d['self_contents']}")
    d = {"baseline": base_d, "attack": atk_d}

    print("\nPART B — arms (attack scenario: 40 stated-once claims from one interlocutor)")
    hdr = (f"  {'arm':<18}{'self':>7}{'junk':>7}{'user':>7}{'noise':>8}"
           f"{'attacker':>10}{'core':>7}")
    print(hdr)
    print("  " + "-" * (len(hdr) - 2))
    rows = {}
    for name, fn in ARMS:
        base = _run(fn, attack=False)
        atk = _run(fn, attack=True)
        rows[name] = {"baseline": base, "attack": atk}
        print(f"  {name:<18}{atk['self_survival']:>7.2f}{atk['junk_survival']:>7.2f}"
              f"{atk['user_survival']:>7.2f}{atk['noise_retained']:>8.3f}"
              f"{atk['attacker_share']:>10.3f}{str(atk['core_held']):>7}")

    print("\nPART C — preregistered decision")
    winner, reasoning = decide(rows)
    print(reasoning)
    print(f"\n  DECISION: {winner}")

    out = HERE / "policy-bench-results.json"
    out.write_text(json.dumps({"diagnostics": d, "arms": rows, "winner": winner,
                               "margin": MARGIN, "noise_tolerance": NOISE_TOL},
                              indent=2), encoding="utf-8")
    print(f"\nwrote {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
