"""Fit inspectable attachment and stance models from frozen source labels."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random

from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

from event_extractor import (
    ROLES, STANCES, attachment_features, classify_stance, linear,
    phrase_options, stance_features, trigger_tokens,
)
from span_ranker import load_parser


HERE = Path(__file__).resolve().parent
STANCE_FILE = HERE / "STANCE_FIXTURES_20261118.json"


def fit(features, labels, *, strength):
    vectorizer = DictVectorizer()
    vectors = vectorizer.fit_transform(features)
    estimator = LogisticRegression(C=strength, solver="lbfgs", class_weight="balanced",
                                   random_state=1, max_iter=300)
    estimator.fit(vectors, labels)
    if max(estimator.n_iter_) >= estimator.max_iter:
        raise RuntimeError("Linear fit did not converge.")
    keys = vectorizer.get_feature_names_out().tolist()
    weights = [
        {"intercept": float(intercept), "coefficients": dict(zip(keys, row.tolist(), strict=True))}
        for intercept, row in zip(estimator.intercept_, estimator.coef_, strict=True)
    ]
    return weights[0] if len(weights) == 1 else dict(zip(estimator.classes_.tolist(), weights, strict=True))


def selected(path, limit, excluded=()):
    """Strict majority exact-span agreement among independent QA-SRL workers."""
    samples = {role: [] for role in ROLES}
    with gzip.open(path, "rt", encoding="utf-8") as file:
        for line in file:
            src = json.loads(line)
            tokens = src["sentenceTokens"]
            if " ".join(tokens).casefold() in excluded:
                continue
            given = defaultdict(set)
            for verb in src["verbEntries"].values():
                index = verb["verbIndex"]
                for q in verb["questionLabels"].values():
                    role = q["questionSlots"]["wh"].casefold()
                    if role not in ROLES or not any(key.startswith("turk-") for key in q["questionSources"]):
                        continue
                    workers = defaultdict(set)
                    for judgment in q["answerJudgments"]:
                        workers[judgment["sourceId"]].update(
                            tuple(pair) for pair in judgment.get("spans", []) if judgment["isValid"]
                        )
                    if len(workers) < 2:
                        continue
                    votes = Counter(pair for answers in workers.values() for pair in answers)
                    given[(role, index)].update(
                        (a, b) for (a, b), vote in votes.items()
                        if vote > len(workers) // 2 and 0 <= a < b <= len(tokens)
                    )
            given = {key: spans for key, spans in given.items() if spans}
            for role, index in given:
                uid = f'{src["sentenceId"]}:{role}:{index}'
                samples[role].append((uid, tokens, role, index, given))
    return [row for role in ROLES for row in sorted(
        samples[role], key=lambda row: (sha256(row[0].encode()).digest(), row[0]))[:limit]]


def offsets(tokens):
    starts = [0]
    for token in tokens:
        starts.append(starts[-1] + len(token) + 1)
    return starts


def parsed_examples(samples, nlp, *, include_deleted=False):
    versions = []
    for uid, tokens, role, index, given in samples:
        versions.append((uid, tokens, role, index, given))
        if include_deleted:
            deletions = {i for a, b in given[(role, index)] for i in range(a, b)}
            kept = [token for i, token in enumerate(tokens) if i not in deletions]
            if index not in deletions and len(kept) >= 3:
                new_index = index - sum(i < index for i in deletions)
                versions.append((uid + "/deleted", kept, role, new_index, {}))
    docs = nlp.pipe((" ".join(sample[1]) for sample in versions), batch_size=64)
    for (uid, tokens, role, index, given), doc in zip(versions, docs, strict=True):
        starts = offsets(tokens)
        trigger_by_offset = {token.idx: token for sentence in doc.sents for token in trigger_tokens(sentence)}
        trigger = trigger_by_offset.get(starts[index])
        if trigger is None:
            yield uid, role, None, {}, set(), bool(given)
            continue
        known_links = {
            (starts[verb], starts[a], starts[b] - 1)
            for (kind, verb), pairs in given.items() if kind == role
            for a, b in pairs
        }
        yield uid, role, trigger, trigger_by_offset, known_links, bool(given)


def fit_attachment(training, development, nlp):
    matrix = defaultdict(list)
    labels = defaultdict(list)
    counts = defaultdict(Counter)
    for uid, role, target, triggers, known, _ in parsed_examples(training, nlp):
        counts[role]["selected_cases"] += 1
        if target is None:
            continue
        counts[role]["parsed_triggers"] += 1
        local = [t for t in triggers.values() if t.sent.start == target.sent.start]
        options = list(phrase_options(target.sent, local))
        positive, random_rows, hard = [], [], []
        for option in options:
            lower, upper = option.span.start_char, option.span.end_char
            if (target.idx, lower, upper) in known:
                positive.append((target, option, 1))
                for rival in local:
                    if rival != target and (rival.idx, lower, upper) not in known:
                        hard.append((rival, option, 0))
            else:
                random_rows.append((target, option, 0))
                if any((rival.idx, lower, upper) in known for rival in local):
                    hard.append((target, option, 0))
        if not positive:
            continue
        rng = random.Random(uid)
        for trigger, phrase, label in positive + hard + rng.sample(random_rows, min(36, len(random_rows))):
            matrix[role].append(attachment_features(trigger, phrase))
            labels[role].append(label)
        counts[role]["positive_edges"] += len(positive)
        counts[role]["wrong_trigger_edges"] += len(hard)
    weights = {role: fit(matrix[role], labels[role], strength=.5) for role in ROLES}
    choices = defaultdict(list)
    for _, role, target, triggers, known, present in parsed_examples(development, nlp, include_deleted=True):
        if target is None:
            choices[role].append((present, False, float("-inf")))
            continue
        local = [t for t in triggers.values() if t.sent.start == target.sent.start]
        options = phrase_options(target.sent, local)
        top = max(((linear(weights[role], attachment_features(target, option)), option.span.start_char,
                    option.span.end_char) for option in options), default=(float("-inf"), 0, 0))
        score, start, end = top
        choices[role].append((present, (target.idx, start, end) in known, score))
    for role, rows in choices.items():
        present = sum(relevant for relevant, _, _ in rows)
        missing = len(rows) - present
        finite = sorted({score for _, _, score in rows if score != float("-inf")})
        if not finite or not present or not missing:
            raise RuntimeError(f"Calibration requires positive and deleted {role} cases.")
        thresholds = finite + [finite[-1] + 1]
        weights[role]["threshold"] = max(thresholds, key=lambda cut: (
            sum(p and correct and score >= cut for p, correct, score in rows) * missing
            + sum(not p and score < cut for p, _, score in rows) * present,
            -cut,
        ))
        cut = weights[role]["threshold"]
        counts[role].update({
            "dev_present": present, "dev_missing": missing,
            "dev_correct_available": sum(p and correct and score >= cut for p, correct, score in rows),
            "dev_deleted_left_empty": sum(not p and score < cut for p, _, score in rows),
            "training_edges": len(labels[role]),
        })
    return weights, {role: dict(values) for role, values in counts.items()}


def fit_stance(nlp):
    fixtures = json.loads(STANCE_FILE.read_text(encoding="utf-8"))
    splits = defaultdict(list)
    counts = Counter()
    for row, doc in zip(fixtures, nlp.pipe(row["text"] for row in fixtures), strict=True):
        label = row["stance"]
        mark = row["trigger"]
        assert row["text"][mark["start"]:mark["start"] + len(mark["text"])] == mark["text"]
        token = next((token for token in doc if token.idx == mark["start"]), None)
        if token is not None and token.pos_ == "VERB":
            splits[row["split"]].append((label, stance_features(token)))
        else:
            counts[f'{row["split"]}_trigger_missing'] += 1
    training_labels, features = zip(*splits["train"], strict=True)
    model = {"classes": fit(features, training_labels, strength=1.), "threshold": 0.}
    if set(model["classes"]) != set(STANCES):
        raise RuntimeError("Missing a stance class from training.")
    dev = [
        (label, prediction, probability)
        for label, sample in splits["dev"]
        for _, probability, prediction in [classify_stance(model, sample)]
    ]
    cuts = {0.33, *(p for _, _, p in dev if p >= .33)}
    model["threshold"] = max(cuts, key=lambda cut: (
        sum((1 if prediction == label else -1 if prediction == "occurred" else -.5)
            for label, prediction, p in dev if p >= cut),
        -cut,
    ))
    counts.update({
        "train_aligned": len(splits["train"]), "dev_aligned": len(dev),
        "dev_correct_and_resolved": sum(label == guess and p >= model["threshold"] for label, guess, p in dev),
        "dev_false_occurred": sum(label != "occurred" and guess == "occurred" and p >= model["threshold"]
                                  for label, guess, p in dev),
    })
    return model, dict(counts)


def train(data, out):
    if out.exists():
        raise ValueError("Use a new path for the fitted model.")
    development = selected(data / "dev.jsonl.gz", 180)
    training = selected(data / "train.jsonl.gz", 900, {" ".join(row[1]).casefold() for row in development})
    print(f"Selected {len(training)} training and {len(development)} development attachment cases.", flush=True)
    nlp = load_parser()
    attach, attach_counts = fit_attachment(training, development, nlp)
    stance, stance_counts = fit_stance(nlp)
    state = {"attachment": attach, "stance": stance, "counts": {"attachment": attach_counts, "stance": stance_counts}}
    with out.open("x", encoding="utf-8") as file:
        json.dump(state, file, indent=2, ensure_ascii=False, allow_nan=False)
        file.write("\n")
    print(json.dumps(state["counts"], indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train(args.data, args.out)
