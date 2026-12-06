"""Run one day of the Mirror study (prereg: docs/MIRROR_STUDY_PREREG.md).

  py -3 experiments/mirror/run_mirror.py --day 0          # seed day
  py -3 experiments/mirror/run_mirror.py --day 3          # mirror day

State: mirror_state.json (autosaved every turn; carried between days).
Traces: mirror_state.traces.jsonl — longitudinal record; aggregate with
experiments/regret/report.py.

Day 0 uses the hand-written seed pack. Days 1+ regenerate the partner's
system prompt from yesterday's store via persona.digest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_DIR = HERE
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "dialogue"))
sys.path.insert(0, str(HERE))

from mercy_v4 import BeliefStore, genesis, load, load_session, save  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from partner import make_partner  # noqa: E402
from persona import digest, digest_facts, seed_system  # noqa: E402

STATE = RUN_DIR / "mirror_state.json"

_VOCAB_CACHE = REPO / "experiments" / "asking_live" / "key_vocab.json"


def _key_vocabulary() -> set:
    """Content words from keys the parser demonstrably emits. Cached: harvesting
    re-parses the whole corpus, and this runs once per day-cell."""
    import json as _json
    if _VOCAB_CACHE.exists():
        return set(_json.loads(_VOCAB_CACHE.read_text(encoding="utf-8")))
    import re as _re
    from mercy_v4.parser import cascade
    corpus = (REPO / "experiments" / "generator" / "out" / "cloud-corpus-v1"
              / "corpus.jsonl")
    vocab = set()
    for line in corpus.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = _json.loads(line)
        if r.get("type") != "fact":
            continue
        p = cascade.rule_predict({"text": r["text"].strip(), "context": {}})
        if p.get("op") == "observe" and p.get("key"):
            for w in _re.split(r"[^a-z]+", p["key"].lower()):
                if len(w) > 3:
                    vocab.add(w)
    _VOCAB_CACHE.parent.mkdir(parents=True, exist_ok=True)
    _VOCAB_CACHE.write_text(_json.dumps(sorted(vocab)), encoding="utf-8")
    return vocab

OPENER_0 = ("Hi Mercy — I'm Roy. Let's get to know each other; ask me about "
            "myself.")
OPENER_N = ("Morning Mercy! Before we start: tell me — what do you know "
            "about me?")


def log(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def snapshot(store) -> list:
    """Every live belief, flat. Used at BOOT and at day end.

    Both ends are needed: restart fidelity (metric 7) is a comparison of the
    state as day N left it against the state as day N+1 loaded it, and until
    now only one of those two was ever written down.
    """
    return sorted(
        ({"subject": b.subject, "key": b.key, "value": b.value,
          "status": b.status, "confidence": round(b.truth.confidence, 4),
          "frequency": round(b.truth.frequency, 4),
          "confirmations": b.confirmations}
         for b in store.by_id.values() if b.status in ("VALIDATED", "PROVISIONAL")),
        key=lambda r: (r["subject"], r["key"], r["value"]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", type=int, required=True)
    ap.add_argument("--turns", type=int, default=40)
    ap.add_argument("--partner", default="ollama:llama3.2:1b")
    ap.add_argument("--persona", default="mirror", choices=("mirror", "seed"),
                    help="mirror = partner regenerated from Mercy's beliefs each "
                         "day (the study). seed = partner regenerated from the "
                         "day-0 seed pack each day (the CONTROL). Everything else "
                         "identical, so a day-over-day change in the mirror arm "
                         "that also appears here is not caused by the feedback.")
    ap.add_argument("--ask-alpha", type=float, default=0.0,
                    help="probability of asking on an abstention. 0.0 = today's "
                         "behaviour, and the baseline arm.")
    ap.add_argument("--ask-policy", default="random", choices=("random", "targeted"),
                    help="random = spend on any abstention. targeted = spend only "
                         "on abstentions naming a key Mercy already carries "
                         "(AL0's fact-strict bucket). Budget-matched against "
                         "random by --ask-budget.")
    ap.add_argument("--ask-budget", type=int, default=0,
                    help="max questions per day (0 = unbounded). Used to match "
                         "the targeted arm's spend to a random arm's.")
    ap.add_argument("--shipped-ask-budget", type=int, default=None,
                    help="override Agent.ASK_BUDGET. The shipped `_maybe_ask` "
                         "(another process, 2026-09-13) fires on the same "
                         "abstention path as this harness's asking, so running "
                         "both measures neither. Set 0 to isolate.")
    ap.add_argument("--seed", type=int, default=None,
                    help="sampling seed, passed to the partner and logged. "
                         "Without it no run is reproducible.")
    ap.add_argument("--dir", default=None,
                    help="run directory; default = this folder. Use a throwaway "
                         "copy for smoke tests.")
    args = ap.parse_args()
    if args.dir:
        global RUN_DIR, STATE
        RUN_DIR = Path(args.dir)
        STATE = RUN_DIR / "mirror_state.json"


    day_log = RUN_DIR / f"day_{args.day:02d}.jsonl"
    if args.day == 0 and STATE.exists():
        print("day 0 state already exists; refusing to overwrite. "
              "Move mirror_state.json or start from a higher day.")
        return 2

    if STATE.exists():
        store = load(STATE)
        agent = Agent(store, speaker="roy")
        # retraction handle is memory, not conversation (same as run.py)
        agent.last_belief_id = load_session(STATE).get("last_belief_id")
    else:
        store = BeliefStore(capacity=512)
        genesis(store)
        agent = Agent(store, speaker="roy")
        save(store, STATE)  # state exists from first boot, even on a 0-turn day

    pack_path = HERE / "seed_pack.json"
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    sha = hashlib.sha256(pack_path.read_bytes()).hexdigest()[:16]

    # Both branches take their voice rules from the SAME pack, so the
    # persona does not change how it speaks at the day-0/day-1 boundary.
    # Mirror days take perception from BOTH channels: the belief store (what
    # was accepted) and yesterday's transcript (what was heard vs understood).
    # Beliefs alone are a lossy summary — abstentions leave no store residue.
    prev_log = RUN_DIR / f"day_{args.day - 1:02d}.jsonl"
    # CONTROL ARM: `--persona seed` rebuilds the partner from the hand-written
    # pack every day instead of from Mercy's evolving beliefs. The loop under
    # test is beliefs -> persona -> statements -> beliefs; cutting the first
    # arrow while holding model, turns, voice and fact-cap fixed is what makes
    # a day-over-day change attributable to the feedback rather than to N days
    # of any conversation.
    system = (seed_system(pack) if args.day == 0 or args.persona == "seed"
              else digest(store, pack=pack, prev_day_log=prev_log))

    # The structured form of what the partner was told to believe. Metric 1
    # compares stored values against THIS, not against the prose rendering.
    facts = digest_facts(store) if args.day else {
        "active": {}, "unsure": {}, "contested": {}, "address": None,
        "seed_facts": pack["facts"]}

    log(day_log, {"day": args.day,
                  "t": datetime.now(timezone.utc).isoformat(),
                  "kind": "day_open", "seed_pack_sha": sha,
                  "partner_spec": args.partner, "turns_planned": args.turns,
                  "persona_mode": args.persona, "seed": args.seed,
                  "ask_alpha": args.ask_alpha, "ask_policy": args.ask_policy,
                  "ask_budget": args.ask_budget,
                  "shipped_ask_budget": args.shipped_ask_budget,
                  "digest_facts": facts,
                  "boot_snapshot": snapshot(store),
                  "system": system})

    # -- asking (AL-series) -------------------------------------------------
    # Mercy's clarify channel is public, so asking needs NO source change: arm
    # `awaiting_value_for`, say the question instead of "I don't follow", and the
    # partner's next turn lands on the pending-value path. `last_unparsed`
    # survives exactly one turn by design, so the answer must come immediately --
    # which is also why a question must never be left hanging.
    # Isolate from the shipped asker when this harness is doing the asking.
    if args.shipped_ask_budget is not None:
        agent.ASK_BUDGET = args.shipped_ask_budget
    ask_vocab = _key_vocabulary() if args.ask_alpha > 0 else set()
    ask_rng = random.Random((args.seed or 0) + 90000 + args.day)
    asked_today = 0

    def key_in(text):
        """TOKEN-level, never substring. A substring match asked "is that about
        your PORT?" for the word "important" -- the same character-vs-token
        defect `language.realize` carried until 2026-09-12."""
        toks = set(re.findall(r"[a-z']+", text.lower()))
        hits = toks & ask_vocab
        return max(hits, key=len) if hits else None

    partner = make_partner(args.partner, system, seed=args.seed)
    incoming = OPENER_0 if args.day == 0 else OPENER_N

    for i in range(args.turns):
        # An empty reply used to `break` SILENTLY: no log line, no error, just a
        # short day. Measured 2026-09-13 on the first live run -- days came back
        # at 24, 8 and 5 turns with zero `partner_error` records, which looks
        # like data and is not. Ragged days make every day-over-day metric
        # unsound, so an empty reply is now RETRIED, and a give-up is recorded.
        utterance = None
        for attempt in range(3):
            try:
                utterance = partner.say(incoming if attempt == 0 else
                                        incoming + " (still there?)")
            except Exception as exc:
                log(day_log, {"day": args.day, "turn": i, "attempt": attempt,
                              "partner_error": str(exc)})
                utterance = None
            if utterance:
                if attempt:
                    log(day_log, {"day": args.day, "turn": i,
                                  "partner_empty_retry": attempt})
                break
        if not utterance:
            log(day_log, {"day": args.day, "turn": i,
                          "partner_gave_up": True,
                          "note": "3 empty/failed replies; day truncated here"})
            break
        raw = utterance
        utterance = utterance.strip().strip('"').split("\n")[0][:300]
        reply = agent.handle(utterance)
        rec = {"day": args.day, "turn": i, "them": utterance,
               "act": reply.act, "ops": reply.ops,
               "mercy": reply.text,
               "understood": reply.ops is not None}

        # ASK: only on an abstention, only within budget, and for the targeted
        # policy only when the turn names a key Mercy demonstrably carries.
        reply_text = reply.text
        if (args.ask_alpha > 0 and reply.act == "abstain"
                and (args.ask_budget == 0 or asked_today < args.ask_budget)):
            k = key_in(utterance)
            eligible = (k is not None) if args.ask_policy == "targeted" else True
            if eligible and ask_rng.random() < args.ask_alpha:
                asked_today += 1
                if k:
                    agent.awaiting_value_for = k
                    agent.session.awaiting_subject = agent.about
                    reply_text = ("I didn't follow - is that about your %s?" % k)
                else:
                    reply_text = "I didn't follow - could you put that another way?"
                rec["asked"] = {"key": k, "question": reply_text,
                                "policy": args.ask_policy}
                rec["mercy"] = reply_text
        # The line above drops everything after the first line of the model's
        # output, and that remainder was previously unrecoverable. A small
        # local model at temperature routinely emits a preamble, so the
        # discarded text is exactly the evidence you want when a day's
        # abstention rate looks wrong.
        if raw.strip() != utterance:
            rec["them_raw"] = raw[:2000]
        log(day_log, rec)
        save(store, STATE,
             session={"last_belief_id": agent.last_belief_id})  # per-turn
        incoming = reply_text

    sha_state = (hashlib.sha256(STATE.read_bytes()).hexdigest()
                 if STATE.exists() else "no-state")
    # Petition lines (metric 5) come from the CONSTITUTIONAL ledger, which is
    # what `_self_report` renders. analyze.py read a key nothing ever wrote,
    # so this metric was silently absent from every run.
    from mercy_v4 import view as _view
    from mercy_v4.subject import user as _user
    petitions = [{"key": c.key, "held": c.held_value,
                  "incoming": c.incoming_value, "count": c.count,
                  "subject": c.subject}
                 for c in _view.conflicts(store)]
    contested = {k: [b.value for b in rivals]
                 for k, rivals in _view.contested(store, _user("roy"))}
    log(day_log, {"day": args.day, "kind": "day_end", "state_sha": sha_state,
                  "belief_snapshot": snapshot(store),
                  "petition_lines": petitions,
                  "contested_keys": contested,
                  "partner_tokens": {"prompt": partner.prompt_tokens,
                                     "completion": partner.completion_tokens}})
    print(f"day {args.day} complete; state sha {sha_state[:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
