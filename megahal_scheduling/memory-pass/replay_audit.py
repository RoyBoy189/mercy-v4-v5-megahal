"""Replay the 33-turn live audit and six diagnostic conversations through the patched CLI."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
FALLBACK = "Are you asking about the time, the place, or a change to the plan?"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def original_files():
    continuous = [json.loads(line) for line in (ROOT / "audit/subagent_transcript.jsonl").read_text(encoding="utf-8").splitlines()]
    other = read(ROOT / "audit/probe_traces.json")["scenarios"]
    expected = {"live_transcript": continuous, **other}
    return {name: ([turn["user"] for turn in rows],
                   [next(turn[key] for key in ("mercy", "reply", "response") if key in turn) for turn in rows])
            for name, rows in expected.items()}


def validate_evidence(value, source_text):
    if isinstance(value, dict):
        if {"source_id", "start", "end", "text"} <= value.keys():
            source = source_text[value["source_id"]]
            if not 0 <= value["start"] < value["end"] <= len(source) or source[value["start"]:value["end"]] != value["text"]:
                raise ValueError(f"Invalid source evidence: {value}")
        for item in value.values():
            validate_evidence(item, source_text)
    elif isinstance(value, list):
        for item in value:
            validate_evidence(item, source_text)


def ask_runtime(file, prompts):
    result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / file), "--jsonl"],
                            input="".join(json.dumps({"text": text}) + "\n" for text in prompts), encoding="utf-8",
                            capture_output=True, check=True, timeout=55)
    replies = [json.loads(line) for line in result.stdout.splitlines()]
    if len(replies) != len(prompts):
        raise RuntimeError(f"Expected {len(prompts)} replies from {file}.")
    sources = {}
    for index, (user, reply) in enumerate(zip(prompts, replies, strict=True), 1):
        identifier = f"t{index}"
        sources[identifier] = user.strip()
        if reply.get("turn_id") != identifier or not reply.get("text", "").strip():
            raise RuntimeError(f"Invalid reply from {file} at {identifier}: {reply}")
        if not set(reply["source_ids"]) <= sources.keys() or reply["trace"]["selection"]["status"] != "fixed":
            raise RuntimeError(f"Unverified reply from {file} at {identifier}.")
        validate_evidence(reply, sources)
    return replies


def replay(item):
    name, (prompts, expected) = item
    before = ask_runtime("audit_baseline.py", prompts)
    if before != expected:
        raise ValueError(f"Old runtime diverged from the original audit at {name}.")
    after = ask_runtime("conversation.py", prompts)
    return name, [{"user": text, "before": old, "after": new}
                  for text, old, new in zip(prompts, before, after, strict=True)]


def metrics(rows, arm):
    return {"replies": len(rows), "questions": sum("?" in row[arm]["text"] for row in rows),
            "generic_schedule_fallbacks": sum(row[arm]["text"] == FALLBACK for row in rows)}


def checks(data, arm):
    def at(group, turn):
        return data[group][turn - 1][arm]

    return {
        "live_planned_shift_remains_a_schedule": at("live_transcript", 7)["kind"] == "schedule",
        "live_sooner_grounded_venue": at("live_transcript", 8)["text"] == "In the depot." and at("live_transcript", 8)["source_ids"] == ["t7"],
        "live_approval_confirms_and_records_venue": set(at("live_transcript", 18)["trace"].get("updated", {})) == {"clock", "place"},
        "live_reason_recovered": at("live_transcript", 28)["kind"] == "explanation" and at("live_transcript", 28)["source_ids"] == ["t27"],
        "live_later_recap_keeps_both_updates": all(text in at("live_transcript", 33)["text"].casefold()
                                                   for text in ("friday", "7 p.m.", "side entrance room")),
        "natural_approval_accepted_first_time": at("affirmation_with_extra_words", 3)["kind"] == "update",
        "bare_venue_accepted_first_time": at("slot_fill", 2)["kind"] == "update",
        "conditional_cancellation_retained": at("conditional_plan", 2)["kind"] == "qualified" and
                                             all(text in at("conditional_plan", 3)["text"].casefold() for text in ("saturday", "if it rains")),
        "supplied_causal_explanation_recovered": at("supplied_explanation", 2)["kind"] == "explanation" and
                                                at("supplied_explanation", 2)["source_ids"] == ["t1"],
        "unusual_approval_accepted_first_time": at("unfamiliar_affirmation", 3)["kind"] == "update",
        "stray_yes_preserves_suspended_proposal": at("right_level_of_confirmation", 5)["kind"] != "update" and
                                                 at("right_level_of_confirmation", 8)["text"] == "Thursday.",
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT / "results/audit_replay.json")
    args = cli.parse_args()
    expected = read(ROOT / "audit/probe_traces.json")["runtime"]["chat_sha256"]
    if sha256((ROOT / "audit_baseline.py").read_bytes()).hexdigest() != expected:
        raise ValueError("The baseline script must match the original live audit.")
    with ThreadPoolExecutor(max_workers=2) as workers:
        data = dict(workers.map(replay, original_files().items()))
    summary = {name: {arm: metrics(rows, arm) for arm in ("before", "after")} for name, rows in data.items()}
    assertions = {arm: checks(data, arm) for arm in ("before", "after")}
    if any(not passed for check, passed in assertions["after"].items() if check != "unusual_approval_accepted_first_time"):
        print(json.dumps(assertions, indent=2))
        raise SystemExit("An audit regression failed.")
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump({"metrics": summary, "checks": assertions, "scenarios": data}, out, indent=2, ensure_ascii=False)
        out.write("\n")
    print(json.dumps({"metrics": summary, "checks": assertions}, indent=2))


if __name__ == "__main__":
    main()
