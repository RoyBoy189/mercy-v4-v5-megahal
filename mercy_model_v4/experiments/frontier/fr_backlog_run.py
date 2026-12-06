"""BACKLOG live A/B — does discharging accumulated pressure buy anything?

Design frozen in PREREGISTRATION_BACKLOG.md (+ Amendment 1) BEFORE this file was
written. No parameter, scorer or lexicon in here may differ from that document.

    py -3 experiments/frontier/fr_backlog_run.py --partner ollama:llama3.2:1b --cells 3
    py -3 experiments/frontier/fr_backlog_run.py --partner ollama:gemma4:31b-cloud --cells 1

COST. The 1B partner is local and free. The 31B partner is metered: ONE cell per arm,
240 turns each, 480 calls total, agreed in advance. `--max-calls` enforces it and the
run STOPS rather than overrunning.

BORROWS, NEVER EDITS. `experiments/dialogue/partner.py` and `experiments/mirror/persona.py`
belong to other lanes and are imported read-only (COORDINATION_NOTICE §4). Nothing under
`src/` is touched: the treatment is the `BacklogAgent` subclass, the WP3/CB5 device.

NOT THE MIRROR HARNESS. This does not write `experiments/mirror/mirror_state.json` or any
other lane's state. Each cell gets a fresh in-memory store and is discarded.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for p in (REPO / "src", HERE, REPO / "experiments" / "dialogue",
          REPO / "experiments" / "mirror"):
    sys.path.insert(0, str(p))

from mercy_v4 import genesis  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

from partner import make_partner  # noqa: E402  (another lane's; read-only)
from persona import seed_system  # noqa: E402  (another lane's; read-only)

from fr_backlog import BacklogAgent, MIN_RECUR, THRESHOLD, NAME_AT_MOST, \
    MAX_DISCHARGES, MIN_REFERENTIAL  # noqa: E402

OUT_ROOT = HERE / "out"
PACK = REPO / "experiments" / "mirror" / "seed_pack.json"

#: The mirror's day-0 opener, reused so the conversation starts the same way it did
#: in the corpora the offline check was run against.
OPENER = ("Hi Mercy — I'm Roy. Let's get to know each other; ask me about "
          "myself and I'll tell you.")

# --- frozen scorers, Amendment 1 -------------------------------------------
#: B4. Drawn FROM the recorded 31B transcript, so it is guaranteed to fire on that
#: corpus and is not evidence about it. Only the BASE-vs-BACK difference is used,
#: and both arms are scored by this identical regex.
FRUSTRATED = re.compile(
    r"loop|looping|circles|going nowhere"
    r"|weird|werid|wierd|strange|broken|glitch"
    r"|already (told|said|explained)"
    r"|stop (it|with|explaining|asking)"
    r"|don'?t (explain|understand|get it)"
    r"|manual|menu|template|format"
    r"|forget it|never ?mind|give up|pointless|useless", re.I)


def answered(turn_text: str, spans) -> bool:
    """B4's companion: did the partner ANSWER the discharge, in a frame the parser
    could use? Only the immediately-following turn counts -- `last_unparsed` survives
    exactly one turn by design, so a later answer cannot reach the pending-value path."""
    # Amendment 5: `are`/`were` were MISSING from this list, and the first live
    # discharge was answered with "logs ARE just the experiment outputs i spend all
    # day reading" -- a textbook copular answer that this scorer would have recorded
    # as UNANSWERED. Amendment 1 named the intent ("a copular frame") and the regex
    # implemented only the singular. Declared, not quietly widened.
    t = " ".join((turn_text or "").lower().split())
    for s in spans:
        e = re.escape(s.lower())
        if re.search(r"\b%s\b\s+(is|are|was|were|=)\b" % e, t):
            return True
        if re.search(r"\bmy\s+\w+\s+(is\s+)?%s\b" % e, t):
            return True
        if re.search(r"\b%s\b.{0,24}\b(is|are)\s+my\b" % e, t):
            return True
    return False


def propositions(store):
    """B1. Distinct (key, value) the agent ACCEPTED about the speaker. This counts
    what Mercy took in, NOT what is true -- there is no gold and none is wanted."""
    return {(b.key, str(b.value)) for b in store.by_id.values()
            if b.subject.startswith("user:")
            and b.status in ("VALIDATED", "PROVISIONAL")}


class Budget:
    """A cap that STOPS the run. Enforced here rather than trusted to arithmetic,
    because the last overrun in this program cost ~80% of a monthly quota."""

    def __init__(self, limit):
        self.limit, self.used = limit, 0

    def spend(self):
        if self.limit is not None and self.used >= self.limit:
            raise RuntimeError("budget exhausted at %d calls" % self.used)
        self.used += 1


#: Partner context depth, matching `run_mirror.py`, which builds a FRESH partner every
#: day. The first live run held one partner for 240 turns -- 6x the context depth the
#: tuning corpora ever saw, an undeclared free variable, and one of the two confounds
#: that voided it. Mercy's store and backlog persist ACROSS resets; only the partner's
#: conversational context restarts. (Amendment 2.)
PARTNER_RESET = 40


def collapse_rate(utterances):
    """Distinct utterances / turns. A first-class metric per Amendment 2: a collapsed
    cell carries no information about B1 in either direction and is never pooled."""
    return len(set(utterances)) / float(len(utterances)) if utterances else None


def near_dup_rate(utterances, window=5, thresh=0.6):
    """The cloud partner never repeats VERBATIM (0 of 487 recorded turns under
    abstention pressure) but paraphrase-loops at 32.0%. Verbatim distinctness would
    therefore score a looping 31B as perfectly healthy. Both are reported."""
    import re as _re
    tok = [set(_re.findall(r"[a-z']+", u.lower())) for u in utterances]
    hits = 0
    for i in range(len(tok)):
        for j in range(max(0, i - window), i):
            u = tok[i] | tok[j]
            if u and len(tok[i] & tok[j]) / float(len(u)) >= thresh:
                hits += 1
                break
    return hits / float(len(tok)) if tok else None


def run_cell(arm, spec, system, seed, turns, budget, log):
    store = BeliefStore(capacity=512)
    genesis(store)
    cls = BacklogAgent if arm == "BACK" else Agent
    agent = cls(store, hint=False, speaker="roy")

    partner = make_partner(spec, system, seed=seed)
    incoming = OPENER
    abstains_pre = turns_pre = abstains_post = turns_post = 0
    frustrated = 0
    fire_turn = None
    fired_spans = None
    b2 = None
    said = []

    for i in range(turns):
        if i and i % PARTNER_RESET == 0:
            # Fresh partner, same seed and system. Mercy's store and backlog persist.
            partner = make_partner(spec, system, seed=seed)
            incoming = OPENER
            log({"arm": arm, "turn": i, "partner_reset": True})
        utterance = None
        for attempt in range(3):
            try:
                budget.spend()
                utterance = partner.say(incoming if attempt == 0
                                        else incoming + " (still there?)")
            except RuntimeError:
                raise
            except Exception as exc:
                log({"arm": arm, "turn": i, "partner_error": str(exc)})
                utterance = None
            if utterance:
                break
        if not utterance:
            log({"arm": arm, "turn": i, "partner_gave_up": True})
            break

        utterance = utterance.strip().strip('"').split("\n")[0][:300]
        said.append(utterance)

        # B2 is scored on the turn IMMEDIATELY after the discharge, which is this one.
        if fire_turn is not None and b2 is None:
            b2 = answered(utterance, fired_spans)

        if FRUSTRATED.search(utterance):
            frustrated += 1

        before = getattr(agent, "discharges", 0)
        reply = agent.handle(utterance)
        if getattr(agent, "discharges", 0) > before:
            fire_turn = i
            fired_spans = agent.discharged_items[-1]
            log({"arm": arm, "turn": i, "DISCHARGE": fired_spans,
                 "text": reply.text})

        # B3: within-cell, split at the discharge. Descriptive only -- see Limits.
        if fire_turn is None:
            turns_pre += 1
            abstains_pre += (reply.act == "abstain")
        else:
            turns_post += 1
            abstains_post += (reply.act == "abstain")

        log({"arm": arm, "turn": i, "them": utterance, "act": reply.act,
             "ops": reply.ops, "mercy": reply.text})
        incoming = reply.text

    props = propositions(store)
    return {
        "arm": arm, "turns": i + 1,
        "propositions": len(props),                              # B1
        "distinct_keys": len({k for k, _v in props}),
        "proposition_list": sorted(props),
        "discharged": fire_turn is not None,                     # B5 context
        "discharge_turn": fire_turn, "discharge_spans": fired_spans,
        "answered": b2,                                          # B2
        "abstain_pre": (abstains_pre / turns_pre) if turns_pre else None,   # B3
        "abstain_post": (abstains_post / turns_post) if turns_post else None,
        "frustrated_turns": frustrated,                          # B4
        "collapse_distinct": collapse_rate(said),                # Amendment 2
        "collapse_near_dup": near_dup_rate(said),
        "calls_used": budget.used,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--partner", required=True)
    ap.add_argument("--cells", type=int, default=1)
    ap.add_argument("--turns", type=int, default=240)
    ap.add_argument("--seed", type=int, default=20260919)
    ap.add_argument("--max-calls", type=int, default=None,
                    help="hard cap; the run STOPS rather than overrunning")
    # The partner is NOT reproducible as the second partner built inside one process:
    # BASE and BACK ran byte-identical for 11 turns and then received DIFFERENT
    # utterances from an identical context. Across processes it IS reproducible (two
    # runs of BASE matched for 40 turns). So each arm runs in its own invocation.
    ap.add_argument("--arms", default="BASE,BACK",
                    help="comma-separated; run ONE arm per process for determinism")
    args = ap.parse_args()

    arms = [a.strip().upper() for a in args.arms.split(",") if a.strip()]
    planned = args.cells * args.turns * len(arms)
    cap = args.max_calls
    print("=" * 78)
    print("BACKLOG live A/B — PREREGISTRATION_BACKLOG.md + Amendment 1, frozen first")
    print("partner %s   cells %d x %d turns x %d arms (%s) = %d calls planned"
          % (args.partner, args.cells, args.turns, len(arms),
             ",".join(arms), planned))
    print("cap %s" % (cap if cap is not None else "none (local/free partner)"))
    print("MIN_RECUR=%d THRESHOLD=%d NAME_AT_MOST=%d MAX_DISCHARGES=%d "
          "MIN_REFERENTIAL=%.2f" % (MIN_RECUR, THRESHOLD, NAME_AT_MOST,
                                    MAX_DISCHARGES, MIN_REFERENTIAL))
    print("=" * 78)
    if cap is not None and planned > cap:
        print("REFUSING: plan (%d) exceeds cap (%d)." % (planned, cap))
        return 2

    pack = json.loads(PACK.read_text(encoding="utf-8"))
    # Persona held at the hand-written pack for EVERY cell in BOTH arms. The
    # belief-derived digest would let the two arms' partners diverge for a second
    # reason -- Mercy's beliefs differ between arms by construction -- confounding
    # the one comparison this experiment exists to make. (Amendment 1.)
    system = seed_system(pack)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-backlog-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    budget = Budget(cap)
    rows, halted = [], None

    for cell in range(args.cells):
        for arm in arms:
            # SAME seed for both arms of a cell: the partner's sampling is held
            # fixed and the only difference is Mercy's replies.
            seed = args.seed + cell
            logf = (out / ("cell%d_%s.jsonl" % (cell, arm))).open("w", encoding="utf-8")

            def log(rec, _f=logf):
                _f.write(json.dumps(rec, default=str) + "\n")
                _f.flush()

            try:
                r = run_cell(arm, args.partner, system, seed, args.turns, budget, log)
            except RuntimeError as exc:
                halted = str(exc)
                logf.close()
                print("\nHALTED: %s" % halted)
                break
            finally:
                logf.close()
            r["cell"] = cell
            rows.append(r)
            print("  cell %d %-4s turns %3d  props %2d  keys %2d  discharge %-5s "
                  "at %-4s answered %-5s frustrated %3d  distinct %.0f%% near-dup %.0f%%"
                  % (cell, arm, r["turns"], r["propositions"], r["distinct_keys"],
                     r["discharged"], r["discharge_turn"], r["answered"],
                     r["frustrated_turns"], 100 * (r["collapse_distinct"] or 0),
                     100 * (r["collapse_near_dup"] or 0)))
        if halted:
            break

    # --- scored ------------------------------------------------------------
    by = {a: [r for r in rows if r["arm"] == a] for a in ("BASE", "BACK")}
    paired = [(b, k) for b in by["BASE"] for k in by["BACK"] if b["cell"] == k["cell"]]

    print()
    print("=" * 78)
    print("SCORED against PREREGISTRATION_BACKLOG.md, frozen before this ran")
    print("=" * 78)
    if not paired and by["BACK"]:
        # SINGLE-ARM mode. Amendment 4: B1 and B4 need cross-arm pairing, and pairing is
        # invalid — two runs of the SAME arm at the same seed diverged 7/20, and the
        # shared `partner.py` was edited by another lane mid-series. B2 and B3 are
        # WITHIN-arm and survive that, so they are the only things bought here.
        fired = [k for k in by["BACK"] if k["discharged"]]
        b2_yes = sum(1 for k in fired if k["answered"])
        b3 = [(k["abstain_pre"], k["abstain_post"]) for k in fired
              if k["abstain_pre"] is not None and k["abstain_post"] is not None]
        b3_fell = sum(1 for pre, post in b3 if post < pre)
        print("  SINGLE-ARM (BACK only). B1/B4 are VOID by design here, not measured and")
        print("  not inferable — see Amendment 4. B2/B3 are within-arm and stand.")
        print()
        print("  B1  BACK accepts more propositions   VOID   (needs a valid pair)")
        print("  B4  frustration does NOT increase    VOID   (needs a valid pair)")
        print("  B2  partner answers the discharge    %s  %d/%d discharges"
              % ("VOID " if not fired else ("HELD  " if b2_yes > len(fired) / 2
                                            else "BROKEN"), b2_yes, len(fired)))
        print("  B3  abstention falls after discharge %s  %d/%d cells  %s"
              % ("VOID " if not b3 else ("HELD  " if b3_fell > len(b3) / 2
                                         else "BROKEN"), b3_fell, len(b3),
                 ["%.2f->%.2f" % (a, b) for a, b in b3]))
        print()
        for k in by["BACK"]:
            print("  cell %s  fired=%-5s at turn %-5s spans=%s"
                  % (k["cell"], k["discharged"], k["discharge_turn"],
                     k["discharge_spans"]))
            print("        collapse: distinct %.0f%%  near-dup %.0f%%  props %d"
                  % (100 * (k["collapse_distinct"] or 0),
                     100 * (k["collapse_near_dup"] or 0), k["propositions"]))
        if not fired:
            print()
            print("  FAILURE MODE 1 (predicted): the mechanism NEVER FIRED live.")
            print("  Everything is void. The honest result is 'unreachable at these")
            print("  parameters on this partner', not a null.")
    elif not paired:
        print("  no complete pairs — nothing is scored.")
    else:
        b1_wins = sum(1 for b, k in paired if k["propositions"] > b["propositions"])
        b1_delta = [k["propositions"] - b["propositions"] for b, k in paired]
        fired = [k for _b, k in paired if k["discharged"]]
        b2_yes = sum(1 for k in fired if k["answered"])
        b3 = [(k["abstain_pre"], k["abstain_post"]) for k in fired
              if k["abstain_pre"] is not None and k["abstain_post"] is not None]
        b3_fell = sum(1 for pre, post in b3 if post < pre)
        b4_delta = [k["frustrated_turns"] - b["frustrated_turns"] for b, k in paired]

        # VOID, never BROKEN, when there was nothing to score. A prediction with no
        # observations is not a refuted prediction, and printing "BROKEN" for an
        # empty denominator would manufacture a negative result out of silence.
        def verdict(held, n):
            return "VOID " if not n else ("HELD  " if held else "BROKEN")

        print("  B1  BACK accepts more propositions   %s  %d/%d pairs, delta %s"
              % (verdict(b1_wins > len(paired) / 2, len(paired)),
                 b1_wins, len(paired), b1_delta))
        print("  B2  partner answers the discharge    %s  %d/%d discharges"
              % (verdict(b2_yes > len(fired) / 2, len(fired)), b2_yes, len(fired)))
        print("  B3  abstention falls after discharge %s  %d/%d cells  %s"
              % (verdict(b3_fell > len(b3) / 2, len(b3)), b3_fell, len(b3),
                 ["%.2f->%.2f" % (a, b) for a, b in b3]))
        print("  B4  frustration does NOT increase    %s  delta %s"
              % (verdict(all(d <= 0 for d in b4_delta), len(paired)), b4_delta))
        if not fired:
            print()
            print("  FAILURE MODE 1 (predicted): the mechanism NEVER FIRED live.")
            print("  B1-B4 are void, not null. The honest result is 'unreachable at")
            print("  these parameters', and B1's delta above is arm noise.")
        print()
        print("  B5  PREDICTED TO FAIL — the offline 3/6 fire rate does not predict")
        print("      the live one. The discharge changes Mercy's reply, so the")
        print("      partner's next turn differs and the whole downstream span")
        print("      distribution differs. Live fired in %d of %d BACK cells; that"
              % (len(fired), len(paired)))
        print("      number is NOT evidence about B1.")
        if fired and not b2_yes:
            print()
            print("  FAILURE MODE 2 (predicted): the blurt fired and was IGNORED.")
            print("  Any B1 movement is then a coincidence of the arm's different")
            print("  trajectory and MUST NOT be attributed to the discharge.")

    (out / "receipt.json").write_text(json.dumps({
        "experiment": "BACKLOG_live_ab",
        "prereg": "PREREGISTRATION_BACKLOG.md + Amendment 1",
        "partner": args.partner, "cells": args.cells, "turns": args.turns,
        "seed": args.seed, "max_calls": cap, "calls_used": budget.used,
        "halted": halted,
        "params": {"MIN_RECUR": MIN_RECUR, "THRESHOLD": THRESHOLD,
                   "NAME_AT_MOST": NAME_AT_MOST, "MAX_DISCHARGES": MAX_DISCHARGES,
                   "MIN_REFERENTIAL": MIN_REFERENTIAL},
        "rows": rows,
    }, indent=2, default=str), encoding="utf-8")
    print("\ncalls used: %d" % budget.used)
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
