"""Score frozen conversations that end in the same words in each pair."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from platform import python_version
import re
import sys


ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"
sys.path.insert(0, str(RUNTIME))
from conversation import Conversation
from span_ranker import load_parser

FIXTURES = "CONTEXT_PAIRS_20261118.json"
MANIFEST = "CONTEXT_FREEZE_20261118.json"
ACTIVE_HASH = "406c0ddfcbf4a13938d896706f99135fdc33e7ea129161fc994412732594274b"
RUNTIME_FILES = (
    "conversation.py", "event_extractor.py", "event_query.py", "span_ranker.py",
    "EVENT_EXTRACTOR_WEIGHTS_20261118.json", "mercy_reader/read.py", "mercy_reader/config.py",
    "mercy_reader/answer_types.py", "mercy_reader/vendor/__init__.py",
    "mercy_reader/vendor/bm25.py", "mercy_reader/vendor/text.py",
)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False, allow_nan=False)
        file.write("\n")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze():
    delivered = load(RUNTIME / "CHAT_MANIFEST_20261118.json")["sha256"]
    actual = {name: digest(RUNTIME / name) for name in RUNTIME_FILES}
    if actual["conversation.py"] != ACTIVE_HASH or any(actual[name] != delivered[name] for name in actual):
        raise ValueError("The runtime must match the delivered conversation package.")
    return {
        "inputs": {name: digest(ROOT / name) for name in (
            FIXTURES, "CONTEXT_PROTOCOL_20261118.md", "run_context_test.py")},
        "runtime": actual,
        "versions": {"python": python_version(), "spacy": version("spacy"),
                     "en_core_web_sm": version("en-core-web-sm"), "numpy": version("numpy")},
    }


def normalize(text):
    return re.sub(r"\s+", " ", text.casefold().strip().replace("’", "'")).rstrip(".!?")


def contains(text, groups):
    return all(any(normalize(term) in text for term in (group if isinstance(group, list) else [group]))
               for group in groups)


def memory(chat):
    """Project the durable content separately from focus and pending questions."""
    slots = {}
    for key, agenda in chat.schedules.items():
        for role in ("date", "clock", "place"):
            slots[f"schedules.{key}.{role}"] = agenda.slots.get(role, {}).get("text")
        slots[f"schedules.{key}.notes"] = [item["text"] for item in agenda.notes]
        slots[f"schedules.{key}.canceled"] = agenda.cancellation is not None
    slots["events"] = deepcopy(chat.events)
    return slots


def check_trace(value, source_turns):
    if isinstance(value, dict):
        if {"source_id", "start", "end", "text"} <= value.keys():
            text = source_turns[value["source_id"]]
            if not 0 <= value["start"] < value["end"] <= len(text) or text[value["start"]:value["end"]] != value["text"]:
                raise ValueError(f"Bad source slice {value}")
        for item in value.values():
            check_trace(item, source_turns)
    elif isinstance(value, list):
        for item in value:
            check_trace(item, source_turns)


def send(chat, user):
    reply = chat.reply(user)
    sources = {turn["event_id"]: turn["text"] for turn in chat.turns}
    if not set(reply["source_ids"]) <= sources.keys():
        raise ValueError(f"Reply cited a turn outside its conversation: {reply['source_ids']}")
    check_trace(reply["trace"], sources)
    return {"user": user, "reply": reply}


def check_fields(state, expected):
    return all(key in state and state[key] == value for key, value in expected.items())


def score_side(side, target, weights, nlp):
    chat = Conversation(weights, nlp)
    history = [send(chat, turn) for turn in side["history"]]
    before = memory(chat)
    last = history[-1]["reply"]
    setup = {
        "fields": check_fields(before, side["pre"]),
        "previous_reply": contains(normalize(last["text"]), side["prior_need"])
        and last["kind"] in side.get("prior_kinds", [last["kind"]]),
    }
    focus = {"schedule": chat.focus, "event": chat.fact_focus, "pending": chat.pending}
    turn = send(chat, target)
    reply = turn["reply"]
    after = memory(chat)
    wanted = side["want"]
    changed = sorted(key for key in before.keys() | after.keys() if key not in before or key not in after
                     or before[key] != after[key])
    unexpected = sorted(set(changed) - set(wanted.get("changes", [])))
    text = normalize(reply["text"])
    checks = {
        "emitted": bool(text),
        "move": reply["kind"] in wanted["kinds"],
        "content": contains(text, wanted["need"]),
        "sources": set(wanted["source"]) <= set(reply["source_ids"]),
        "expected_state": check_fields(after, wanted.get("fields", {})),
        "scope": not unexpected,
    }
    return {
        "scenario": side["description"], "history": history, "target": turn,
        "before": before, "after": after, "focus_before": focus, "wanted": wanted,
        "setup": setup, "setup_passed": all(setup.values()), "checks": checks,
        "target_passed": all(checks.values()), "passed": all(setup.values()) and all(checks.values()),
        "changed_fields": changed, "unexpected_changes": unexpected,
    }


def run(fixtures):
    weights = load(RUNTIME / "EVENT_EXTRACTOR_WEIGHTS_20261118.json")
    nlp = load_parser()
    result = []
    for pair in fixtures:
        sides = {key: score_side(arm, pair["target"], weights, nlp) for key, arm in pair["arms"].items()}
        a, b = sides["a"], sides["b"]
        result.append({
            "id": pair["id"], "family": pair["family"], "message": pair["target"], "arms": sides,
            "same_stored_information": a["before"] == b["before"],
            "different_reply_text": normalize(a["target"]["reply"]["text"]) != normalize(b["target"]["reply"]["text"]),
            "passed": a["passed"] and b["passed"],
        })
    return result


def summarize(pairs):
    arms = [arm for pair in pairs for arm in pair["arms"].values()]
    counter = Counter(sum(arm["passed"] for arm in pair["arms"].values()) for pair in pairs)
    same = [pair for pair in pairs if pair["same_stored_information"]]
    return {
        "pairs": len(pairs), "scenarios": len(arms),
        "target_replies_emitted": sum(arm["checks"]["emitted"] for arm in arms),
        "scenarios_passed": sum(arm["passed"] for arm in arms),
        "setup_failures": sum(not arm["setup_passed"] for arm in arms),
        "target_passes_without_setup_requirement": sum(arm["target_passed"] for arm in arms),
        "both_passed": counter[2], "one_passed": counter[1], "neither_passed": counter[0],
        "same_information_pairs": len(same), "same_information_pairs_passed": sum(pair["passed"] for pair in same),
        "different_reply_text_pairs": sum(pair["different_reply_text"] for pair in pairs),
        "failures_by_check": {check: sum(not arm["checks"][check] for arm in arms) for check in arms[0]["checks"]},
        "by_family": {
            name: {"pairs": sum(pair["family"] == name for pair in pairs),
                   "pairs_passed": sum(pair["family"] == name and pair["passed"] for pair in pairs),
                   "scenarios_passed": sum(arm["passed"] for pair in pairs if pair["family"] == name
                                           for arm in pair["arms"].values())}
            for name in sorted({pair["family"] for pair in pairs})
        },
    }


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--freeze", action="store_true")
    arg.add_argument("--out", type=Path)
    args = arg.parse_args()
    manifest = freeze()
    fixtures = load(ROOT / FIXTURES)
    if len(fixtures) != 16 or len({row["id"] for row in fixtures}) != 16:
        raise ValueError("Expected 16 distinct pairs.")
    if any(set(row["arms"]) != {"a", "b"} or not row["target"] or
           any(not arm["history"] for arm in row["arms"].values()) for row in fixtures):
        raise ValueError("Each pair must specify two histories and one shared target.")
    if args.freeze:
        save(ROOT / MANIFEST, manifest)
        return
    if args.out is None or args.out.exists():
        arg.error("Supply a new --out path.")
    if load(ROOT / MANIFEST) != manifest:
        raise ValueError("Frozen fixtures, evaluator, runtime, or environment changed.")
    results = run(fixtures)
    report = summarize(results)
    save(args.out, {"manifest": manifest, "summary": report, "pairs": results})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
