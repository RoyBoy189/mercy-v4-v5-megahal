"""Compare a fixed reply bias with one that responds to uncertainty."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
import math
from pathlib import Path

import numpy as np

from fixtures import UTILITY, build
from relations import Probe, RelationEncoder, fit_probe, view
from selection import REVISION, default_snapshot, rank


ROOT = Path(__file__).resolve().parent
INPUTS = ("PROTOCOL.md", "fixtures.py", "experiment.py", "relations.py", "selection.py", "frozen/fixtures.json")
STRENGTHS = (0.25, 0.5, 1.0, 2.0)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def value(outcomes):
    return sum(UTILITY[item["label"]] for item in outcomes) / len(outcomes)


def validate(data):
    counts = {"train": 16, "development": 4, "test": 16}
    assert {name: len(items) for name, items in data.items()} == counts
    all_messages = [row["message"].casefold() for subset in data.values() for row in subset]
    assert len(set(all_messages)) == len(all_messages)
    for subset in data.values():
        assert len({row["id"] for row in subset}) == len(subset)
        for row in subset:
            candidates = {entry["id"] for entry in row["menu"]}
            assert len(candidates) == len({entry["text"] for entry in row["menu"]}) == 5
            assert {c["condition"] for c in row["cases"]} == {"a", "b", "ambiguous"}
            assert len({c["history"][2][1] for c in row["cases"]}) == 3
            for case in row["cases"]:
                assert set(case["outcomes"]) == candidates
                best = "clarify" if case["condition"] == "ambiguous" else case["condition"]
                values = {key: value(feedback) for key, feedback in case["outcomes"].items()}
                assert all(values[best] > utility for key, utility in values.items() if key != best)


def freeze():
    frozen = ROOT / "frozen"
    data = build()
    validate(data)
    frozen.mkdir()
    save(frozen / "fixtures.json", data)
    save(frozen / "manifest.json", {"sha256": {name: digest(ROOT / name) for name in INPUTS},
                                    "encoder_revision": REVISION, "utility": UTILITY})


def verified_data():
    manifest = ROOT / "frozen/manifest.json"
    for name, expected in load(manifest)["sha256"].items():
        if digest(ROOT / name) != expected:
            raise ValueError(f"Frozen input changed: {name}")
    data = load(ROOT / "frozen/fixtures.json")
    validate(data)
    return data, digest(manifest)


def ambiguity_features(encoder, message, history):
    # At runtime all three spans come from conversation, with the two possible issues surfaced by the fixture.
    user = np.asarray(encoder.encode(view(message, [history[-2]]))[0])
    strengths = sorted(float(user @ encoder.encode(earlier)[0]) for _, earlier in history[:2])
    return np.concatenate((user, strengths, [strengths[1] - strengths[0]]))


def fit(data, encoder):
    from sklearn.linear_model import Ridge

    rows, utilities, ambiguity_rows, labels = [], [], [], []
    observations = defaultdict(list)
    for trial in data:
        for case in trial["cases"]:
            label = case["condition"] == "ambiguous"
            history = case["history"]
            context = view(trial["message"], history)
            ambiguity_rows.append(ambiguity_features(encoder, trial["message"], history))
            labels.append(label)
            for reply in trial["menu"]:
                outcome = value(case["outcomes"][reply["id"]])
                rows.append(encoder.separate(context, reply["text"]))
                utilities.append(outcome)
                observations[reply["mode"]].append((label, outcome))
    evidence = Ridge(alpha=1.0).fit(np.asarray(rows), utilities)
    bias = {}
    for mode, outcomes in observations.items():
        frequencies = {"static": [v for _, v in outcomes], "clear": [v for label, v in outcomes if not label],
                       "ambiguous": [v for label, v in outcomes if label]}
        bias[mode] = {key: sum(entries) / len(entries) for key, entries in frequencies.items()}
    ambiguity = fit_probe(ambiguity_rows, labels)
    return {"evidence": Probe(np.asarray(evidence.coef_), float(evidence.intercept_)).export(),
            "uncertainty": ambiguity.export(), "prior": bias}


def score_case(encoder, evidence, uncertainty, trial, case, *, include_b):
    history = case["history"]
    context = view(trial["message"], history)
    reps = [encoder.separate(context, candidate["text"]) for candidate in trial["menu"]]
    evidence_scores = evidence.logits(reps)
    feature = ambiguity_features(encoder, trial["message"], history)
    logit = uncertainty.logits([feature])[0]
    probability = 1 / (1 + math.exp(-logit))
    result = {"evidence": evidence_scores, "uncertainty": probability}
    if include_b:
        result["B"] = rank(context, trial["menu"], "b", encoder)
    return result


def prepares(data, weights, encoder, include_b=False):
    evidence = Probe.load(weights["evidence"])
    uncertainty = Probe.load(weights["uncertainty"])
    return [[score_case(encoder, evidence, uncertainty, trial, case, include_b=include_b) for case in trial["cases"]]
            for trial in data]


def adjusted(base, menu, prior, strength, uncertainty):
    scores = []
    for score, candidate in zip(base, menu):
        bias = prior[candidate["mode"]]
        weight = bias["static"] if uncertainty is None else (1 - uncertainty) * bias["clear"] + uncertainty * bias["ambiguous"]
        scores.append(score + strength * weight)
    return scores


def choose(menu, scores):
    winner = max(range(len(menu)), key=scores.__getitem__)
    return menu[winner]["id"]


def tune(data, prepared, prior, dynamic):
    rows = []
    for strength in STRENGTHS:
        utility = 0.0
        for trial, priors in zip(data, prepared):
            menu = trial["menu"]
            for case, scores in zip(trial["cases"], priors):
                uncertainty = float(case["condition"] == "ambiguous") if dynamic else None
                scored = adjusted(scores["evidence"], menu, prior, strength, uncertainty)
                utility += value(case["outcomes"][choose(menu, scored)])
        rows.append({"strength": strength, "mean_utility": round(utility / (3 * len(data)), 8)})
    return {"chosen": max(rows, key=lambda item: (item["mean_utility"], -item["strength"]))["strength"], "sweep": rows}


def evaluate(data, prepared, prior, scale):
    summary = defaultdict(Counter)
    results = []
    for trial, features in zip(data, prepared):
        menu = trial["menu"]
        per_case = []
        for case, values in zip(trial["cases"], features):
            oracle = float(case["condition"] == "ambiguous")
            # Move the oracle signal to the wrong side of every comparison.
            reverse = float(case["condition"] == "a")
            base = values["evidence"]
            methods = {"evidence": base, "static": adjusted(base, menu, prior, scale["static"]["chosen"], None)}
            for method, uncertainty in (("oracle", oracle), ("inferred", values["uncertainty"]), ("swapped", reverse)):
                methods[method] = adjusted(base, menu, prior, scale["dynamic"]["chosen"], uncertainty)
            scores = {method: {"selected": choose(menu, values), "scores": dict(zip((reply["id"] for reply in menu), values))}
                      for method, values in methods.items()}
            scores["B"] = values["B"]
            outcomes = {candidate: value(feedback) for candidate, feedback in case["outcomes"].items()}
            for method, score in scores.items():
                selected = score["selected"]
                labels = [entry["label"] for entry in case["outcomes"][selected]]
                score["utility"] = outcomes[selected]
                score["optimal"] = outcomes[selected] == max(outcomes.values())
                summary[method]["utility_sum"] += score["utility"]
                summary[method]["optimal"] += score["optimal"]
                summary[method]["ambiguous_clarified"] += bool(oracle and selected == "clarify")
                summary[method]["unnecessary_question"] += bool(not oracle and next(r for r in menu if r["id"] == selected)["mode"] == "ask")
                summary[method]["clear_resolved"] += bool(not oracle and "resolved" in labels)
                summary[method]["wrong_answer_any_goal"] += "corrected" in labels
            per_case.append({**case, "uncertainty": values["uncertainty"], "scoring": scores})
        results.append({**trial, "cases": per_case})
        for method in scores:
            summary[method]["complete_triplets"] += all(case["scoring"][method]["optimal"] for case in per_case)
    size = 3 * len(results)
    for stat in summary.values():
        stat["mean_utility"] = round(stat.pop("utility_sum") / size, 6)
    all_cases = [case for trial in results for case in trial["cases"]]
    estimate = {"correct_at_half": sum((c["uncertainty"] >= 0.5) == (c["condition"] == "ambiguous") for c in all_cases),
                "ambiguous_detected": sum(c["uncertainty"] >= 0.5 and c["condition"] == "ambiguous" for c in all_cases),
                "clear_mistaken_for_ambiguous": sum(c["uncertainty"] >= 0.5 and c["condition"] != "ambiguous" for c in all_cases)}
    return {"summary": summary, "uncertainty": estimate, "traces": results, "scenarios": size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "run"))
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    parser.add_argument("--snapshot", type=Path, default=default_snapshot())
    args = parser.parse_args()
    if args.stage == "freeze":
        freeze()
        return
    if args.output.exists():
        parser.error("Choose a fresh output directory.")
    data, frozen_hash = verified_data()
    encoder = RelationEncoder(args.snapshot)
    weights = fit(data["train"], encoder)
    development = prepares(data["development"], weights, encoder)
    prior = weights["prior"]
    scale = {name: tune(data["development"], development, prior, name == "dynamic") for name in ("static", "dynamic")}
    args.output.mkdir(parents=True)
    weight_path = args.output / "weights.json"
    save(weight_path, {**weights, "scale": scale})
    test = prepares(data["test"], weights, encoder, include_b=True)
    result = evaluate(data["test"], test, prior, scale)
    save(args.output / "evaluation.json", {"freeze_sha256": frozen_hash, "weights_sha256": digest(weight_path),
          "versions": {name: version(name) for name in ("torch", "transformers", "tokenizers", "scikit-learn", "numpy")},
          "scale": scale, **result})
    print(json.dumps({"scenarios": result["scenarios"], "uncertainty": result["uncertainty"], "summary": result["summary"]}, indent=2))


if __name__ == "__main__":
    main()
