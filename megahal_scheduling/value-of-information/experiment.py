"""Replay the frozen reply menus with a value-of-information decision rule."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
import math
from pathlib import Path
import unittest

from decision import decide, expected
from fixtures import DEVELOPMENT, TEST, TRAIN, UTILITY, build
from relations import Probe, RelationEncoder, fit_probe, view
from selection import REVISION, default_snapshot


ROOT = Path(__file__).resolve().parent
FIXTURES = "source/bias-fixtures.json"
BASELINE = "source/bias-evaluation.json"
INPUTS = ("decision.py", "experiment.py", "test_decision.py", "fixtures.py", "relations.py", "selection.py", "PROTOCOL.md", FIXTURES, BASELINE)
PRIOR_INPUTS = {FIXTURES: "9fc73d5b65f28921add2bfa37945892d188a5aec405548204976850cfb6123fd",
                BASELINE: "2e591a1d6efc5ec509b3f196af63adfb7b0940eed15fc46059dc1a55940a999e"}
COSTS = (0.0, 0.05, 0.10, 0.20, 0.25, 0.35, 0.50)
TEMPERATURES = (0.25, 0.5, 1.0, 2.0, 4.0)
THRESHOLDS = (0.5, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.0)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def freeze():
    if any(digest(ROOT / file) != expected for file, expected in PRIOR_INPUTS.items()):
        raise ValueError("The previous study files changed.")
    if build() != load(ROOT / FIXTURES):
        raise ValueError("The original fixture generator does not reproduce the frozen menus.")
    save(ROOT / "freeze.json", {"sha256": {file: digest(ROOT / file) for file in INPUTS},
                              "encoder_revision": REVISION, "question_costs": COSTS})


def probability_from_logit(logit, temperature):
    return 1 / (1 + math.exp(-min(40, max(-40, logit / temperature))))


def dialogue_features(encoder, message, case, issues):
    text = view(message, [case["history"][2]])
    return encoder.separate(text, issues[0]) - encoder.separate(text, issues[1])


def issue_text(case):
    return [text for _, text in case["history"][:2]]


def observations(split, fixtures, encoder):
    rows = {key: [] for key in ("intent", "resolution", "question")}
    for trial, original in zip(fixtures[split], {"train": TRAIN, "development": DEVELOPMENT}[split], strict=True):
        goal_by_issue = {original[1][1]: "a", original[2][1]: "b"}
        ambiguous = next(case for case in trial["cases"] if case["condition"] == "ambiguous")
        issues = issue_text(ambiguous)
        for case in trial["cases"]:
            data = dialogue_features(encoder, trial["message"], case, issues)
            possible_goals = {item["goal"] for item in case["outcomes"]["a"]}
            rows["intent"].extend((data, goal_by_issue[issues[0]] == goal) for goal in sorted(possible_goals))
        for candidate in trial["menu"]:
            if candidate["mode"] == "answer":
                for issue in issues:
                    goal = goal_by_issue[issue]
                    outcome = next(item for item in ambiguous["outcomes"][candidate["id"]] if item["goal"] == goal)
                    rows["resolution"].append((encoder.separate(issue, candidate["text"]), outcome["label"] == "resolved"))
            elif candidate["mode"] == "ask":
                outcomes = ambiguous["outcomes"][candidate["id"]]
                feature = encoder.separate("\n".join(issues), candidate["text"])
                rows["question"].extend((feature, outcome["label"] == "clarified") for outcome in outcomes)
    return rows


def train(fixtures, encoder):
    training = observations("train", fixtures, encoder)
    development = observations("development", fixtures, encoder)
    models = {}
    for label, rows in training.items():
        inputs, gold = zip(*rows)
        probe = fit_probe(inputs, gold)
        features, truth = zip(*development[label])
        predictions = probe.logits(features)
        temperatures = []
        for temperature in TEMPERATURES:
            likelihoods = [probability_from_logit(estimate if correct else -estimate, temperature)
                           for estimate, correct in zip(predictions, truth)]
            error = -sum(math.log(p) for p in likelihoods) / len(likelihoods)
            temperatures.append({"temperature": temperature, "dev_log_loss": error})
        best = min(temperatures, key=lambda row: (row["dev_log_loss"], abs(math.log(row["temperature"]))))
        models[label] = {**probe.export(), "temperature": best["temperature"], "development": temperatures}
    return models


def estimate(trials, models, encoder):
    probes = {key: Probe.load(model) for key, model in models.items()}

    def probability(kind, features):
        logits = probes[kind].logits(features)
        return [probability_from_logit(logit, models[kind]["temperature"]) for logit in logits]

    results = []
    for trial in trials:
        branches = []
        for case in trial["cases"]:
            issues = issue_text(case)
            first, = probability("intent", [dialogue_features(encoder, trial["message"], case, issues)])
            values = {}
            questions = {}
            for candidate in trial["menu"]:
                key, mode, text = candidate["id"], candidate["mode"], candidate["text"]
                if mode == "answer":
                    estimates = probability("resolution", [encoder.separate(issue, text) for issue in issues])
                    values[key] = [UTILITY["corrected"] + p * (UTILITY["resolved"] - UTILITY["corrected"]) for p in estimates]
                elif mode == "ask":
                    questions[key], = probability("question", [encoder.separate("\n".join(issues), text)])
                else:
                    values[key] = [UTILITY["stalled"]] * len(issues)
            branches.append({"issues": issues, "beliefs": [first, 1 - first], "payoffs": values, "questions": questions})
        results.append(branches)
    return results


def goal_order(original, prediction):
    refs = {original[1][1]: "a", original[2][1]: "b"}
    return [refs[issue] for issue in prediction["issues"]]


def replay(case, prediction, goals, plan, cost, *, first=None):
    first = first if first is not None else plan["selected"]
    question = first in prediction["questions"]
    first_feedback = case["outcomes"][first]
    branches = []
    for user in first_feedback:
        revealed = question and user["label"] in {"clarified", "unnecessary"}
        index = goals.index(user["goal"])
        after = plan["followups"][index] if revealed else plan["direct"]
        terminal = after if question else first
        outcome = next(result for result in case["outcomes"][terminal] if result["goal"] == user["goal"])
        branches.append({"first_feedback": user, "revealed": revealed, "final_reply": terminal, "final_label": outcome["label"],
                         "utility": UTILITY[outcome["label"]] - (cost if question else 0)})
    initial_value = expected([UTILITY[feedback["label"]] for feedback in first_feedback], [1 / len(branches)] * len(branches))
    best_first_value = max(sum(UTILITY[item["label"]] for item in outcomes) / len(outcomes)
                           for outcomes in case["outcomes"].values())
    return {"first_reply": first, "branches": branches, "one_turn_optimal": initial_value == best_first_value,
            "wrong_initial_guess": not question and any(r["label"] == "corrected" for r in first_feedback),
            "unnecessary_question": question and case["condition"] != "ambiguous",
            "ambiguous_clarified": case["condition"] == "ambiguous" and question and all(b["revealed"] for b in branches),
            "asked": question,
            "resolution": sum(b["final_label"] == "resolved" for b in branches) / len(branches),
            "utility": sum(b["utility"] for b in branches) / len(branches)}


def baseline_check(trials, baseline):
    for trial, row in zip(trials, baseline["traces"], strict=True):
        if any(trial[key] != row[key] for key in ("id", "message", "menu")):
            raise ValueError("Archived baseline menu differs from the frozen fixture.")
        for actual, expected in zip(trial["cases"], row["cases"], strict=True):
            if any(actual[key] != expected[key] for key in ("condition", "history", "outcomes")):
                raise ValueError("Archived baseline scenario differs from the frozen fixture.")


def tune_thresholds(fixtures, estimates):
    outcomes = []
    for cost in COSTS:
        trials = []
        for threshold in THRESHOLDS:
            utility = 0.0
            for trial, branches, original in zip(fixtures, estimates, DEVELOPMENT, strict=True):
                for case, prediction in zip(trial["cases"], branches, strict=True):
                    plan = decide(prediction["beliefs"], prediction["payoffs"], prediction["questions"], cost,
                                  confidence_threshold=threshold)
                    utility += replay(case, prediction, goal_order(original, prediction), plan, cost)["utility"]
            trials.append({"threshold": threshold, "dev_utility": round(utility / (len(fixtures) * 3), 8)})
        outcomes.append({"cost": cost, "threshold": max(trials, key=lambda item: (item["dev_utility"], -item["threshold"]))["threshold"],
                         "sweep": trials})
    return outcomes


def evaluate(trials, prepared, baseline, thresholds):
    summaries = []
    traces = []
    for cost, dev in zip(COSTS, thresholds, strict=True):
        totals = defaultdict(Counter)
        branches = []
        for trial, predictions, original, ref in zip(trials, prepared, TEST, baseline["traces"], strict=True):
            for case, prediction, archived in zip(trial["cases"], predictions, ref["cases"], strict=True):
                goals = goal_order(original, prediction)
                p, a, q = (prediction[key] for key in ("beliefs", "payoffs", "questions"))
                learned = decide(p, a, q, cost)
                threshold = decide(p, a, q, cost, confidence_threshold=dev["threshold"])
                present = {row["goal"] for row in case["outcomes"]["a"]}
                oracle = decide([int(goal in present) / len(present) for goal in goals], a, q, cost)
                result = {"value_of_information": replay(case, prediction, goals, learned, cost),
                          "confidence_threshold": replay(case, prediction, goals, threshold, cost),
                          "direct_only": replay(case, prediction, goals, learned, cost, first=learned["direct"]),
                          "supplied_intent": replay(case, prediction, goals, oracle, cost)}
                for label in ("evidence", "static", "inferred"):
                    result[f"previous_{label}"] = replay(case, prediction, goals, learned, cost, first=archived["scoring"][label]["selected"])
                for policy, record in result.items():
                    totals[policy].update({k: v for k, v in record.items() if isinstance(v, (bool, float))})
                branches.append({"id": trial["id"], "condition": case["condition"], "predictions": prediction,
                                 "decision": learned, "result": result})
        for row in totals.values():
            row["utility"] = round(row["utility"] / len(branches), 6)
            row["resolution"] = round(row["resolution"], 6)
        summaries.append({"cost": cost, "policies": totals})
        traces.append({"cost": cost, "cases": branches})
    return {"cost_sweep": summaries, "traces": traces}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("freeze", "run"))
    cli.add_argument("--output", type=Path, default=ROOT / "results")
    cli.add_argument("--snapshot", type=Path, default=default_snapshot())
    args = cli.parse_args()
    if args.stage == "freeze":
        freeze()
        return
    if args.output.exists():
        cli.error("Choose a fresh replay directory.")
    manifest = ROOT / "freeze.json"
    if any(digest(ROOT / file) != expected for file, expected in load(manifest)["sha256"].items()):
        raise ValueError("Frozen experiment input changed.")
    tests = unittest.TextTestRunner().run(unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py"))
    if not tests.wasSuccessful():
        raise SystemExit(1)
    fixtures, baseline = load(ROOT / FIXTURES), load(ROOT / BASELINE)
    baseline_check(fixtures["test"], baseline)
    encoder = RelationEncoder(args.snapshot)
    weights = train(fixtures, encoder)
    thresholds = tune_thresholds(fixtures["development"], estimate(fixtures["development"], weights, encoder))
    prepared = estimate(fixtures["test"], weights, encoder)
    results = evaluate(fixtures["test"], prepared, baseline, thresholds)
    args.output.mkdir(parents=True)
    weight_path = args.output / "weights.json"
    save(weight_path, {"models": weights, "thresholds": thresholds})
    save(args.output / "evaluation.json", {"freeze_sha256": digest(manifest), "weights_sha256": digest(weight_path),
          "tests_passed": tests.testsRun, "versions": {name: version(name) for name in ("torch", "transformers", "scikit-learn", "numpy")},
          **results})
    print(json.dumps(results["cost_sweep"], indent=2))


if __name__ == "__main__":
    main()
