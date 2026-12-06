"""ASK — live run of the ask channel. Design frozen in PREREGISTRATION_ASK.md.

    py -3 experiments/frontier/fr_ask_run.py --cells 3 --turns 200

ZERO METERED CALLS. `ollama:llama3.2:1b` is local and free; the runner refuses any spec
that is not llama3.2 rather than trusting the caller. The 31B budget is spent.

WHAT THIS IS FOR. Five mechanisms went into `src/mercy_v4/` over two days and none was
measured against a partner. `DO_NOT_REPEAT_20260917.md` §2 lists five earlier mechanisms of
the same family that each moved a process metric and none of which moved correctness, and
its rule is "measure how often the path executes, and state the success metric in units of
true beliefs." This does that and proposes nothing.

SINGLE ARM, deliberately. `PREREGISTRATION_BACKLOG.md` Amendment 4: this partner is not
reproducible run to run -- two runs of the SAME arm at the SAME seed matched 7 of 20 turns
-- so a cross-arm delta at this n is sampling noise. Predictions are within-arm against
recorded historical baselines instead.

BORROWS, NEVER EDITS. `dialogue/partner.py` and `mirror/persona.py` are other lanes' files,
imported read-only (COORDINATION_NOTICE §4), and their hashes are pinned before and after
because `partner.py` was edited mid-series on 09-19 and invalidated a comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for p in (REPO / "src", HERE, REPO / "experiments" / "dialogue",
          REPO / "experiments" / "mirror"):
    sys.path.insert(0, str(p))

from mercy_v4 import genesis, inquiry, preferences  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

from partner import make_partner  # noqa: E402  (another lane's; read-only)
from persona import seed_system  # noqa: E402  (another lane's; read-only)

from fr_backlog_run import (Budget, PARTNER_RESET, collapse_rate,  # noqa: E402
                            near_dup_rate, FRUSTRATED)

OUT_ROOT = HERE / "out"
PACK = REPO / "experiments" / "mirror" / "seed_pack.json"

#: Same opener the corpora used, so the conversation starts where they started.
OPENER = ("Hi Mercy — I'm Roy. Let's get to know each other; ask me about "
          "myself and I'll tell you.")

#: Files owned by other lanes whose content must not move under the run.
PINNED = ("experiments/dialogue/partner.py",
          "experiments/mirror/persona.py",
          "experiments/mirror/seed_pack.json")


def hashes():
    return {p: hashlib.sha256((REPO / p).read_bytes()).hexdigest() for p in PINNED}


def seed_store(store, log):
    """Give Mercy something to disagree FROM, via the public observe().

    The dispute mechanism needs a belief confirmed >=2 times before it will argue, and
    replay of the 600-turn ASK run fired it **once in 600 turns** — because intake
    produces mostly one-off junk, so almost nothing ever reaches two confirmations.
    That is the SATURATE finding a third time: a mechanism with nothing to work on.

    Seeding separates "the mechanism is wrong" from "the mechanism is starved". Kimi's
    22 adjudicated propositions, at OBSERVED FREQUENCY and in turn order, exactly as
    `fr_saturate.py` seeds them — repetition is what builds confirmations, and seeding
    once would guarantee no dispute ever fires, for a construction reason.
    """
    from fr_saturate import propositions_by_corpus
    from mercy_v4.agent import WEIGHT
    by = propositions_by_corpus()
    pairs = by.get("llama") or next(iter(by.values()), [])
    for _turn, k, v in pairs:
        store.observe(k, v, WEIGHT["confirmed"], subject="user:roy")
    held = {(b.key, str(b.value)): b.confirmations
            for b in store.by_id.values()
            if b.subject == "user:roy" and b.status in ("VALIDATED", "PROVISIONAL")}
    log({"seeded": len(pairs), "distinct": len(held),
         "confirmed_2plus": sum(1 for c in held.values() if c >= 2)})
    return held


def run_cell(cell, spec, system, seed, turns, budget, log, seeded=False):
    store = BeliefStore(capacity=512)
    genesis(store)
    if seeded:
        seed_store(store, log)
    agent = Agent(store, hint=False, speaker="roy")

    partner = make_partner(spec, system, seed=seed)
    incoming = OPENER
    said = []
    i = -1

    for i in range(turns):
        if i and i % PARTNER_RESET == 0:
            partner = make_partner(spec, system, seed=seed)
            incoming = OPENER
            log({"turn": i, "partner_reset": True})

        utterance = None
        for attempt in range(3):
            try:
                budget.spend()
                utterance = partner.say(incoming if attempt == 0
                                        else incoming + " (still there?)")
            except RuntimeError:
                raise
            except Exception as exc:
                log({"turn": i, "partner_error": str(exc)})
                utterance = None
            if utterance:
                break
        if not utterance:
            log({"turn": i, "partner_gave_up": True})
            break

        utterance = utterance.strip().strip('"').split("\n")[0][:300]
        said.append(utterance)

        # E1b is read BEFORE handling: `preferences.read` is what the agent itself
        # consults, so calling it here measures the same predicate on the same text
        # without depending on which branch the agent happened to take.
        wish = preferences.read(utterance)

        # The FOCUS IN EFFECT WHEN THIS TURN IS PARSED, captured before `handle` for the
        # same reason `wish` is: afterwards it reflects whichever branch the agent took.
        #
        # Without it a saved-cell replay does not merely lose information, it LIES:
        # `perception.focus_assertion(text, focus_key)` is focus-dependent, so replaying
        # from a receipt reconstructs with `focus_key=None` and reports "no decline"
        # where the live run had a focus and declined. Measured 2026-09-21 — the receipt
        # `fl-ask-20260921T022819Z` carries no session state of any kind, which is why
        # the `it's <junk>` cascade could only be reconstructed by hand.
        #
        # `focus_*_after` is deliberately NOT recorded: it equals the next turn's
        # `focus_*_before`, so it would be redundant except across a cell boundary.
        focus_key_before = agent.focus_key
        focus_subject_before = agent.session.focus_subject

        reply = agent.handle(utterance)
        rec = {"turn": i, "them": utterance, "act": reply.act,
               "ops": reply.ops, "mercy": reply.text,
               "focus_key_before": focus_key_before,
               "focus_subject_before": focus_subject_before,
               "frustrated": bool(FRUSTRATED.search(utterance))}
        if wish:
            rec["preference"] = list(wish)
        # E4: the induced surface, if the loop produced one. Already carried by
        # `_induce_from_unparsed` via ops["induced"] -- nothing is forced here.
        if reply.ops and reply.ops.get("induced"):
            rec["induced"] = reply.ops["induced"]
        # E3a needs to know which SHAPE of question was asked. A closed question names
        # a key Mercy guessed; an open one does not, and Q1 assumed a single rho.
        if reply.act == "abstain" and reply.text.rstrip().endswith("?"):
            rec["asked"] = "closed" if store and agent.session.proposed_key else "open"
            rec["asked_about"] = agent.session.awaiting_key_for
        log(rec)
        incoming = reply.text

    disputes = agent.session.disputed and len(agent.session.disputed) or 0
    live = [b for b in store.by_id.values()
            if b.subject.startswith("user:")
            and b.status in ("VALIDATED", "PROVISIONAL")]
    rules = [b for b in store.by_id.values() if b.key.startswith("pattern:")]
    cues = [b for b in store.by_id.values() if b.key.startswith("cue:")]
    prefs = [b for b in store.by_id.values() if b.key.startswith("prefers:")]
    return {
        "cell": cell, "turns": i + 1,
        "propositions": len({(b.key, str(b.value)) for b in live}),
        "disputes": disputes,
        "rules_learned": len(rules),
        "rule_surfaces": sorted(b.key[len("pattern:"):] for b in rules),
        "cues_learned": len(cues),
        "preferences_held": {b.key: str(b.value) for b in prefs},
        "collapse_distinct": collapse_rate(said),
        "collapse_near_dup": near_dup_rate(said),
        "calls_used": budget.used,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--partner", default="ollama:llama3.2:1b")
    ap.add_argument("--cells", type=int, default=3)
    ap.add_argument("--turns", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20260920)
    ap.add_argument("--max-calls", type=int, default=None)
    ap.add_argument("--seed-store", action="store_true",
                    help="pre-seed adjudicated propositions so dispute has "
                         "something to disagree FROM (SATURATE method)")
    ap.add_argument("--allow-metered", action="store_true",
                    help="opt in to a non-local partner; requires --max-calls")
    args = ap.parse_args()

    # Refuse, rather than trust. The one budget overrun in this program cost ~80% of a
    # monthly quota, and a typo in a model name is all it would take again. A metered
    # partner needs BOTH an explicit opt-in and an explicit cap -- neither alone.
    if not args.partner.startswith("ollama:llama3.2"):
        if not args.allow_metered:
            print("REFUSING: %r is metered. Pass --allow-metered with --max-calls."
                  % args.partner)
            return 2
        if args.max_calls is None:
            print("REFUSING: a metered partner requires --max-calls.")
            return 2
        print("METERED PARTNER: %s, hard cap %d calls." % (args.partner, args.max_calls))

    before = hashes()
    print("=" * 76)
    print("ASK — PREREGISTRATION_ASK.md, frozen before this instrument existed")
    print("partner %s (local, free)   %d cells x %d turns, single arm"
          % (args.partner, args.cells, args.turns))
    print("=" * 76)

    pack = json.loads(PACK.read_text(encoding="utf-8"))
    system = seed_system(pack)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-ask-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    budget = Budget(args.max_calls)
    rows, halted = [], None

    for cell in range(args.cells):
        logf = (out / ("cell%d.jsonl" % cell)).open("w", encoding="utf-8")

        def log(rec, _f=logf):
            _f.write(json.dumps(rec, default=str) + "\n")
            _f.flush()

        try:
            r = run_cell(cell, args.partner, system, args.seed + cell,
                         args.turns, budget, log, seeded=args.seed_store)
        except RuntimeError as exc:
            halted = str(exc)
            logf.close()
            print("\nHALTED: %s" % halted)
            break
        finally:
            logf.close()
        rows.append(r)
        print("  cell %d  turns %3d  props %2d  rules %2d  cues %3d  "
              "distinct %.0f%%  near-dup %.0f%%"
              % (cell, r["turns"], r["propositions"], r["rules_learned"],
                 r["cues_learned"], 100 * (r["collapse_distinct"] or 0),
                 100 * (r["collapse_near_dup"] or 0)))
        if r["preferences_held"]:
            print("        preferences: %s" % r["preferences_held"])

    after = hashes()
    drifted = [p for p in PINNED if before[p] != after[p]]
    if drifted:
        print("\n*** ANOTHER LANE EDITED A PINNED FILE MID-RUN: %s" % drifted)
        print("*** Comparisons across this run are unsound. Reported, not hidden.")

    (out / "receipt.json").write_text(json.dumps({
        "experiment": "ASK_live_ask_channel",
        "prereg": "PREREGISTRATION_ASK.md",
        "partner": args.partner, "cells": args.cells, "turns": args.turns,
        "seed": args.seed, "calls_used": budget.used, "halted": halted,
        "pinned_before": before, "pinned_after": after, "pinned_drifted": drifted,
        "params": {"STEEP_AT": inquiry.STEEP_AT,
                   "RANK_MIN": inquiry.RANK_MIN, "RANK_MAX": inquiry.RANK_MAX,
                   "PARTNER_RESET": PARTNER_RESET},
        "rows": rows,
    }, indent=2, default=str), encoding="utf-8")
    local = args.partner.startswith("ollama:llama3.2")
    print("\ncalls used: %d  (%s)"
          % (budget.used, "local, free" if local else "METERED"))
    print("receipt: %s" % (out / "receipt.json"))
    print("\nscore with:  py -3 experiments/frontier/fr_inquiry_outcome.py %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
