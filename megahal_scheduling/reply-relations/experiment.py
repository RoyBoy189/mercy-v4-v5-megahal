"""Freeze and replay the fixed-menu conversation experiment."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path

from fixtures import build
from relations import Probe, RelationEncoder, anchor_features, fit, view
from selection import REVISION, default_snapshot, rank


ROOT = Path(__file__).resolve().parent
INPUTS = ("experiment.py", "relations.py", "fixtures.py", "selection.py", "PROTOCOL.md")
EXPECTED_SCORER = "5c2fafdb931c648bce47fa0c3b2ec0047e917ee419886e2a3e1e61e49fa6e726"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate(data):
    assert set(data) == {"train", "test"}
    train_messages = {pair["message"].casefold() for pair in data["train"]}
    test_messages = {pair["message"].casefold() for pair in data["test"]}
    assert len(train_messages) == len(test_messages) == 24 and not train_messages & test_messages
    for pairs in data.values():
        assert len(pairs) == 24 and len({pair["id"] for pair in pairs}) == 24
        assert Counter(pair["family"] for pair in pairs) == {"latest": 6, "return": 6, "explanation": 6, "constraint": 6}
        for pair in pairs:
            a, b = pair["sides"]
            assert len({item["id"] for item in pair["menu"]}) == len({item["text"] for item in pair["menu"]}) == 3
            assert a["history"] != b["history"] and a["acceptable"] != b["acceptable"]
            for side in (a, b):
                assert side["target"] in range(len(side["history"]))
                assert side["acceptable"] in {item["id"] for item in pair["menu"]}
            assert a["history"][a["target"]][1] != b["history"][b["target"]][1]


def freeze():
    frozen = ROOT / "frozen"
    data = build()
    validate(data)
    if digest(ROOT / "selection.py") != EXPECTED_SCORER:
        raise ValueError("B differs from the previous frozen scorer.")
    frozen.mkdir()
    save(frozen / "pairs.json", data)
    save(frozen / "manifest.json", {"sha256": {name: digest(ROOT / name) for name in (*INPUTS, "frozen/pairs.json")},
                                    "minilm_revision": REVISION})


def verified_data():
    manifest = ROOT / "frozen" / "manifest.json"
    header = load(manifest)
    for name, expected in header["sha256"].items():
        if digest(ROOT / name) != expected:
            raise ValueError(f"Frozen input changed: {name}")
    data = load(ROOT / "frozen" / "pairs.json")
    validate(data)
    return data, digest(manifest)


def chosen(menu, scores):
    index = max(range(len(menu)), key=scores.__getitem__)
    return {"selected": menu[index]["id"], "scores": dict(zip((item["id"] for item in menu), scores))}


def score_side(encoder, probes, pair, side):
    menu, message, history = pair["menu"], pair["message"], side["history"]
    target = side["target"]
    latest = len(history) - 1
    anchor_logits = probes["anchor"].logits([anchor_features(encoder, message, history, i) for i in range(len(history))])
    predicted = max(range(len(history)), key=anchor_logits.__getitem__)
    full = view(message, history)
    gold = view(message, history, target)

    def learned(mode, context, encode=encoder.joint):
        return chosen(menu, probes[mode].logits([encode(context, candidate["text"]) for candidate in menu]))

    scores = {
        "fixed": rank(message, menu, "fixed"),
        "b_message": rank(message, menu, "b", encoder),
        "b_full": rank(full, menu, "b", encoder),
        "b_target": rank(gold, menu, "b", encoder),
        "separate_target": learned("target_separate", gold, encoder.separate),
        "joint_target": learned("target", gold),
        "joint_latest": learned("target", view(message, history, latest)),
        "joint_inferred": learned("target", view(message, history, predicted)),
        "joint_full": learned("history", full),
    }
    for result in scores.values():
        result["correct"] = result["selected"] == side["acceptable"]
    return {"side": side, "anchors": {"latest": latest, "predicted": predicted, "scores": anchor_logits}, "ranking": scores}


def summarize(traces):
    cases = [side for pair in traces for side in pair["sides"]]
    methods = cases[0]["ranking"]
    result = {"pairs": len(traces), "scenarios": len(cases), "methods": {}, "anchors": {}}
    for method in methods:
        result["methods"][method] = {
            "pairs_correct": sum(all(side["ranking"][method]["correct"] for side in pair["sides"]) for pair in traces),
            "scenarios_correct": sum(side["ranking"][method]["correct"] for side in cases),
            "changed_pick": sum(len({side["ranking"][method]["selected"] for side in pair["sides"]}) == 2 for pair in traces),
        }
    for method in ("latest", "predicted"):
        valid = [case for case in cases if case["anchors"][method] == case["side"]["target"]]
        result["anchors"][method] = {"scenarios_correct": len(valid), "older_targets_correct": sum(
            case["side"]["target"] != len(case["side"]["history"]) - 1 for case in valid)}
    result["older_targets"] = sum(case["side"]["target"] != len(case["side"]["history"]) - 1 for case in cases)
    result["oracle_only_scenarios"] = sum(side["ranking"]["joint_target"]["correct"] and
                                         not side["ranking"]["joint_inferred"]["correct"] for side in cases)
    result["inferred_only_scenarios"] = sum(side["ranking"]["joint_inferred"]["correct"] and
                                            not side["ranking"]["joint_target"]["correct"] for side in cases)
    return result


def evaluate(encoder, weights, pairs):
    probes = {key: Probe.load(values) for key, values in weights.items()}
    traces = [{**pair, "sides": [score_side(encoder, probes, pair, side) for side in pair["sides"]]} for pair in pairs]
    summary = summarize(traces)
    if any(summary["methods"][method]["changed_pick"] for method in ("fixed", "b_message")):
        raise RuntimeError("The matched menus or wording controls failed to stay fixed.")
    groups = {family: summarize([pair for pair in traces if pair["family"] == family])
              for family in ("latest", "return", "explanation", "constraint")}
    return {"summary": summary, "by_family": groups, "traces": traces}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("freeze", "run"))
    cli.add_argument("--output", type=Path, default=ROOT / "results")
    cli.add_argument("--snapshot", type=Path, default=default_snapshot())
    args = cli.parse_args()
    if args.stage == "freeze":
        freeze()
        return
    data, frozen_hash = verified_data()
    if args.output.exists():
        cli.error("Choose a new result directory for the replay.")
    encoder = RelationEncoder(args.snapshot)
    weights = fit(data["train"], encoder)
    args.output.mkdir(parents=True)
    weight_path = args.output / "weights.json"
    save(weight_path, weights)
    result = evaluate(encoder, load(weight_path), data["test"])
    save(args.output / "evaluation.json", {"freeze_sha256": frozen_hash, "weights_sha256": digest(weight_path),
          "versions": {name: version(name) for name in ("torch", "transformers", "tokenizers", "scikit-learn", "numpy")},
          **result})
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
