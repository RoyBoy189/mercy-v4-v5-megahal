"""Generate a reply from structured evidence using the frozen QA entry point."""

import argparse
from collections import defaultdict
from itertools import chain
import json

import structured_qa_current as qa


ROLES = ("subject", "object")
DETAIL_QUESTIONS = {
    "why": "Was a reason given?",
    "when": "Was a date or time given?",
    "where": "Was a location given?",
    "how": "Did the source explain how it was done?",
}


def quote(event):
    speaker = "You" if event["speaker"] == "PARTNER" else "I"
    return f'{speaker} said, “{event["text"].strip()}”'


def reply(kind, text, *, evidence=(), quotes=(), value=None):
    return {
        "kind": kind,
        "text": text,
        "score": 1.0,
        "value": value,
        "evidence_ids": list(evidence),
        "quote_ids": [event["event_id"] for event in quotes],
    }


def with_quotes(kind, quotes, *, prefix="", suffix=""):
    text = " ".join(part for part in (prefix, *(quote(event) for event in quotes), suffix) if part)
    return reply(kind, text, evidence=[event["event_id"] for event in quotes], quotes=quotes)


def surface(entity, sources, *, role):
    if entity == "SELF":
        return "I" if role == "subject" else "me"
    if entity == "PARTNER":
        return "you"
    for tokens in sources:
        for index, token in enumerate(tokens):
            if token["POS"] not in {"NOUN", "PROPN"}:
                continue
            if entity not in {token["text"].casefold(), token["lemma"].casefold()}:
                continue
            word = token["text"]
            if index and tokens[index - 1]["text"].casefold() == "the":
                return "the " + word
            return word
    return entity.replace("_", " ")


def joined(words):
    if len(words) < 2:
        return words[0]
    if len(words) == 2:
        return " and ".join(words)
    return ", ".join(words[:-1]) + ", and " + words[-1]


def title_sentence(text):
    return text[:1].upper() + text[1:] + "."


def lexical_terms(tokens):
    return {
        token["lemma"].casefold()
        for token in tokens
        if token["POS"] in {"NOUN", "PROPN", "VERB", "ADJ", "NUM"}
    }


def mentions_relation(query, tokens, speaker):
    """Use lexical overlap solely to surface a source quotation."""
    anchors = lexical_terms(tokens)
    for token in tokens:
        word = token["text"].casefold()
        if word in {"i", "me"}:
            anchors.add(speaker)
        elif word == "you":
            anchors.add("SELF" if speaker == "PARTNER" else "PARTNER")
    bound_terms = {query[role] for role in ROLES if query[role]}
    return bound_terms | {query["predicate"]} <= anchors


def related(query, fact):
    shared = [role for role in ROLES if query[role] and query[role] == fact[role]]
    if query["kind"] in ROLES:
        return bool(shared)
    return len(shared) == 2 or (bool(shared) and query["predicate"] == fact["predicate"])


def unique_sources(events):
    by_utterance = {}
    for event in events:
        key = event["speaker"], event["text"].strip()
        by_utterance.setdefault(key, event)
    return list(by_utterance.values())


def conflict_sources(query, facts):
    """Keep affirmative and negative reports plus uncontested WH answers."""
    keys = defaultdict(dict)
    for event, fact in facts:
        if query["predicate"] != fact["predicate"]:
            continue
        if any(query[role] and query[role] != fact[role] for role in ROLES):
            continue
        keys[(fact["subject"], fact["object"])].setdefault(fact["negative"], event)
    return [
        event
        for polarities in keys.values()
        for polarity, event in polarities.items()
        if len(polarities) == 2 or polarity == query["negative"]
    ]


def check_evidence(query, tokens, context):
    sources = [tokens, *(trace["tokens"] for _, trace in context)]
    alternatives = {}
    for _, trace in context:
        fact = trace["frame"]
        if query["kind"] in ROLES and fact and not fact["negative"]:
            role = query["kind"]
            alternatives[fact[role]] = surface(fact[role], sources, role=role)
    if alternatives:
        names = " or ".join(alternatives.values())
        return f"Could you confirm whether the answer includes {names}?"
    participants = [
        surface(query[role], sources, role="object") for role in ROLES if query[role]
    ]
    return (
        f"Is there a separate account that says whether {joined(participants)} "
        f"are involved in the action “{query['predicate']}”?"
        if len(participants) == 2 else
        f"Is there another source about {joined(participants)} that covers “{query['predicate']}”?"
    )


