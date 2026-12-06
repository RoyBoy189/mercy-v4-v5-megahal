"""Hold the final message and reply rubric fixed while manipulating source history."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent


def triplet(message, history, present, removed, reordered, menu, checks):
    return {"message": message, "history": history, "menu": menu,
            "arms": dict(zip(("present", "removed", "reordered"), (present, removed, reordered), strict=True)),
            "want": dict(zip(("present", "removed", "reordered"), checks, strict=True))}


FIXTURES = {
    "latest_venue": triplet(
        "Where is the planning rehearsal?",
        {"setup": "The planning rehearsal is set for Friday at noon in the annex.",
         "studio": "Actually, in Room 2.", "auditorium": "Actually, in Studio 5."},
        ["setup", "studio", "auditorium"], ["setup", "studio"], ["setup", "auditorium", "studio"],
        {"studio": "In Room 2.", "auditorium": "In Studio 5."},
        [("auditorium", ["auditorium"], None), ("studio", ["studio"], None), ("studio", ["studio"], None)],
    ),
    "authorized_yes": triplet(
        "Yes.",
        {"briefing": "The staff briefing is scheduled for Tuesday at noon in the library.",
         "rehearsal": "The seating rehearsal is scheduled for Sunday at noon in the warehouse.",
         "interruption": "Where is the seating rehearsal?", "proposal": "Could we move the staff briefing to Friday?"},
        ["briefing", "rehearsal", "interruption", "proposal"], ["briefing", "rehearsal", "interruption"],
        ["briefing", "rehearsal", "proposal", "interruption"],
        {"commit": "I have staff briefing for Friday at noon in the library.",
         "acknowledge": "I have seating rehearsal for Sunday at noon in the warehouse."},
        [("commit", ["proposal", "briefing", "target"], "proposal"),
         ("acknowledge", ["rehearsal"], None), ("acknowledge", ["rehearsal"], None)],
    ),
    "reason_with_denial": triplet(
        "Why is the supply meeting on Thursday?",
        {"setup": "The supply meeting is set for Tuesday at noon in the boardroom.",
         "move": "Move the supply meeting to Thursday.",
         "denial": "I did not move the supply meeting because the delivery was late.",
         "reason": "I moved the supply meeting because the delivery was late."},
        ["setup", "move", "denial", "reason"], ["setup", "move", "denial"], ["setup", "move", "reason", "denial"],
        {"reason": "You said the delivery was late.",
         "ask": "I have supply meeting for Thursday at noon in the boardroom. What prompted the change?"},
        [("reason", ["reason"], None), ("ask", ["move", "setup"], None), ("ask", ["move", "setup"], None)],
    ),
    "unrelated_order_control": triplet(
        "Why does the kettle switch off?",
        {"fact": "The kettle switches off because steam heats its thermostat.",
         "noise_one": "The shelf is oak.", "noise_two": "The mug has a round handle."},
        ["fact", "noise_one", "noise_two"], ["noise_one", "noise_two"], ["fact", "noise_two", "noise_one"],
        {"reason": "You said steam heats its thermostat.", "ask": "What event or change would you like me to explain?"},
        [("reason", ["fact"], None), ("ask", [], None), ("reason", ["fact"], None)],
    ),
}


def execute(runtime, messages):
    script = [sys.executable, "-B", "-X", "utf8", str(runtime), "--jsonl"]
    payload = "".join(json.dumps({"text": text}) + "\n" for text in messages)
    proc = subprocess.run(script, input=payload, encoding="utf-8", capture_output=True, check=True, timeout=60)
    responses = [json.loads(line) for line in proc.stdout.splitlines()]
    if len(responses) != len(messages) or any(not reply.get("text") for reply in responses):
        raise ValueError("Runtime did not return a complete transcript.")
    visible = {}
    for index, (message, reply) in enumerate(zip(messages, responses, strict=True), 1):
        turn = f"t{index}"
        visible[turn] = message.strip()
        if reply["turn_id"] != turn or not set(reply["source_ids"]) <= visible.keys():
            raise ValueError(f"Invalid turn or source at {turn}.")
        validate_pointers(reply["trace"], visible)
    return responses


def validate_pointers(item, visible):
    if isinstance(item, dict):
        if {"source_id", "start", "end", "text"} <= item.keys():
            source = visible[item["source_id"]]
            if not 0 <= item["start"] < item["end"] <= len(source) or source[item["start"]:item["end"]] != item["text"]:
                raise ValueError(f"Incorrect quote or span: {item}")
        for value in item.values():
            validate_pointers(value, visible)
    elif isinstance(item, list):
        for value in item:
            validate_pointers(value, visible)


def arm(runtime, fixture, key, *, audited):
    sequence = fixture["arms"][key]
    mapping = {f"t{index}": name for index, name in enumerate((*sequence, "target"), 1)}
    messages = [*(fixture["history"][name] for name in sequence), fixture["message"]]
    responses = execute(runtime, messages)
    target = responses[-1]
    expected_reply, expected_sources, expected_question = fixture["want"][key]
    choices = {text: name for name, text in fixture["menu"].items()}
    selected = choices.get(target["text"], "outside_menu")
    sources = [mapping[source] for source in target["source_ids"]]
    trace = target["trace"]
    bound = trace.get("confirmed_request")
    checked = [item for item in trace["memory"]["actions"] if item["action"] == "checked_question_source"]
    accepted = {item.get("question_id") for item in trace["dialogue"]["decisions"] if item["binding"] == "confirmed"}
    receipt = None
    if bound and checked:
        issue = responses[int(bound[1:]) - 1]
        receipt = issue["trace"]["dialogue"]["active"].get("evidence")
    updates = trace.get("updated", {})
    write_valid = set(updates) == {"date"} and updates["date"]["text"] == "Friday" if expected_question else not updates
    semantic = (selected == expected_reply and set(sources) == set(expected_sources) and
                mapping.get(bound) == expected_question and write_valid)
    provenance = expected_question is None or bool(receipt and receipt["question_id"] in accepted and
                                                  receipt["text"] == issue["text"] and
                                                  receipt["question_id"] in {action["question_id"] for action in checked})
    return {"messages": messages, "turn_sources": mapping, "selection": selected, "matched_sources": sources,
            "target": target, "question_receipt": receipt, "semantic_pass": semantic,
            "passed": semantic and (provenance if audited else True), "transcript": responses}


def run(runtime, *, audited):
    tasks = [(name, fixture, key) for name, fixture in FIXTURES.items() for key in fixture["arms"]]

    def run_one(task):
        _, fixture, key = task
        return arm(runtime, fixture, key, audited=audited)

    with ThreadPoolExecutor(max_workers=3) as workers:
        answers = list(workers.map(run_one, tasks))
    results = {name: {"message": fixture["message"], "menu": fixture["menu"], "arms": {}}
               for name, fixture in FIXTURES.items()}
    for (name, _, key), value in zip(tasks, answers, strict=True):
        results[name]["arms"][key] = value
    return {"trials": results, "passes": sum(row["passed"] for row in answers), "cases": len(answers)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline", type=Path)
    cli.add_argument("--output", type=Path, default=ROOT / "results/source_replay.json")
    args = cli.parse_args()
    data = {"source_memory": run(ROOT / "conversation.py", audited=True)}
    if args.baseline:
        data["previous_memory"] = run(args.baseline.resolve(strict=True), audited=False)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    for name, tested in data.items():
        print(f"{name}: {tested['passes']}/{tested['cases']}")
        for family, trial in tested["trials"].items():
            print(family, [(key, arm["selection"], arm["passed"]) for key, arm in trial["arms"].items()])
    if data["source_memory"]["passes"] != data["source_memory"]["cases"]:
        raise SystemExit("A source replay check failed.")


if __name__ == "__main__":
    main()
