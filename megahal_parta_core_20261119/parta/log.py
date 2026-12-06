"""The log: LineLog over the vendored EventLog (BUILD_SPEC S3.1 to S3.8, S3.12 to S3.15;
S20.1 and S20.2 row `log`).

    LineLog(path)
    LineLog.append_line(text, cls, session, turn, *, learn, answers=None, status=None,
                        provenance=None) -> Event
    LineLog.events() -> list[Event]          a fresh read from disk

S3.1   One append-only file, stored with the vendored EventLog: UTF-8, one compact JSON
       object per line, sorted keys, LF line ends, flushed and synced on every append.
S3.2   Each record has the ten fields of the vendored Event. kind is "line"; actor is
       "operator" for class seed, "partner" for partner:human and partner:llm, "system"
       for self; observed_at is float(ordinal), a logical clock. No wall time is stored.
S3.3   The payload has exactly the keys text, class, learn, answers, status.
S3.5   The line id is the event id "E%08d" of the record's zero-based place in the file.
       At most 10**8 events fit in one log.
S3.7   The allowed combinations of class, learn, answers and status.
S3.8   `answers` names an earlier partner line that no earlier self line has answered.
S3.12  Opening a log refuses a record whose event id is not that of its place, whose kind
       is not "line", whose payload keys are not the five, or that breaks S3.7 or S3.8.
S3.14  Logs are written only under the local data folder.
S3.15  Text that cannot be encoded as UTF-8 is refused at append.

Every refusal is a ValueError (S20.2 row `errors`) and is raised before anything is
written. The learning schedule of S3.9 is not here: it is Replayer.apply in `tables`.
"""

import json

from parta import paths
from parta.vendor import load as vendor_load

KIND = "line"
PAYLOAD_KEYS = ("text", "class", "learn", "answers", "status")      # S3.3
LEARN = ("now", "on_answer", "never")                               # S3.6
STATUS = ("ok", "no_voice")                                         # S3.3
ACTOR = {"seed": "operator", "partner:human": "partner",            # S3.2
         "partner:llm": "partner", "self": "system"}
ALLOWED_LEARN = {"seed": ("now",), "partner:human": ("now", "on_answer"),   # S3.7
                 "partner:llm": ("never",), "self": ("never",)}
PARTNER_CLASSES = ("partner:human", "partner:llm")                  # S3.8
PROVENANCE_KEYS = ("row", "sha256", "source")                       # S3.2
MAX_EVENTS = 10 ** 8                                                # S3.5


def line_id(ordinal):
    """The line id of the record at zero-based place `ordinal` (S3.5)."""
    return "E%08d" % ordinal


class _Lines:
    """What S3.8 needs to know of the lines so far: the class of each line id, and the
    partner lines that a self line has answered."""

    __slots__ = ("classes", "answered")

    def __init__(self):
        self.classes = {}
        self.answered = set()

    def check(self, cls, learn, answers, status):
        """Raise ValueError unless a line with these values may stand next (S3.7, S3.8)."""
        if not isinstance(cls, str) or cls not in ALLOWED_LEARN:
            raise ValueError("unknown class: %r" % (cls,))
        if not isinstance(learn, str) or learn not in LEARN:
            raise ValueError("unknown learn: %r" % (learn,))
        if learn not in ALLOWED_LEARN[cls]:
            raise ValueError("class %s cannot have learn %s (S3.7)" % (cls, learn))
        if cls != "self":
            if answers is not None or status is not None:
                raise ValueError("answers and status must be null on a %s line (S3.7)" % cls)
            return
        if not isinstance(status, str) or status not in STATUS:
            raise ValueError("a self line needs status ok or no_voice (S3.7): %r" % (status,))
        if not isinstance(answers, str) or self.classes.get(answers) not in PARTNER_CLASSES:
            raise ValueError("answers must name an earlier partner line (S3.8): %r" % (answers,))
        if answers in self.answered:
            raise ValueError("%s has been answered already (S3.8)" % answers)

    def add(self, lid, cls, answers):
        self.classes[lid] = cls
        if cls == "self":
            self.answered.add(answers)


def _checked(events):
    """The _Lines of a list of events read from a file; refuses what S3.12 names."""
    lines = _Lines()
    for ordinal, event in enumerate(events):
        if event.event_id != line_id(ordinal):
            raise ValueError("the event at place %d has the id %r, not %s (S3.12)"
                             % (ordinal, event.event_id, line_id(ordinal)))
        if event.kind != KIND:
            raise ValueError("%s: kind is %r, not %r (S3.12)" % (event.event_id, event.kind, KIND))
        payload = event.payload
        if sorted(payload) != sorted(PAYLOAD_KEYS):
            raise ValueError("%s: the payload keys are not the five of S3.3: %r"
                             % (event.event_id, sorted(payload)))
        if not isinstance(payload["text"], str):
            raise ValueError("%s: text is not a string (S3.3)" % event.event_id)
        lines.check(payload["class"], payload["learn"], payload["answers"], payload["status"])
        lines.add(event.event_id, payload["class"], payload["answers"])
    return lines


class LineLog:
    """One log file of lines. Opening an existing file checks every record (S3.12)."""

    def __init__(self, path):
        if not paths.is_under(path, paths.LOCAL_ROOT):
            raise ValueError("a log is written only under the local data folder (S3.14): %s"
                             % (path,))
        vendored = vendor_load.load("events")
        self._event_class = vendored.Event
        self._log = vendored.EventLog(path)  # reads the whole file; refuses a torn line
        self.path = self._log.path
        self._lines = _checked(list(self._log.replay()))

    def __len__(self):
        return len(self._lines.classes)

    def events(self):
        """Every event of the file, in file order: a fresh read from disk, checked as on
        opening (S3.12)."""
        events = list(self._log.replay())
        _checked(events)
        return events

    def append_line(self, text, cls, session, turn, *, learn, answers=None, status=None,
                    provenance=None):
        """Append one line and return its Event. Any input the tables of S3.2, S3.3 and
        S3.7 do not allow raises ValueError, and then nothing is written."""
        ordinal = len(self)
        if ordinal >= MAX_EVENTS:
            raise ValueError("a log holds at most 10**8 events (S3.5)")
        if not isinstance(text, str):
            raise ValueError("text must be a string (S3.3)")
        if not isinstance(session, str) or not session:
            raise ValueError("session must be a non-empty string (S3.2)")
        self._lines.check(cls, learn, answers, status)
        if provenance is None:
            provenance = {}
        if not isinstance(provenance, dict) or (
                provenance and set(provenance) != set(PROVENANCE_KEYS)):
            raise ValueError("provenance is {} or {source, sha256, row} (S3.2)")
        try:  # S3.15: a lone surrogate cannot be written as UTF-8
            json.dumps([text, session, provenance], ensure_ascii=False,
                       allow_nan=False).encode("utf-8")
        except (UnicodeError, TypeError, ValueError) as exc:
            raise ValueError("the line cannot be stored as UTF-8 JSON (S3.15)") from exc
        event = self._event_class(
            event_id=line_id(ordinal), kind=KIND, session=session, turn=turn,
            actor=ACTOR[cls], observed_at=float(ordinal),
            payload={"text": text, "class": cls, "learn": learn, "answers": answers,
                     "status": status},
            provenance=provenance, authorization=None)
        self._log.append(event)
        self._lines.add(event.event_id, cls, answers)
        return event
