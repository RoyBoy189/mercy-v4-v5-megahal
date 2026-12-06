"""Small offline dialogue loop for source-grounded scheduling and event questions."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from commitments import (
    AFFIRM, CHANGE, DECLINE, LABELS, PROPOSAL_WORD, RETURN, TENTATIVE,
    Commitments, ReplyCues, Request,
)
from event_extractor import WEIGHTS, answer_records, extract_events, participants, pointer, predicate, trigger_tokens
from memory_pass import (
    CONDITION, PREDICATION, MemoryPass, approval_phrase, clause_starts, compound_venue,
    conditional_clause, reasons, source_status, venue_key, venue_name,
)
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
WHY = re.compile(r"^why\b", re.I)
MOVE_WORD = re.compile(r"\b(?:move|moved|reschedule|rescheduled|switch|switched|postpone|postponed|change|changed)\b", re.I)
RECALL_VENUE = re.compile(r"\b(?:remember|record|keep) that as (?:the )?(?:venue|place|location)\b", re.I)


@dataclass
class Schedule:
    title: str
    source_id: str
    slots: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    cancellation: str | None = None
    cancellation_condition: dict | None = None
    last_change: str | None = None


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
    def __init__(self, weights, parser=None, *, interpreter=None, selector=None):
        self.weights = weights
        self.parser = parser if parser is not None else load_parser()
        self.turns = []
        self.events = []
        self.event_traces = []
        self.schedules = {}
        self.focus = None
        self.fact_focus = None
        self.commitments = Commitments(interpreter)
        self.selector = selector
        self.explicit_focus = None
        self.memory = None
        self.reason_focus = None

    @property
    def pending(self):
        request = self.commitments.active
        return (request.event, request.role) if request else None

    def result(self, turn, kind, text, sources=(), *, alternatives=(), **trace):
        source_ids = list(dict.fromkeys(sources))
        menu = [{"id": f"{kind}-{index}", "kind": kind, "text": candidate, "source_ids": source_ids}
                for index, candidate in enumerate(dict.fromkeys((text, *alternatives))) if candidate.strip()]
        selected = {"selected": menu[0]["id"], "status": "fixed", "scores": None}
        if self.selector is not None and len(menu) > 1:
            selected = self.selector(turn["text"], menu, source_ids)
        text = next(candidate["text"] for candidate in menu if candidate["id"] == selected["selected"])
        if kind != "explanation":
            self.reason_focus = None
        self.commitments.record_question(turn, text, source_ids)
        dialogue = self.commitments.finish(turn["event_id"], kind)
        return {
            "turn_id": turn["event_id"], "kind": kind, "text": text, "source_ids": source_ids,
            "trace": {"schedule_focus": self.focus, "event_focus": self.fact_focus,
                      "dialogue": dialogue, "memory": self.memory.trace(),
                      "selection": {"menu": menu, **selected}, **trace},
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
        self.commitments.ask(Request("fill", canonical(agenda.title), role, self.turns[-1]["event_id"]))
        return f"What {LABELS[role]} should I record for {agenda.title}?"

    def proposal_reply(self, turn, topic, request):
        request = self.commitments.renewed(request, turn["event_id"])
        self.focus, self.fact_focus = request.event, None
        proposed = detail_text(request.proposed, request.role)
        sources = [topic.source_id, request.proposed["source_id"]]
        if request.previous:
            previous = detail_text(request.previous, request.role)
            sources.append(request.previous["source_id"])
            change = f"change the {LABELS[request.role]} for {topic.title} from {previous} to {proposed}"
        else:
            change = f"record {proposed} as the {LABELS[request.role]} for {topic.title}"
        return self.result(turn, "proposal", f"Should I {change}?", sources,
                           alternatives=(f"Would you like me to {change}?",))

    def propose(self, turn, topic, role, value, return_to=None):
        if topic.cancellation:
            return self.schedule_reply(turn, topic, role)
        request = Request("confirm", canonical(topic.title), role, turn["event_id"],
                          topic.slots.get(role), value, return_to)
        return self.proposal_reply(turn, topic, request)

    def ask_again(self, turn, topic, role, *, lead="", sources=()):
        prompt = self.ask_for(topic, role)
        title = topic.title
        alternative = f"For {title}, what {LABELS[role]} should I record?"
        return self.result(turn, "grounded_follow_up", lead + prompt, [topic.source_id, *sources],
                           alternatives=(lead + alternative,))

    def resume_proposal(self, turn, normalized, mentions):
        if not (RETURN.search(normalized) and (mentions or PROPOSAL_WORD.search(normalized))):
            return None
        proposals = self.commitments.suspended.copy()
        active = self.commitments.active
        if active and active.kind == "confirm":
            proposals[active.event] = active
        if mentions:
            proposals = {event: request for event, request in proposals.items() if event in mentions}
        if len(proposals) > 1 or len(mentions) > 1:
            return self.ambiguity(turn)
        if not proposals:
            if mentions:
                topic = self.schedules[mentions[0]]
                return self.result(turn, "clarification", f"What change should I consider for {topic.title}?",
                                   [topic.source_id])
            return self.result(turn, "clarification", "Which schedule change should I consider?")
        request = next(iter(proposals.values()))
        topic = self.schedules[request.event]
        self.commitments.decisions.append({"binding": "resumed", "request_id": request.asked_turn})
        return self.proposal_reply(turn, topic, request)

    def reply_to_request(self, turn, topic, normalized, mentions, is_question):
        request = self.commitments.active
        if request is None or is_question or topic is None or request.event != canonical(topic.title):
            return None
        if OPENING.match(turn["text"]) or CANCEL.search(normalized) or SUPPLY_CORRECTION.match(turn["text"]):
            return None
        confirmed_and_venue = compound_venue(turn) if request.kind == "confirm" and request.role != "place" else None
        extra_venue = confirmed_and_venue[1] if confirmed_and_venue else None
        decision_input = confirmed_and_venue[0] if confirmed_and_venue else turn["text"]
        found = details(turn, allow_to=request.kind == "confirm", bare_place=request.role == "place") if not extra_venue else {}
        if request.role == "place" and "place" in found and not PLACE.search(turn["text"]) and PREDICATION.search(turn["text"]):
            found.pop("place")
        bare = request.kind == "fill" and request.role == "place" and not found and venue_name(turn["text"])
        if bare:
            name = turn["text"].rstrip(".!?")
            found = {"place": [pointer(turn, 0, len(name), name)]}
        values = one_value(found)
        prefix = min((item["start"] for item in values.values()), default=0)
        initial = canonical(decision_input).rstrip(".!? ")
        decision_text = re.sub(r"[, ]+(?:please|thanks|thank you)$", "", initial)
        decision = AFFIRM.fullmatch(decision_text) or DECLINE.fullmatch(decision_text)
        if decision is None and mentions == [request.event]:
            suffix = re.search(rf"[, ]+(?:for|on) (?:the )?{re.escape(request.event)}$", decision_text)
            if suffix:
                short = decision_text[:suffix.start()]
                decision = AFFIRM.fullmatch(short) or DECLINE.fullmatch(short)
        eligible_acceptance = approval_phrase(decision_text) or (decision and AFFIRM.fullmatch(decision.group(0)))
        answer = AFFIRM.match(normalized) or DECLINE.match(normalized)
        explicit = CORRECTION.search(normalized)
        compound = bool(found and (answer or CHANGE.search(normalized)))
        literal = bool(found and canonical(turn["text"][:prefix]).rstrip(",") in {
            "", "at", "on", "around", "it's", "it's at", "it is", "it is at"})
        if explicit and not answer:
            return None
        if not (eligible_acceptance or decision or answer or literal or compound):
            return None
        if not self.memory.check_request(request, turn["speaker"]):
            self.memory.mark("unverified_pending_question", request.asked_turn)
            self.commitments.retire(request.event, {request.role})
            if request.kind == "fill":
                return self.ask_again(turn, topic, request.role)
            return self.result(turn, "clarification", f"What change should I consider for {topic.title}?", [topic.source_id])
        if len(found) != len(values):
            values = {}
        cues = ReplyCues(decision_input, self.commitments.previous_act, request,
                         tuple(sorted(found if (bare or extra_venue) else details(turn, allow_to=True, bare_place=True))),
                         "named" if mentions else "inherited")
        move, confidence = self.commitments.predict(cues)
        entry = {"request_id": request.asked_turn, "question_id": request.evidence.question_id, "event": request.event,
                 "field": request.role, "reply_move": move, "confidence": confidence,
                 "binding": "needs_detail"}
        self.commitments.decisions.append(entry)
        if request.kind == "fill":
            if request.role in values and move == "supply":
                entry["binding"] = "filled"
                if bare:
                    self.memory.mark("bound_bare_venue", request.asked_turn, turn["event_id"], venue=values["place"])
                return self.update(turn, topic, {request.role: [values[request.role]]})
            if len(values) == 1 and request.role not in values and (literal or compound) and move == "counter":
                role, value = next(iter(values.items()))
                entry["binding"] = "off_field_proposal"
                return self.propose(turn, topic, role, value, request.role)
            return self.ask_again(turn, topic, request.role)
        if found:
            if len(values) == 1 and (literal or compound) and move == "counter":
                role, value = next(iter(values.items()))
                entry["binding"] = "counterproposal"
                return self.propose(turn, topic, role, value, request.return_to)
            return self.proposal_reply(turn, topic, request)
        eligible = decision.group(0) if decision else ""
        if move == "accept" and eligible_acceptance:
            if topic.cancellation or topic.slots.get(request.role) != request.previous:
                self.commitments.retire(request.event, {request.role})
                return self.result(turn, "clarification", f"What change should I consider for {topic.title}?",
                                   [topic.source_id])
            entry["binding"] = "confirmed"
            self.commitments.active = None
            changes = {request.role: [request.proposed]}
            if extra_venue:
                changes["place"] = [extra_venue]
                self.memory.mark("confirmed_with_venue", request.asked_turn, request.proposed["source_id"], turn["event_id"], venue=extra_venue)
            return self.update(turn, topic, changes, confirmed=request, extra_sources=[turn["event_id"]])
        if move == "reject" and DECLINE.fullmatch(eligible):
            entry["binding"] = "rejected"
            self.commitments.active = None
            lead = f"I’ll keep the current {LABELS[request.role]} for {topic.title}. " if request.previous else "I’ve set that change aside. "
            sources = [request.proposed["source_id"], turn["event_id"]]
            if request.previous:
                sources.append(request.previous["source_id"])
            if request.return_to and request.return_to not in topic.slots:
                return self.ask_again(turn, topic, request.return_to, lead=lead, sources=sources)
            return self.result(turn, "proposal_rejected", lead.strip(), [topic.source_id, *sources])
        return self.proposal_reply(turn, topic, request)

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

    def update(self, turn, agenda, found, *, opening=False, confirmed=None, extra_sources=()):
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
        if any(role in old_values and canonical(value["text"]) != canonical(old_values[role]["text"])
               for role, value in changed.items()):
            agenda.last_change = turn["event_id"]
        event = canonical(agenda.title)
        self.commitments.retire(event, changed)
        agenda.slots.update(changed)
        self.schedules[event] = agenda
        self.focus, self.fact_focus = event, None
        detail, ids = self.schedule_text(agenda)
        lead = f"I have {agenda.title} for {detail}" if "date" in agenda.slots else f"I have {agenda.title} {detail}"
        text = render_fragment(lead)
        if agenda.cancellation:
            text = f"The record still lists {agenda.title} as canceled. Should it be put back on the schedule?"
            ids.append(agenda.cancellation)
        elif opening:
            missing = next((role for role in ("date", "clock", "place") if role not in agenda.slots), None)
            if missing:
                text += " " + self.ask_for(agenda, missing)
        elif confirmed and confirmed.return_to and confirmed.return_to not in agenda.slots:
            text += " " + self.ask_for(agenda, confirmed.return_to)
        confirmed_trace = {"confirmed_request": confirmed.asked_turn} if confirmed else {}
        return self.result(turn, "schedule" if opening else "update", text, [*ids, *extra_sources],
                           updated=changed, replaced=old_values, **confirmed_trace)

    def schedule_reply(self, turn, topic, role, actual=False):
        self.focus, self.fact_focus = canonical(topic.title), None
        self.commitments.suspend()
        if role == "bring" and topic.notes:
            return self.result(turn, "answer", render_fragment(", ".join(note["text"] for note in topic.notes)),
                               [note["source_id"] for note in topic.notes])
        if topic.cancellation:
            return self.result(turn, "qualified", f"{topic.title.capitalize()} was reported canceled. Was it rescheduled?",
                               [topic.cancellation, topic.source_id])
        if topic.cancellation_condition:
            return self.condition_reply(turn, topic)
        if actual:
            detail, ids = self.schedule_text(topic)
            return self.result(turn, "qualified", f"{topic.title.capitalize()} was scheduled for {detail}. Did it take place?",
                               [topic.source_id, *ids])
        if role in topic.slots:
            field_value = topic.slots[role]
            value = detail_text(field_value, role)
            self.memory.mark("read_schedule_detail", field_value["source_id"], field=role, detail=field_value)
            return self.result(turn, "answer", render_fragment(value), [field_value["source_id"]],
                               alternatives=(f"For {topic.title}, I have {value.rstrip('.')}.",))
        if role == "when" and any(field in topic.slots for field in ("date", "clock")):
            detail, ids = self.schedule_text(topic, ("date", "clock"))
            return self.result(turn, "answer", render_fragment(detail), ids)
        if role == "bring":
            detail, ids = self.schedule_text(topic)
            return self.result(turn, "grounded_follow_up",
                               f"For {topic.title} {detail}, what are you bringing?", [topic.source_id, *ids])
        detail, ids = self.schedule_text(topic)
        missing = "date" if role == "when" else role
        lead = render_fragment(f"I have {topic.title} for {detail}") + " " if detail else ""
        return self.ask_again(turn, topic, missing, lead=lead, sources=ids)

    def condition_reply(self, turn, topic):
        detail, ids = self.schedule_text(topic)
        condition = topic.cancellation_condition
        if topic.cancellation:
            return self.result(turn, "qualified", f"The latest unconditional record lists {topic.title} as canceled.",
                               [topic.cancellation, condition["source_id"]])
        self.memory.mark("read_cancellation_condition", condition["source_id"], condition=condition)
        schedule = render_fragment(f"I have {topic.title} scheduled for {detail}")
        qualifier = condition["text"][:1].lower() + condition["text"][1:]
        return self.result(turn, "qualified", f"{schedule} You said it would be canceled {qualifier}.",
                           [*ids, condition["source_id"]], condition=condition)

    def scoped_reason(self, text, topic):
        if self.named_topics(canonical(text)) == [canonical(topic.title)]:
            return True
        noun = canonical(topic.title).split()[-1]
        matches = [key for key in self.schedules if key.split()[-1] == noun]
        return len(matches) == 1 and bool(re.search(rf"\b(?:the|our|this) {re.escape(noun)}\b", canonical(text)))

    def reason_signatures(self, text):
        content = [token for token in self.parser(text) if not token.is_stop and token.pos_ in {"NOUN", "PROPN", "VERB"}]
        words = {token.lemma_.casefold() for token in content}
        return words - {"happen", "cause", "reason", "ask", "mean", "know", "explain", "say", "tell"}

    def why_reply(self, turn, topic):
        current = turn["text"]
        query = self.reason_signatures(current)
        schedule_query = topic is not None and bool(MOVE_WORD.search(current) or self.named_topics(canonical(current)))
        cutoff = int(topic.last_change[1:]) if schedule_query and topic.last_change else 0
        for previous in reversed(self.memory.recent):
            if int(previous["event_id"][1:]) < cutoff:
                break
            candidate = reasons(previous)
            if not candidate:
                continue
            effect, cause, status = candidate.effect, candidate.cause, candidate.status
            if schedule_query:
                matches = MOVE_WORD.search(effect) and self.scoped_reason(effect, topic)
            else:
                tokens = self.reason_signatures(effect)
                continuing = (self.reason_focus == previous["event_id"] and query <= tokens
                              and re.search(r"\b(?:it|that)\b", current, re.I))
                matches = (len(query) >= 2 and query <= tokens) or continuing
            if not matches:
                continue
            self.memory.mark("checked_reason_source", cause["source_id"], status=status, reason=cause)
            if status == "denied":
                break
            if status != "asserted":
                continue
            self.memory.mark("recovered_reason", cause["source_id"], reason=cause)
            self.reason_focus = cause["source_id"]
            return self.result(turn, "explanation", render_fragment(f"You said {cause['text']}"),
                               [cause["source_id"]], reason=cause)
        if schedule_query:
            detail, ids = self.schedule_text(topic)
            return self.result(turn, "grounded_follow_up",
                               render_fragment(f"I have {topic.title} for {detail}") + " What prompted the change?", ids)
        return self.result(turn, "clarification", "What event or change would you like me to explain?")

    def recover_place(self, event):
        report = event["reports"][0]
        fields = report["fields"]
        if "where" in fields or "when" not in fields:
            return event
        timing = fields["when"].get("text", "")
        original = self.memory.source(report["source"])
        if not original or not CLOCK.search(timing) or original["text"].count(timing) != 1:
            return event
        label = event["label"]
        if source_status(label, label) != "asserted":
            self.memory.mark("withheld_location_source", report["source"], status=source_status(label, label))
            return event
        start = original["text"].index(timing)
        bounded = {**original, "text": original["text"][:start + len(timing)]}
        place = one_value(details(bounded, start)).get("place")
        if not place or not venue_name(place["text"]):
            return event
        self.memory.mark("recovered_location_from_source", report["source"], venue=place)
        location = {"key": canonical(place["text"]), "text": place["text"]}
        return {**event, "reports": [{**report, "fields": {**fields, "where": location}}, *event["reports"][1:]]}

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
        if role == "place" and len(mentioned) == 1:
            mentioned = [self.recover_place(mentioned[0])]
        result = answer_records(self.turns, mentioned, query)
        self.focus, self.explicit_focus = None, None
        self.commitments.suspend()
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
        alternatives = (f"I recorded the {noun}{tail}.",) if stance == "occurred" else ()
        return self.result(turn, kind, reply, [report["source"]], alternatives=alternatives, **trace)

    def reply(self, text):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("A turn needs some text.")
        turn = {"event_id": f"t{len(self.turns) + 1}", "text": text.strip(), "speaker": "PARTNER", "by": "PARTNER"}
        self.turns.append(turn)
        self.memory = MemoryPass(self.turns, self.commitments.active, self.focus, self.fact_focus)
        normalized = canonical(turn["text"])
        topic = self.target(normalized)
        role = role_of_question(normalized)
        is_question = role is not None or normalized.endswith("?")
        mentions = self.named_topics(normalized)

        if is_question:
            for start in reversed(list(clause_starts(turn["text"]))):
                clause = canonical(turn["text"][start:])
                if WHY.match(clause):
                    return self.why_reply(turn, self.target(clause))
                if start and (clause_role := role_of_question(clause)):
                    role, normalized = clause_role, clause
                    topic, mentions = self.target(clause), self.named_topics(clause)
                    break
                if start and TENTATIVE.match(clause) and approval_phrase(turn["text"][:start]):
                    normalized = clause
                    topic, mentions = self.target(clause), self.named_topics(clause)
                    break

        resumed = self.resume_proposal(turn, normalized, mentions)
        if resumed:
            return resumed
        if len(mentions) > 1 and (CORRECTION.search(normalized) or TENTATIVE.match(normalized)):
            return self.ambiguity(turn)
        if topic and TENTATIVE.match(normalized):
            found = details(turn, allow_to=True)
            values = one_value(found)
            if len(values) == len(found) == 1:
                field, value = next(iter(values.items()))
                return self.propose(turn, topic, field, value)
            if found:
                return self.result(turn, "disambiguation", f"Which one detail should I change for {topic.title}?",
                                   [topic.source_id, turn["event_id"]])

        answered = self.reply_to_request(turn, topic, normalized, mentions, is_question)
        if answered:
            return answered

        if is_question:
            if topic and RECALL_VENUE.search(normalized):
                return self.schedule_reply(turn, topic, "place")
            if role is None and topic and re.match(r"^(?:is|are|was)\b", normalized):
                fields = details(turn)
                role = next((field for field in ("place", "date", "clock") if field in fields), None)
            if role is None:
                if topic and re.search(r"\b(?:recap|schedule|what's changed)\b", normalized):
                    summary, ids = self.schedule_text(topic)
                    return self.result(turn, "recap", render_fragment(f"{topic.title} {summary}"), ids)
                return self.result(turn, "clarification", "Are you asking about the time, the place, or a change to the plan?")
            if topic and (mentions or re.search(r"\b(?:it|that|same)\b", normalized) or elliptical_question(normalized)):
                if mentions:
                    self.explicit_focus = mentions[0]
                return self.schedule_reply(turn, topic, role,
                                           actual=bool(re.search(r"\b(?:did|happen(?:ed)?|took place|occur(?:red)?)\b", normalized)
                                                       and not re.search(r"\b(?:plan|expect|schedule|supposed)", normalized)))
            factual = self.fact_question(turn, role, normalized)
            if factual:
                return factual
            if len(mentions) > 1:
                return self.ambiguity(turn)
            return self.result(turn, "clarification", "Which event should I look up?")

        cancellation = CANCEL.search(turn["text"])
        if cancellation and topic and (mentions or re.search(r"\bit\b", normalized)):
            condition = conditional_clause(turn, cancellation)
            if condition:
                topic.cancellation_condition = condition
                return self.condition_reply(turn, topic)
            topic.cancellation = turn["event_id"]
            topic.cancellation_condition = None
            self.commitments.retire(canonical(topic.title), LABELS)
            return self.result(turn, "cancellation", f"I’ve marked {topic.title} as canceled.", [turn["event_id"], topic.source_id])
        if topic and (replacement := SUPPLY_CORRECTION.match(turn["text"])):
            return self.correct_supply(turn, topic, replacement)
        if CORRECTION.search(normalized):
            if topic is None or (len(self.schedules) > 1 and not mentions and self.explicit_focus != self.focus):
                return self.ambiguity(turn)
            if condition := conditional_clause(turn, CORRECTION.search(turn["text"])):
                detail, ids = self.schedule_text(topic)
                self.memory.mark("read_change_condition", turn["event_id"], condition=condition)
                qualifier = condition["text"][:1].lower() + condition["text"][1:]
                return self.result(turn, "qualified",
                                   render_fragment(f"I have {topic.title} for {detail}") + f" The proposed change applies {qualifier}.",
                                   [*ids, turn["event_id"]], condition=condition)
            if mentions:
                self.explicit_focus = mentions[0]
            return self.update(turn, topic, details(turn, allow_to=True))
        if not CONDITION.search(normalized):
            for start in clause_starts(turn["text"]):
                opening = OPENING.match(turn["text"][start:])
                if not opening:
                    continue
                label = opening["title"].strip()
                explicit = opening["verb"].lower() in {"is scheduled for", "is set for", "is planned for"}
                if (start and not explicit) or label.casefold() in PERSONAL:
                    continue
                if not explicit and canonical(label).split()[-1] not in TOPIC_WORDS:
                    continue
                found = details(turn, start + opening.start("body"))
                if found:
                    if start:
                        self.memory.mark("read_schedule_clause", turn["event_id"], start=start)
                    agenda = self.schedules.get(canonical(label)) or Schedule(label, turn["event_id"])
                    self.explicit_focus = None
                    return self.update(turn, agenda, found, opening=True)

        if topic and self.commitments.active is None and approval_phrase(normalized) and self.commitments.previous_act in {"update", "answer", "recap"}:
            detail, ids = self.schedule_text(topic)
            return self.result(turn, "remark", render_fragment(f"I have {topic.title} for {detail}"), ids)
        if topic and venue_name(turn["text"]) and (stored := topic.slots.get("place")):
            if venue_key(stored["text"]) == venue_key(turn["text"]):
                self.memory.mark("recognized_stored_venue", stored["source_id"], venue=stored)
                return self.result(turn, "answer", render_fragment(detail_text(stored, "place")), [stored["source_id"]])

        if topic and (re.match(r"^(?:it's|it is|at|in)\b", normalized) or re.fullmatch(rf"{DAYS}[.!]?", normalized, re.I)):
            if len(self.schedules) > 1 and not mentions and self.explicit_focus != self.focus:
                return self.ambiguity(turn)
            found = details(turn)
            first = min((item["start"] for values in found.values() for item in values), default=-1)
            prefix = canonical(turn["text"][:max(0, first)]).rstrip(",")
            if found and prefix in {"", "at", "on", "around", "it's", "it's at", "it is", "it is at"}:
                if all(field not in topic.slots for field in found):
                    return self.update(turn, topic, found)
                if len(found) == 1 and (values := one_value(found)):
                    field, value = next(iter(values.items()))
                    return self.propose(turn, topic, field, value)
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
            self.fact_focus, self.focus, self.explicit_focus = focused["id"], None, None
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
    args.add_argument("--trial-results", type=Path, default=Path(__file__).resolve().parent / "results",
                      help="Use trial components only when the recorded comparison qualifies them.")
    args.add_argument("--snapshot", type=Path, help="Path to the verified local MiniLM snapshot.")
    options = args.parse_args()
    interpreter, selector = None, None
    promotion = options.trial_results / "promotion.json"
    manifest = Path(__file__).resolve().parent / "frozen" / "manifest.json"
    if promotion.is_file() and manifest.is_file():
        gate = json.loads(promotion.read_text(encoding="utf-8"))
        if gate["freeze_sha256"] != sha256(manifest.read_bytes()).hexdigest():
            args.error("Trial results belong to a different experiment freeze.")
        if gate["context_enabled"]:
            from interpreter import ReplyInterpreter

            path = options.trial_results / "context_weights.json"
            if sha256(path.read_bytes()).hexdigest() != gate["context_weights_sha256"]:
                args.error("Context weights differ from the verified trial weights.")
            interpreter = ReplyInterpreter.load(path)
        if gate["b_enabled"]:
            from selection import GroundedSelector

            selector = GroundedSelector("b", options.snapshot)
    chat = Conversation(json.loads(options.weights.read_text(encoding="utf-8")),
                        interpreter=interpreter, selector=selector)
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
