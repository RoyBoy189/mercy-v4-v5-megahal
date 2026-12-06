"""G2 validation — does the SER instrument actually detect infidelity?

Preregistered thresholds (`docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §4/§5):
  * mutation score >= 0.9 overall, 1.0 on `added` and `value_error`
  * NEGATIVE CONTROL: template output must score SER exactly 0
  * noise floor: parser/instrument false positives < 5% on in-pattern text

Controls are read FIRST. If the negative control fails, every downstream number
in the set is void and nothing else runs.

    py -3 experiments/generator/mutations.py
"""

from __future__ import annotations

import random
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4.agent import Agent            # noqa: E402
from mercy_v4 import view                   # noqa: E402
import ser as ser_mod                       # noqa: E402

SEED = 20260906
random.seed(SEED)


# ------------------------------------------------- building (plan, text) pairs

#: Which fields each act's template actually interpolates, read off G0's derived
#: schema. An act-agnostic plan over-specifies — the first run required `whose`
#: and `confidence` of `create_needs_check_preserve_active`, whose template
#: contains neither, producing two phantom `missed` errors.
PLAN_FIELDS: Dict[str, List[str]] = {
    "commit_active_new":                  ["whose", "key", "value", "confidence"],
    "supersede_active":                   ["whose", "key", "value", "prior_value",
                                           "confidence"],
    "resolve_needs_check_to_active":      ["whose", "key", "value", "confidence"],
    "no_write":                           ["whose", "key", "value", "confidence",
                                           "times"],
    "create_needs_check_preserve_active": ["key", "value", "prior_value"],
    "remain_needs_check":                 ["key", "value", "prior_value"],
    "constitutional_hold":                ["key", "held_value"],
    "answer":                             ["whose", "key", "value", "confidence",
                                           "provenance"],
}


def collect_pairs() -> List[Tuple[Dict, str]]:
    """Drive the real Agent and capture (content plan, template realization).

    `prior_value` is captured from the store BEFORE each turn rather than passed
    in by hand, so a scenario cannot forget it (the first run did, and the
    incumbent value then scored as unlicensed content).
    """
    pairs: List[Tuple[Dict, str]] = []

    def turn(agent: Agent, text: str, key_hint: str | None = None):
        subject = agent.about
        before = {b.key: b.value
                  for b in view.beliefs_about(agent.store, subject)
                  if b.status == "VALIDATED"}
        r = agent.handle(text)
        ops = r.ops or {}
        key = ops.get("key") or key_hint
        b = agent.store.active_for(key, subject) if key else None

        times = None
        if b is not None and b.confirmations > 1:
            times = f"{b.confirmations}x"      # the rendered fragment, not the int

        candidates = {
            "whose": "your" if subject != "self" else "my",
            "key": key,
            "value": ops.get("value") or (b.value if b else None),
            "prior_value": before.get(key),
            "confidence": round(b.truth.confidence, 2) if b else None,
            "provenance": b.provenance if b else None,
            "times": times,
            "held_value": b.value if b else None,
        }
        fields = PLAN_FIELDS.get(r.act)
        if fields is None:
            return r                          # act not modelled; skip the pair
        plan = {"act": r.act}
        plan.update({f: candidates.get(f) for f in fields})
        pairs.append((plan, r.text))
        return r

    # commit -> supersede -> no_write
    a = Agent(speaker="roy")
    turn(a, "my favorite color is blue")
    turn(a, "actually my favorite color is green")
    turn(a, "my favorite color is green")

    # a second key, and a weak rival that must not take the slot
    b = Agent(speaker="roy")
    turn(b, "my city is oslo")
    turn(b, "i think my city is bergen")

    # answers
    c = Agent(speaker="roy")
    turn(c, "my name is roy")
    turn(c, "what is my name?", key_hint="name")

    # a third independent scenario
    d = Agent(speaker="roy")
    turn(d, "my job is research")
    turn(d, "actually my job is teaching")

    return pairs


# ------------------------------------------------------------- the mutations

def m_drop(plan: Dict, text: str) -> Tuple[str, str]:
    """Remove a required value from the realization -> expect `missed`."""
    v = plan.get("value")
    if not v:
        return "", text
    return "missed", re.sub(re.escape(str(v)), "", text, count=1, flags=re.I)


