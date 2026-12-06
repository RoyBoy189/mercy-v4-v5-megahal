"""Learned attachment and stance for explicit time and place claims."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from math import exp, fsum
import json
from pathlib import Path

import event_query
import span_ranker
from mercy_reader.read import units


ROLES = ("when", "where")
STANCES = ("occurred", "expected", "planned", "possible", "conditional", "canceled", "denied")
WEIGHTS = Path(__file__).with_name("EVENT_EXTRACTOR_WEIGHTS_20261118.json")


def pointer(turn, start, end, text):
    if not 0 <= start < end <= len(turn["text"]) or turn["text"][start:end] != text:
        raise ValueError(f'Invalid source pointer for {turn["event_id"]} at {start}:{end}.')
    return {"source_id": turn["event_id"], "start": start, "end": end, "text": text}


def trigger_tokens(sentence):
    return [token for token in sentence if token.pos_ == "VERB" and token.dep_ not in {"aux", "auxpass"}]


def candidate_spans(sentence):
    """The frozen QA ranker's span geometry, used without a question."""
    doc = sentence.doc
    for start in range(sentence.start, sentence.end):
        if doc[start].is_space or doc[start].is_punct:
            continue
        for stop in range(start + 1, min(sentence.end, start + span_ranker.MAX_TOKENS) + 1):
            if not doc[stop - 1].is_space and not doc[stop - 1].is_punct:
                yield doc[start:stop]


def name(token):
    return token.lemma_.casefold() or token.lower_


def predicate(trigger):
    return " ".join([name(trigger), *(name(token) for token in trigger.children if token.dep_ == "prt")])


def participants(trigger):
    slots = {}
    owner = trigger
    subject = None
    while True:
        subject = next((t for t in owner.children if t.dep_ in {"nsubj", "nsubjpass"}), None)
        if subject is not None or owner.dep_ not in {"conj", "xcomp", "advcl"}:
            break
        owner = owner.head
    objects = [t for t in trigger.children if t.dep_ in {"dobj", "obj"}]
    if objects:
        slots["object"] = name(objects[0])
    if subject is not None:
        if owner == trigger and subject.dep_ == "nsubjpass":
            slots["object"] = name(subject)
            for agent in (t for t in trigger.children if t.dep_ == "agent"):
                noun = next((t for t in agent.children if t.dep_ == "pobj"), None)
                if noun is not None:
                    slots["actor"] = name(noun)
        else:
            slots["actor"] = name(subject)
    return slots


@dataclass(slots=True)
class Phrase:
    span: object
    anchor: int
    governors: tuple
    features: dict


def phrase_options(sentence, triggers):
    """Prepare phrase features shared by all trigger-to-phrase edges."""
    for span in candidate_spans(sentence):
        head = span.root
        governors = tuple(token.i for token in head.ancestors if token.pos_ == "VERB")
        anchor = next(iter(governors), None)
        if anchor is None:
            anchor = min(triggers, key=lambda trigger: (abs(trigger.i - head.i), trigger.i)).i
        yield Phrase(span, anchor, governors, {
            "length": len(span) / span_ranker.MAX_TOKENS,
            "has_digit": float(any(ch.isdigit() for ch in span.text)),
            "whole_subtree": float(head.left_edge.i == span.start and head.right_edge.i == span.end - 1),
            f"first={span[0].lower_}": 1.,
            f"last={span[-1].lower_}": 1.,
            f"head={head.lower_}": 1.,
            f"dep={head.dep_}": 1.,
            f"shape={span[0].pos_}/{head.pos_}/{span[-1].pos_}": 1.,
            f"ent={head.ent_type_ or span[0].ent_type_ or 'none'}": 1.,
        })


def attachment_features(trigger, option):
    span = option.span
    head = span.root
    return {
        **option.features,
        "governor_is_trigger": float(option.anchor == trigger.i),
        "trigger_ancestor": float(trigger.i in option.governors),
        "covers_trigger": float(span.start <= trigger.i < span.end),
        "distance": min(25, abs(head.i - trigger.i)) / 25,
        "before": float(span.end <= trigger.i),
        "nearest_gap": min(25, abs(option.anchor - trigger.i)) / 25,
        f"trigger_dep={trigger.dep_}": 1.,
        f"relation={head.dep_}/{option.anchor == trigger.i}": 1.,
    }


def stance_features(trigger):
    sentence = trigger.sent
    features = {f"trigger_dep={trigger.dep_}": 1., f"verb_tag={trigger.tag_}": 1.}
    # Ancestors and their local dependents expose which clause scopes over the trigger.
    scope = [trigger, *list(trigger.ancestors)[:3]]
    for depth, head in enumerate(scope):
        if depth:
            features[f"ancestor={name(head)}"] = 1.
            features[f"ancestor{depth}={name(head)}"] = 1.
            features[f"ancestor_dep={head.dep_}"] = 1.
        for child in head.children:
            if child.dep_ in {"aux", "auxpass", "neg", "mark", "advmod"}:
                features[f"scope_{child.dep_}={name(child)}"] = 1.
        for token in head.subtree:
            if token.dep_ == "mark":
                features[f"subtree_marker={name(token)}"] = 1.
    start, end = max(sentence.start, trigger.i - 6), min(sentence.end, trigger.i + 7)
    for token in trigger.doc[start:end]:
        if token == trigger or token.is_punct:
            continue
        direction = "left" if token.i < trigger.i else "right"
        features[f"window={token.lower_}"] = 1.
        features[f"{direction}={token.lower_}"] = 1.
    return features


