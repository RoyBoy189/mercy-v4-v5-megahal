"""Read scoped source turns and interpret a few explicit relationships before replying."""

import re
from dataclasses import dataclass

from commitments import AFFIRM
from event_extractor import pointer


RECENT_LIMIT = 12
VENUE_WORD = re.compile(r"\b(?:annex|arena|atrium|auditorium|bay|building|chapel|court(?:yard)?|depot|dock|foyer|garage|garden|gate|gym|hall|hangar|library|lobby|office|pavilion|room|shed|site|stage|station|studio|tent|theater|warehouse|wing|workroom)\b", re.I)
VENUE_NAME = re.compile(r"(?:[\w][\w’'-]*)(?: +[\w][\w’'-]*){0,7}$")
PREDICATION = re.compile(r"\b(?:is|are|was|were|may|might|must|can|could|should|would|will|if|unless|because|needs?)\b", re.I)
CONDITION = re.compile(r"\b(?:only\s+if|if|unless|provided\s+that|as\s+long\s+as|in\s+case)\b", re.I)
VENUE_DIRECTIVE = re.compile(r"^(?:let['’]s use|use|please use|make the venue)\s+(?P<place>.+?)(?:\s+for\s+(?:it|the (?:event|meeting)))?[.!]?\s*$", re.I)
SEPARATE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
LEAD_IN = re.compile(r"(?:before we decide|by the way|for context|quick update)\s*,\s*", re.I)
WHY_RELATION = re.compile(r"(?:,\s*)?\bwhich is why\s+(?P<effect>.+)$", re.I)
BECAUSE = re.compile(r"\bbecause\s+", re.I)
AGREEMENT_VARIANTS = {"that works for me", "sounds good to me"}
NEGATION = re.compile(r"\b(?:not|never|no longer)\b|n['’]t\b", re.I)
TENTATIVE_SOURCE = re.compile(r"\b(?:maybe|perhaps|may|might|possibly|could be)\b", re.I)


@dataclass(frozen=True)
class ReasonEvidence:
    effect: str
    cause: dict
    status: str


class MemoryPass:
    def __init__(self, turns, request, scope, fact):
        self.turns = turns
        self.recent = turns[-RECENT_LIMIT - 1:-1]
        self.scope = scope
        self.fact = fact
        self.request = request
        self.checked = []

    def source(self, source_id):
        if not re.fullmatch(r"t[1-9]\d*", source_id):
            return None
        index = int(source_id[1:]) - 1
        return self.turns[index] if index < len(self.turns) - 1 else None

    def mark(self, action, *sources, **fields):
        self.checked.append({"action": action, "source_ids": list(dict.fromkeys(sources)), **fields})

    def trace(self):
        return {"scope": self.scope, "event_focus": self.fact,
                "request": self.request.asked_turn if self.request else None,
                "actions": self.checked}

    def check_request(self, request, speaker):
        evidence = request.evidence
        if not evidence or (evidence.recipient, evidence.event, evidence.field) != (speaker, request.event, request.role):
            return False
        if evidence.question_id != f"{request.asked_turn}:question" or not all(self.source(item) for item in evidence.source_ids):
            return False
        value = request.proposed
        if value:
            original = self.source(value["source_id"])
            if (value["source_id"] not in evidence.source_ids or not original or
                    original["text"][value["start"]:value["end"]] != value["text"]):
                return False
        self.mark("checked_question_source", *evidence.source_ids, question_id=evidence.question_id,
                  event=evidence.event, field=evidence.field)
        return True


def span(turn, start, end):
    while start < end and turn["text"][start].isspace():
        start += 1
    while end > start and turn["text"][end - 1] in " .,;!?":
        end -= 1
    return pointer(turn, start, end, turn["text"][start:end]) if end > start else None


def venue_name(text):
    clean = text.strip().rstrip(".!?")
    return bool(VENUE_NAME.fullmatch(clean) and VENUE_WORD.search(clean) and not PREDICATION.search(clean))


def venue_key(text):
    return re.sub(r"^(?:the\s+)?", "", re.sub(r"^(?:(?:at|in)\s+)", "", text.strip().casefold())).rstrip(".!?")


def approval_phrase(text):
    body = re.sub(r"[, ]+(?:please|thanks|thank you)$", "", text.strip().casefold().rstrip(".!? "))
    chunks = [chunk.strip() for chunk in body.split(",")]
    return all(AFFIRM.fullmatch(chunk) or chunk in AGREEMENT_VARIANTS for chunk in chunks)


def compound_venue(turn):
    first = SEPARATE.search(turn["text"])
    if not first or not approval_phrase(turn["text"][:first.start()]):
        return None
    suffix = first.end()
    directive = VENUE_DIRECTIVE.fullmatch(turn["text"][suffix:])
    if directive and venue_name(directive["place"]):
        location = span(turn, suffix + directive.start("place"), suffix + directive.end("place"))
        return turn["text"][:first.start()], location
    return None


def clause_starts(text):
    for start in (0, *(match.end() for match in SEPARATE.finditer(text))):
        yield start
        if intro := LEAD_IN.match(text, start):
            yield intro.end()


def conditional_clause(turn, cancellation):
    if cancellation is None:
        return None
    text = turn["text"]
    start, end = 0, len(text)
    for boundary in SEPARATE.finditer(text):
        if boundary.start() > cancellation.end():
            end = boundary.start()
            break
        if boundary.end() <= cancellation.start():
            start = boundary.end()
    marker = CONDITION.search(text, start, end)
    if not marker:
        return None
    if marker.start() < cancellation.start():
        ending = text.find(",", marker.end(), cancellation.start())
        return span(turn, marker.start(), ending if ending != -1 else end)
    return span(turn, marker.start(), end)


def source_status(claim, text):
    if "?" in text:
        return "questioned"
    if CONDITION.search(text) or TENTATIVE_SOURCE.search(claim):
        return "qualified"
    if NEGATION.search(claim):
        return "denied"
    return "asserted"


def reasons(turn):
    text = turn["text"]
    if link := WHY_RELATION.search(text):
        candidate = span(turn, 0, link.start())
        effect = link["effect"]
        return ReasonEvidence(effect, candidate, source_status(effect, text)) if candidate else None
    if link := BECAUSE.search(text):
        candidate = span(turn, link.end(), len(text))
        effect = text[:link.start()]
        return ReasonEvidence(effect, candidate, source_status(effect, text)) if candidate else None
    return None
