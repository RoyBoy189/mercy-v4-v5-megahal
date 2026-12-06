"""Load and run the reply classifier from plain JSON weights."""

from collections import Counter
import json
import math
import re


def features(text, roles, *, context=None):
    words = re.findall(r"\w+(?:[’']\w+)?", text.casefold())
    normalized = " " + " ".join(words).replace("’", "'") + " "
    values = Counter(f"word:{word}" for word in words)
    values.update(f"bigram:{a} {b}" for a, b in zip(words, words[1:]))
    values.update(f"char:{normalized[i:i + n]}" for n in (3, 4) for i in range(len(normalized) - n + 1))
    values.update(f"literal:{role}" for role in roles)
    if context:
        kind, role, previous_act, event_match = context
        values.update((f"act:{previous_act}", f"request:{kind}", f"field:{role}", f"event:{event_match}"))
        if roles and kind == "fill":
            relation = "matching" if role in roles else "different"
        else:
            relation = "value-in-confirmation" if roles else "no-value"
        values.update((f"relation:{relation}", f"kind-relation:{kind}:{relation}"))
    return values


class ReplyInterpreter:
    def __init__(self, weights):
        self.context = weights["context"]
        self.labels = weights["labels"]
        self.bias = weights["bias"]
        self.coefficients = weights["coefficients"]
        self.threshold = weights["threshold"]

    @classmethod
    def load(cls, path):
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def score(self, values):
        logits = self.bias.copy()
        for feature, count in values.items():
            coefficients = self.coefficients.get(feature)
            if coefficients is not None:
                for index, coefficient in enumerate(coefficients):
                    logits[index] += coefficient * count
        index = max(range(len(logits)), key=logits.__getitem__)
        probability = 1 / sum(math.exp(logit - logits[index]) for logit in logits)
        return self.labels[index], probability

    def __call__(self, cues):
        context = (cues.request.kind, cues.request.role, cues.previous_act, cues.event_match) if self.context else None
        label, confidence = self.score(features(cues.text, cues.roles, context=context))
        return (label if confidence >= self.threshold else "uncertain"), confidence


def row_features(row, context):
    history = (row["kind"], row["role"], row["previous_act"], row["event_match"]) if context else None
    return features(row["text"], row["roles"], context=history)


def fit(training, development, context):
    import sklearn
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression

    vocabulary = DictVectorizer()
    matrix = vocabulary.fit_transform([row_features(row, context) for row in training])
    model = LogisticRegression(C=1.0, max_iter=1000, solver="lbfgs", random_state=0)
    model.fit(matrix, [row["label"] for row in training])
    weights = {"context": context, "labels": model.classes_.tolist(), "bias": model.intercept_.tolist(),
               "coefficients": dict(zip(vocabulary.feature_names_, model.coef_.T.tolist())), "threshold": 0.0,
               "sklearn": sklearn.__version__}
    interpreter = ReplyInterpreter(weights)
    predictions = [interpreter.score(row_features(row, context)) for row in development]
    truth = [row["label"] for row in development]
    thresholds = (0.30, 0.40, 0.50, 0.60, 0.70, 0.80)

    def evaluate(threshold):
        kept = [(guess, target) for (guess, confidence), target in zip(predictions, truth) if confidence >= threshold]
        correct = sum(guess == target for guess, target in kept)
        false_accepts = sum(guess == "accept" and target != "accept" for guess, target in kept)
        return {"threshold": threshold, "correct": correct, "covered": len(kept), "false_accepts": false_accepts}

    trials = [evaluate(threshold) for threshold in thresholds]
    champion = max(trials, key=lambda row: (-row["false_accepts"], row["correct"], row["threshold"]))
    weights["threshold"] = champion["threshold"]
    return weights, trials
