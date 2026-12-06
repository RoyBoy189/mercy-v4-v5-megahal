"""Fit linear rankers, calibrate action thresholds, and score frozen evaluations."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import gzip
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from platform import python_version
import random
import re

from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

from span_ranker import QUESTION_TYPES, candidate_menu, compose, load_parser, rank


HERE = Path(__file__).resolve().parent
FIXTURES = "DIALOGUE_SPAN_FIXTURES_20261118.json"
FREEZE = "SPAN_RANKER_FREEZE_20261118.json"
WEIGHTS = "SPAN_RANKER_WEIGHTS_20261118.json"
RESULTS = "SPAN_RANKER_RESULTS_20261118.json"
PARTS = {"train": 1000, "dev": 180, "test": 240}
ARMS = ("overlap", "lexical", "syntax")
SLATE_SOURCES = ("span_ranker.py", "run_span_experiment.py", FIXTURES, "SPAN_RANKER_PROTOCOL_20261118.md")


@dataclass(slots=True)
class Case:
    id: str
    question: str
    events: list
    gold_offsets: set
    gold_event: str | None
    answers: set
    pair: int | None = None

    @property
    def answerable(self):
        return bool(self.gold_offsets or self.answers)


def exact_text(text):
    return re.sub(r"\s+", " ", text.strip().casefold())


def write_new(path, obj):
    with path.open("x", encoding="utf-8") as file:
        json.dump(obj, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")


def manifest(data):
    files = {name: sha256((HERE / name).read_bytes()).hexdigest() for name in SLATE_SOURCES}
    datasets = {name: sha256((data / f"{name}.jsonl.gz").read_bytes()).hexdigest() for name in PARTS}
    return {
        "files": files, "qasrl_original_gzip_sha256": datasets,
        "environment": {
            "python": python_version(),
            **{name: version(name) for name in ("spacy", "en-core-web-sm", "numpy", "scikit-learn", "scipy")},
        },
        "source": "https://qasrl.org/data/qasrl-v2.tar",
    }


def materialize(part_path, cap, denied_contexts):
    """Choose human-authored labels with strict-majority exact span agreement."""
    choices = {wh: [] for wh in QUESTION_TYPES}
    with gzip.open(part_path, "rt", encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            tokens = row["sentenceTokens"]
            body = " ".join(tokens)
            if exact_text(body) in denied_contexts:
                continue
            positions = [0]
            for token in tokens:
                positions.append(positions[-1] + len(token) + 1)
            for index, verb in row["verbEntries"].items():
                for question, label in verb["questionLabels"].items():
                    wh = question.split()[0].casefold()
                    if wh not in QUESTION_TYPES:
                        continue
                    if not any(source.startswith("turk-") for source in label["questionSources"]):
                        continue
                    judgments = {}
                    for answer in label["answerJudgments"]:
                        judgments.setdefault(answer["sourceId"], set()).update(
                            tuple(span) for span in answer.get("spans", ()) if answer["isValid"]
                        )
                    if len(judgments) < 2:
                        continue
                    votes = Counter(span for spans in judgments.values() for span in spans)
                    consensus = [
                        (start, stop) for (start, stop), count in votes.items()
                        if count > len(judgments) // 2 and 0 <= start < stop <= len(tokens)
                    ]
                    if consensus:
                        identifier = f'{row["sentenceId"]}:{index}:{question}'
                        pick = sha256(identifier.encode("utf-8")).digest()
                        choices[wh].append((pick, identifier, question, tokens, positions, votes, consensus))
    cases = []
    for wh, candidates in sorted(choices.items()):
        for pick, identifier, question, tokens, positions, votes, consensus in sorted(candidates)[:cap]:
            record = {"event_id": "e0", "text": " ".join(tokens), "speaker": "PARTNER"}
            offsets = {("e0", positions[a], positions[b] - 1) for a, b in consensus}
            cases.append(Case(identifier, question, [record], offsets, "e0", set()))
            # Delete all human-proposed spans for this role, including boundary variants.
            removed = {i for first, last in votes for i in range(first, last)}
            retained = [token for i, token in enumerate(tokens) if i not in removed]
            remaining = " ".join(retained)
            if len(retained) >= 3 and all(
                exact_text(" ".join(tokens[a:b])) not in exact_text(remaining) for a, b in consensus
            ):
                masked = {**record, "text": remaining}
                cases.append(Case(identifier + ":deleted", question, [masked], set(), "e0", set()))
    return cases


def dialogue_cases():
    rows = json.loads((HERE / FIXTURES).read_text(encoding="utf-8"))
    return [
        Case(row["id"], row["question"], row["events"], set(), row["gold_event"],
             {exact_text(answer) for answer in row["answers"]}, row.get("pair"))
        for row in rows
    ]


def batch_menus(cases, parser):
    texts = (
        text for case in cases for text in (case.question, *(event["text"] for event in case.events))
    )
    docs = iter(parser.pipe(texts, batch_size=64))
    for case in cases:
        query = next(docs)
        events = [next(docs) for _ in case.events]
        yield case, candidate_menu(query, case.events, events)


def correct_span(case, candidate):
    if candidate is None or not case.answerable:
        return False
    event, start, stop, text = (
        (candidate["event_id"], candidate["start"], candidate["stop"], candidate["text"])
        if isinstance(candidate, dict) else
        (candidate.event_id, candidate.start, candidate.stop, candidate.text)
    )
    return (event, start, stop) in case.gold_offsets or (
        event == case.gold_event and exact_text(text) in case.answers
    )


def lexical_features(features):
    return {name: value for name, value in features.items() if not name.startswith("syn:")}


def train(cases, parser):
    rows, labels = [], []
    statistics = Counter()
    for case, (_, candidates, _) in batch_menus(cases, parser):
        positive, negative = [], []
        for candidate in candidates:
            (positive if correct_span(case, candidate) else negative).append(candidate)
        # Preserve all gold spans. Sample both nearby lexical competitors and ordinary negatives.
        hard = sorted(negative, key=lambda item: -item.terms)
        randomizer = random.Random(case.id)
        sample = hard[:20] + randomizer.sample(hard[20:], min(36, max(0, len(hard) - 20)))
        rows.extend(candidate.features for candidate in positive + sample)
        labels.extend([1] * len(positive) + [0] * len(sample))
        statistics["topics"] += 1
        statistics["positive_spans"] += len(positive)
        statistics["negative_spans"] += len(sample)
    models = {"overlap": {}}
    for arm in ("lexical", "syntax"):
        vectorizer = DictVectorizer()
        inputs = (lexical_features(row) for row in rows) if arm == "lexical" else iter(rows)
        matrix = vectorizer.fit_transform(inputs)
        model = LogisticRegression(C=0.5, solver="liblinear", random_state=1, max_iter=250)
        model.fit(matrix, labels)
        if int(model.n_iter_[0]) >= 250:
            raise RuntimeError(f"{arm} ranker exhausted the iteration allowance.")
        models[arm] = {
            "intercept": float(model.intercept_[0]),
            "coefficients": dict(zip(vectorizer.get_feature_names_out().tolist(), model.coef_[0].tolist(), strict=True)),
        }
    return models, dict(statistics)


def predict_cases(cases, parser, models):
    for case, (wh, candidates, sources) in batch_menus(cases, parser):
        has_oracle_span = any(correct_span(case, candidate) for candidate in candidates)
        top = {
            arm: rank(candidates, models[arm] if arm != "overlap" else None) for arm in ARMS
        }
        yield case, wh, sources, top, len(candidates), has_oracle_span


def choose_threshold(dev_rows, arm):
    """Maximize the mean of exact answered recall and correct missing-slot routing."""
    present = sum(case.answerable for case, *_ in dev_rows)
    missing = len(dev_rows) - present
    rows = [(case, top[arm]) for case, _, _, top, _, _ in dev_rows]
    scores = sorted({top["score"] for _, top in rows if top is not None})
    if present == 0 or missing == 0 or not scores:
        raise RuntimeError("Threshold selection requires present and deleted development examples.")
    thresholds = scores + [scores[-1] + 1]
    cases = [(top["score"] if top else float("-inf"), case.answerable, correct_span(case, top))
             for case, top in rows]
    return max(thresholds, key=lambda threshold: (
        sum(score >= threshold and exact for score, _, exact in cases) * missing
        + sum(score < threshold and not answerable for score, answerable, _ in cases) * present,
        threshold,
    ))


def evaluate(rows, models):
    output = []
    for case, wh, sources, ranked, count, available in rows:
        arms = {}
        for arm, top in ranked.items():
            response = compose(wh, top, sources, models[arm]["threshold"])
            exact = correct_span(case, top)
            direct = response["kind"] == "answer"
            focused = response["kind"] == "grounded_follow_up" and response["event_id"] == case.gold_event
            fulfilled = direct and exact if case.answerable else focused
            arms[arm] = {
                "top": top, "response": response, "ranked_exact": exact, "direct_exact": direct and exact,
                "wrong_direct": direct and not exact, "grounded_follow_up": focused, "passed": fulfilled,
            }
        output.append({
            "id": case.id, "question": case.question, "pair": case.pair, "type": wh,
            "answerable": case.answerable, "candidate_count": count, "gold_available": available,
            "arms": arms,
        })
    return output


def summarize(output):
    report = {
        "cases": len(output),
        "answerable": sum(row["answerable"] for row in output),
        "missing": sum(not row["answerable"] for row in output),
        "gold_available": sum(row["gold_available"] for row in output),
        "arms": {},
    }
    pairs = {row["pair"] for row in output if row["pair"] is not None}
    for arm in ARMS:
        rows = [row["arms"][arm] for row in output]
        report["arms"][arm] = {
            "emitted": sum(bool(row["response"]["text"].strip()) for row in rows),
            "ranked_exact": sum(row["ranked_exact"] for row in rows),
            "direct_exact": sum(row["direct_exact"] for row in rows),
            "wrong_direct_on_answerable": sum(
                row["wrong_direct"] and case["answerable"] for row, case in zip(rows, output, strict=True)
            ),
            "unsupported_direct_on_missing": sum(
                row["wrong_direct"] and not case["answerable"] for row, case in zip(rows, output, strict=True)
            ),
            "grounded_follow_up_on_missing": sum(
                row["grounded_follow_up"] and not case["answerable"] for row, case in zip(rows, output, strict=True)
            ),
            "passed": sum(row["passed"] for row in rows),
            "both_pair_members_passed": sum(
                all(row["arms"][arm]["passed"] for row in output if row["pair"] == pair) for pair in pairs
            ),
        }
    return report


def context_set(cases):
    return {exact_text(event["text"]) for case in cases for event in case.events}


def record_id(value):
    return sha256(value.encode("utf-8")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path, help="Directory with the three orig JSONL.GZ files")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    freeze = HERE / FREEZE
    current = manifest(args.data)
    if args.freeze:
        write_new(freeze, current)
        return
    if args.out is None:
        parser.error("--out is required for a scoring run")
    if current != json.loads(freeze.read_text(encoding="utf-8")):
        raise SystemExit("Input, source, or environment differs from the freeze.")
    args.out.mkdir(parents=True, exist_ok=True)
    if any((args.out / name).exists() for name in (WEIGHTS, RESULTS)):
        raise SystemExit("Use a new output directory for a scoring run.")

    fresh = dialogue_cases()
    test = materialize(args.data / "test.jsonl.gz", PARTS["test"], context_set(fresh))
    dev = materialize(args.data / "dev.jsonl.gz", PARTS["dev"], context_set(test + fresh))
    training = materialize(args.data / "train.jsonl.gz", PARTS["train"], context_set(dev + test + fresh))
    print(f"Prepared train={len(training)}, dev={len(dev)}, held-out={len(test)}, dialogue={len(fresh)}.", flush=True)
    nlp = load_parser()
    models, fit_counts = train(training, nlp)
    print(f"Fitted {fit_counts['positive_spans']} positive and {fit_counts['negative_spans']} negative candidates.", flush=True)
    dev_predictions = list(predict_cases(dev, nlp, models))
    for arm in ARMS:
        models[arm]["threshold"] = choose_threshold(dev_predictions, arm)
    write_new(args.out / WEIGHTS, models)
    print("Selected development thresholds. Scoring both held-out sets.", flush=True)
    evaluated = {
        "development": evaluate(dev_predictions, models),
        "qasrl_test": evaluate(predict_cases(test, nlp, models), models),
        "dialogue": evaluate(predict_cases(fresh, nlp, models), models),
    }
    totals = {name: summarize(rows) for name, rows in evaluated.items()}
    qasrl_checks = [
        {
            "id_sha256": record_id(row["id"]), "type": row["type"],
            "answerable": row["answerable"], "candidate_count": row["candidate_count"],
            "gold_available": row["gold_available"],
            "arms": {
                name: {key: value for key, value in arm.items() if key not in {"top", "response"}}
                for name, arm in row["arms"].items()
            },
        }
        for row in evaluated["qasrl_test"]
    ]
    write_new(args.out / RESULTS, {
        "manifest": current, "fit_counts": fit_counts,
        "qasrl_split_id_sha256": {name: [record_id(case.id) for case in rows]
                                  for name, rows in (("train", training), ("dev", dev), ("test", test))},
        "summary": totals, "qasrl_test_cases": qasrl_checks, "dialogue_cases": evaluated["dialogue"],
    })
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
