"""A3 — the acquisition loop: does the being learn to speak, and does variety survive?

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` (A-series).

L5 showed retention selects on USE — but the reuse was generated synthetically.
This closes the loop: real utterances in, frames acquired by inversion, frames
chosen to speak with, and the choosing is what produces the reuse.

FROZEN PREDICTION — a predicted FAILURE:
  variety collapses. Speaking with a frame reinforces it (NARS revision), which
  raises its expectation, which makes selection favour it more. Rich-get-richer:
  distinct-frames-used should SHRINK over rounds even as frames-acquired grows.
  `argmax` is the control arm and must collapse harder than `sample`; if it does
  not, sampling is not the mitigation it was built to be.

Secondary predictions: knowledge survival stays flat (the v3 language budget), and
consolidation holds with real reuse rather than L5's synthetic reuse.

    py -3 experiments/generator/acquisition.py
"""

from __future__ import annotations

import json
import math
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import language                        # noqa: E402
from mercy_v4.beliefs import VALIDATED               # noqa: E402
from mercy_v4.genesis import GENESIS, genesis        # noqa: E402
from mercy_v4.store import BeliefStore               # noqa: E402
from mercy_v4.subject import SELF, user              # noqa: E402

USER = user("roy")
SEED = 20260908

#: The being's own knowledge, which must survive the whole run untouched.
FACTS = [("name", "roy"), ("city", "oslo"), ("job", "research")]
WEAK = [(f"detail{i}", f"value{i}") for i in range(12)]


def utterances(limit: int = 600) -> List[Tuple[str, str, str]]:
    """(text, key, value) from the real batteries — genuine phrasings, gold ops."""
    out: List[Tuple[str, str, str]] = []
    for name in ("b2_paraphrase_holdout.jsonl", "b1_scaffold_replay.jsonl"):
        p = MERCY / "parser_corpus" / "v1" / "batteries" / name
        if not p.is_file():
            continue
        with p.open(encoding="utf-8") as fh:
            for line in fh:
                if len(out) >= limit:
                    break
                if not line.strip():
                    continue
                row = json.loads(line)
                if row.get("gold_op") != "observe":
                    continue
                g = row.get("gold_fields") or {}
                if g.get("key") and g.get("value") and row.get("text"):
                    out.append((row["text"], g["key"], g["value"]))
    return out


def seed_store() -> BeliefStore:
    s = BeliefStore(capacity=96, language_capacity=40,
                    language_prefixes=language.LANGUAGE_PREFIXES)
    genesis(s)
    for k, v in FACTS:
        s.observe(k, v, 6.0, subject=USER)
    for k, v in WEAK:
        s.observe(k, v, 1.0, subject=USER)
    return s


def knowledge_survival(s: BeliefStore) -> float:
    live = {(b.subject, b.key) for b in s.by_id.values() if b.status == VALIDATED}
    return sum(1 for k, _v in WEAK if (USER, k) in live) / len(WEAK)


def entropy(counts: Counter) -> float:
    """Shannon entropy in bits of the frames actually spoken with.

    The collapse metric: one phrasing per target drives this to 0 regardless of
    how many frames were acquired.
    """
    n = sum(counts.values())
    if n == 0:
        return 0.0
    return -sum((c / n) * math.log2(c / n) for c in counts.values() if c)


def run(mode: str, turns: List[Tuple[str, str, str]], rounds: int = 6):
    rng = random.Random(SEED)
    s = seed_store()
    per_round = []
    for r in range(rounds):
        spoken = Counter()
        for text, key, value in turns:
            # --- acquire: an understood turn becomes a frame
            surface = language.frame_from_turn(text, key, value)
            if surface:
                language.learn(s, surface, key, subject=SELF)
            # --- speak: choose a frame for that target and use it
            #
            # BUG FIXED 2026-09-08: this used to call `speak()` (which chooses
            # internally and returns only a string) and then SEPARATELY call
            # `choose_frame(mode="argmax")` to decide what to record. That
            # recorded the argmax frame in every arm regardless of the arm's own
            # policy, so all three arms measured the same quantity — "how much
            # does the argmax wander", not "what did it actually say". Every
            # entropy number produced before this fix is void.
            b = language.choose_frame(s, key, subject=SELF, rng=rng, mode=mode)
            if b is not None:
                spoken[b.key] += 1
                surface = b.key[len(language.FRAME_PREFIX):]
                language.learn(s, surface, key, subject=SELF)   # speaking reinforces
        held = [b for b in s.by_id.values()
                if b.key.startswith(language.FRAME_PREFIX) and b.is_live()]
        per_round.append({
            "round": r + 1,
            "held": len(held),
            "spoken_distinct": len(spoken),
            "entropy": entropy(spoken),
            "knowledge": knowledge_survival(s),
        })
    return s, per_round


def main() -> None:
    turns = utterances(600)
    print("=" * 74)
    print("A3 · ACQUISITION LOOP")
    print("=" * 74)
    print(f"real utterances from the batteries : {len(turns)}")
    print(f"distinct target keys               : {len({k for _t, k, _v in turns})}")
    print(f"store: capacity 96, language cap 40, prefixes "
          f"{language.LANGUAGE_PREFIXES}")

    results = {}
    for mode in ("sample", "argmax", "priority"):
        s, rows = run(mode, turns)
        results[mode] = rows
        print()
        print("-" * 74)
        print(f"ARM: {mode}")
        print("-" * 74)
        print(f"  {'round':>5} {'frames held':>12} {'distinct spoken':>16} "
              f"{'entropy(bits)':>14} {'knowledge':>10}")
        for row in rows:
            print(f"  {row['round']:>5} {row['held']:>12} "
                  f"{row['spoken_distinct']:>16} {row['entropy']:>14.3f} "
                  f"{row['knowledge']:>9.0%}")

    print()
    print("=" * 74)
    print("VERDICT")
    print("=" * 74)
    for mode in ("sample", "argmax", "priority"):
        rows = results[mode]
        first, last = rows[0], rows[-1]
        d_ent = last["entropy"] - first["entropy"]
        d_dist = last["spoken_distinct"] - first["spoken_distinct"]
        trend = "COLLAPSING" if d_ent < -0.1 else ("growing" if d_ent > 0.1
                                                   else "flat")
        print(f"  {mode:8} entropy {first['entropy']:.3f} -> {last['entropy']:.3f} "
              f"({d_ent:+.3f})   distinct {first['spoken_distinct']} -> "
              f"{last['spoken_distinct']} ({d_dist:+d})   {trend}")

    s_ent = results["sample"][-1]["entropy"]
    a_ent = results["argmax"][-1]["entropy"]
    print()
    print(f"  sampling preserves more variety than argmax : "
          f"{'PASS' if s_ent > a_ent else 'FAIL'}  ({s_ent:.3f} vs {a_ent:.3f})")
    kn = min(r["knowledge"] for rows in results.values() for r in rows)
    print(f"  knowledge survival never dips               : "
          f"{'PASS' if kn >= 1.0 else f'FAIL ({kn:.0%})'}")


if __name__ == "__main__":
    main()
