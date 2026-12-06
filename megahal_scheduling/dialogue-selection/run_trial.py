"""Freeze, train, and replay the isolated Mercy conversation experiment."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from platform import python_version
import unittest

import baseline_conversation
from conversation import Conversation, WEIGHTS
from fixtures import paired_tests, training_rows
from interpreter import ReplyInterpreter, fit
from menu_fixtures import build
from regression import run_context_test as historical
from selection import Encoder, GroundedSelector, REVISION, default_snapshot, rank
from span_ranker import load_parser


ROOT = Path(__file__).resolve().parent
FROZEN = ROOT / "frozen"
BASELINE_SHA = "406c0ddfcbf4a13938d896706f99135fdc33e7ea129161fc994412732594274b"
INPUTS = ("conversation.py", "baseline_conversation.py", "commitments.py", "selection.py", "interpreter.py",
          "fixtures.py", "menu_fixtures.py", "run_trial.py", "test_conversation.py", "test_commitments.py",
          "event_extractor.py", "event_query.py", "span_ranker.py", WEIGHTS.name, "PROTOCOL.md")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(value, file, indent=2, ensure_ascii=False, allow_nan=False)
        file.write("\n")


def freeze():
    train, dev, pairs = training_rows("train"), training_rows("development"), paired_tests()
    train_text, dev_text, held_text = ({row["text"].casefold() for row in rows} for rows in (train, dev, pairs))
    if train_text & dev_text or train_text & held_text or dev_text & held_text:
        raise ValueError("Reply text leaked across splits.")
    train_events, dev_events = ({row["event"] for row in rows} for rows in (train, dev))
    histories = "\n".join(turn for pair in pairs for side in pair["sides"] for turn in side["history"]).casefold()
    if train_events & dev_events or any(event in histories for event in train_events | dev_events):
        raise ValueError("Event names leaked across splits.")
    FROZEN.mkdir()
    save(FROZEN / "training.json", train)
    save(FROZEN / "development.json", dev)
    save(FROZEN / "paired_chat.json", pairs)
    save(FROZEN / "menus.json", build(pairs))
    paths = [ROOT / name for name in INPUTS]
    paths += sorted(path for path in (ROOT / "mercy_reader").rglob("*.py"))
    paths += sorted(path for path in (ROOT / "regression").iterdir() if path.is_file())
    paths += sorted(FROZEN.glob("*.json"))
    files = {path.relative_to(ROOT).as_posix(): digest(path) for path in paths}
    if files["baseline_conversation.py"] != BASELINE_SHA:
        raise ValueError("Baseline no longer matches the delivered runtime.")
    save(FROZEN / "manifest.json", {"sha256": files, "minilm_revision": REVISION,
                                      "python": python_version(), "spacy": version("spacy"),
                                      "en_core_web_sm": version("en-core-web-sm")})


def verify():
    manifest_path = FROZEN / "manifest.json"
    for file, expected in load(manifest_path)["sha256"].items():
        if digest(ROOT / file) != expected:
            raise ValueError(f"Frozen file changed: {file}")
    return digest(manifest_path)


def slot_values(chat):
    return {f"{event}.{role}": value["text"] for event, record in chat.schedules.items()
            for role, value in record.slots.items()}


def active_signature(chat):
    if not hasattr(chat, "commitments"):
        return [chat.pending[0], "fill", chat.pending[1]] if chat.pending else None
    request = chat.commitments.active
    return [request.event, request.kind, request.role] if request else None


def proposed_signature(chat):
    if hasattr(chat, "commitments") and (request := chat.commitments.active) and request.kind == "confirm":
        return [request.event, request.role, request.proposed["text"]]
    return None


def score_side(side, text, parser, weights, strategy, selector=None):
    if strategy == "baseline":
        chat = baseline_conversation.Conversation(weights, parser)
    else:
        chat = Conversation(weights, parser, selector=selector)
    history = [historical.send(chat, text) for text in side["history"]]
    before = slot_values(chat)
    before_active = active_signature(chat)
    if strategy != "baseline":
        if strategy == "gold" and side["label"]:
            chat.commitments.interpreter = lambda cues: (side["label"], 1.0)
        elif callable(strategy):
            chat.commitments.interpreter = strategy
    target = historical.send(chat, text)
    after = slot_values(chat)
    actual = {key: after.get(key) for key in sorted(before.keys() | after.keys()) if after.get(key) != before.get(key)}
    expected = side["changed"]
    reply = target["reply"]
    expected_proposal, proposal = side["proposal"], proposed_signature(chat)
    checks = {
        "setup": before_active == side["active"],
        "action": reply["kind"] == side["kind"],
        "response": all(terms.casefold().rstrip(".") in reply["text"].casefold() for terms in side["need"]),
        "writes": actual == expected,
        "proposal": proposal == expected_proposal,
        "next_question": side["pending"] is None or active_signature(chat) == side["pending"],
    }
    reply_moves = [item["reply_move"] for item in reply["trace"].get("dialogue", {}).get("decisions", [])
                   if "reply_move" in item]
    return {"checks": checks, "passed": all(checks.values()), "history": history, "target": target,
            "before_active": before_active, "after_active": active_signature(chat), "writes": actual,
            "expected": side, "wrong_writes": {key: val for key, val in actual.items() if expected.get(key) != val},
            "move_prediction": reply_moves[0] if reply_moves else None, "proposal": proposal}


def score_pairs(pairs, parser, weights, strategy, selector=None):
    traces = []
    for pair in pairs:
        sides = [score_side(side, pair["text"], parser, weights, strategy, selector) for side in pair["sides"]]
        traces.append({"id": pair["id"], "family": pair["family"], "sides": sides,
                       "passed": all(side["passed"] for side in sides)})
    sides = [side for pair in traces for side in pair["sides"]]
    labels = [side for side in sides if side["expected"]["label"] is not None]
    summary = {"pairs_passed": sum(pair["passed"] for pair in traces), "scenarios_passed": sum(s["passed"] for s in sides),
               "setup_failures": sum(not s["checks"]["setup"] for s in sides),
               "wrong_writes": sum(len(s["wrong_writes"]) for s in sides),
               "correct_interpretations": sum(s["move_prediction"] == s["expected"]["label"] for s in labels),
               "labeled_turns": len(labels), "passed_by_family": dict(Counter(p["family"] for p in traces if p["passed"]))}
    return {"summary": summary, "pairs": traces}


def gold(pairs, parser, weights):
    suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py")
    tests = unittest.TextTestRunner(verbosity=1).run(suite)
    result = score_pairs(pairs, parser, weights, "gold")
    result["tests_run"] = tests.testsRun
    result["passed"] = tests.wasSuccessful() and result["summary"]["scenarios_passed"] == 2 * len(pairs)
    return result


def old_replay():
    historical.RUNTIME = ROOT
    results = {}
    for variant, cls in (("baseline", baseline_conversation.Conversation), ("trial", Conversation)):
        historical.Conversation = cls
        groups = {}
        for label, file in (("pairs", "CONTEXT_PAIRS_20261118.json"), ("probes", "CONTEXT_PROBES_20261118.json")):
            fixtures = load(ROOT / "regression" / file)
            traces = historical.run(fixtures if isinstance(fixtures, list) else fixtures["pairs"])
            groups[label] = {"summary": historical.summarize(traces), "traces": traces}
        results[variant] = groups
    baseline_pairs = results["baseline"]["pairs"]["traces"]
    trial_pairs = results["trial"]["pairs"]["traces"]
    results["previously_passing_pairs_lost"] = [a["id"] for a, b in zip(baseline_pairs, trial_pairs)
                                                if a["passed"] and not b["passed"]]
    return results


def menu_scores(rows, pairs, parser, weights, encoder):
    traces = []
    by_id = {pair["id"]: pair for pair in pairs}
    totals = Counter()
    by_family = {}
    for row in rows:
        setup = None
        if "context_pair" in row:
            pair = by_id[row["context_pair"]]
            side = pair["sides"][row["side"]]
            setup = score_side(side, pair["text"], parser, weights, "gold")["checks"]["setup"]
            if not setup:
                raise ValueError(f"Context menu setup failed: {row['id']}")
        scored = {}
        items, question, gold_ids = row["menu"], row["question"], row["acceptable"]
        family = by_family.setdefault(row["family"], Counter())
        for method in ("fixed", "pooled", "b"):
            result = rank(question, items, method, encoder)
            result["acceptable"] = result["selected"] in gold_ids
            totals[method] += result["acceptable"]
            family[method] += result["acceptable"]
            if method == "b" and not result["acceptable"]:
                index = next(i for i, item in enumerate(items) if item["id"] == result["selected"])
                result["strongest_matches"] = encoder.strongest_matches(question, [item["text"] for item in items], index)
            scored[method] = result
        family["menus"] += 1
        family["with_answer"] += bool(gold_ids)
        traces.append({**row, "setup": setup, "selectors": scored})
    return {"summary": {"menus": len(rows), "with_answer": sum(bool(row["acceptable"]) for row in rows),
                        "hits": dict(totals), "by_family": by_family, "truncations_per_model_call": dict(encoder.truncated)},
            "traces": traces}


def grounded_replay(pairs, parser, weights, encoder):
    result = score_pairs(pairs, parser, weights, "gold", GroundedSelector("b", encoder=encoder))
    turns = [turn for pair in result["pairs"] for side in pair["sides"] for turn in (*side["history"], side["target"])]
    ranked = 0
    for turn in turns:
        reply = turn["reply"]
        selected = reply["trace"]["selection"]
        ranked += selected["status"] == "b"
        item = next(candidate for candidate in selected["menu"] if candidate["id"] == selected["selected"])
        if (item["kind"], item["source_ids"], item["text"]) != (reply["kind"], reply["source_ids"], reply["text"]):
            raise ValueError("Ungrounded reply entered the trial.")
    result["ranked_turns"] = ranked
    result["passed"] = bool(ranked and result["summary"]["scenarios_passed"] == 2 * len(pairs))
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("freeze", "gold", "fit", "chat", "menus", "decide"))
    cli.add_argument("--results", type=Path, default=ROOT / "results")
    cli.add_argument("--snapshot", type=Path, default=default_snapshot())
    args = cli.parse_args()
    phase, directory = args.phase, args.results
    if phase == "freeze":
        freeze()
        print("Frozen fixtures and implementation.")
        return
    frozen_sha = verify()
    directory.mkdir(parents=True, exist_ok=True)
    if phase != "gold" and not load_checked(directory / "gold.json", frozen_sha)["passed"]:
        raise ValueError("The controlled transitions must pass before training and scoring.")
    pairs = load(FROZEN / "paired_chat.json")
    if phase == "fit":
        train, develop = load(FROZEN / "training.json"), load(FROZEN / "development.json")
        result = {}
        for name in ("wording", "context"):
            fitted, thresholds = fit(train, develop, name == "context")
            path = directory / f"{name}_weights.json"
            save(path, fitted)
            result[name] = {"threshold": fitted["threshold"], "threshold_scores": thresholds, "sha256": digest(path)}
    elif phase == "decide":
        chat = load_checked(directory / "chat.json", frozen_sha)
        menus = load_checked(directory / "menus.json", frozen_sha)
        context, wording = chat["context"]["summary"], chat["wording"]["summary"]
        hits = menus["frozen_menus"]["summary"]["hits"]
        context_gain = context["pairs_passed"] - wording["pairs_passed"]
        b_gain = hits["b"] - max(hits["pooled"], hits["fixed"])
        result = {"context_enabled": context_gain >= 4 and context["wrong_writes"] == 0
                                      and not chat["historical"]["previously_passing_pairs_lost"],
                  "b_enabled": b_gain >= 4 and menus["grounded_replay"]["passed"],
                  "context_pair_gain": context_gain, "b_menu_gain_vs_best_control": b_gain,
                  "context_wrong_writes": context["wrong_writes"],
                  "grounded_replay_passed": menus["grounded_replay"]["passed"],
                  "context_weights_sha256": load_checked(directory / "fit.json", frozen_sha)["context"]["sha256"]}
    else:
        parser, weights = load_parser(), load(WEIGHTS)
        if phase == "gold":
            result = gold(pairs, parser, weights)
        elif phase == "chat":
            result = {name: score_pairs(pairs, parser, weights, name) for name in ("baseline", "procedure")}
            fitted = load_checked(directory / "fit.json", frozen_sha)
            for name in ("wording", "context"):
                path = directory / f"{name}_weights.json"
                if digest(path) != fitted[name]["sha256"]:
                    raise ValueError(f"Weights changed after training: {name}")
                result[name] = score_pairs(pairs, parser, weights, ReplyInterpreter.load(path))
            result["historical"] = old_replay()
        else:
            encoder = Encoder(args.snapshot)
            result = {"frozen_menus": menu_scores(load(FROZEN / "menus.json"), pairs, parser, weights, encoder),
                      "grounded_replay": grounded_replay(pairs, parser, weights, encoder),
                      "versions": {name: version(name) for name in ("torch", "transformers", "tokenizers")}}
    filename = "promotion.json" if phase == "decide" else f"{phase}.json"
    save(directory / filename, {"freeze_sha256": frozen_sha, **result})
    if phase == "gold" and not result["passed"]:
        for pair in result["pairs"]:
            for side in pair["sides"]:
                if not side["passed"]:
                    print(pair["id"], side["checks"], side["target"]["reply"]["text"])
        raise SystemExit("Controlled transition tests failed.")
    print(f"Wrote {directory / filename}")


def load_checked(path, frozen_sha):
    data = load(path)
    if data["freeze_sha256"] != frozen_sha:
        raise ValueError(f"Replay manifest mismatch in {path.name}")
    return data


if __name__ == "__main__":
    main()
