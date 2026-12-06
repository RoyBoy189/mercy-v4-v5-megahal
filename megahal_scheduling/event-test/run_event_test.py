"""Freeze and score the event-query diagnostic and its comparison arms."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from platform import python_version
import re

import event_query
import span_ranker


ROOT = Path(__file__).parent
FIXTURES = "EVENT_RECORD_FIXTURES_20261118.json"
FREEZE = "EVENT_RECORD_FREEZE_20261118.json"
WEIGHTS = "SPAN_RANKER_WEIGHTS_20261118.json"
ARMS = ("full_record", "status_removed", "span_ranker")
FILES = (FIXTURES, "EVENT_RECORD_PROTOCOL_20261118.md", "event_query.py", "run_event_test.py",
         "span_ranker.py", WEIGHTS)
BASELINE_HASHES = {
    "span_ranker.py": "c51b7ceb86f1d189bf5a1451268005a0fe0532d4221768c9f4736a94782e1289",
    WEIGHTS: "67da8954aa52a3b18343b0ba2cf8620a6230449dc1a86755075efa1973ca98cc",
}
STANCES = {"occurred", "expected", "planned", "conditional", "possible", "canceled", "denied"}


def dump_new(path, value):
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def fingerprint():
    digests = {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
    if any(digests[name] != digest for name, digest in BASELINE_HASHES.items()):
        raise ValueError("Raw span ranker must match the prior frozen version and weights.")
    return {
        "sha256": digests,
        "environment": {
            "python": python_version(),
            "spacy": version("spacy"),
            "en_core_web_sm": version("en-core-web-sm"),
        },
    }


def normalized(text):
    return re.sub(r"\s+", " ", text.strip().casefold()).rstrip(".!?")


def validate(dialogues):
    assert len({dialogue["id"] for dialogue in dialogues}) == len(dialogues)
    for dialogue in dialogues:
        sources = {row["event_id"]: row for row in dialogue["sources"]}
        events = {row["id"] for row in dialogue["events"]}
        assert len(sources) == len(dialogue["sources"]) and len(events) == len(dialogue["events"])
        report_ids = set()
        for event in dialogue["events"]:
            seen = {}
            assert event["reports"]
            for report in event["reports"]:
                assert report["id"] not in report_ids
                assert report["source"] in sources and report["stance"] in STANCES
                report_ids.add(report["id"])
                if revision := report.get("revises"):
                    target = seen[revision["report"]]
                    assert set(revision["fields"]) <= target["fields"].keys()
                for role, detail in report["fields"].items():
                    if "key" in detail:
                        assert normalized(detail["text"]) in normalized(sources[report["source"]]["text"])
                    else:
                        assert role == "when" and detail["relation"] in {"before", "after"}
                        assert detail["anchor"] in events - {event["id"]}
                seen[report["id"]] = report
        for request in dialogue["questions"]:
            assert request["text"].split()[0].lower() == request["role"]
            assert set(request["want"]["sources"]) <= sources.keys()


def score(reply, gold):
    text = normalized(reply["text"])
    direct = reply["kind"] == "answer"
    expected_direct = gold["mode"] == "direct"
    exact = expected_direct and text in {normalized(value) for value in gold.get("exact", [])}
    target_details = all(any(normalized(phrase) in text for phrase in options)
                         for options in gold.get("need", []))
    right_sources = set(reply["source_ids"]) == set(gold["sources"])
    passed = right_sources and (
        (direct and exact)
        or (not direct and gold["mode"] == "non_direct" and target_details and bool(text))
    )
    return {
        "emitted": bool(text),
        "exact_direct": direct and exact and right_sources,
        "direct_miss": direct and not (exact and right_sources),
        "passed": passed,
        "source_match": right_sources,
        "substantive_non_direct": not direct and passed,
    }


def make_span_reply(sources, query, weights, nlp):
    result = span_ranker.respond(sources, query["text"], weights, nlp)
    response = result["reply"]
    return {
        "kind": response["kind"], "text": response["text"],
        "source_ids": [response["event_id"]] if response["event_id"] is not None else [],
        "top_span": result["top_span"],
    }


def run(dialogues):
    weights = read(WEIGHTS)["syntax"]
    nlp = span_ranker.load_parser()
    rows = []
    for item in dialogues:
        for index, request in enumerate(item["questions"], 1):
            gold = request["want"]
            query = {key: value for key, value in request.items() if key != "want"}
            source, records = item["sources"], item["events"]
            replies = {
                "full_record": event_query.respond(source, records, query),
                "status_removed": event_query.respond(source, records, query, use_status=False),
                "span_ranker": make_span_reply(source, query, weights, nlp),
            }
            rows.append({
                "id": f'{item["id"]}/{index}', "family": item["family"],
                "question": request["text"], "expected": gold,
                "arms": {arm: {"reply": reply, "score": score(reply, gold)} for arm, reply in replies.items()},
            })
    return rows


def summarize(rows):
    totals = defaultdict(dict)
    groups = {"all": rows}
    for family in sorted({row["family"] for row in rows}):
        groups[family] = [row for row in rows if row["family"] == family]
    for label, scoped in groups.items():
        totals[label]["questions"] = len(scoped)
        totals[label]["expected_modes"] = dict(Counter(row["expected"]["mode"] for row in scoped))
        for arm in ARMS:
            evaluations = [row["arms"][arm]["score"] for row in scoped]
            totals[label][arm] = {key: sum(result[key] for result in evaluations) for key in evaluations[0]}
    return dict(totals)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    current = fingerprint()
    dialogues = read(FIXTURES)
    validate(dialogues)
    if args.freeze:
        dump_new(ROOT / FREEZE, current)
        return
    if args.out is None or args.out.exists():
        parser.error("Scoring requires a new --out file.")
    if current != read(FREEZE):
        raise SystemExit("Code, fixtures, baseline, or environment differ from the freeze.")
    rows = run(dialogues)
    summary = summarize(rows)
    dump_new(args.out, {"manifest": current, "summary": summary, "questions": rows})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
