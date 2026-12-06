"""Q1 — the arithmetic of asking: can a question raise `q` past retirement?

Preregistered in `PREREGISTRATION.md` (frozen 2026-09-12, before this ran).

M1 established that a rule's expectation converges to `1 - q(1-p)`, its
observed precision. I3 established that retirement needs
`q* = 1/(2(1-p))`, reachable only for `p < 1/2`. In both, `q` is a property of
the human's patience.

This asks whether the agent can supply `q` itself. Three parameters, named for
Donmez & Carbonell's proactive-learning oracle:

    alpha   fraction of wrong firings the agent ASKS about   (its budget)
    rho     fraction of questions the human ANSWERS          (reluctance)
    eta     fraction of answers that are CORRECT             (fallibility)

    q_eff  =  q_passive + (1 - q_passive) * alpha * rho * eta

Asking can only convert errors the passive channel did not already catch; an
unanswered question converts nothing; and a WRONG answer converts nothing while
still writing at `WEIGHT["correction"]` — the strongest write the being has.
That last term is why this file also measures residual damage, and it is the
whole reason Q4 exists.

Everything runs through the real `Agent`. The ask/answer loop is driven through
the clarify channel that already exists — `awaiting_value_for` is a public
property with a setter — so there is NO source change anywhere in this file.

Reuses I3's harness shape deliberately: same rule, same key, same GOOD/BAD
value pools, same horizon. The passive arm must reproduce I3, and that
reproduction is the first thing printed.

    py -3 experiments/curiosity/q1_ask_math.py
"""

from __future__ import annotations

import importlib.util
import json
import random
import sys
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4.agent import Agent               # noqa: E402
from mercy_v4.store import BeliefStore         # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
SEED = 20260912
HORIZON = 60
SURFACE = "i love x"
KEY = "preference"

GOOD = ["blues", "jazz", "reggae", "soul", "funk", "techno"]
BAD = ["my job", "the rain", "a good argument", "long walks", "being right"]

TOLERANCE = 0.02          # M1's, carried forward unchanged


