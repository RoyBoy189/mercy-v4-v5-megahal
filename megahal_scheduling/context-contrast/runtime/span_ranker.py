"""Rank source spans for when/where questions with inspectable linear weights."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from math import fsum
from pathlib import Path
import re


MAX_TOKENS = 8
QUESTION_TYPES = {"when", "where"}
FOLLOW_UP = {
    "when": "Did the account give a time for that event?",
    "where": "Did the account name a place for that event?",
}


@dataclass(slots=True)
class Candidate:
    event_id: str
    start: int
    stop: int
    text: str
    terms: float
    features: dict[str, float]


@dataclass(slots=True)
class Source:
    event_id: str
    speaker: str
    text: str
    overlap: float


def load_parser():
    import spacy

    nlp = spacy.load("en_core_web_sm")
    if nlp.meta["version"] != "3.8.0" or "Transformer" in nlp.config.to_str():
        raise RuntimeError("Expected the frozen non-transformer spaCy English model 3.8.0.")
    return nlp


def terms(tokens, *, lemma=False):
    return {
        (t.lemma_ if lemma else t.text).casefold()
        for t in tokens if not t.is_stop and not t.is_punct and not t.is_space
    }


def event_parent(token, *, include_token=False):
    if include_token and token.pos_ == "VERB":
        return token
    return next((parent for parent in token.ancestors if parent.pos_ == "VERB"), None)


def categorical(features, group, value, wh):
    features[f"{group}={value}"] = 1.0
    features[f"{group}@{wh}={value}"] = 1.0


def features_for(span, outside, local, source, wh, verbs, query_lemmas, governors, scope):
    first, last = span[0], span[-1]
    features = {
        "bias_when": float(wh == "when"),
        "outside_overlap": outside,
        "local_overlap": local,
        "candidate_overlap": source - outside,
        "length": len(span) / MAX_TOKENS,
        "has_digit": float(any(character.isdigit() for character in span.text)),
        "starts_uppercase": float(first.text[0].isupper()),
        "starts_sentence": float(span.start == span.sent.start),
    }
    categorical(features, "first_word", first.lower_, wh)
    categorical(features, "last_word", last.lower_, wh)

    head = span.root
    governor = governors[head.i]
    features["syn:governor_matches"] = float(governor is not None and governor.lemma_.casefold() in verbs)
    features["syn:ancestor_matches"] = float(
        any(token.pos_ == "VERB" and token.lemma_.casefold() in verbs for token in head.ancestors)
    )
    features["syn:governor_in_span"] = float(governor is not None and span.start <= governor.i < span.end)
    features["syn:scoped_overlap"] = len(query_lemmas & scope.get(governor.i if governor is not None else -1, set())) / max(1, len(query_lemmas))
    features["syn:whole_subtree"] = float(head.left_edge.i == span.start and head.right_edge.i == span.end - 1)
    features["syn:governor_distance"] = min(12, abs(governor.i - head.i)) / 12 if governor is not None else 1.0
    features["syn:governor_negated"] = float(governor is not None and any(child.dep_ == "neg" for child in governor.children))
    categorical(features, "syn:boundaries", (first.pos_, last.pos_), wh)
    categorical(features, "syn:head", (head.pos_, head.dep_), wh)
    categorical(features, "syn:entity_boundaries", (first.ent_iob_, last.ent_iob_), wh)
    categorical(features, "syn:head_entity", head.ent_type_ or "none", wh)
    categorical(features, "syn:span_entity", span[0].ent_type_ or "none", wh)
    return features


def candidate_menu(question, events, docs):
    """Generate spans from history independently of scores and target labels."""
    wh = question[0].lower_ if question else ""
    if wh not in QUESTION_TYPES:
        raise ValueError("The span experiment accepts when/where questions.")
    if len(events) != len(docs):
        raise ValueError("Each event must have one parsed document.")
    query = terms(question)
    query_lemmas = terms(question, lemma=True)
    verbs = {token.lemma_.casefold() for token in question if token.pos_ == "VERB"}
    count = max(1, len(query))
    candidates, sources = [], []
    for event, doc in zip(events, docs, strict=True):
        governors = {token.i: event_parent(token) for token in doc}
        scope = {}
        for token in doc:
            governor = event_parent(token, include_token=True)
            if governor is not None:
                scope.setdefault(governor.i, set()).add(token.lemma_.casefold())
        for sentence in doc.sents:
            source_overlap = len(query & terms(sentence)) / count
            sources.append(Source(event["event_id"], event["speaker"], sentence.text.strip(), source_overlap))
            matched = [[t.i for t in sentence if t.text.casefold() == word] for word in query]
            for start in range(sentence.start, sentence.end):
                if doc[start].is_punct or doc[start].is_space:
                    continue
                for stop in range(start + 1, min(sentence.end, start + MAX_TOKENS) + 1):
                    if doc[stop - 1].is_punct or doc[stop - 1].is_space:
                        continue
                    span = doc[start:stop]
                    outside = sum(any(i < start or i >= stop for i in positions) for positions in matched) / count
                    local = sum(any(start - 5 <= i < start or stop <= i < stop + 5 for i in positions) for positions in matched) / count
                    features = features_for(span, outside, local, source_overlap, wh, verbs, query_lemmas, governors, scope)
                    candidates.append(Candidate(
                        event["event_id"], span.start_char, span.end_char, span.text,
                        outside + 0.25 * local, features,
                    ))
    return wh, candidates, sources


def rank(candidates, weights=None):
    """Return the top candidate, logit or overlap score, and active contributions."""
    best = None
    best_score = float("-inf")
    for candidate in candidates:
        if weights is None:
            score = candidate.terms
        else:
            score = weights["intercept"] + fsum(
                value * weights["coefficients"].get(name, 0.0)
                for name, value in candidate.features.items()
            )
        if score > best_score:
            best, best_score = candidate, score
    if best is None:
        return None
    contributions = {}
    if weights is not None:
        values = {
            name: value * weights["coefficients"][name]
            for name, value in best.features.items() if value and name in weights["coefficients"]
        }
        contributions = dict(sorted(values.items(), key=lambda item: -abs(item[1]))[:8])
    return {
        "event_id": best.event_id, "start": best.start, "stop": best.stop, "text": best.text,
        "score": best_score, "contributions": contributions,
    }


def compose(wh, top, sources, threshold):
    if top is not None and top["score"] >= threshold:
        phrase = top["text"].strip()
        text = phrase[:1].upper() + phrase[1:]
        if not text.endswith((".", "!", "?")):
            text += "."
        return {"kind": "answer", "text": text, "event_id": top["event_id"]}
    source = max(sources, key=lambda item: item.overlap, default=None)
    if source is not None and source.overlap >= 0.35:
        speaker = "You" if source.speaker == "PARTNER" else "I"
        text = f'{speaker} said, “{source.text}” {FOLLOW_UP[wh]}'
        return {"kind": "grounded_follow_up", "text": text, "event_id": source.event_id}
    return {"kind": "clarification", "text": FOLLOW_UP[wh], "event_id": None}


def respond(events, question, model, parser=None):
    """Offline QA experiment. A low span score changes which reply is composed."""
    parser = parser if parser is not None else load_parser()
    parsed = list(parser.pipe([question, *(event["text"] for event in events)]))
    wh, candidates, sources = candidate_menu(parsed[0], events, parsed[1:])
    top = rank(candidates, model if "coefficients" in model else None)
    return {
        "reply": compose(wh, top, sources, model["threshold"]),
        "top_span": top,
        "candidates": len(candidates),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path,
                        default=Path(__file__).with_name("SPAN_RANKER_WEIGHTS_20261118.json"))
    parser.add_argument("--arm", choices=("overlap", "lexical", "syntax"), default="syntax")
    parser.add_argument("--fact", action="append", default=[], metavar="SPEAKER=TEXT")
    parser.add_argument("--question", required=True)
    args = parser.parse_args()
    if not re.match(r"(?i)^\s*(when|where)\b", args.question):
        parser.error("--question requires a when/where question")
    events = []
    for index, raw in enumerate(args.fact):
        speaker, separator, value = raw.partition("=")
        if not separator or speaker not in {"PARTNER", "SELF"} or not value.strip():
            parser.error("--fact requires SELF=text or PARTNER=text")
        events.append({"event_id": f"e{index}", "speaker": speaker, "text": value})
    model = json.loads(args.weights.read_text(encoding="utf-8"))[args.arm]
    print(json.dumps(respond(events, args.question.strip(), model), indent=2))


if __name__ == "__main__":
    main()
