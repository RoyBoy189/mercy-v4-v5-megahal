"""Exercise the sealed Mercy chat with targeted transcripts and retain raw traces."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
DEFAULT_RUNTIME = ROOT.parent / "megahal-dialogue-selection" / "package-verification" / "conversation.py"
CASES = {
    "slot_fill": [
        "The robotics workshop is scheduled for Friday at 4 p.m.",
        "South Atrium.",
        "Where is the robotics workshop?",
        "In the South Atrium.",
        "Where is the robotics workshop?",
    ],
    "affirmation_with_extra_words": [
        "The staff briefing is scheduled for Tuesday at noon in the library.",
        "Could we move the staff briefing to Friday?",
        "Yes, that works for me.",
        "Yes.",
        "What day is the staff briefing?",
    ],
    "unfamiliar_affirmation": [
        "The book club meeting is scheduled for Monday at noon in the foyer.",
        "Could we move the book club meeting to Thursday?",
        "Thursday suits everyone, let's settle on that.",
        "What day is the book club meeting?",
    ],
    "conditional_plan": [
        "The garden tour is scheduled for Saturday at noon in the courtyard.",
        "The garden tour is canceled if it rains.",
        "When is the garden tour?",
    ],
    "supplied_explanation": [
        "The mirror fogs after a hot shower because water vapor condenses on the cooler glass.",
        "Why does the mirror fog after a hot shower?",
        "I'm asking about the cause of the fog. Why does it happen?",
    ],
    "right_level_of_confirmation": [
        "The committee meeting is scheduled for Tuesday at noon in the boardroom.",
        "The seating rehearsal is scheduled for Friday at noon in the warehouse.",
        "Could we move the committee meeting to Thursday?",
        "Where is the seating rehearsal?",
        "Yes.",
        "Back to the committee meeting change.",
        "Yes.",
        "What day is the committee meeting?",
    ],
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_runtime(runtime):
    root = runtime.parent
    manifest = root / "frozen/manifest.json"
    gate = json.loads((root / "results/promotion.json").read_text(encoding="utf-8"))
    if gate["freeze_sha256"] != digest(manifest):
        raise ValueError("The chat promotion file does not match the sealed runtime.")
    hashes = json.loads(manifest.read_text(encoding="utf-8"))["sha256"]
    for name in ("conversation.py", "commitments.py", "interpreter.py", "event_extractor.py"):
        if hashes[name] != digest(root / name):
            raise ValueError(f"Changed runtime input: {name}")
    model_path = root / "results/context_weights.json"
    if gate["context_enabled"] and digest(model_path) != gate["context_weights_sha256"]:
        raise ValueError("Changed context-classifier weights.")
    model = json.loads(model_path.read_text(encoding="utf-8"))
    return {"chat_sha256": hashes["conversation.py"], "context_classifier_active": gate["context_enabled"],
            "context_threshold": model["threshold"], "b_active": gate["b_enabled"], "freeze_sha256": digest(manifest)}


def run_case(item, runtime):
    name, turns = item
    result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(runtime), "--jsonl"],
                            input="".join(json.dumps({"text": turn}) + "\n" for turn in turns),
                            encoding="utf-8", capture_output=True, check=True, timeout=45)
    responses = [json.loads(line) for line in result.stdout.splitlines()]
    if len(responses) != len(turns):
        raise RuntimeError(f"Missing replies in {name}")
    for index, response in enumerate(responses, 1):
        if response.get("turn_id") != f"t{index}" or not response.get("text", "").strip():
            raise RuntimeError(f"Malformed reply in {name} at turn {index}")
        if response["trace"]["selection"]["status"] != "fixed":
            raise RuntimeError(f"Unexpected response selector in {name}")
    return name, [{"user": turn, "mercy": response} for turn, response in zip(turns, responses, strict=True)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=DEFAULT_RUNTIME)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/probe_traces.json")
    args = parser.parse_args()
    runtime = args.runtime.resolve(strict=True)
    trace = verify_runtime(runtime)
    with ThreadPoolExecutor(max_workers=2) as workers:
        scenarios = dict(workers.map(lambda item: run_case(item, runtime), CASES.items()))
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump({"runtime": trace, "scenarios": scenarios}, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(f"Saved {len(scenarios)} probes with {sum(map(len, scenarios.values()))} actual replies.")


if __name__ == "__main__":
    main()
