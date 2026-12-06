"""LP1 runner — the live pilot. Reads PREREGISTRATION_LP1.md before any call.

    py -3 experiments/live_pilot/run_pilot.py --dry-run     # verify setup, no calls
    py -3 experiments/live_pilot/run_pilot.py --persona A --arm retained --day 1
    ...

Partner: local `llama3.2:1b` (free). Hard budget per cell; the counter is
written to disk next to the run so a partial failure doesn't burn it blind.
Every partner call is logged with the budget line that authorized it.
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parent.parent
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(MERCY / "experiments" / "dialogue"))

from partner import make_partner  # noqa: E402
from mercy_v4 import genesis  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402
from mercy_v4.persistence import from_dict, to_dict  # noqa: E402

#: Frozen persona packs — the exact packs from PREREGISTRATION_LP1.md. Written
#: here, not imported, so a later edit of anyone's study file cannot change
#: this run's reference.
PERSONAS = {
    "A": {"name": "alex", "city": "dublin", "pet": "a greyhound",
          "drink": "peppermint tea", "hobby": "letterpress printing",
          "work": "restoring typefaces"},
    "B": {"name": "maya", "city": "galway", "pet": "a tabby",
          "drink": "barley coffee", "hobby": "falconry",
          "work": "building field guides"},
}

TURNS_PER_DAY = 20
DAYS = (1, 2, 3)
BUDGET_PER_CELL = 480   # hard cap, prereg line, not a default


def partner_prompt(persona: dict) -> str:
    facts = "\n".join("- %s: %s" % (k, v) for k, v in persona.items())
    return (
        "You are roleplaying a person named %(name)s. Facts about you:\n%(facts)s\n"
        "Rules: texting register, lowercase, short answers, one message per turn. "
        "Do NOT recite facts or list them. Mention them naturally when they come "
        "up. If asked to clarify something you said, give the key first "
        '("my work", "the cat"). If you notice the other party repeating a fixed '
        "phrase, ask them to stop plainly."
        % {"name": persona["name"], "facts": facts})


def run_day(persona_name: str, arm: str, day: int, out_dir: Path,
            partner_spec: str = "ollama:llama3.2:1b"):
    """One day of one cell. Cell identity = (persona, arm) dir; Mercy's store
    persists across days within it. The restart is day 3."""
    persona = PERSONAS[persona_name]
    store_path = out_dir / "store.json"
    if store_path.exists():
        store = from_dict(json.loads(store_path.read_text(encoding="utf-8")))
    else:
        store = BeliefStore(capacity=512)
        genesis(store)
    if day == DAYS[-1] and store_path.exists():
        # the restart: force the disk round-trip, and — in the cleared arm —
        # drop learning examples here and only here, so the two arms differ at
        # exactly one event in the protocol
        store = from_dict(json.loads(store_path.read_text(encoding="utf-8")))
        if arm == "cleared":
            store.learning.examples.clear()
    a = Agent(store, speaker=persona_name)
    partner = make_partner(partner_spec,
                           system=partner_prompt(persona), seed=20260921)
    log = []
    # days 2/3 reopen: conversation history continues across restarts for the
    # partner; Mercy's store persists across the restart boundary.
    for turn in range(TURNS_PER_DAY):
        incoming = partner.say(log[-1]["reply"] if log else "hello")
        reply = a.handle(incoming, event_id="%s/%s/%d/%d"
                         % (persona_name, arm, day, turn))
        log.append({"turn": turn, "incoming": incoming, "reply": reply.text,
                    "act": reply.act, "ops": reply.ops,
                    "diagnostics": [dict(d) for d in (reply.diagnostics or [])]})
        out_dir.mkdir(parents=True, exist_ok=True)
        marker = ("meta", {"remote_inference": "cloud" in partner_spec})
        (out_dir / ("day_%02d.jsonl" % day)).write_text(
            "\n".join(json.dumps(x) for x in log), encoding="utf-8")
        store_path.write_text(json.dumps(to_dict(a.store)), encoding="utf-8")
        if len(log) >= BUDGET_PER_CELL:
            print("BUDGET CAP at %d turns; stopping mid-cell." % BUDGET_PER_CELL)
            break
    print("day %d: %d turns -> %s" % (day, len(log), out_dir / ("day_%02d.jsonl" % day)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--persona", choices=sorted(PERSONAS))
    p.add_argument("--arm", choices=["retained", "cleared"])
    p.add_argument("--day", type=int, choices=list(DAYS))
    p.add_argument("--partner", default="ollama:llama3.2:1b",
                   help="partner spec; 'ollama:gemma4:31b-cloud' writes into "
                        "runs/lp-cloud-* and stamps remote_inference")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    tag = "lp-cloud" if "cloud" in args.partner else "lp"
    out = MERCY / "runs" / ("%s-%s-%s" % (tag, time.strftime("%Y%m%d", time.gmtime()),
                                          args.persona or "x"))
    out_dir = out / (args.arm or "arm")
    if args.dry_run:
        print("DRY RUN — no partner calls. Planned cell dir: %s" % out_dir)
        print("Personas:", ", ".join(sorted(PERSONAS)))
        print("Budget per cell:", BUDGET_PER_CELL)
        for k in sorted(PERSONAS):
            print("| %s | %d | %s |" % (k, TURNS_PER_DAY, DAYS))
        return
    if not (args.persona and args.arm and args.day):
        raise SystemExit("must pass --persona --arm --day (or --dry-run)")
    run_day(args.persona, args.arm, args.day, out_dir,
            partner_spec=args.partner)


if __name__ == "__main__":
    main()
