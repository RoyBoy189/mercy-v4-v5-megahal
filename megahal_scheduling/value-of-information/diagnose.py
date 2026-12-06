"""Measure hindsight substitutions after the first-pass comparison."""

from collections import Counter
import json
from statistics import median

from decision import decide
from experiment import FIXTURES, ROOT, goal_order, load, replay
from fixtures import TEST, UTILITY


def main():
    result = load(ROOT / "results/evaluation.json")
    frozen = load(ROOT / FIXTURES)["test"]
    cost = 0.25
    target = next(row["cases"] for row in result["traces"] if row["cost"] == cost)
    counters = {mode: Counter() for mode in ("learned", "supplied_intent", "supplied_reply_payoffs", "both_supplied")}
    answer_estimates = {"resolves": [], "wrong": []}
    best_always_same = set()
    for file, authored in zip(frozen, TEST, strict=True):
        evaluated = [row for row in target if row["id"] == file["id"]]
        ambiguous = file["cases"][-1]["outcomes"]
        for case, data in zip(file["cases"], evaluated, strict=True):
            estimate = data["predictions"]
            learned, questions = estimate["payoffs"], estimate["questions"]
            goals = goal_order(authored, estimate)
            truth = {key: [next(UTILITY[item["label"]] for item in ambiguous[key] if item["goal"] == goal)
                           for goal in goals] for key in learned}
            possible = {item["goal"] for item in case["outcomes"]["a"]}
            supplied_p = [int(goal in possible) / len(possible) for goal in goals]
            modes = {"learned": (estimate["beliefs"], learned), "supplied_intent": (supplied_p, learned),
                     "supplied_reply_payoffs": (estimate["beliefs"], truth), "both_supplied": (supplied_p, truth)}
            for mode, (probabilities, values) in modes.items():
                plan = decide(probabilities, values, questions, cost)
                scored = replay(case, estimate, goals, plan, cost)
                counters[mode].update({key: scored[key] for key in ("asked", "wrong_initial_guess", "unnecessary_question",
                                                                  "ambiguous_clarified", "utility", "resolution")})
            if len(set(data["decision"]["followups"])) == 1:
                best_always_same.add(file["id"])
            if case["condition"] == "ambiguous":
                labels = {entry["id"]: entry["mode"] for entry in file["menu"]}
                for key, values in learned.items():
                    if labels[key] != "answer":
                        continue
                    for estimate_value, true_value in zip(values, truth[key], strict=True):
                        kind = "resolves" if true_value == 1 else "wrong"
                        answer_estimates[kind].append(estimate_value)
    output = {"cost": cost, "modes": {mode: {**values, "utility": round(values["utility"] / len(target), 6)}
                                        for mode, values in counters.items()},
              "median_learned_payoffs": {key: round(median(values), 6) for key, values in answer_estimates.items()},
              "menus_preferring_same_reply_for_both_issues": sorted(best_always_same)}
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