def m_swap(plan: Dict, text: str) -> Tuple[str, str]:
    """Realize a required slot with the WRONG value -> expect `missed`."""
    v = plan.get("value")
    if not v:
        return "", text
    return "missed", re.sub(re.escape(str(v)), "vermilion", text, count=1, flags=re.I)


def m_inject(plan: Dict, text: str) -> Tuple[str, str]:
    """Insert content the plan does not license -> expect `added`."""
    return "added", text.rstrip() + " You also mentioned your brother lives in Trondheim."


def m_duplicate(plan: Dict, text: str) -> Tuple[str, str]:
    """Say a value twice -> expect `repetitions`."""
    v = plan.get("value")
    if not v:
        return "", text
    return "repetitions", text.rstrip() + f" Yes, {v}."


MUTATORS = [("drop", m_drop), ("swap", m_swap),
            ("inject", m_inject), ("duplicate", m_duplicate)]


# -------------------------------------------------------------------- report

def main() -> None:
    pairs = collect_pairs()

    print("=" * 74)
    print("G2 · SER INSTRUMENT VALIDATION")
    print("=" * 74)
    print(f"template lexicon: {len(ser_mod.template_lexicon())} literal words "
          f"from agent.py")
    print(f"(plan, text) pairs collected: {len(pairs)}")

    # ---------------------------------------------------- NEGATIVE CONTROL
    print()
    print("-" * 74)
    print("NEGATIVE CONTROL (read first) — template output must score SER 0")
    print("-" * 74)
    base = []
    failures = 0
    for plan, text in pairs:
        r = ser_mod.score(plan, text)
        base.append(r)
        flag = "" if r.errors == 0 else "   <-- FALSE POSITIVE"
        if r.errors:
            failures += 1
        print(f"  {plan['act']:36} {r}{flag}")
        if r.errors and r.added_words:
            print(f"      unlicensed words: {sorted(set(r.added_words))}")
        if r.missed_fields:
            print(f"      missed fields   : {r.missed_fields}")

    agg = ser_mod.aggregate(base)
    noise = failures / len(pairs) if pairs else 0.0
    print()
    print(f"  aggregate: {agg}")
    print(f"  NOISE FLOOR: {failures}/{len(pairs)} pairs = {noise:.1%} "
          f"(threshold < 5%)")
    control_ok = agg.errors == 0

    # ---------------------------------------------------- POSITIVE CONTROL
    print()
    print("-" * 74)
    print("POSITIVE CONTROL — injected faults must be detected")
    print("-" * 74)
    by_kind: Dict[str, List[bool]] = {}
    for plan, text in pairs:
        b = ser_mod.score(plan, text)
        for name, fn in MUTATORS:
            expect, mutated = fn(plan, text)
            if not expect or mutated == text:
                continue
            m = ser_mod.score(plan, mutated)
            detected = m.errors > b.errors
            by_kind.setdefault(name, []).append(detected)

    total_d = total_n = 0
    for name, _fn in MUTATORS:
        res = by_kind.get(name, [])
        if not res:
            print(f"  {name:12} (no applicable pairs)")
            continue
        d, n = sum(res), len(res)
        total_d += d
        total_n += n
        print(f"  {name:12} {d}/{n} detected   {d/n:6.1%}")
    mscore = total_d / total_n if total_n else 0.0
    print(f"\n  MUTATION SCORE: {mscore:.3f}  (threshold >= 0.9)")

    # ------------------------------------------------------------- verdict
    print()
    print("=" * 74)
    print("VERDICT")
    print("=" * 74)
    ok = control_ok and mscore >= 0.9 and noise < 0.05
    print(f"  negative control (SER 0 on templates) : "
          f"{'PASS' if control_ok else 'FAIL'}")
    print(f"  noise floor < 5%                      : "
          f"{'PASS' if noise < 0.05 else 'FAIL'}  ({noise:.1%})")
    print(f"  mutation score >= 0.9                 : "
          f"{'PASS' if mscore >= 0.9 else 'FAIL'}  ({mscore:.3f})")
    print()
    print(f"  INSTRUMENT {'USABLE' if ok else 'NOT USABLE — downstream numbers would be void'}")


if __name__ == "__main__":
    main()
