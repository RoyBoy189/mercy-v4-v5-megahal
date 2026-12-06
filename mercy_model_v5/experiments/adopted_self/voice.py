"""Bounded viewpoint transduction for experiment-only self answers."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .ledger import OfferedSelfQuestion
from .schema import normalize_option


@dataclass(frozen=True, slots=True)
class VoiceResult:
    available: bool
    text: str
    reason: str
    selected_option: str


HEAD_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^.*?\bwould\s+you\s+rather\s+", re.I), "I would rather "),
    (re.compile(r"^.*?\bwould\s+you\s+prefer\s+", re.I), "I would prefer "),
    (re.compile(r"^.*?\bdo\s+you\s+prefer\s+", re.I), "I prefer "),
    (re.compile(r"^.*?\bdo\s+you\s+like\s+", re.I), "I like "),
    (re.compile(r"^.*?\bdo\s+you\s+enjoy\s+", re.I), "I enjoy "),
    (re.compile(r"^.*?\bare\s+you\s+", re.I), "I am "),
    (re.compile(r"^.*?\bwere\s+you\s+", re.I), "I was "),
    (re.compile(r"^.*?\bdo\s+you\s+have\s+", re.I), "I have "),
    (re.compile(r"^.*?\bhave\s+you\s+", re.I), "I have "),
    (re.compile(r"^.*?\bcan\s+you\s+", re.I), "I can "),
    (re.compile(r"^.*?\bdo\s+you\s+", re.I), "I "),
)


def _locate(haystack: str, needle: str) -> tuple[int, int] | None:
    match = re.search(rf"(?<!\w){re.escape(needle.strip())}(?!\w)", haystack, re.I)
    return match.span() if match else None


def voice_commitment(question: OfferedSelfQuestion, selected_option: str) -> VoiceResult:
    if not question.eligible or question.exclusion_reason != "none":
        return VoiceResult(False, "", "ineligible", selected_option)
    if len(question.options) != 2:
        return VoiceResult(False, "", "requires_exactly_two_options", selected_option)
    selected_norm = normalize_option(selected_option)
    normalized_options = tuple(normalize_option(item) for item in question.options)
    if selected_norm not in normalized_options:
        return VoiceResult(False, "", "selected_option_not_offered", selected_option)
    spans = [_locate(question.raw_question, option) for option in question.options]
    if any(span is None for span in spans):
        return VoiceResult(False, "", "option_span_not_found", selected_option)
    left_span, right_span = spans  # type: ignore[misc]
    if left_span[1] > right_span[0]:
        return VoiceResult(False, "", "overlapping_option_spans", selected_option)
    chosen_index = normalized_options.index(selected_norm)
    chosen_span = (left_span, right_span)[chosen_index]
    # A full right-hand clause gets its own head; otherwise both alternatives share the left frame.
    right_text = question.raw_question[right_span[0] : right_span[1]]
    right_clause = re.match(r"^(?:do|are|would|can|have|were)\s+you\b", right_text, re.I)
    frame_end = chosen_span[0] if chosen_index == 0 or right_clause else left_span[0]
    frame = question.raw_question[:frame_end].strip(" ,;:?!.") + " "
    if chosen_index == 1 and right_clause:
        frame = right_text[: right_text.lower().find(selected_option.lower())]
    for pattern, replacement in HEAD_RULES:
        if pattern.search(frame):
            transformed = pattern.sub(replacement, frame, count=1)
            transformed = re.sub(r"\byour\b", "my", transformed, flags=re.I)
            transformed = re.sub(r"\byours\b", "mine", transformed, flags=re.I)
            transformed = re.sub(r"\byou\b", "I", transformed, flags=re.I)
            transformed = " ".join(transformed.split())
            text = f"{transformed} {selected_option}".strip()
            text = text[0].upper() + text[1:]
            if not text.endswith((".", "!", "?")):
                text += "."
            return VoiceResult(True, text, "bounded_viewpoint", selected_option)
    return VoiceResult(False, "", "unsupported_frame", selected_option)


def preference_template(selected_option: str) -> str:
    return f"I'd go with {selected_option}."

