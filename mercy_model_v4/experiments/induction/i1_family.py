"""I1 — does ONE correction repair a whole FAMILY?

Preregistered in `PREREGISTRATION.md` Amendment 4 (frozen 2026-09-11, before
this ran).

This is the trajectory measurement the rest of the series lacked. Every other
instrument here answers "how good is the output right now"; this one answers
"is it better than it was, because of something that happened in the
conversation" — which is the only question that bears on whether the being
LEARNS language rather than merely parses it.

The shape, end to end through the real `Agent`:

    1. confirm the being parses NONE of a family
    2. the being abstains on ONE member; the speaker rephrases it
    3. measure how many HELD-OUT members it now parses correctly

Two controls, read FIRST:

  * SHUFFLED   — induce from a mismatched (sentence, key) pairing. If the
    held-out family parses just as well, the family was simply easy and the
    induction did nothing.
  * NEIGHBOUR  — members of a DIFFERENT family must not start parsing. This is
    the over-generalisation check: the one that catches "i live in hope"
    becoming a city.

    py -3 experiments/induction/i1_family.py
"""

from __future__ import annotations

import json
import random
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent                  # noqa: E402
from mercy_v4.parser import cascade               # noqa: E402
from mercy_v4.store import BeliefStore            # noqa: E402

CORPUS = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1" / "corpus.jsonl"
OUT_ROOT = Path(__file__).resolve().parent / "out"
SEED = 20260911


def fresh() -> Agent:
    return Agent(BeliefStore(capacity=512), hint=False, speaker="roy")


def abstains(text: str) -> bool:
    return cascade.rule_predict({"text": text, "context": {}}).get("op") == "abstain"


#: How many leading words define a family. Three, because that is where the
#: measured families sit — `i've lived in`, `i specialize in`, `i used to` — and
#: a longer opening eats the first word of the value.
OPENING = 3


def families(min_members: int = 4) -> dict:
    """Abstained FACT turns grouped by shared opening — E1's families, rebuilt.

    `type == "fact"` is load-bearing and was missing from the first run. The
    biggest abstention families in this corpus are questions — `do you remember`
    (72), `do you think` (36) — and E1 itself records those as families the
    parser SHOULD abstain on. Selecting by size alone picks exactly the turns
    where there is no value to learn, and measures 0% for the right reason while
    looking like induction failed.

    A family is kept only when its members carry DISTINCT short tails: the tail
    is what a rule has to extract, so a family whose members share one tail, or
    whose tails are whole clauses, would measure nothing.
    """
    rows = [json.loads(l) for l in CORPUS.read_text(encoding="utf-8").splitlines() if l.strip()]
    groups = defaultdict(list)
    for r in rows:
        if r.get("type") != "fact":
            continue
        t = r["text"].strip()
        if not abstains(t):
            continue
        w = re.sub(r"[^a-z' ]", " ", t.lower()).split()
        if len(w) < OPENING + 1:
            continue
        groups[" ".join(w[:OPENING])].append(t)
    out = {}
    for opening, members in groups.items():
        uniq = sorted({m for m in members})
        tails = {tail_of(m).lower() for m in uniq}
        short = [t for t in tails if t and len(t.split()) <= 3]
        if len(uniq) >= min_members and len(short) >= min_members - 1:
            out[opening] = [m for m in uniq if 0 < len(tail_of(m).split()) <= 3]
    return {k: v for k, v in out.items() if len(v) >= min_members}


def tail_of(text: str, opening_words: int = OPENING) -> str:
    """The part after the family opening — what a rule of this family extracts."""
    return " ".join(text.split()[opening_words:]).strip(" .!?,")


def teach_by_rephrasing(a: Agent, sentence: str, key: str, value: str) -> str | None:
    """The repair shape: the being fails, the speaker rephrases, a rule is induced."""
    a.handle(sentence)                       # abstains; remembers the sentence
    r = a.handle(f"my {key} is {value}")     # the rephrasing it CAN parse
    return (r.ops or {}).get("induced")


def score(a: Agent, held_out: list, key: str) -> tuple:
    """How many held-out members does the being now extract correctly?"""
    parsed = correct = 0
    misses = []
    for text in held_out:
        r = a.handle(text)
        ops = r.ops or {}
        if ops.get("op") != "observe":
            misses.append((text, None))
            continue
        parsed += 1
        got, want = str(ops.get("value", "")).lower(), tail_of(text).lower()
        if got == want and ops.get("key") == key:
            correct += 1
        else:
            misses.append((text, got))
    return parsed, correct, misses


