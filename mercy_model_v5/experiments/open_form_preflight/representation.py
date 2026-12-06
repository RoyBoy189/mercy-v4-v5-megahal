"""Pure, experiment-local skeleton representation.

This module deliberately imports neither mercy_v4 nor mercy_v5.  The lexical and
morphological resources are data loaded by the caller from frozen, hashed files.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass

TOK = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*")
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?;])\s+|\s+[-—]\s+")

PRONOUNS = set(
    "i me my mine you your he him his she her hers it its we us our they them their "
    "i'm i've i'd i'll im ive you're we're they're he's she's it's".split()
)
DETS = set("a an the my your his her our their this that these those some another every any".split())
OBJ_NEXT = DETS | set("to in on at with me him them it us out up off down away back over".split())

QUESTION_INITIAL = {
    "am", "are", "can", "could", "did", "do", "does", "had", "has", "have",
    "how", "is", "may", "might", "should", "was", "were", "what", "when",
    "where", "which", "who", "why", "will", "would",
}
NEGATION = {"no", "not", "never"}
HYPOTHETICAL = {"if", "would"}
MERCY_ADDRESS = {"you", "your", "you're", "youre"}


def tokens(text: str) -> list[str]:
    """Reproduce the pinned things-first tokenizer, including possessive splitting."""
    out: list[str] = []
    for token in TOK.findall(text.lower()):
        if token.endswith("'s") and len(token) > 2:
            out.extend((token[:-2], "'s"))
        else:
            out.append(token)
    return out


def sentences(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE_BOUNDARY.split(text) if part.strip()]


@dataclass(frozen=True)
class FillerSpan:
    slot: int
    start: int
    end: int
    surface: str
    tokens: tuple[str, ...]
    lemmas: tuple[str, ...]
    morphology: tuple[str, ...]


@dataclass(frozen=True)
class ClauseInstance:
    source_id: str
    partner: str
    session: str
    turn: str
    time: str
    arm: str
    surface: str
    tokens: tuple[str, ...]
    skeleton: tuple[str, ...]
    fillers: tuple[FillerSpan, ...]
    eligibility_tags: tuple[str, ...]
    eligible: bool

    def json(self) -> dict[str, object]:
        return asdict(self)


class Morphology:
    """The minimal pure behavior copied from the pinned v4 experiment prototype."""

    def __init__(self, word_features: Mapping[str, str], frames: Mapping[str, object]):
        self.word_features = word_features
        self.verbs = frames["verbs"]
        self.irregular = frames["irregular"]

    def word_code(self, token: str) -> str | None:
        if token in self.word_features:
            return self.word_features[token]
        candidates = (token[:-1], token[:-2]) if token.endswith("s") else ()
        for candidate in candidates:
            if candidate in self.word_features:
                return self.word_features[candidate]
        return None

    def verb_lemma(self, word: str) -> str | None:
        if word in self.irregular:
            return self.irregular[word]
        candidates = (
            word,
            word[:-1],
            word[:-2],
            word[:-3],
            word[:-2] + "e",
            word[:-3] + "e",
        )
        for candidate in candidates:
            if candidate and candidate in self.verbs:
                return candidate
        for suffix in ("ies", "ied"):
            if word.endswith(suffix) and word[:-3] + "y" in self.verbs:
                return word[:-3] + "y"
        return None

    def verbish(self, token: str, previous: str | None, following: str | None) -> bool:
        if previous in DETS:
            return False
        if token in self.irregular:
            return True
        lemma = self.verb_lemma(token)
        if lemma is None or token == lemma:
            return False
        if token.endswith(("ed", "ing")):
            return True
        return token.endswith("s") and (
            previous in PRONOUNS or previous is None or following in OBJ_NEXT
        )

    def lemma(self, token: str) -> str:
        return self.verb_lemma(token) or token

    def label(self, token: str, previous: str | None, following: str | None) -> str:
        if self.verbish(token, previous, following):
            return "inflected_verb"
        code = self.word_code(token)
        return code or "unknown"


def eligibility_tags(text: str, token_list: Sequence[str]) -> tuple[str, ...]:
    stripped = text.strip()
    tags: list[str] = []
    if stripped.startswith("[") and stripped.endswith("]"):
        tags.append("stage_direction")
    if stripped.endswith("?") or (token_list and token_list[0] in QUESTION_INITIAL):
        tags.append("question")
    if any(token in NEGATION or token.endswith("n't") for token in token_list):
        tags.append("negated")
    if any(token in HYPOTHETICAL for token in token_list):
        tags.append("hypothetical")
    if token_list and token_list[0] in MERCY_ADDRESS:
        tags.append("mercy_addressed")
    return tuple(tags)


def _groups(
    token_list: Sequence[str], arm: str, closed: set[str], morphology: Morphology
) -> list[tuple[bool, int, int]]:
    """Return (is_filler, start, end) groups over the token sequence."""
    groups: list[tuple[bool, int, int]] = []
    i = 0
    while i < len(token_list):
        if token_list[i] in closed:
            groups.append((False, i, i + 1))
            i += 1
            continue
        if arm == "TOKEN":
            groups.append((True, i, i + 1))
            i += 1
            continue
        j = i
        while j < len(token_list) and token_list[j] not in closed:
            j += 1
        if arm == "RUN":
            groups.append((True, i, j))
        elif arm == "MORPH":
            start = i
            for k in range(i, j):
                previous = token_list[k - 1] if k else None
                following = token_list[k + 1] if k + 1 < len(token_list) else None
                if morphology.verbish(token_list[k], previous, following):
                    if start < k:
                        groups.append((True, start, k))
                    groups.append((True, k, k + 1))
                    start = k + 1
            if start < j:
                groups.append((True, start, j))
        else:
            raise ValueError(f"unknown arm: {arm}")
        i = j
    return groups


def skeletonize_clause(
    text: str,
    arm: str,
    *,
    closed: set[str],
    morphology: Morphology,
    source_id: str = "synthetic",
    partner: str = "unknown",
    session: str = "unknown",
    turn: str = "0",
    time: str = "0",
) -> ClauseInstance:
    token_list = tokens(text)
    skeleton: list[str] = []
    fillers: list[FillerSpan] = []
    for is_filler, start, end in _groups(token_list, arm, closed, morphology):
        part = token_list[start:end]
        if not is_filler:
            skeleton.extend(part)
            continue
        slot = len(fillers) + 1
        skeleton.append(f"_{slot}")
        lemmas = tuple(morphology.lemma(token) for token in part)
        labels = tuple(
            morphology.label(
                token,
                token_list[k - 1] if k else None,
                token_list[k + 1] if k + 1 < len(token_list) else None,
            )
            for k, token in enumerate(token_list[start:end], start=start)
        )
        fillers.append(
            FillerSpan(slot, start, end, " ".join(part), tuple(part), lemmas, labels)
        )
    tags = eligibility_tags(text, token_list)
    return ClauseInstance(
        source_id=source_id,
        partner=partner,
        session=session,
        turn=turn,
        time=time,
        arm=arm,
        surface=text,
        tokens=tuple(token_list),
        skeleton=tuple(skeleton),
        fillers=tuple(fillers),
        eligibility_tags=tags,
        eligible=not tags,
    )


def skeletonize(
    text: str,
    arm: str,
    *,
    closed: set[str],
    morphology: Morphology,
    source_id: str = "synthetic",
    partner: str = "unknown",
    session: str = "unknown",
    turn: str = "0",
    time: str = "0",
) -> list[ClauseInstance]:
    return [
        skeletonize_clause(
            sentence,
            arm,
            closed=closed,
            morphology=morphology,
            source_id=f"{source_id}#{index}",
            partner=partner,
            session=session,
            turn=turn,
            time=time,
        )
        for index, sentence in enumerate(sentences(text))
    ]


def reconstruct(instance: ClauseInstance) -> tuple[str, ...]:
    by_slot = {f"_{filler.slot}": filler.tokens for filler in instance.fillers}
    result: list[str] = []
    for part in instance.skeleton:
        result.extend(by_slot.get(part, (part,)))
    return tuple(result)


def exact_object_slot(instance: ClauseInstance, answer: str) -> FillerSpan | None:
    wanted = tuple(tokens(answer))
    hits = [filler for filler in instance.fillers if filler.tokens == wanted]
    return hits[0] if len(hits) == 1 else None


def slot_context(instance: ClauseInstance, slot: int) -> tuple[str | None, str | None]:
    marker = f"_{slot}"
    index = instance.skeleton.index(marker)
    left = next((x for x in reversed(instance.skeleton[:index]) if not x.startswith("_")), None)
    right = next((x for x in instance.skeleton[index + 1 :] if not x.startswith("_")), None)
    return left, right


def aligned_replacement(
    target: ClauseInstance,
    reply: ClauseInstance,
    old_value: str | None = None,
    new_value: str | None = None,
) -> tuple[FillerSpan, FillerSpan] | None:
    old_fillers: Iterable[FillerSpan] = target.fillers
    new_fillers: Iterable[FillerSpan] = reply.fillers
    if old_value is not None:
        match = exact_object_slot(target, old_value)
        old_fillers = (match,) if match else ()
    if new_value is not None:
        match = exact_object_slot(reply, new_value)
        new_fillers = (match,) if match else ()
    candidates: list[tuple[FillerSpan, FillerSpan]] = []
    for old in old_fillers:
        old_context = slot_context(target, old.slot)
        for new in new_fillers:
            new_context = slot_context(reply, new.slot)
            shares_anchor = any(
                a is not None and a == b for a, b in zip(old_context, new_context, strict=True)
            )
            if shares_anchor and old.tokens != new.tokens:
                candidates.append((old, new))
    return candidates[0] if len(candidates) == 1 else None


@dataclass(frozen=True)
class CorrectionResult:
    verdict: str
    old_value: str | None
    new_value: str | None
    reason: str


def detect_correction(
    target: str,
    reply: str,
    arm: str,
    *,
    closed: set[str],
    morphology: Morphology,
) -> CorrectionResult:
    targets = skeletonize(target, arm, closed=closed, morphology=morphology)
    replies = skeletonize(reply, arm, closed=closed, morphology=morphology)
    if not targets or not replies:
        return CorrectionResult("unresolved", None, None, "missing_voiced_clause")
    candidates: list[tuple[FillerSpan, FillerSpan]] = []
    for target_instance in targets:
        for reply_instance in replies:
            replacement = aligned_replacement(target_instance, reply_instance)
            if replacement is not None:
                candidates.append(replacement)
    if len(candidates) == 1:
        old, new = candidates[0]
        return CorrectionResult("correction", old.surface, new.surface, "one_aligned_filler_changed")
    reply_tokens = tokens(reply)
    if any(token in NEGATION or token.endswith("n't") for token in reply_tokens):
        aligned_repeated_slot = False
        for target_instance in targets:
            for reply_instance in replies:
                for old in target_instance.fillers:
                    for new in reply_instance.fillers:
                        old_context = slot_context(target_instance, old.slot)
                        new_context = slot_context(reply_instance, new.slot)
                        shares_anchor = any(
                            a is not None and a == b
                            for a, b in zip(old_context, new_context, strict=True)
                        )
                        if shares_anchor and old.tokens == new.tokens:
                            aligned_repeated_slot = True
        if aligned_repeated_slot:
            return CorrectionResult("correction", None, None, "explicit_negation_of_aligned_slot")
    return CorrectionResult("unresolved", None, None, "no_unique_aligned_replacement")