def generate(events, state):
    """Build a candidate based on the current evidence and source utterances."""
    by_id = {event["event_id"]: event for event in events}
    traces = [(by_id[trace["event_id"]], trace) for trace in state["events"]]
    query = state["question"]["frame"]
    tokens = state["question"]["tokens"]
    value = state["value"]
    if state["query_interpretation"] == "complete":
        rejected = unique_sources(
            event for event, trace in traces
            if not trace["stored"] and mentions_relation(
                query, trace["extraction"]["tokens"], event["speaker"]
            )
        )
        if value == "CONFLICT":
            facts = [(event, trace["extraction"]["frame"]) for event, trace in traces if trace["stored"]]
            sources = conflict_sources(query, facts)
            return with_quotes("conflict", unique_sources(chain(sources, rejected)),
                               prefix="The accounts disagree.")
        if value != "UNKNOWN":
            evidence = state["evidence_ids"]
            if rejected:
                cited = (by_id[event_id] for event_id in evidence)
                return with_quotes("qualified", unique_sources(chain(cited, rejected)))
            if value.startswith("ENT:"):
                source_tokens = [
                    trace["extraction"]["tokens"] for event, trace in traces
                    if event["event_id"] in evidence
                ]
                parts = (
                    surface(entity, source_tokens, role=query["kind"])
                    for entity in value[4:].split("+")
                )
                return reply("answer", title_sentence(joined(list(parts))), evidence=evidence, value=value)
            text = qa.canonical_text(value)
            if query["negative"]:
                cited = by_id[evidence[0]]
                text += " " + quote(cited)
                return reply("answer", text, evidence=evidence, quotes=[cited], value=value)
            return reply("answer", text, evidence=evidence, value=value)

        context = [
            (event, trace["extraction"]) for event, trace in traces
            if trace["stored"] and related(query, trace["extraction"]["frame"])
        ]
        sources = unique_sources(chain(rejected, (event for event, _ in context)))
        if sources:
            follow_up = check_evidence(query, tokens, context)
            return with_quotes("follow_up", sources, suffix=follow_up)
        if query["kind"] == "yesno":
            text = "What source could confirm or contradict that specific claim?"
        else:
            text = "Is there a source with names or other details that would identify the answer?"
        return reply("clarification", text)

    first_word = next((token["text"].casefold() for token in tokens if token["text"].isalpha()), "")
    if first_word in DETAIL_QUESTIONS:
        anchors = lexical_terms(tokens)
        context = unique_sources(
            event for event, trace in traces
            if len(anchors) >= 2 and anchors <= lexical_terms(trace["extraction"]["tokens"])
        )
        if context:
            return with_quotes("follow_up", context, suffix=DETAIL_QUESTIONS[first_word])
        return reply("clarification", DETAIL_QUESTIONS[first_word])
    if first_word in {"hello", "hi", "hey"}:
        return reply("clarification", "Hi! What would you like to talk about?")
    return reply("clarification", "What would you like to work out together?")


def respond(events, question, extractor=None):
    """Return the selected generated reply and the unchanged evidence diagnostics."""
    state = qa.execute(events, question, extractor)
    candidate = generate(events, state)
    return {"response": qa.choose_response([candidate], state), "evidence": state}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fact", action="append", default=[], metavar="SPEAKER=TEXT")
    parser.add_argument("--question", required=True)
    args = parser.parse_args()
    events = []
    for number, raw in enumerate(args.fact):
        speaker, separator, text = raw.partition("=")
        if not separator or speaker not in {"SELF", "PARTNER"} or not text.strip():
            parser.error("--fact requires SELF=text or PARTNER=text")
        events.append({"event_id": f"e{number}", "speaker": speaker, "text": text})
    result = respond(events, {"speaker": "PARTNER", "text": args.question})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