def run_family(opening: str, members: list, key: str, rng: random.Random) -> dict:
    seed_sentence = members[0]
    held_out = members[1:]

    before = fresh()
    b_parsed, b_correct, _ = score(before, members, key)

    # -- candidate: induce from the real pair -----------------------------
    a = fresh()
    induced = teach_by_rephrasing(a, seed_sentence, key, tail_of(seed_sentence))
    parsed, correct, misses = score(a, held_out, key)

    # -- control 1: induce from a SHUFFLED pairing ------------------------
    other = rng.choice([m for m in members if m != seed_sentence])
    sh = fresh()
    sh_induced = teach_by_rephrasing(sh, seed_sentence, key, tail_of(other))
    sh_parsed, sh_correct, _ = score(sh, held_out, key)

    return {
        "opening": opening, "key": key, "members": len(members),
        "seed": seed_sentence, "held_out": len(held_out),
        "baseline_correct": b_correct, "baseline_parsed": b_parsed,
        "induced": induced,
        "parsed": parsed, "correct": correct,
        "rate": round(correct / max(len(held_out), 1), 4),
        "shuffled_induced": sh_induced,
        "shuffled_correct": sh_correct,
        "shuffled_rate": round(sh_correct / max(len(held_out), 1), 4),
        "misses": misses[:4],
    }


def main() -> None:
    rng = random.Random(SEED)
    fams = families()
    print("=" * 78)
    print("I1 - DOES ONE CORRECTION REPAIR A FAMILY?")
    print("=" * 78)
    print(f"seed={SEED}   abstained FACT families with >=4 distinct members: {len(fams)}")
    if not fams:
        print("  no family large enough — nothing to measure")
        return

    picked = sorted(fams.items(), key=lambda kv: -len(kv[1]))[:4]
    KEYS = {0: "city", 1: "city", 2: "city", 3: "city"}

    rows = []
    for n, (opening, members) in enumerate(picked):
        rows.append(run_family(opening, members, KEYS.get(n, "city"), rng))

    print()
    print("CONTROL FIRST - shuffled induction (a mismatched pair)")
    print("-" * 78)
    for r in rows:
        print(f"  {r['opening']!r:<28} shuffled {r['shuffled_correct']}/{r['held_out']}"
              f" = {r['shuffled_rate']:.0%}   induced={r['shuffled_induced']!r}")
    sh_rate = sum(r["shuffled_correct"] for r in rows) / max(sum(r["held_out"] for r in rows), 1)
    print(f"  -> pooled shuffled rate {sh_rate:.1%}   (I1b bar: <= 10%)")

    print()
    print("CANDIDATE - induce from the real rephrasing")
    print("-" * 78)
    print(f"  {'family':<28} {'base':>6} {'after':>10}  induced")
    for r in rows:
        print(f"  {r['opening']!r:<28} {r['baseline_correct']:>3}/{r['held_out']:<3}"
              f" {r['correct']:>4}/{r['held_out']:<3} {r['rate']:>5.0%}  {r['induced']!r}")
    rate = sum(r["correct"] for r in rows) / max(sum(r["held_out"] for r in rows), 1)
    base = sum(r["baseline_correct"] for r in rows) / max(sum(r["held_out"] for r in rows), 1)
    print(f"  -> pooled {base:.1%} before, {rate:.1%} after one correction"
          f"   (I1a bar: >= 50%)")

    # -- control 2: neighbouring family must not start parsing -------------
    print()
    print("CONTROL - neighbouring family (over-generalisation check)")
    print("-" * 78)
    leak = 0
    total = 0
    nb = fresh()
    seed_sentence = rows[0]["seed"]
    teach_by_rephrasing(nb, seed_sentence, "city", tail_of(seed_sentence))
    for opening, members in picked[1:]:
        for text in members[:6]:
            total += 1
            r = nb.handle(text)
            if (r.ops or {}).get("op") == "observe" and (r.ops or {}).get("key") == "city":
                leak += 1
    lk = leak / max(total, 1)
    print(f"  members of other families now parsed as `city`: {leak}/{total} = {lk:.0%}"
          f"   (I1c bar: <= 10%)")

    print()
    print("=" * 78)
    print(f"I1a held-out >=50%   : {'HELD' if rate >= 0.50 else 'BROKEN'}  ({rate:.1%})")
    print(f"I1b shuffled <=10%   : {'HELD' if sh_rate <= 0.10 else 'BROKEN'}  ({sh_rate:.1%})")
    print(f"I1c leakage  <=10%   : {'HELD' if lk <= 0.10 else 'BROKEN'}  ({lk:.1%})")
    void = abs(rate - sh_rate) < 0.10
    print(f"stop condition       : {'TRIGGERED - induction generalises nothing' if void else 'not triggered'}")
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / f"i1-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "I1_family_repair", "seed": SEED,
        "held_out_rate": round(rate, 4), "baseline_rate": round(base, 4),
        "shuffled_rate": round(sh_rate, 4), "leakage": round(lk, 4),
        "families": rows,
    }, indent=2), encoding="utf-8")
    print(f"receipt: {out / 'receipt.json'}")


if __name__ == "__main__":
    main()
