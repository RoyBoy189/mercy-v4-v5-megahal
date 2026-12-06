"""Track the schedule question a short reply can answer."""

from dataclasses import asdict, dataclass, replace
import re


LABELS = {"date": "day", "clock": "start time", "place": "venue"}
AFFIRM = re.compile(r"^(?:yes|yeah|yep|yup|sure|absolutely|agreed|confirmed|fine|go ahead|please do|that works|sounds good|do it|you can|i (?:agree|approve)|let's do (?:it|that)|works for me|i'm good with that|okay|ok|all right|perfect)\b", re.I)
DECLINE = re.compile(r"^(?:no|nope|nah|don't|do not|leave it|keep it|stay with it|i'd (?:keep|rather keep) it|please (?:keep it|leave it|don't)|let's (?:keep|leave) it|scratch that|hold off|cancel that|i decline)\b", re.I)
CHANGE = re.compile(r"\b(?:but|instead|make it|change it|rather|could we do|try|switch to|go with|how about|what about)\b", re.I)
TENTATIVE = re.compile(r"^(?:how about|what about|could we|can we|should we|would it work to|would .+ work)\b", re.I)
RETURN = re.compile(r"\b(?:back to|resume|return to|reopen|revisit|pick up)\b", re.I)
PROPOSAL_WORD = re.compile(r"\b(?:proposal|(?:proposed )?change|reschedul\w*|move|switch)\b", re.I)


@dataclass(frozen=True)
class QuestionEvidence:
    question_id: str
    recipient: str
    event: str
    field: str
    text: str
    source_ids: tuple[str, ...]


@dataclass(frozen=True)
class Request:
    kind: str
    event: str
    role: str
    asked_turn: str
    previous: dict | None = None
    proposed: dict | None = None
    return_to: str | None = None
    evidence: QuestionEvidence | None = None


@dataclass(frozen=True)
class ReplyCues:
    text: str
    previous_act: str
    request: Request
    roles: tuple
    event_match: str


def polarity(text):
    if DECLINE.match(text):
        return "reject"
    if AFFIRM.match(text):
        return "accept"
    return None


def procedure(cues):
    """Conservative interpreter for the trial until a learned model qualifies."""
    answer = polarity(cues.text)
    if cues.roles and (CHANGE.search(cues.text) or answer == "accept"):
        return "supply" if cues.request.kind == "fill" and cues.request.role in cues.roles else "counter"
    if answer:
        return answer if cues.request.kind == "confirm" else "acknowledge"
    if cues.roles:
        request = cues.request
        return "supply" if request.kind == "fill" and request.role in cues.roles else "counter"
    return "other"


class Commitments:
    def __init__(self, interpreter=None):
        self.active = None
        self.suspended = {}
        self.interpreter = interpreter
        self.previous_act = "opening"
        self.decisions = []

    def suspend(self):
        if self.active and self.active.kind == "confirm":
            self.suspended[self.active.event] = self.active
            self.decisions.append({"binding": "suspended", "request": asdict(self.active)})
        self.active = None

    def ask(self, request):
        if self.active and self.active.kind == "confirm" and self.active.event != request.event:
            self.suspend()
        if request.kind == "confirm":
            self.suspended.pop(request.event, None)
        self.active = request

    def retire(self, event, roles):
        for request in (self.active, self.suspended.get(event)):
            if request and request.event == event and request.role in roles:
                if request == self.active:
                    self.active = None
                if request == self.suspended.get(event):
                    self.suspended.pop(event)
                self.decisions.append({"binding": "retired", "request": asdict(request)})

    def predict(self, cues):
        if self.interpreter is None:
            return procedure(cues), None
        return self.interpreter(cues)

    def renewed(self, request, turn_id):
        self.ask(replace(request, asked_turn=turn_id, evidence=None))
        return self.active

    def record_question(self, turn, text, source_ids):
        request = self.active
        if request and request.asked_turn == turn["event_id"]:
            evidence = QuestionEvidence(f"{request.asked_turn}:question", turn["speaker"], request.event,
                                        request.role, text, tuple(dict.fromkeys([*source_ids, turn["event_id"]])))
            self.active = replace(request, evidence=evidence)

    def finish(self, turn_id, kind):
        if self.active and self.active.asked_turn != turn_id:
            self.suspend()
        self.previous_act = kind
        trace = {"active": asdict(self.active) if self.active else None,
                 "suspended": [asdict(request) for request in self.suspended.values()],
                 "decisions": self.decisions}
        self.decisions = []
        return trace
