"""Freeze and score the five arms of the literal-event extraction experiment."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from platform import python_version
import re

import span_ranker
from event_extractor import answer_records, candidate_spans, extract_events, pointer, trigger_tokens


ROOT = Path(__file__).resolve().parent
FIXTURE = "EXTRACTOR_DIALOGUES_20261118.json"
WEIGHTS = "EVENT_EXTRACTOR_WEIGHTS_20261118.json"
BASELINE_WEIGHTS = "SPAN_RANKER_WEIGHTS_20261118.json"
FREEZE = "EVENT_EXTRACTOR_FREEZE_20261118.json"
ARMS = ("span_ranker", "learned", "nearest_verb", "status_removed", "reference_records")
FILES = (FIXTURE, WEIGHTS, BASELINE_WEIGHTS, "STANCE_FIXTURES_20261118.json",
         "EVENT_EXTRACTOR_PROTOCOL_20261118.md", "event_extractor.py", "fit_extractor.py",
         "run_extractor_test.py", "span_ranker.py", "event_query.py")
QA_HASHES = {
    "train.jsonl.gz": "836676f1dd6722fd299baa13a19654ab0d6ee9c49f15fedb8c2047d9ac935470",
    "dev.jsonl.gz": "c186acf2bfd4a211ed1ff31bbae4fbe39c53f9a4d5c802c942e716c53baed1bb",
}
BASELINE_HASHES = {
    "span_ranker.py": "c51b7ceb86f1d189bf5a1451268005a0fe0532d4221768c9f4736a94782e1289",
    BASELINE_WEIGHTS: "67da8954aa52a3b18343b0ba2cf8620a6230449dc1a86755075efa1973ca98cc",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def save(path, obj):
    with path.open("x", encoding="utf-8") as file:
        json.dump(obj, file, indent=2, ensure_ascii=False, allow_nan=False)
        file.write("\n")


def manifest():
    sources = [ROOT / name for name in FILES] + sorted((ROOT / "mercy_reader").rglob("*.py"))
    hashes = {path.relative_to(ROOT).as_posix(): digest(path) for path in sources}
    if any(hashes[name] != expected for name, expected in BASELINE_HASHES.items()):
        raise ValueError("The existing span baseline hash changed.")
    return {
        "sha256": hashes, "qa_srl_original_source": "https://qasrl.org/data/qasrl-v2.tar",
        "qa_srl_gzip_sha256": QA_HASHES,
        "runtime": {"python": python_version(), "spacy": version("spacy"),
                    "en_core_web_sm": version("en-core-web-sm"), "numpy": version("numpy")},
        "fitting": {"scikit_learn": "1.7.2", "scipy": "1.16.3", "openblas_num_threads": 1},
    }


def normalize(text):
    return re.sub(r"\s+", " ", text.lower().strip()).rstrip(".!?")


def verify_fixtures(fixtures):
    if len(fixtures) != 64 or len({case["id"] for case in fixtures}) != 64:
        raise ValueError("Expected 64 unique questions.")
    pairs = Counter(case["pair"] for case in fixtures)
    if len(pairs) != 32 or set(pairs.values()) != {2}:
        raise ValueError("Expected 32 pairs of two questions.")
    for case in fixtures:
        by_id = {row["event_id"]: row for row in case["sources"]}
        for event in case["events"]:
            trigger = event["trigger"]
            pointer(by_id[trigger["source_id"]], trigger["start"], trigger["end"], trigger["text"])
            for report in event["reports"]:
                source = by_id[report["source"]]["text"]
                for field in report["fields"].values():
                    if field["text"] not in source:
                        raise ValueError(f'Unbound reference field in {case["id"]}.')
        if not set(case["want"]["sources"]) <= by_id.keys():
            raise ValueError(f'Invalid reference sources in {case["id"]}.')


def score(reply, gold):
    text = normalize(reply["text"])
    direct = reply["kind"] == "answer"
    actual_direct = gold["mode"] == "direct"
    exact = actual_direct and text in {normalize(value) for value in gold.get("exact", [])}
    sources = set(reply["source_ids"]) == set(gold["sources"])
    supported = direct and exact and sources
    needed = all(any(normalize(term) in text for term in group) for group in gold.get("need", []))
    contextual = not direct and not actual_direct and sources and needed and bool(text)
    return {
        "emitted": bool(text), "supported_direct": supported, "unsupported_direct": direct and not supported,
        "substantive_non_direct": contextual, "passed": supported or contextual,
    }


def span_reply(sources, query, weights, parser):
    result = span_ranker.respond(sources, query["text"], weights, parser)
    reply = result["reply"]
    return {
        "kind": reply["kind"], "text": reply["text"], "top_span": result["top_span"],
        "source_ids": [] if reply["event_id"] is None else [reply["event_id"]],
    }


def geometry(sources, parser):
    result = {}
    docs = parser.pipe(row["text"] for row in sources)
    for source, doc in zip(sources, docs, strict=True):
        for sentence in doc.sents:
            spans = {span.text for span in candidate_spans(sentence)}
            for token in trigger_tokens(sentence):
                result[(source["event_id"], token.idx, token.idx + len(token))] = spans
    return result


def span_key(trigger):
    return trigger["source_id"], trigger["start"], trigger["end"]


def alignment(records, gold, availability):
    by_id = {row["id"]: row for row in records["events"]}
    predicted = {span_key(trace["trigger"]): by_id[trace["event_id"]] for trace in records["trace"]}
    counts = Counter()
    rows = []
    for event in gold:
        key = span_key(event["trigger"])
        gold_report = event["reports"][0]
        candidate = predicted.get(key)
        report = candidate["reports"][0] if candidate else None
        stance = None if report is None else report["stance"]
        counts["reference_triggers"] += 1
        counts["trigger_available"] += key in availability
        counts["triggers_extracted"] += candidate is not None
        counts["participants_correct"] += bool(candidate and candidate["participants"] == event["participants"])
        counts["status_total"] += 1
        counts["status_correct"] += stance == gold_report["stance"]
        counts["unresolved_status"] += stance == "unresolved"
        counts["false_occurred"] += stance == "occurred" and gold_report["stance"] != "occurred"
        fields = []
        for role, detail in gold_report["fields"].items():
            found = None if report is None else report["fields"].get(role, {}).get("text")
            offered = detail["text"] in availability.get(key, set())
            exact = found == detail["text"]
            counts["reference_fields"] += 1
            counts["available_fields"] += offered
            counts["exact_attachments"] += exact
            fields.append({"role": role, "expected": detail["text"], "predicted": found,
                           "available": offered, "exact": exact})
        rows.append({"reference_id": event["id"], "predicted_id": None if candidate is None else candidate["id"],
                     "expected_status": gold_report["stance"], "predicted_status": stance, "fields": fields})
    counts["predicted_fields"] = sum(len(event["reports"][0]["fields"]) for event in records["events"])
    counts["predicted_triggers"] = len(records["events"])
    return dict(counts), rows


def run(fixtures, models, span, parser):
    results = []
    for case in fixtures:
        sources, expected, query = case["sources"], case["events"], case["query"]
        gold = case["want"]
        available = geometry(sources, parser)
        learned = extract_events(sources, models, parser)
        nearest = extract_events(sources, models, parser, nearest=True)
        replies = {
            "span_ranker": span_reply(sources, query, span, parser),
            "learned": answer_records(learned["sources"], learned["events"], query),
            "nearest_verb": answer_records(nearest["sources"], nearest["events"], query),
            "status_removed": answer_records(learned["sources"], learned["events"], query, drop_status=True),
            "reference_records": answer_records(sources, expected, query),
        }
        diag = {}
        for label, records in (("learned", learned), ("nearest_verb", nearest)):
            counts, compared = alignment(records, expected, available)
            diag[label] = {"alignment_counts": counts, "aligned": compared, "records": records}
        results.append({"id": case["id"], "pair": case["pair"], "family": case["family"],
                        "question": query["text"], "want": gold, "diagnostics": diag,
                        "arms": {name: {"reply": reply, "score": score(reply, gold)}
                                 for name, reply in replies.items()}})
    return results


def summary(results):
    pairs = defaultdict(list)
    for row in results:
        pairs[row["pair"]].append(row)
    totals = {}
    for family in ("overall", *sorted({row["family"] for row in results})):
        group = [row for row in results if family == "overall" or row["family"] == family]
        totals[family] = {"questions": len(group), "arms": {}}
        for arm in ARMS:
            scores = [row["arms"][arm]["score"] for row in group]
            totals[family]["arms"][arm] = {key: sum(score[key] for score in scores) for key in scores[0]}
            totals[family]["arms"][arm]["both_pair_members_passed"] = sum(
                all(row["arms"][arm]["score"]["passed"] for row in members)
                for members in pairs.values() if family == "overall" or members[0]["family"] == family
            )
    diagnostics = {}
    for arm in ("learned", "nearest_verb"):
        counts = Counter()
        for row in results:
            counts.update(row["diagnostics"][arm]["alignment_counts"])
        diagnostics[arm] = dict(counts)
    learned = totals["overall"]["arms"]["learned"]
    baseline = totals["overall"]["arms"]["span_ranker"]
    screen = {
        "at_least_eight_more_substantive_replies": learned["passed"] >= baseline["passed"] + 8,
        "at_least_as_many_correct_direct_replies": learned["supported_direct"] >= baseline["supported_direct"],
        "fewer_unsupported_direct_replies": learned["unsupported_direct"] < baseline["unsupported_direct"],
    }
    return {"totals": totals, "diagnostics": diagnostics, "screen_checks": screen,
            "screen_passed": all(screen.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--data", type=Path, help="Original QA-SRL split directory for freeze verification")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    current = manifest()
    fixtures = read(FIXTURE)
    verify_fixtures(fixtures)
    if args.freeze:
        if args.data is None or any(digest(args.data / name) != expected for name, expected in QA_HASHES.items()):
            parser.error("--freeze requires original QA-SRL training and development files")
        save(ROOT / FREEZE, current)
        return
    if args.out is None or args.out.exists():
        parser.error("Scoring requires a new --out file.")
    if read(FREEZE) != current:
        raise SystemExit("Frozen source, weights, inputs, or runtime changed.")
    models = read(WEIGHTS)
    results = run(fixtures, models, read(BASELINE_WEIGHTS)["syntax"], span_ranker.load_parser())
    report = summary(results)
    save(args.out, {"manifest": current, "fit_counts": models["counts"], "summary": report, "results": results})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
