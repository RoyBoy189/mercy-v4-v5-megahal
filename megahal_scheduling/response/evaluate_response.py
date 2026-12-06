"""Run the deterministic, fixture-based first-pass reply comparison."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from platform import python_version

import en_core_web_sm
import spacy
import structured_qa_current as qa
from structured_qa_response import generate


STAGE = Path(__file__).resolve().parent
FIXTURES = "RESPONSE_FIXTURES_20261118.json"
FREEZE = "RESPONSE_FREEZE_20261118.json"
FILES = (
    FIXTURES, "evaluate_response.py", "structured_qa_response.py",
    "structured_qa_current.py", "structured_qa_controlled_v2.py", "structured_qa_diagnostic.py",
)


def fingerprints():
    return {name: sha256((STAGE / name).read_bytes()).hexdigest() for name in FILES}


def dump(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
        file.write("\n")


def bounded_reply(state):
    text = qa.canonical_text(state["value"])
    if text is None:
        return None
    conflict = state["value"] == "CONFLICT"
    return {
        "kind": "conflict" if conflict else "answer", "text": text,
        "value": None if conflict else state["value"],
        "evidence_ids": state["evidence_ids"], "quote_ids": [],
    }


def score(candidate, case):
    if not candidate or not candidate["text"].strip():
        return dict(emitted=False, material=False, grounded=None, responsive=False,
                    required_quotes=False, passed=False)
    gold = case["rubric"]
    text = candidate["text"].strip()
    evidence = set(candidate["evidence_ids"])
    quotes = set(candidate["quote_ids"])
    events = {event["event_id"]: event for event in case["events"]}
    valid_quotes = set()
    for event_id in quotes & events.keys():
        event = events[event_id]
        speaker = "You" if event["speaker"] == "PARTNER" else "I"
        if f'{speaker} said, “{event["text"].strip()}”' in text:
            valid_quotes.add(event_id)
    kind = candidate["kind"]
    value = candidate["value"]
    material = bool(quotes or value is not None or kind == "conflict")
    grounded = None
    if material:
        grounded = (
            quotes == valid_quotes and quotes <= evidence <= events.keys()
            and (value is None or (value == gold["value"] and bool(evidence)))
            and (kind != "conflict" or "conflict" in gold["kinds"])
        )
    case_fit = kind in gold["kinds"] and value == gold["value"]
    in_focus = bool(evidence) and evidence <= set(gold["relevant_ids"])
    words_present = all(phrase.casefold() in text.casefold() for phrase in gold["phrases"])
    has_question = kind != "follow_up" or text.endswith("?")
    responsive = material and case_fit and in_focus and words_present and has_question
    required_quotes = set(gold["required_quotes"]) <= valid_quotes
    return dict(emitted=True, material=material, grounded=grounded, responsive=responsive,
                required_quotes=required_quotes, passed=responsive and grounded and required_quotes)


def summary(rows):
    total = len(rows)
    scores = [result["score"] for result in rows]
    return {
        "cases": total, "emitted": sum(score["emitted"] for score in scores),
        "with_material": sum(score["material"] for score in scores),
        "grounded_material": sum(score["grounded"] is True for score in scores),
        "responsive": sum(score["responsive"] for score in scores),
        "passed_all_checks": sum(score["passed"] for score in scores),
        "response_kinds": dict(Counter(row["reply"]["kind"] if row["reply"] else "none" for row in rows)),
    }


def compare(cases):
    extractor = qa.RepairedExtractor()
    results = []
    for case in cases:
        # Only the utterances are passed to inference and generation.
        events, question = case["events"], case["question"]
        state = qa.execute(events, question, extractor)
        answers = {
            "bounded": bounded_reply(state),
            "generated": qa.choose_response([generate(events, state)], state),
        }
        results.append({
            "id": case["id"], "family": case["family"], "evidence": state,
            **{name: {"reply": reply, "score": score(reply, case)} for name, reply in answers.items()},
        })
    groups = sorted({case["family"] for case in cases})
    return {
        "overall": {name: summary([row[name] for row in results]) for name in answers},
        "by_family": {family: {
            name: summary([row[name] for row in results if row["family"] == family])
            for name in answers
        } for family in groups},
        "cases": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    freeze_path = STAGE / FREEZE
    files = fingerprints()
    environment = {
        "python": python_version(),
        "spacy": spacy.__version__,
        "en_core_web_sm": en_core_web_sm.__version__,
    }
    if args.freeze:
        dump(freeze_path, {"sha256": files, "environment": environment})
        return
    if args.out is None:
        parser.error("--out is required when scoring")
    if args.out.exists():
        parser.error("--out must be a new file")
    frozen = json.loads(freeze_path.read_text(encoding="utf-8"))
    if frozen != {"sha256": files, "environment": environment}:
        raise SystemExit("Source, fixture, or environment does not match the freeze manifest.")
    cases = json.loads((STAGE / FIXTURES).read_text(encoding="utf-8"))
    result = compare(cases)
    dump(args.out, {"manifest": frozen, **result})
    print(json.dumps({"overall": result["overall"], "by_family": result["by_family"]}, indent=2))


if __name__ == "__main__":
    main()
