"""Explicit conduct directives, separate from factual and language evidence."""
from dataclasses import asdict, dataclass, field

BEHAVIORS = frozenset(('asking', 'explaining', 'repeating', 'talking'))


@dataclass(frozen=True)
class Preference:
    speaker: str
    behavior: str
    direction: str
    source_text: str
    event_id: str


@dataclass
class PolicyState:
    limit: int = 128
    records: list[Preference] = field(default_factory=list)

    def __post_init__(self):
        if type(self.limit) is not int or self.limit < 0:
            raise ValueError('policy limit must be a nonnegative integer')

    def get(self, speaker: str, behavior: str):
        return next((p.direction for p in self.records
                     if p.speaker == speaker and p.behavior == behavior), None)

    def set(self, speaker: str, behavior: str, direction: str, source_text: str, event_id: str):
        if behavior not in BEHAVIORS or direction not in ('less', 'more'):
            raise ValueError('unsupported conduct directive')
        record = Preference(speaker, behavior, direction, source_text, event_id)
        self.records[:] = [p for p in self.records if (p.speaker, p.behavior) != (speaker, behavior)]
        if self.limit:
            self.records.append(record)
            self.records[:] = self.records[-self.limit:]
        return record

    def to_dict(self):
        return {'version': 1, 'limit': self.limit, 'records': [asdict(p) for p in self.records]}

    def clear(self, speaker: str, behavior: str):
        self.records[:] = [p for p in self.records if (p.speaker, p.behavior) != (speaker, behavior)]

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get('version') != 1:
            raise ValueError('unsupported policy section')
        state = cls(limit=data['limit'])
        identities = set()
        for row in data['records']:
            p = Preference(**row)
            if (not all(isinstance(v, str) for v in asdict(p).values()) or
                    not p.speaker.startswith('user:') or p.behavior not in BEHAVIORS or
                    p.direction not in ('less', 'more')):
                raise ValueError('invalid policy record')
            if (p.speaker, p.behavior) in identities:
                raise ValueError('duplicate current preference')
            identities.add((p.speaker, p.behavior))
            state.records.append(p)
        if len(state.records) > state.limit:
            raise ValueError('policy limit exceeded')
        return state
