"""Bounded, attributable language evidence. Suggestions are questions, never writes.

Legacy cue beliefs are deliberately not imported: they have no speaker or source
history. Scores use NAL evidence arithmetic and are rankings, not probabilities.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field

from .cues import cue_words
from .truth import positive_evidence


def normal(text: str) -> str:
    return " ".join(re.findall(r"[\w']+", text.casefold()))


def identity(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()[:24]


def source_span(text: str, value: str) -> tuple[int, int] | None:
    """Whole token sequence, with offsets into the original utterance."""
    tokens = list(re.finditer(r"[\w']+", text))
    wanted = normal(value).split()
    if not wanted:
        return None
    for i in range(len(tokens) - len(wanted) + 1):
        group = tokens[i:i + len(wanted)]
        if [t.group().casefold() for t in group] == wanted:
            return group[0].start(), group[-1].end()
    return None


@dataclass(frozen=True)
class SourceContext:
    event_id: str
    speaker: str
    subject: str
    text: str
    span: tuple[int, int]


@dataclass
class UnresolvedItem:
    item_id: str
    speaker: str
    subject: str
    value: str
    contexts: list[SourceContext] = field(default_factory=list)


@dataclass
class BindingExample:
    example_id: str
    source: SourceContext
    key: str
    value: str
    binding_event_id: str
    binding_id: str
    question_id: str
    valid: bool = True
    retraction_ref: str | None = None


@dataclass(frozen=True)
class CueSuggestion:
    key: str
    ranking_score: float
    supporting_example_ids: tuple[str, ...]
    cues: tuple[str, ...]


@dataclass
class LearningState:
    unresolved_limit: int = 128
    contexts_per_item: int = 4
    examples_limit: int = 512
    unresolved: list[UnresolvedItem] = field(default_factory=list)
    examples: list[BindingExample] = field(default_factory=list)

    def __post_init__(self):
        for limit in (self.unresolved_limit, self.contexts_per_item, self.examples_limit):
            if type(limit) is not int or limit < 0:
                raise ValueError("learning limits must be nonnegative integers")

    def remember(self, speaker: str, subject: str, text: str, value: str,
                 event_id: str) -> SourceContext | None:
        span = source_span(text, value)
        if span is None:
            return None
        context = SourceContext(event_id, speaker, subject, text, span)
        iid = identity(speaker, subject, normal(value))
        item = next((x for x in self.unresolved if x.item_id == iid), None)
        if item is None:
            item = UnresolvedItem(iid, speaker, subject, value)
            self.unresolved.append(item)
        if not any(normal(x.text) == normal(text) for x in item.contexts):
            item.contexts.append(context)
        item.contexts[:] = item.contexts[-self.contexts_per_item:] if self.contexts_per_item else []
        self.unresolved[:] = self.unresolved[-self.unresolved_limit:] if self.unresolved_limit else []
        return context

    def seen(self, speaker: str, subject: str) -> dict:
        return {x.value: {normal(c.text) for c in x.contexts}
                for x in self.unresolved if x.speaker == speaker and x.subject == subject}

    def resolve(self, source: SourceContext, key: str, value: str,
                binding_event_id: str, binding_id: str, question_id: str) -> BindingExample | None:
        # One answer resolves ONE source. Other observations are not independent labels.
        eid = identity(source.speaker, source.subject, normal(source.text),
                       normal(value), key)
        if any(e.example_id == eid for e in self.examples):
            return None
        example = BindingExample(eid, source, key, value, binding_event_id, binding_id,
                                 question_id)
        if self.examples_limit:
            self.examples.append(example)
            self.examples[:] = self.examples[-self.examples_limit:]
        self.unresolved[:] = [x for x in self.unresolved if x.item_id !=
                              identity(source.speaker, source.subject, normal(value))]
        return example if self.examples_limit else None

    def invalidate_binding(self, binding_id: str, reference: str) -> list[str]:
        changed = []
        for e in self.examples:
            if e.valid and e.binding_id == binding_id:
                e.valid = False
                e.retraction_ref = reference
                changed.append(e.example_id)
        return changed

    def suggest(self, speaker: str, subject: str, text: str, span: str = "") -> CueSuggestion | None:
        requested = set(cue_words(text, span))
        groups = defaultdict(list)
        for e in self.examples:
            if not e.valid or e.source.speaker != speaker or e.source.subject != subject:
                continue
            for cue in requested.intersection(cue_words(e.source.text, e.value + " " + e.key)):
                groups[cue, e.key].append(e)
        scores, support, used = defaultdict(float), defaultdict(set), defaultdict(set)
        for (cue, key), examples in groups.items():
            count = len({normal(e.source.text) for e in examples})
            if count < 2:
                continue
            scores[key] += positive_evidence(float(count)).expectation() - 0.5
            support[key].update(e.example_id for e in examples)
            used[key].add(cue)
        if not scores:
            return None
        ranked = sorted(scores, key=lambda k: (-scores[k], k))
        if len(ranked) > 1 and abs(scores[ranked[0]] - scores[ranked[1]]) < 1e-12:
            return None
        key = ranked[0]
        return CueSuggestion(key, scores[key], tuple(sorted(support[key])), tuple(sorted(used[key])))

    def to_dict(self) -> dict:
        return {"version": 1, **asdict(self)}

    @classmethod
    def from_dict(cls, data: dict) -> LearningState:
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError("unsupported learning section")
        state = cls(**{k: data[k] for k in ("unresolved_limit", "contexts_per_item", "examples_limit")})
        def context(d):
            result = SourceContext(**{**d, "span": tuple(d["span"])})
            if (not all(isinstance(getattr(result, k), str) for k in
                        ("event_id", "speaker", "subject", "text")) or
                    len(result.span) != 2 or not all(type(v) is int for v in result.span) or
                    not 0 <= result.span[0] < result.span[1] <= len(result.text)):
                raise ValueError("invalid learning source")
            return result
        for d in data["unresolved"]:
            item = UnresolvedItem(**{**d, "contexts": [context(c) for c in d["contexts"]]})
            if not all(isinstance(getattr(item, k), str) for k in ("item_id", "speaker", "subject", "value")):
                raise ValueError("invalid unresolved item")
            if any(c.speaker != item.speaker or c.subject != item.subject for c in item.contexts):
                raise ValueError("inconsistent unresolved ownership")
            if len(item.contexts) > state.contexts_per_item:
                raise ValueError("learning context limit exceeded")
            state.unresolved.append(item)
        for d in data["examples"]:
            e = BindingExample(**{**d, "source": context(d["source"])})
            if type(e.valid) is not bool or not all(isinstance(getattr(e, k), str) for k in
                    ("example_id", "key", "value", "binding_event_id", "binding_id", "question_id")):
                raise ValueError("invalid learning example")
            if e.retraction_ref is not None and not isinstance(e.retraction_ref, str):
                raise ValueError("invalid retraction reference")
            state.examples.append(e)
        if len(state.unresolved) > state.unresolved_limit or len(state.examples) > state.examples_limit:
            raise ValueError("learning storage limit exceeded")
        if (len({e.example_id for e in state.examples}) != len(state.examples) or
                len({x.item_id for x in state.unresolved}) != len(state.unresolved)):
            raise ValueError("duplicate learning record identity")
        return state
