"""I2 — does induction COMPOUND, or collapse?

Preregistered in `PREREGISTRATION.md` Amendment 5 (frozen 2026-09-11, before
this ran).

I1 showed one correction repairing one family. That is a demo. This asks what
happens at rule #2, #10, #133 — because three things could go wrong and none is
hypothetical:

  * INTERFERENCE  `learned_patterns()` sorts longest-surface-first, so a later
    rule can shadow an earlier one or fire on a family it does not own.
  * PRECISION DECAY  every induced rule is a new chance to misfire, and every
    misfire blames a rule. Coverage rising while precision falls is the
    bootstrapping drift the literature documents, arriving on the input side.
  * EVICTION  induced rules live under SELF, which `budget._PRIORITY_FLOOR` does
    not floor (M2c). At 133 rules the store may forget competence it just got.

THE TEACHER'S TARGET IS SYNTHETIC AND SAYS SO. `key` is the family opening;
`value` is the tail after it. The 43-item adjudication established there is no
annotator-independent answer to "what should this sentence store", so the
teacher supplies a SELF-CONSISTENT target rather than a pretended-correct one.
This measures whether the MECHANISM compounds toward a consistent target — not
whether the being understands English. A clean pass is therefore weak evidence;
a failure is unambiguous.

    py -3 experiments/induction/i2_compounding.py
    py -3 experiments/induction/i2_compounding.py --arms q1 off
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4.agent import Agent                  # noqa: E402
from mercy_v4.parser import cascade               # noqa: E402
from mercy_v4.store import BeliefStore            # noqa: E402
from mercy_v4.subject import SELF                 # noqa: E402

CORPUS = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1" / "corpus.jsonl"
OUT_ROOT = Path(__file__).resolve().parent / "out"
SEED = 20260911
OPENING = 3          # words that define a family (matches I1)
WINDOW = 120         # trailing window for the coverage/precision curves


def opening_of(text: str) -> str:
    w = re.sub(r"[^a-z' ]", " ", text.lower()).split()
    return " ".join(w[:OPENING])


def tail_of(text: str) -> str:
    return " ".join(text.split()[OPENING:]).strip(" .!?,")


def load() -> tuple:
    """Fact turns, and the families among the ones the parser abstains on."""
    rows = [json.loads(l) for l in CORPUS.read_text(encoding="utf-8").splitlines() if l.strip()]
    facts = [r["text"].strip() for r in rows if r.get("type") == "fact"]
    groups = defaultdict(list)
    for t in facts:
        if cascade.rule_predict({"text": t, "context": {}}).get("op") != "abstain":
            continue
        if len(t.split()) <= OPENING or not tail_of(t):
            continue
        groups[opening_of(t)].append(t)
    fams = {k: sorted(set(v)) for k, v in groups.items() if len(set(v)) >= 2}
    return facts, fams


def slot_labels(fams: dict) -> dict:
    """A stable slot NAME per family, guaranteed absent from the sentences.

    The first version of this used the family opening itself as the key — which
    is literally the first three words of every member. `frame_from_turn` blanks
    the key as well as the value when the key appears in the text, producing
    `{key} {value}`, and the inducer refuses that (two slots; `try_learned` has
    one). The run then measured my key choice, not compounding: 524 corrections
    produced 6 rules.

    A label is what the teacher actually needs. It has to be stable, unique, and
    outside the sentence's vocabulary; it does NOT have to mean anything, and
    pretending it did is what the 43-item adjudication ruled out. `slotaa`,
    `slotab`, ... are lowercase words `perception.assertion` accepts as a key and
    that no corpus sentence contains.
    """
    out, i = {}, 0
    for fam in sorted(fams):
        a, b = divmod(i, 26)
        out[fam] = "slot" + chr(97 + a) + chr(97 + b)
        i += 1
    return out


def run_arm(name: str, facts: list, fams: dict, labels: dict, q: float,
            induct: bool, shuffled: bool, seed: int) -> dict:
    """One pass over the shuffled corpus. Returns the curve and the totals."""
    rng = random.Random(seed)
    turns = facts[:]
    rng.shuffle(turns)

    member_of = {t: op for op, ms in fams.items() for t in ms}
    a = Agent(BeliefStore(capacity=4096), hint=False, speaker="roy")
    #: which family induced which surface — for attribution, so interference is
    #: COMPUTED rather than inferred from precision
    surface_family: dict = {}

    win_parsed, win_right = deque(maxlen=WINDOW), deque(maxlen=WINDOW)
    win_near = deque(maxlen=WINDOW)
    curve = []
    n_parsed = n_right = n_near = n_interf = n_taught = 0

    for i, text in enumerate(turns, 1):
        fam = member_of.get(text)
        want_key, want_val = (labels[fam], tail_of(text)) if fam else (None, None)

        r = a.handle(text)
        ops = r.ops or {}
        parsed = ops.get("op") == "observe"
        right = False
        if parsed:
            n_parsed += 1
            got_k, got_v = ops.get("key"), str(ops.get("value", "")).lower()
            want_lc = (want_val or "").lower()
            right = (want_key is not None and got_k == want_key and got_v == want_lc)
            # The teacher's tail runs to the full stop; `try_learned` and
            # `extent.clause_cut` stop the value at a CLAUSE boundary. So the
            # being returns 'lorry' where the target says 'lorry, collect goods
            # from factories' — arguably more right, and counted as wrong by
            # exact match. Reported both ways rather than picking the flattering
            # one: prefix-tolerant means the rule found the right span START.
            near = (want_key is not None and got_k == want_key and got_v
                    and (want_lc.startswith(got_v) or got_v.startswith(want_lc)))
            n_right += right
            n_near += near
            # INTERFERENCE: a rule induced by family A fired on a member of B
            owner = {labels[f]: f for f in fams}.get(got_k)
            if fam and owner is not None and owner != fam:
                n_interf += 1
        win_parsed.append(parsed)
        win_right.append(right)
        win_near.append(near if parsed else False)

        # the teacher: on an abstention, sometimes rephrase
        if induct and not parsed and fam and rng.random() < q:
            value = want_val
            if shuffled:
                # Shuffle ACROSS families, not within. Within-family shuffling
                # does not isolate what it claims: a sibling's tail often still
                # occurs in the sentence, so `frame_from_turn` blanks a narrower
                # but still VALID span and the control quietly learns real rules
                # (measured: 102 of them, 44% coverage). Drawing from an
                # unrelated family makes the value genuinely absent, which is the
                # condition the control is supposed to create.
                other_fam = rng.choice([f for f in fams if f != fam])
                value = tail_of(rng.choice(fams[other_fam]))
            before = set(dict(a.learned_patterns()))
            a.handle(f"my {labels[fam]} is {value}")
            for surf in set(dict(a.learned_patterns())) - before:
                surface_family[surf] = fam     # attribution, for interference
            n_taught += 1

        if i % 50 == 0:
            cov = sum(win_parsed) / len(win_parsed)
            prec = (sum(win_right) / max(sum(win_parsed), 1))
            nearp = (sum(win_near) / max(sum(win_parsed), 1))
            curve.append({"turn": i, "coverage": round(cov, 4),
                          "precision": round(prec, 4),
                          "precision_prefix": round(nearp, 4),
                          "rules": len(a.learned_patterns()),
                          "retired": len(a.retired_patterns())})

    rules = a.learned_patterns()
    held = {b.key for b in a.store.by_id.values()
            if b.subject == SELF and b.key.startswith(a.PATTERN_PREFIX)}
    return {
        "arm": name, "q": q, "induction": induct, "shuffled": shuffled,
        "turns": len(turns), "taught": n_taught,
        "final_coverage": round(curve[-1]["coverage"], 4) if curve else None,
        "final_precision": round(curve[-1]["precision"], 4) if curve else None,
        "final_precision_prefix": round(curve[-1]["precision_prefix"], 4) if curve else None,
        "overall_parsed": round(n_parsed / len(turns), 4),
        "interference": round(n_interf / max(n_parsed, 1), 4),
        "rules_live": len(rules), "rules_retired": len(a.retired_patterns()),
        "rules_evicted": max(0, n_taught - len(held)),
        "curve": curve,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", nargs="*", default=None)
    args = ap.parse_args()

    facts, fams = load()
    labels = slot_labels(fams)
    covered = sum(len(v) for v in fams.values())
    abst = sum(1 for t in facts
               if cascade.rule_predict({"text": t, "context": {}}).get("op") == "abstain")
    ceiling = (len(facts) - abst + covered) / len(facts)

    print("=" * 78)
    print("I2 - DOES INDUCTION COMPOUND, OR COLLAPSE?")
    print("=" * 78)
    print(f"seed={SEED}  window={WINDOW}  fact turns={len(facts)}")
    print(f"  abstained {abst} ({abst/len(facts):.0%})   families {len(fams)}"
          f"   covering {covered} ({covered/max(abst,1):.0%} of abstentions)")
    print(f"  singleton abstentions {abst-covered} — induction cannot help these")
    print(f"  CEILING if every family is learned: {ceiling:.0%}")

    ARMS = [
        ("OFF",      dict(q=0.0,  induct=False, shuffled=False)),
        ("SHUFFLED", dict(q=1.0,  induct=True,  shuffled=True)),
        ("q0.25",    dict(q=0.25, induct=True,  shuffled=False)),
        ("q0.50",    dict(q=0.50, induct=True,  shuffled=False)),
        ("q1.00",    dict(q=1.00, induct=True,  shuffled=False)),
    ]
    if args.arms:
        want = {a.lower() for a in args.arms}
        ARMS = [x for x in ARMS if x[0].lower() in want]

    res = {}
    for name, cfg in ARMS:
        res[name] = run_arm(name, facts, fams, labels, seed=SEED, **cfg)

    print()
    print("CONTROLS FIRST — nothing below is readable unless these hold")
    print("-" * 78)
    for n in ("OFF", "SHUFFLED"):
        if n in res:
            r = res[n]
            print(f"  {n:<9} final coverage {r['final_coverage']:.1%}"
                  f"  overall {r['overall_parsed']:.1%}"
                  f"  rules {r['rules_live']}  taught {r['taught']}")
    off = res.get("OFF")
    void = off is not None and off["final_coverage"] > 0.30
    print(f"  -> OFF flat at ~21%? {'NO — RUN IS VOID' if void else 'yes'}")

    print()
    print("CANDIDATE ARMS")
    print("-" * 78)
    print(f"  {'arm':<8} {'coverage':>9} {'exact':>10} {'prefix-ok':>9} {'interf':>7}"
          f" {'rules':>6} {'retired':>8} {'taught':>7}")
    for n in ("q0.25", "q0.50", "q1.00"):
        if n not in res:
            continue
        r = res[n]
        print(f"  {n:<8} {r['final_coverage']:>8.1%} {r['final_precision']:>10.1%}"
              f" {r['final_precision_prefix']:>8.1%}"
              f" {r['interference']:>7.1%} {r['rules_live']:>6} {r['rules_retired']:>8}"
              f" {r['taught']:>7}")

    if "q1.00" in res:
        print()
        print("COVERAGE CURVE, q=1.00  (trailing %d-turn window)" % WINDOW)
        print("-" * 78)
        for p in res["q1.00"]["curve"][::3]:
            bar = "#" * int(p["coverage"] * 50)
            print(f"  turn {p['turn']:>4}  {p['coverage']:>5.1%} prec {p['precision']:>5.1%}"
                  f"  rules {p['rules']:>3}  {bar}")

    print()
    print("=" * 78)
    q1 = res.get("q1.00")
    if q1:
        mono = q1["curve"][-1]["coverage"] > q1["curve"][0]["coverage"]
        print(f"I2a rises, OFF flat : {'HELD' if mono and not void else 'BROKEN'}"
              f"  ({q1['curve'][0]['coverage']:.0%} -> {q1['final_coverage']:.0%})")
        print(f"I2b precision >=90% : {'HELD' if q1['final_precision'] >= 0.90 else 'BROKEN'}"
              f"  (exact {q1['final_precision']:.1%}, prefix-tolerant "
              f"{q1['final_precision_prefix']:.1%})")
        print(f"I2c interference<10%: {'HELD' if q1['interference'] < 0.10 else 'BROKEN'}"
              f"  ({q1['interference']:.1%})")
        if "q0.25" in res:
            gap = q1["final_coverage"] - res["q0.25"]["final_coverage"]
            print(f"I2d q sweep         : {'HELD' if gap > 0.05 else 'BROKEN'}"
                  f"  (q1 {q1['final_coverage']:.0%} vs q.25 "
                  f"{res['q0.25']['final_coverage']:.0%}, gap {gap:+.0%})")
        if q1["final_precision"] < 0.70 and mono:
            print("  STOP CONDITION: precision < 70% while coverage rises — input-side drift")
    print("=" * 78)
    print("SCOPE: the teacher's target is synthetic and learnable by construction.")
    print("       A pass means the MECHANISM compounds, not that the being knows English.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / f"i2-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "I2_compounding", "seed": SEED, "window": WINDOW,
        "fact_turns": len(facts), "abstained": abst, "families": len(fams),
        "ceiling": round(ceiling, 4), "void": void, "arms": res,
    }, indent=2), encoding="utf-8")
    print(f"receipt: {out / 'receipt.json'}")


if __name__ == "__main__":
    main()
