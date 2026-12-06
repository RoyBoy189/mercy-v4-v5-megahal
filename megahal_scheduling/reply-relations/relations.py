"""Features and fitted binary probes over a frozen non-generative MiniLM."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from selection import Encoder, MAX_LENGTH


class RelationEncoder(Encoder):
    @lru_cache(maxsize=2048)
    def joint(self, context, candidate):
        batch = self.tokenizer(context, candidate, max_length=MAX_LENGTH, truncation=False, return_tensors="pt")
        if batch["input_ids"].shape[-1] > MAX_LENGTH:
            raise ValueError("Pair exceeds the experiment's frozen tokenizer budget.")
        sequence_ids = batch.sequence_ids()
        with self.torch.inference_mode():
            hidden = self.model(**batch).last_hidden_state[0]
            normalize = self.torch.nn.functional.normalize
            first = normalize(hidden[[i for i, item in enumerate(sequence_ids) if item == 0]].mean(0), dim=0)
            second = normalize(hidden[[i for i, item in enumerate(sequence_ids) if item == 1]].mean(0), dim=0)
            cls = normalize(hidden[0], dim=0)
        return np.concatenate((cls.numpy(), pair_features(first.numpy(), second.numpy())))

    @lru_cache(maxsize=1024)
    def separate(self, context, candidate):
        return pair_features(np.asarray(self.encode(context)[0]), np.asarray(self.encode(candidate)[0]))


def pair_features(first, second):
    return np.concatenate((first, second, np.abs(first - second), first * second, [first @ second]))


def view(message, history, target=None):
    before = history if target is None else [history[target]]
    return "\n".join([*(f"{speaker}: {text}" for speaker, text in before), f"User: {message}"])


def anchor_features(encoder, message, history, index):
    speaker, text = history[index]
    encoding = encoder.joint(view(message, history), f"{speaker}: {text}")
    # Compete against a latest-turn baseline while allowing a learned preference for an older turn.
    return np.concatenate((encoding, [index == len(history) - 1, index == 0, speaker == "User",
                                      (len(history) - index - 1) / (len(history) - 1)]))


@dataclass
class Probe:
    coefficient: np.ndarray
    bias: float

    def logits(self, rows):
        return (np.asarray(rows, dtype=np.float64) @ self.coefficient + self.bias).tolist()

    def export(self):
        return {"coefficient": self.coefficient.tolist(), "bias": self.bias}

    @classmethod
    def load(cls, data):
        return cls(np.asarray(data["coefficient"], dtype=np.float64), data["bias"])


def fit_probe(rows, labels):
    from sklearn.linear_model import LogisticRegression

    model = LogisticRegression(C=2.0, max_iter=1000, solver="lbfgs", random_state=0, class_weight="balanced")
    model.fit(np.asarray(rows, dtype=np.float64), labels)
    return Probe(model.coef_[0], float(model.intercept_[0]))


def fit(scenarios, encoder):
    configurations = {"target": (encoder.joint, True), "target_separate": (encoder.separate, True),
                      "history": (encoder.joint, False)}
    rows = {mode: [] for mode in (*configurations, "anchor")}
    labels = {mode: [] for mode in rows}
    for scenario in scenarios:
        message = scenario["message"]
        for side in scenario["sides"]:
            history, target = side["history"], side["target"]
            for index in range(len(history)):
                rows["anchor"].append(anchor_features(encoder, message, history, index))
                labels["anchor"].append(index == target)
            for mode, (function, use_target) in configurations.items():
                ctx = view(message, history, target if use_target else None)
                for candidate in scenario["menu"]:
                    rows[mode].append(function(ctx, candidate["text"]))
                    labels[mode].append(candidate["id"] == side["acceptable"])
    return {mode: fit_probe(rows[mode], labels[mode]).export() for mode in rows}
