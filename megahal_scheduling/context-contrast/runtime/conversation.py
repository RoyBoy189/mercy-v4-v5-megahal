"""Small offline dialogue loop for source-grounded scheduling and event questions."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys

from event_extractor import WEIGHTS, answer_records, extract_events, participants, pointer, predicate, trigger_tokens
from span_ranker import load_parser


DAYS = r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|today|tomorrow|yesterday)"
DATE = re.compile(rf"\b(?:(?:next|this|last)\s+)?{DAYS}\b|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?) \d{{1,2}}\b", re.I)
CLOCK = re.compile(r"\b(?:(?:[01]?\d|2[0-3]):[0-5]\d(?:\s*[ap]\.?m\.?)?|(?:0?[1-9]|1[0-2])\s*[ap]\.?m\.?|noon|midnight)(?=\W|$)", re.I)
PLACE = re.compile(r"\b(?:at|in|inside|outside|near|to)\s+(?=[\w])", re.I)
PLACE_TAIL = re.compile(r"[\w][\w '’\-]*")
OPENING = re.compile(r"^(?:(?:the|our|a|an|my)\s+)?(?P<title>[\w][\w '\-]{0,62}?)\s+(?P<verb>is scheduled for|is set for|is planned for|will be|takes place|starts|is)\s+(?P<body>.+)$", re.I)
TOPIC_WORDS = set("appointment briefing class concert conference demo dinner drill event game inspection interview lesson meeting meetup pickup practice rehearsal session show test tour training visit workshop".split())
CORRECTION = re.compile(r"^(?:actually\b|correction\b|change of plans\b|make that\b|instead\b|(?:let's |please )?(?:move|reschedule|switch)\b)|\b(?:moved|rescheduled|switched) to\b", re.I)
CANCEL = re.compile(r"\b(?:is|was|has been|got) cancel(?:l)?ed\b|^(?:we |i )?cancel(?:l)?ed\b", re.I)
BRING = re.compile(r"^(?:i|we)(?:['’]ll| will| can)\s+bring\s+(.+?)[.!]?$", re.I)
SUPPLY_CORRECTION = re.compile(r"^(?:actually[,\s]+|correction[,\s]+)?(?:i meant|i mean|i['’]ll bring|i will bring)\s+(?P<new>.+?)[,;]?\s+(?:not|instead of)\s+(?P<old>[^.!?]+)[.!]?$", re.I)
QUESTION_LEAD = re.compile(r"^(?:do (?:we|you) know|can you tell me|could you tell me)\s+")
APPRAISE = re.compile(r"^(?:i['’]m glad|glad|good to hear|that['’]s good|nice|phew|thanks(?: again)?)\b", re.I)
FOCUSED_ALIASES = {"deliver": {"arrive", "reach"}}
EVENT_NOUN = {"arrive": "arrival", "deliver": "delivery", "review": "review", "test": "test"}
PERSONAL = {"i", "we", "you", "they", "he", "she", "it", "them", "me", "us"}


@dataclass
class Schedule:
    title: str
    source_id: str
    slots: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    cancellation: str | None = None


def canonical(text):
    return " ".join(text.casefold().replace("’", "'").split())


def render_fragment(text):
    return text[:1].upper() + text[1:] + ("" if text.endswith((".", "!", "?")) else ".")


def role_of_question(text):
    text = QUESTION_LEAD.sub("", text, count=1)
    if re.match(r"^(?:what time|at what time)\b", text):
        return "clock"
    if re.match(r"^(?:what day|which day|what date|which date)\b", text):
        return "date"
    if re.match(r"^when\b", text):
        return "when"
    if re.match(r"^(?:where\b|what(?:'s| is) the (?:location|venue)\b)", text):
        return "place"
    if re.match(r"^what\b.*\bbring(?:ing)?\b", text):
        return "bring"
    return None


def elliptical_question(text):
    return bool(re.fullmatch(r"(?:when|where|what time|what day|which day|what date|which date|what am i bringing)(?: again| exactly| now| right now)?[?.!]*", text))


def details(turn, start=0, *, allow_to=False, bare_place=False):
    text = turn["text"]
    found = {}
    for role, regex in (("date", DATE), ("clock", CLOCK)):
        for match in regex.finditer(text, start):
            evidence = pointer(turn, match.start(), match.end(), match.group(0))
            found.setdefault(role, []).append(evidence)
    for match in PLACE.finditer(text, start):
        if match.group(0).strip().casefold() == "to" and not allow_to:
            continue
        rest = text[match.end():]
        if DATE.match(rest) or CLOCK.match(rest) or re.match(r"^(?:the )?(?:same|that|this)\s+(?:time|place)\b", rest, re.I):
            continue
        tail = PLACE_TAIL.match(text, match.end()).group(0)
        raw = match.group(0) + tail
        # The next time phrase or conjunction terminates the location phrase.
        until = re.split(
            rf"\s+(?=(?:(?:on|at|for)\s+)?(?:(?:next|this|last)\s+)?{DAYS}\b|(?:at|by)\s+(?:\d|noon\b|midnight\b)|(?:and|but|if|instead|then)\b)",
            raw, maxsplit=1, flags=re.I,
        )[0].rstrip()
        if len(until.split()) >= 2:
            found.setdefault("place", []).append(pointer(turn, match.start(), match.start() + len(until), until))
    if bare_place and not found and re.fullmatch(r"(?:the|a|an)\s+[\w][\w '\-]{1,48}[.!]?", text, re.I):
        location = text.rstrip(".!")
        found["place"] = [pointer(turn, 0, len(location), location)]
    return found


def detail_text(evidence, role):
    text = evidence["text"]
    if role == "place" and text.lower().startswith("to "):
        return "at " + text[3:]
    return text


def one_value(found):
    return {role: values[0] for role, values in found.items()
            if len({canonical(value["text"]) for value in values}) == 1}


def literal_time(text):
    body = re.sub(r"^(?:on|at|around|by)\s+", "", text.strip(), flags=re.I).rstrip(".")
    return CLOCK.fullmatch(body) is not None or DATE.fullmatch(body) is not None


def typed_records(events):
    """Keep an explicit date or clock reading out of the location slot."""
    repairs = []
    for event in events:
        report = event["reports"][0]
        fields = report["fields"]
        place = fields.get("where")
        if place and literal_time(place["text"]):
            fields.pop("where")
            promoted = "when" not in fields
            if promoted:
                fields["when"] = place
            repairs.append({"event_id": event["id"], "source_id": report["source"],
                            "phrase": place["text"], "time_slot_filled": promoted})
    return repairs


class Conversation:
    def __init__(self, weights, parser=None):
        self.weights = weights
        self.parser = parser if parser is not None else load_parser()
        self.turns = []
        self.events = []
        self.event_traces = []
        self.schedules = {}
        self.focus = None
        self.fact_focus = None
        self.pending = None

    def result(self, turn, kind, text, sources=(), **trace):
        return {
            "turn_id": turn["event_id"], "kind": kind, "text": text, "source_ids": list(dict.fromkeys(sources)),
            "trace": {"schedule_focus": self.focus, "event_focus": self.fact_focus, **trace},
        }

    def named_topics(self, text):
        named = [key for key in self.schedules if re.search(rf"(?<![\w-]){re.escape(key)}(?![\w-])", text)]
        return [key for key in named if not any(key != other and key in other for other in named)]

    def target(self, text):
        named = self.named_topics(text)
        if len(named) == 1:
            return self.schedules[named[0]]
        if named or self.focus is None:
            return None
        return self.schedules[self.focus]

    def schedule_text(self, agenda, roles=("date", "clock", "place")):
        pieces, ids = [], []
        for role in roles:
            field_value = agenda.slots.get(role)
            if field_value:
                value = detail_text(field_value, role)
                if role == "clock":
                    value = "at " + value
                elif role == "place" and not re.match(r"^(?:at|in|inside|outside|near)\b", value, re.I):
                    value = "at " + value
                pieces.append(value)
                ids.append(field_value["source_id"])
        return " ".join(pieces), ids

    def ask_for(self, agenda, role):
        self.pending = (canonical(agenda.title), role)
        label = {"date": "day", "clock": "start time", "place": "venue"}[role]
        return f"What {label} should I record for {agenda.title}?"

    def correct_supply(self, turn, topic, match):
        obsolete = canonical(match.group("old"))
        candidates = [i for i, note in enumerate(topic.notes)
                      if canonical(note["text"]) == obsolete or canonical(note["text"]).endswith(" " + obsolete)]
        if len(candidates) != 1:
            return self.result(turn, "clarification",
                               f"Which item for {topic.title} should {match.group('new')} replace?",
                               [topic.source_id, *(note["source_id"] for note in topic.notes)])
        index = candidates[0]
        previous = topic.notes[index]
        note = pointer(turn, match.start("new"), match.end("new"), match.group("new"))
        topic.notes[index] = note
        self.focus = canonical(topic.title)
        return self.result(turn, "note_update", f"I have you bringing {note['text']} for {topic.title}.",
                           [turn["event_id"], topic.source_id], note=note, replaced_note=previous)

    def ambiguity(self, turn):
        titles = [agenda.title for agenda in self.schedules.values()]
        if titles:
            return self.result(turn, "disambiguation", "Which event do you mean, " + " or ".join(titles) + "?",
                               [agenda.source_id for agenda in self.schedules.values()])
        return self.result(turn, "clarification", "Which event are you planning?")

    def update(self, turn, agenda, found, *, opening=False):
        changed = one_value(found)
        ambiguous = sorted(set(found) - changed.keys())
        if ambiguous:
            role = ambiguous[0]
            options = " or ".join(item["text"] for item in found[role])
            return self.result(turn, "disambiguation",
                               f"For {agenda.title}, did you mean {options}?", [turn["event_id"]])
        if not changed:
            return self.result(turn, "clarification",
                               f"What detail should I update for {agenda.title}?", [agenda.source_id])
        old_values = {role: agenda.slots[role] for role in changed if role in agenda.slots}
        agenda.slots.update(changed)
        self.schedules[canonical(agenda.title)] = agenda
        self.focus, self.fact_focus, self.pending = canonical(agenda.title), None, None
        detail, ids = self.schedule_text(agenda)
        text = f"I have {agenda.title} for {detail}." if "date" in agenda.slots else f"I have {agenda.title} {detail}."
        if agenda.cancellation:
            text = f"The record still lists {agenda.title} as canceled. Should it be put back on the schedule?"
            ids.append(agenda.cancellation)
        elif opening:
            missing = next((role for role in ("date", "clock", "place") if role not in agenda.slots), None)
            if missing:
                text += " " + self.ask_for(agenda, missing)
        return self.result(turn, "schedule" if opening else "update", text, ids,
                           updated=changed, replaced=old_values)

    def schedule_reply(self, turn, topic, role, actual=False):
        self.focus, self.fact_focus = canonical(topic.title), None
        self.pending = None
        if role == "bring" and topic.notes:
            return self.result(turn, "answer", render_fragment(", ".join(note["text"] for note in topic.notes)),
                               [note["source_id"] for note in topic.notes])
        if topic.cancellation:
            return self.result(turn, "qualified", f"{topic.title.capitalize()} was reported canceled. Was it rescheduled?",
                               [topic.cancellation, topic.source_id])
        if actual:
            detail, ids = self.schedule_text(topic)
            return self.result(turn, "qualified", f"{topic.title.capitalize()} was scheduled for {detail}. Did it take place?",
                               [topic.source_id, *ids])
        if role in topic.slots:
            field_value = topic.slots[role]
            return self.result(turn, "answer", render_fragment(detail_text(field_value, role)), [field_value["source_id"]])
        if role == "when" and any(field in topic.slots for field in ("date", "clock")):
            detail, ids = self.schedule_text(topic, ("date", "clock"))
            return self.result(turn, "answer", render_fragment(detail), ids)
        if role == "bring":
            detail, ids = self.schedule_text(topic)
            return self.result(turn, "grounded_follow_up",
                               f"For {topic.title} {detail}, what are you bringing?", [topic.source_id, *ids])
        detail, ids = self.schedule_text(topic)
        missing = "date" if role == "when" else role
        return self.result(turn, "grounded_follow_up",
                           f"I have {topic.title} for {detail}. " + self.ask_for(topic, missing), ids)

    def fact_question(self, turn, role, normalized):
        if role == "bring" or not self.events:
            return None
        question_doc = self.parser(turn["text"])
        verbs = [token for sentence in question_doc.sents for token in trigger_tokens(sentence)
                 if predicate(token) not in {"happen", "occur", "plan", "expect"}]
        mentioned = [event for event in self.events if any(predicate(token) == event["predicate"] for token in verbs)]
        selector_slots = {}
        if mentioned:
            target_token = next(token for token in reversed(verbs)
                                if any(predicate(token) == event["predicate"] for event in mentioned))
            selector_slots = {key: value for key, value in participants(target_token).items() if value not in PERSONAL}
            mentioned = [event for event in mentioned if event["predicate"] == predicate(target_token)
                         and all(event["participants"].get(key) == val for key, val in selector_slots.items())]
        elif not verbs and self.fact_focus:
            mentioned = [event for event in self.events if event["id"] == self.fact_focus]
        elif self.fact_focus and re.search(r"\b(?:it|they)\b", normalized):
            mentioned = [event for event in self.events if event["id"] == self.fact_focus
                         and any(predicate(token) in FOCUSED_ALIASES.get(event["predicate"], ()) for token in verbs)]
        if not mentioned:
            return None
        if len(mentioned) == 1:
            selector_slots = mentioned[0]["participants"]
        basis = "plan" if re.search(r"\b(?:plan(?:ned)?|expect(?:ed)?|scheduled|supposed)\b", normalized) else "actual"
        if not verbs and not re.search(r"\b(?:did|happen|occur)\b", normalized):
            if all(event["reports"][0]["stance"] in {"planned", "expected"} for event in mentioned):
                basis = "plan"
        query = {"text": turn["text"], "role": "where" if role == "place" else "when", "basis": basis,
                 "selector": {"predicate": mentioned[0]["predicate"], "participants": selector_slots}}
        result = answer_records(self.turns, mentioned, query)
        self.focus, self.pending = None, None
        if len(result["matched_events"]) == 1:
            self.fact_focus = result["matched_events"][0]
        return self.result(turn, result["kind"], result["text"], result["source_ids"], query=query)

    def acknowledge_event(self, turn, event, kind, **trace):
        report = event["reports"][0]
        noun = EVENT_NOUN.get(event["predicate"], "event")
        detail = " ".join(report["fields"][role]["text"] for role in ("when", "where") if role in report["fields"]).rstrip(".")
        tail = f" {detail}" if detail else ""
        stance = report["stance"]
        if stance == "occurred":
            reply = f"I have the {noun} recorded{tail}."
        elif stance == "canceled":
            reply = f"The account has the {noun} canceled. Was it rescheduled?"
        elif stance == "denied":
            reply = f"The account says the {noun} did not happen."
        elif stance in {"expected", "planned"}:
            reply = f"The {noun} was {stance}{tail}. Did it go ahead?"
        else:
            reply = f"The account mentions the {noun}{tail}. Did it go ahead?"
        return self.result(turn, kind, reply, [report["source"]], **trace)

    def reply(self, text):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("A turn needs some text.")
        turn = {"event_id": f"t{len(self.turns) + 1}", "text": text.strip(), "speaker": "PARTNER", "by": "PARTNER"}
        self.turns.append(turn)
        normalized = canonical(turn["text"])
        topic = self.target(normalized)
        role = role_of_question(normalized)
        is_question = role is not None or normalized.endswith("?")
        mentions = self.named_topics(normalized)

        if is_question:
            hypothetical = re.match(r"^(?:what about|how about)\b", normalized)
            if topic and hypothetical and (date := DATE.search(turn["text"])):
                summary, ids = self.schedule_text(topic)
                return self.result(turn, "proposal",
                                   f"I have {topic.title} for {summary}. Are you proposing {date.group(0)}?",
                                   [*ids, turn["event_id"]])
            if role is None and topic and re.match(r"^(?:is|are|was)\b", normalized):
                fields = details(turn)
                role = next((field for field in ("place", "date", "clock") if field in fields), None)
            if role is None:
                if topic and re.search(r"\b(?:recap|schedule|what's changed)\b", normalized):
                    summary, ids = self.schedule_text(topic)
                    return self.result(turn, "recap", render_fragment(f"{topic.title} {summary}"), ids)
                return self.result(turn, "clarification", "Are you asking about the time, the place, or a change to the plan?")
            if topic and (mentions or re.search(r"\b(?:it|that|same)\b", normalized) or elliptical_question(normalized)):
                return self.schedule_reply(turn, topic, role,
                                           actual=bool(re.search(r"\b(?:did|happen(?:ed)?|took place|occur(?:red)?)\b", normalized)
                                                       and not re.search(r"\b(?:plan|expect|schedule|supposed)", normalized)))
            factual = self.fact_question(turn, role, normalized)
            if factual:
                return factual
            if len(mentions) > 1:
                return self.ambiguity(turn)
            return self.result(turn, "clarification", "Which event should I look up?")

        if CANCEL.search(normalized) and topic and (mentions or re.search(r"\bit\b", normalized)):
            topic.cancellation = turn["event_id"]
            self.pending = None
            return self.result(turn, "cancellation", f"I’ve marked {topic.title} as canceled.", [turn["event_id"], topic.source_id])
        if topic and (replacement := SUPPLY_CORRECTION.match(turn["text"])):
            return self.correct_supply(turn, topic, replacement)
        if CORRECTION.search(normalized):
            return self.update(turn, topic, details(turn, allow_to=True)) if topic else self.ambiguity(turn)
        opening = OPENING.match(turn["text"])
        if opening:
            label = opening["title"].strip()
            explicit = opening["verb"].lower() in {"is scheduled for", "is set for", "is planned for"}
            if label.casefold() not in PERSONAL and (explicit or canonical(label).split()[-1] in TOPIC_WORDS):
                found = details(turn, opening.start("body"))
                if found:
                    agenda = self.schedules.get(canonical(label)) or Schedule(label, turn["event_id"])
                    return self.update(turn, agenda, found, opening=True)

        if topic and (self.pending or re.match(r"^(?:it's|it is|at|in)\b", normalized) or re.fullmatch(rf"{DAYS}[.!]?", normalized, re.I)):
            pending_role = self.pending[1] if self.pending and self.pending[0] == canonical(topic.title) else None
            found = details(turn, bare_place=pending_role == "place")
            first = min((item["start"] for values in found.values() for item in values), default=-1)
            prefix = canonical(turn["text"][:max(0, first)]).rstrip(",")
            if found and prefix in {"", "at", "on", "around", "it's", "it's at", "it is", "it is at"}:
                return self.update(turn, topic, found)
        if topic and (bring := BRING.match(turn["text"])):
            note = pointer(turn, bring.start(1), bring.end(1), bring.group(1))
            topic.notes.append(note)
            return self.result(turn, "note", f"I’ve noted that you’re bringing {note['text']} for {topic.title}.",
                               [turn["event_id"], topic.source_id], note=note)
        if topic and re.search(r"\b(?:sounds good|that works|great|thanks|thank you|looking forward|excited|late)\b", normalized):
            summary, ids = self.schedule_text(topic)
            if topic.cancellation:
                return self.result(turn, "remark", f"I have {topic.title} marked canceled. Let me know if a new date is set.", [topic.cancellation])
            if "late" in normalized and "clock" in topic.slots:
                time = topic.slots["clock"]
                return self.result(turn, "remark",
                                   f"{topic.title.capitalize()} is down for {time['text']}. Are you expecting to arrive after it starts?",
                                   [time["source_id"]])
            return self.result(turn, "remark", f"The plan I have for {topic.title} is {summary}.", ids)

        if self.fact_focus and APPRAISE.match(normalized) and not details(turn):
            focus = next(event for event in self.events if event["id"] == self.fact_focus)
            return self.acknowledge_event(turn, focus, "remark")
        extracted = extract_events([turn], self.weights, self.parser)
        repairs = typed_records(extracted["events"])
        self.events.extend(extracted["events"])
        self.event_traces.extend(extracted["trace"])
        useful = [event for event in extracted["events"] if event["reports"][0]["fields"]]
        if useful:
            focused = useful[-1]
            self.fact_focus, self.focus, self.pending = focused["id"], None, None
            return self.acknowledge_event(turn, focused, "event_note",
                                          extraction=extracted["trace"], literal_time_repairs=repairs)
        if topic:
            summary, ids = self.schedule_text(topic)
            return self.result(turn, "remark", f"For {topic.title}, I have {summary}. Did your message change the plan?", ids)
        return self.result(turn, "clarification", "Tell me which event you have in mind and I can keep track of its details.")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--jsonl", action="store_true", help='Read each line as {"text": "..."} and write one JSON reply.')
    args.add_argument("--weights", type=Path, default=WEIGHTS)
    options = args.parse_args()
    chat = Conversation(json.loads(options.weights.read_text(encoding="utf-8")))
    if not options.jsonl:
        print("MegaHAL offline chat. Type /quit to exit.", flush=True)
    for line in sys.stdin:
        if line.strip() == "/quit":
            break
        if not line.strip():
            continue
        try:
            text = json.loads(line)["text"] if options.jsonl else line
            reply = chat.reply(text)
        except (ValueError, KeyError, TypeError) as error:
            if options.jsonl:
                print(json.dumps({"error": str(error)}), flush=True)
            else:
                print(f"Input error. {error}", flush=True)
            continue
        print(json.dumps(reply, ensure_ascii=True) if options.jsonl else reply["text"], flush=True)


if __name__ == "__main__":
    main()
