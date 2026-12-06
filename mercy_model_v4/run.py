"""Run the being.

    py -3 run.py                 # interactive
    py -3 run.py --state s.json  # use a specific state file
    echo "my color is blue" | py -3 run.py    # scripted / piped

State autosaves every turn, so continuity across restarts is real, not simulated.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from mercy_v4 import BeliefStore, genesis, load, load_session, save  # noqa: E402
from mercy_v4.agent import Agent                       # noqa: E402

HELP = """commands:
  /beliefs            what I currently hold
  /why <key>          why I hold it (confidence, source, challenges)
  /conflicts          tensions I'm holding against my core
  /seed <key> = <val> install a constitutional (protected) belief
  /amend <key> = <val> deliberately change the core
  /forget <key>       retract the active belief on a key (it was never valid)
  /help  /quit

otherwise just talk:
  my favorite color is blue        maybe my city is oslo
  what is my favorite color?       actually my color is green
  no, i didn't say that            (retracts what I last recorded)
"""


def log_turn(trace_path: Path, text: str, reply) -> None:
    """Append one (utterance -> understanding) pair.

    Every turn is logged, but the **abstentions matter most**: each one is a
    labelled example of language the current parser cannot handle, which is
    exactly the material a learned parser would need. Logging successes alone
    would only teach a future model to imitate these regexes.
    """
    record = {
        "t": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input": text,
        "event_id": reply.event_id,
        "act": reply.act,
        "diagnostics": reply.diagnostics,
        "ops": reply.ops,             # None == not understood
        "understood": reply.ops is not None,
        "reply": reply.text,
    }
    with open(trace_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--speaker", default="you", help="speaker identity for facts and preferences")
    ap.add_argument("--state", default="being_state.json")
    ap.add_argument("--traces", default=None,
                    help="JSONL turn log (default: <state>.traces.jsonl)")
    ap.add_argument("--no-traces", action="store_true")
    ap.add_argument("--frames", default=None,
                    help="optional first-person frame pack (JSON) installed as "
                         "ordinary taught beliefs at boot; measured at ~22%% "
                         "coverage of real abstentions "
                         "(experiments/frames_seed/). Off by default.")
    ap.add_argument("--learning-loop", action="store_true",
                    help="LEARNING-LOOP v4 (experiments/learning_loop_v4/): episodes, the key "
                         "vector, move-outcome learning, and a Dream at /quit. Off by default.")
    args = ap.parse_args()
    if args.learning_loop:
        Agent.LEARNING_LOOP = True
    path = Path(args.state)
    trace_path = None if args.no_traces else Path(
        args.traces or path.with_suffix(".traces.jsonl"))

    if path.is_file():
        store = load(path)
        agent = Agent(store, speaker=args.speaker)
        # the retraction handle is memory, not conversation: restore it so
        # "no, i didn't say that" still works after a restart
        saved_session = load_session(path)
        owner = saved_session.get("speaker", "user:you")
        if owner == agent.about:
            agent.last_belief_id = saved_session.get("last_belief_id")
        n = sum(1 for b in store.by_id.values() if b.status in ("VALIDATED", "PROVISIONAL"))
        print(f"[woke up: {n} live beliefs, "
              f"{len(store.constitution.protected_keys)} constitutional, "
              f"from {path}]")
    else:
        store = BeliefStore(capacity=512)
        # a new being is born with its constitution (mercy_v4.genesis):
        # identity is a first-boot property, not something it must be told
        seeded = genesis(store)
        agent = Agent(store, speaker=args.speaker)
        if args.frames:
            pack = json.loads(Path(args.frames).read_text(encoding="utf-8"))
            n = 0
            for fr in pack["frames"]:
                agent.learn_pattern(fr["surface"], fr["key"])
                n += 1
            print(f"[frame pack: {n} taught rules from {args.frames}]")
        print(f"[new being: {len(seeded)} constitutional beliefs seeded; "
              f"state will be saved to {path}]")
    print("type /help for commands\n")

    interactive = sys.stdin.isatty()
    while True:
        try:
            line = input("you> " if interactive else "")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not interactive:
            if not line:
                break
            print(f"you> {line}")
        cmd = line.strip()
        if not cmd:
            continue

        if cmd in ("/quit", "/exit"):
            break
        elif cmd == "/help":
            print(HELP)
        elif cmd == "/beliefs":
            print("\n".join(agent.beliefs()))
        elif cmd == "/conflicts":
            print("\n".join(agent.conflicts()))
        elif cmd.startswith("/why "):
            print(agent.why(cmd[5:].strip()))
        elif cmd.startswith("/seed "):
            body = cmd[6:]
            if "=" not in body:
                print("usage: /seed <key> = <value>")
            else:
                k, v = (s.strip() for s in body.split("=", 1))
                agent.store.seed(k, v)
                print(f"[constitutional] {k} = {v} — protected from forgetting "
                      f"and from evidence alone.")
        elif cmd.startswith("/amend "):
            body = cmd[7:]
            if "=" not in body:
                print("usage: /amend <key> = <value>")
            else:
                k, v = (s.strip() for s in body.split("=", 1))
                try:
                    agent.store.amend(k, v)
                    print(f"[amended] {k} = {v}")
                except ValueError as e:
                    print(f"can't amend: {e}")
        elif cmd.startswith("/forget "):
            k = cmd[8:].strip()
            b = agent.store.active_for_key(k)
            if b is None:
                print(f"I hold no active belief about {k}.")
            else:
                try:
                    restored = agent.store.retract(b.bid, reason="user retraction")
                    msg = f"[retracted] {k} = {b.value}"
                    if restored:
                        r = agent.store.by_id[restored[0]]
                        msg += f"; restored {r.key} = {r.value}"
                    print(msg)
                except ValueError as e:
                    print(f"can't retract: {e}")
        else:
            reply = agent.handle(cmd, event_id=str(uuid.uuid4()))
            print("mercy>", reply.text)
            if trace_path is not None:
                log_turn(trace_path, cmd, reply)

        # continuity every turn, retraction handle included
        save(agent.store, path, session={"last_belief_id": agent.last_belief_id, "speaker": agent.about})

    dreamt = agent.dream()                    # None unless --learning-loop
    if dreamt is not None:
        print(f"[dream: queued {len(dreamt['queued'])} question(s) for next time, "
              f"let go of {len(dreamt['forgotten'])} old mention(s)]")
    save(agent.store, path, session={"last_belief_id": agent.last_belief_id, "speaker": agent.about})
    print(f"[saved to {path}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