def _i3():
    """I3's module, imported by path so `q_star` is the same function."""
    path = MERCY / "experiments" / "induction" / "i3_qsweep.py"
    spec = importlib.util.spec_from_file_location("i3", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def q_eff(q_passive: float, alpha: float, rho: float, eta: float) -> float:
    """The frozen closed form. Asking converts only what passive missed."""
    return q_passive + (1.0 - q_passive) * alpha * rho * eta


def reachable_budget(q_star: float, q_passive: float) -> float:
    """Minimum alpha*rho*eta that clears retirement. >1 means unreachable."""
    if q_star == float("inf"):
        return float("inf")
    if q_passive >= q_star:
        return 0.0
    return (q_star - q_passive) / (1.0 - q_passive)


def run_cell(p: float, q_passive: float, alpha: float, rho: float, eta: float,
             rng: random.Random) -> dict:
    """One conversation. `alpha=0` is I3's passive arm exactly."""
    a = Agent(BeliefStore(capacity=512), hint=False, speaker="roy")
    a.handle(f'teach: "i love X" -> {KEY}')

    retired_at = None
    wrong = passive_fix = asked = answered = wrong_answers = 0

    for turn in range(1, HORIZON + 1):
        if not a.learned_patterns():
            retired_at = retired_at or turn
            break
        if rng.random() < p:
            a.handle(f"i love {rng.choice(GOOD)}")
            continue

        a.handle(f"i love {rng.choice(BAD)}")      # the rule misreads this
        wrong += 1

        if rng.random() < q_passive:               # volunteered correction
            passive_fix += 1
            a.handle(f"actually my {KEY} is {rng.choice(GOOD)}")
            continue

        if rng.random() >= alpha:                  # agent stays quiet
            continue

        # -- the agent ASKS. No source change: the clarify slot is public. --
        asked += 1
        a.awaiting_value_for = KEY
        a.session.awaiting_subject = a.about
        if rng.random() >= rho:                    # reluctant oracle: no reply
            a.handle("what do you think")          # an unrelated turn instead
            continue
        answered += 1
        if rng.random() < eta:
            a.handle(rng.choice(GOOD))             # a correct answer
        else:
            wrong_answers += 1
            a.handle(rng.choice(BAD))              # fallible oracle

    rule = a.rule_belief(SURFACE)
    held = a.store.active_for(KEY, a.about)
    corrections = passive_fix + answered - wrong_answers
    return {
        "p": p, "q_passive": q_passive, "alpha": alpha, "rho": rho, "eta": eta,
        "q_eff_predicted": round(q_eff(q_passive, alpha, rho, eta), 4),
        "q_eff_observed": round(corrections / wrong, 4) if wrong else None,
        "rule_f": round(rule.truth.frequency, 4) if rule else None,
        "predicted_f": round(1.0 - q_eff(q_passive, alpha, rho, eta) * (1.0 - p), 4),
        "retired": retired_at is not None,
        "retired_at": retired_at,
        "wrong_firings": wrong,
        "questions_asked": asked,
        "questions_answered": answered,
        "wrong_answers": wrong_answers,
        "residual_damage": bool(held and held.value in BAD),
        "active_value": held.value if held else None,
    }


def main() -> None:
    i3 = _i3()
    print("=" * 78)
    print("Q1 - CAN ASKING RAISE q PAST RETIREMENT?")
    print("=" * 78)
    print(f"seed={SEED}  horizon={HORIZON}  rule={SURFACE!r} -> {KEY}")
    print(f"q_eff = q_passive + (1 - q_passive) * alpha * rho * eta")
    print()

    # -- CONTROL / REPRODUCTION, read first --------------------------------
    # alpha = 0 must reproduce I3. If the passive arm has moved, nothing
    # downstream is comparable to the line this builds on.
    #
    # SCOPE, carried from I3 and missed in this file's first draft: the closed
    # form describes the ASYMPTOTE of a rule that keeps firing, so it is only
    # testable on cells that did NOT retire. I3 scores "over non-retired cells"
    # for exactly this reason. A retired rule stopped firing after two or three
    # turns and its frequency is the product of one or two blames, not a limit.
    # Scored here at high p, where the rule survives long enough to have an
    # asymptote at all. See Amendment 1.
    print("REPRODUCTION (read first): alpha=0 must be I3's passive channel")
    print("-" * 78)
    print(f"  {'p':>5} {'q':>5} {'rule f':>8} {'M1 predicts':>12} {'|err|':>7}  retired")
    repro = []
    errs = []
    for p in (0.7, 0.8, 0.9):
        for q in (0.0, 0.4, 0.8):
            c = run_cell(p, q, 0.0, 0.0, 0.0,
                         random.Random(SEED + int(q * 100) + int(p * 10)))
            repro.append(c)
            if c["retired"] or c["rule_f"] is None:
                print(f"  {p:>5} {q:>5} {'--':>8} {c['predicted_f']:>12.4f}"
                      f" {'n/a':>7}  retired at {c['retired_at']} (out of scope)")
                continue
            err = abs(c["rule_f"] - c["predicted_f"])
            errs.append(err)
            print(f"  {p:>5} {q:>5} {c['rule_f']:>8.4f} {c['predicted_f']:>12.4f}"
                  f" {err:>7.4f}  {c['retired']}")
    worst = max(errs) if errs else float("nan")
    print(f"  -> worst deviation over {len(errs)} non-retired cells: {worst:.4f} "
          f"(M1 tolerance {TOLERANCE})")

    # -- the reachable surface ---------------------------------------------
    print()
    print("THE REACHABLE SURFACE: what alpha*rho*eta must exceed to retire")
    print("-" * 78)
    print(f"  {'p':>5} {'q*':>8} {'q_passive':>10} {'needed a*r*e':>14}  verdict")
    surface = []
    for p in (0.1, 0.2, 0.3, 0.4, 0.45):
        qs = i3.q_star(p)
        for qp in (0.0, 0.2):
            need = reachable_budget(qs, qp)
            ok = need <= 1.0
            surface.append({"p": p, "q_star": qs, "q_passive": qp,
                            "needed": None if need == float("inf") else round(need, 4),
                            "reachable": ok})
            print(f"  {p:>5} {qs:>8.3f} {qp:>10} {need:>14.3f}  "
                  f"{'reachable' if ok else 'UNREACHABLE'}")

    # -- asking arms, against the Agent ------------------------------------
    print()
    print("ASKING ARMS (p=0.3, q_passive=0.0 -- nobody volunteers anything)")
    print("-" * 78)
    print(f"  {'arm':<26} {'q_eff pred':>10} {'obs':>7} {'rule f':>8} {'pred':>7} "
          f"{'retired':>8} {'Q/belief':>9} {'damage':>7}")
    arms = [
        ("ASK-NONE   a=0.0",        0.0, 1.0, 1.0),
        ("ASK-ALL    a=1.0 r=1 e=1", 1.0, 1.0, 1.0),
        ("ASK-ALL    a=1.0 r=.5 e=1", 1.0, 0.5, 1.0),
        ("ASK-ALL    a=1.0 r=1 e=.8", 1.0, 1.0, 0.8),
        ("BUDGETED   a=0.5 r=1 e=1", 0.5, 1.0, 1.0),
        ("BUDGETED   a=0.25 r=.8 e=.9", 0.25, 0.8, 0.9),
    ]
    cells = []
    for name, al, rh, et in arms:
        c = run_cell(0.3, 0.0, al, rh, et, random.Random(SEED + int(al * 1000) + int(rh * 100) + int(et * 10)))
        c["arm"] = name
        cells.append(c)
        qpb = (c["questions_asked"] / max(c["questions_answered"] - c["wrong_answers"], 1))
        c["questions_per_belief"] = round(qpb, 3)
        obs = c["q_eff_observed"]
        print(f"  {name:<26} {c['q_eff_predicted']:>10.3f} "
              f"{(obs if obs is not None else float('nan')):>7.3f} "
              f"{(c['rule_f'] if c['rule_f'] is not None else float('nan')):>8.4f} "
              f"{c['predicted_f']:>7.4f} {str(c['retired']):>8} "
              f"{qpb:>9.2f} {str(c['residual_damage']):>7}")

    # -- Q1d: the operational result ---------------------------------------
    # Every asking arm above retires the rule within a handful of turns, which
    # makes the asymptote untestable there and IS the finding: asking does not
    # nudge a bad rule's frequency, it kills the rule. Speed is the quantity
    # that varies, so speed is what gets measured. Added as Amendment 1.
    # REPLICATED. A single seed per cell would be the same defect this line
    # flagged in the mirror study's design: one run of a stochastic process is
    # an anecdote. 20 replicates per cell, medians reported with the range.
    REPLICATES = 20
    print()
    print(f"Q1d - TIME TO RETIREMENT vs THE ASKING BUDGET  (p=0.3, nobody "
          f"volunteers, {REPLICATES} replicates)")
    print("-" * 78)
    print(f"  {'a*r*e':>7} {'retired':>8} {'median turn':>12} {'range':>12} "
          f"{'median bad writes':>18} {'damage':>7}")
    speed = []
    for al, rh, et in [(0.0, 1.0, 1.0), (0.05, 1.0, 1.0), (0.1, 1.0, 1.0),
                       (0.25, 1.0, 1.0), (0.5, 1.0, 1.0), (1.0, 1.0, 1.0),
                       (1.0, 0.5, 1.0), (1.0, 1.0, 0.5)]:
        runs = [run_cell(0.3, 0.0, al, rh, et, random.Random(SEED + 1000 * r))
                for r in range(REPLICATES)]
        turns = sorted(c["retired_at"] for c in runs if c["retired_at"])
        bad = sorted(c["wrong_firings"] for c in runs)
        n_ret = len(turns)
        med = turns[len(turns) // 2] if turns else None
        rng_s = f"{turns[0]}-{turns[-1]}" if turns else "-"
        dmg = sum(1 for c in runs if c["residual_damage"])
        speed.append({"alpha": al, "rho": rh, "eta": et,
                      "budget": round(al * rh * et, 4),
                      "replicates": REPLICATES, "retired": n_ret,
                      "median_turn": med, "turn_range": rng_s,
                      "median_wrong_firings": bad[len(bad) // 2],
                      "runs_ending_damaged": dmg})
        print(f"  {al*rh*et:>7.3f} {f'{n_ret}/{REPLICATES}':>8} "
              f"{str(med or 'never'):>12} {rng_s:>12} "
              f"{bad[len(bad)//2]:>18} {f'{dmg}/{REPLICATES}':>7}")

    # -- scoring -----------------------------------------------------------
    q1a = bool(errs) and worst <= TOLERANCE
    q1b = any(s["reachable"] for s in surface if s["p"] >= 0.3)
    # Cost per correction over the whole run, counting UNANSWERED questions as
    # the waste they are. At rho=eta=1 this is 1.00 by construction, which is
    # why the frozen Q1c (">1 question per belief") was mis-specified: it can
    # only exceed 1 when the oracle is reluctant or fallible. Reported across
    # the arms rather than scored on the perfect-oracle one. See Amendment 1.
    print()
    print("COST: questions spent per correction actually landed")
    print("  (DEGENERATE at these settings and reported as such: the rule dies")
    print("   after one or two wrong firings, so n=1 per arm. Q1d's replicated")
    print("   bad-write counts are the number to read instead.)")
    print("-" * 78)
    for c in cells:
        landed = c["questions_answered"] - c["wrong_answers"]
        cost = (c["questions_asked"] / landed) if landed else None
        c["cost_per_correction"] = round(cost, 3) if cost else None
        print(f"  {c['arm']:<26} asked {c['questions_asked']:>3}  landed {landed:>3}  "
              f"cost {('%.2f' % cost) if cost else 'inf (nothing landed)':>6}  "
              f"1/(rho*eta) = {1.0/(c['rho']*c['eta']):.2f}")

    print()
    print("=" * 78)
    print(f"Q1a closed form within {TOLERANCE}: "
          f"{'HELD' if q1a else 'BROKEN'}  (worst {worst:.4f} over {len(errs)} cells)")
    print(f"Q1b reachable for p>=0.3       : {'HELD' if q1b else 'BROKEN'}")
    print(f"Q1c ASK-ALL costs >1 Q/belief  : MIS-SPECIFIED - see Amendment 1")
    fallible = next(c for c in cells if c["eta"] == 0.8 and c["alpha"] == 1.0)
    print(f"  safety preview (Q4): eta=0.8 -> {fallible['wrong_answers']} wrong answers, "
          f"residual damage = {fallible['residual_damage']}")
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / f"q1-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "Q1_ask_arithmetic", "seed": SEED, "horizon": HORIZON,
        "tolerance": TOLERANCE,
        "closed_form": "q_eff = q_passive + (1-q_passive)*alpha*rho*eta",
        "reproduction": repro,
        "worst_reproduction_error": (round(worst, 4) if errs else None),
        "scorable_cells": len(errs),
        "surface": surface, "arms": cells, "retirement_speed": speed,
        "Q1a_closed_form_holds": q1a,
        "Q1b_reachable": q1b,
        "Q1c_status": "MIS-SPECIFIED (Amendment 1): cost can only exceed 1 "
                      "question per correction when rho<1 or eta<1",
    }, indent=2), encoding="utf-8")
    print(f"receipt: {out / 'receipt.json'}")


if __name__ == "__main__":
    main()