def linear(weights, features):
    coefficients = weights["coefficients"]
    return weights["intercept"] + fsum(value * coefficients.get(key, 0.) for key, value in features.items())


def classify_stance(model, features):
    scores = {label: linear(weights, features) for label, weights in model["classes"].items()}
    best = max(scores, key=scores.get)
    confidence = 1. / sum(exp(score - scores[best]) for score in scores.values())
    return (best if confidence >= model["threshold"] else "unresolved"), confidence, best


def proposals(sentence, triggers, model, nearest):
    rows = []
    for option in phrase_options(sentence, triggers):
        for trigger in triggers:
            if nearest and trigger.i != option.anchor:
                continue
            features = attachment_features(trigger, option)
            for role in ROLES:
                score = linear(model[role], features)
                rows.append((score - model[role]["threshold"], trigger, option.span, role, score))
    return sorted(rows, key=lambda row: (-row[0], row[1].i, row[2].start, row[2].end, row[3]))


def extract_events(turns, model, parser=None, *, nearest=False):
    """Return query-compatible event records plus evidence linked to exact offsets."""
    parser = parser if parser is not None else span_ranker.load_parser()
    sources, events, traces = [], [], []
    docs = parser.pipe(turn["text"] for turn in turns)
    for turn, doc in zip(turns, docs, strict=True):
        source = {**turn, "by": turn.get("by", turn["speaker"])}
        sources.append(source)
        units_for_turn = [pointer(source, unit["start"], unit["end"], unit["text"]) for unit in units(source["text"])]
        for clause in doc.sents:
            triggers = trigger_tokens(clause)
            if not triggers:
                continue
            positions, assigned, used = set(), {}, set()
            rows = proposals(clause, triggers, model["attachment"], nearest)
            for margin, trigger, span, role, score in rows:
                if margin < 0:
                    break
                tokens = set(range(span.start, span.end))
                key = (trigger.i, role)
                if key in used or positions & tokens:
                    continue
                used.add(key)
                positions.update(tokens)
                assigned[key] = (span, score)
            for trigger in triggers:
                event_id = f'{source["event_id"]}:{trigger.idx}'
                stance, confidence, prediction = classify_stance(model["stance"], stance_features(trigger))
                fields, selected = {}, {}
                for role in ROLES:
                    if (trigger.i, role) in assigned:
                        span, score = assigned[(trigger.i, role)]
                        selected[role] = {
                            "evidence": pointer(source, span.start_char, span.end_char, span.text), "logit": score,
                        }
                        fields[role] = {"key": span.text.casefold(), "text": span.text}
                report = {"id": f"{event_id}:report", "source": source["event_id"], "stance": stance, "fields": fields}
                events.append({
                    "id": event_id, "predicate": predicate(trigger), "participants": participants(trigger),
                    "label": clause.text, "reports": [report],
                })
                traces.append({
                    "event_id": event_id,
                    "trigger": pointer(source, trigger.idx, trigger.idx + len(trigger), trigger.text),
                    "status_evidence": pointer(source, clause.start_char, clause.end_char, clause.text),
                    "status": stance, "status_prediction": prediction, "status_confidence": confidence,
                    "mercy_units": units_for_turn, "selected": selected,
                    "candidate_count": sum(row[1] == trigger for row in rows),
                    "best_candidates": [
                        {"role": role, "text": span.text, "start": span.start_char, "end": span.end_char, "logit": score}
                        for _, token, span, role, score in [row for row in rows if row[1] == trigger][:10]
                    ],
                })
    return {"sources": sources, "events": events, "trace": traces}


def answer_records(sources, events, query, *, drop_status=False):
    """Use an explicit reporting basis to resolve mentions without merging events."""
    if drop_status:
        events = [{**event, "reports": [{**report, "stance": "occurred"} for report in event["reports"]]}
                  for event in events]
    selector = query["selector"]
    matches = [event for event in events if event["predicate"] == selector["predicate"]
               and all(event["participants"].get(key) == value for key, value in selector["participants"].items())
               and ("episode" not in selector or event.get("episode") == selector["episode"])]
    basis = [event for event in matches if any(event_query.fits_basis(report, query["basis"]) for report in event["reports"])]
    if query["basis"] == "actual":
        competing = [event for event in matches if any(report["stance"] == "denied" for report in event["reports"])]
        if competing and basis and any(event not in basis for event in competing):
            return event_query.with_reports("conflict", [event["id"] for event in basis + competing],
                                            [report for event in basis + competing for report in event["reports"]],
                                            {row["event_id"]: row for row in sources},
                                            before="The accounts disagree on whether it happened.")
    if basis:
        events = basis
    return event_query.respond(sources, events, query)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON object with turns and an optional interpreted query")
    parser.add_argument("--weights", type=Path, default=WEIGHTS)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    model = json.loads(args.weights.read_text(encoding="utf-8"))
    result = extract_events(data["turns"], model)
    if "query" in data:
        result["reply"] = answer_records(result["sources"], result["events"], data["query"])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
