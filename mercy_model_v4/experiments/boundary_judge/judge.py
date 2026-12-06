"""Judge spec v1 (frozen: BOUNDARY_JUDGE_REGISTRY_v1).

Prompt template, verdict schema, fail-closed parsing, and the deterministic
structural audit. The model call wraps paraphrase._ollama_generate so retry
and timeout behaviour matches the already-proven cloud path.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.parser.paraphrase import _ollama_generate  # noqa: E402
from mercy_v4 import perception as P                    # noqa: E402

PROMPT_VERSION = "v1"
MODEL_PRIMARY = "gpt-oss:20b-cloud"
MODEL_FALLBACK = "gemma4:31b-cloud"

PROMPT_VERSION_V2 = "v2"

SYSTEM_V2 = """You adjudicate memory links for an agent's long-term memory. You will see
one user utterance, candidate value fragments extracted from it, and memory
slots already anchored by parsed turns of the same session.

A KEY is a durable attribute ("favorite movie", "hometown", "allergy") --
a category a person could update over time. A VALUE is what fills the
attribute ("The Matrix"). Keys are never titles, names, entities, or the
value itself.

Decide for THIS utterance:
  LINK - it expresses the same fact as one anchored slot. Return the slot
         index and value_span: the exact substring of TEXT carrying the
         value.
  MINT - it carries a NEW durable attribute not among the anchors. Return
         key_name: a short category noun phrase (NOT a title, name, or
         entity), and value_span: the exact substring of TEXT carrying
         the value.
  UNRESOLVABLE - nothing durable or no defensible link.

Reply with ONE line of JSON and nothing else:
{"decision":"link","slot":<int>,"value_span":"<verbatim substring>"}
{"decision":"mint","key_name":"<attribute>","value_span":"<verbatim substring>"}
{"decision":"unresolvable"}
The value_span MUST appear word-for-word inside TEXT. Never invent values.
When torn between LINK and UNRESOLVABLE, choose UNRESOLVABLE."""

SYSTEM_V1 = """You adjudicate memory links for an agent's long-term memory. You will see
one user utterance, the candidate value fragments extracted from it, and
the memory slots already anchored by parsed turns of the same session.
Decide for THIS utterance:
  LINK   - the utterance expresses the same fact as one anchored slot;
           return that slot's index.
  MINT   - the utterance carries a NEW durable key not among the anchors;
           return the key name exactly as a short noun phrase from the text.
  UNRESOLVABLE - nothing durable or no defensible link.
Reply with ONE line of JSON and nothing else:
{"decision":"link","slot":<int>} | {"decision":"mint","key_name":"<np>"} |
{"decision":"unresolvable"}
Never invent values. When torn between LINK and UNRESOLVABLE, choose
UNRESOLVABLE."""

STOPWORDS = {"the", "a", "an", "of", "my", "is", "was", "and", "or", "to",
             "for", "in", "on", "at"}


def build_user_prompt(text: str, spans: list[str],
                      anchors: list[dict]) -> str:
    if anchors:
        anchor_lines = "\n".join(
            f"[{i}] {a['key']} = {', '.join(sorted(a['values']))}"
            for i, a in enumerate(anchors))
    else:
        anchor_lines = "(none)"
    return (f"TEXT: {text}\n"
            f"FRAGMENTS: {spans}\n"
            f"ANCHORED SLOTS:\n{anchor_lines}\n"
            "VERDICT:")


def call_judge(text: str, spans: list[str], anchors: list[dict],
               model: str = MODEL_PRIMARY,
               host: str = "http://localhost:11434") -> tuple[dict, str]:
    """Returns (verdict_dict, raw_text). Never raises on model misbehaviour:
    every failure mode degrades to unresolvable (fail-closed)."""
    prompt = SYSTEM_V1 + "\n\n" + build_user_prompt(text, spans, anchors)
    raw = _ollama_generate(model, prompt, host=host, temperature=0.0)
    return parse_verdict(raw), raw


def parse_verdict(raw: str) -> dict:
    try:
        start = raw.index("{")
        end = raw.rindex("}") + 1
        obj = json.loads(raw[start:end])
        decision = obj.get("decision")
        if decision == "link":
            slot = obj.get("slot")
            if isinstance(slot, int):
                return {"decision": "link", "slot": slot}
        elif decision == "mint":
            name = obj.get("key_name")
            if isinstance(name, str) and name.strip():
                return {"decision": "mint", "key_name": name.strip()}
        elif decision == "unresolvable":
            return {"decision": "unresolvable"}
    except (ValueError, json.JSONDecodeError):
        pass
    return {"decision": "unresolvable"}  # fail-closed


def structural_audit(verdict: dict, n_anchors: int,
                     key_name: str | None = None) -> dict:
    """Registry §Structural audit. Returns the effective verdict."""
    d = verdict.get("decision")
    if d == "link":
        if not (0 <= verdict.get("slot", -1) < n_anchors):
            return {"decision": "unresolvable"}
        return verdict
    if d == "mint":
        words = [w for w in (key_name or "").lower().split()
                 if w not in STOPWORDS]
        if not (1 <= len((key_name or "").split()) <= 4 and words):
            return {"decision": "unresolvable"}
        return verdict
    return {"decision": "unresolvable"}


# --------------------------------------------------------------------- v2

def call_judge_v2(text: str, spans: list[str], anchors: list[dict],
                  model: str = MODEL_PRIMARY,
                  host: str = "http://localhost:11434") -> tuple[dict, str]:
    """Prompt-v2 judging with dual extraction. Fail-closed like v1."""
    prompt = SYSTEM_V2 + "\n\n" + build_user_prompt(text, spans, anchors)
    raw = _ollama_generate(model, prompt, host=host, temperature=0.0)
    return parse_verdict_v2(raw, text=text, n_anchors=len(anchors)), raw


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def parse_verdict_v2(raw: str, text: str | None = None,
                     n_anchors: int = 0) -> dict:
    """Schema v2 with structural audit v2 folded in (registry v2):
      LINK  slot valid AND value_span substring-of-text (normalized)
      MINT  key_name 1-4 words with a content word AND
            canonical(key_name) != canonical(value_span)
            AND value_span substring check
    Any failure -> unresolvable."""
    try:
        start = raw.index("{")
        end = raw.rindex("}") + 1
        obj = json.loads(raw[start:end])
        decision = obj.get("decision")
        span = obj.get("value_span")
        span_ok = (isinstance(span, str) and bool(_norm(span))
                   and text is not None and _norm(span) in _norm(text))
        if decision == "link":
            slot = obj.get("slot")
            if isinstance(slot, int) and 0 <= slot < n_anchors \
                    and isinstance(span, str) and span_ok:
                return {"decision": "link", "slot": slot,
                        "value_span": span}
        elif decision == "mint":
            name = obj.get("key_name")
            if isinstance(name, str) and isinstance(span, str) and span_ok:
                words = name.strip().split()
                content = [w for w in name.lower().split()
                           if w not in STOPWORDS]
                key_is_value = P.canonical_key(name) == P.canonical_key(span)
                if not (1 <= len(words) <= 4 and content and not key_is_value):
                    return {"decision": "unresolvable"}
                return {"decision": "mint", "key_name": name.strip(),
                        "value_span": span}
        elif decision == "unresolvable":
            return {"decision": "unresolvable"}
    except (ValueError, json.JSONDecodeError):
        pass
    return {"decision": "unresolvable"}


# ----------------------------------------------------------------- explanation

EXPLAIN_SYSTEM_V2 = """You are auditing your own earlier memory adjudication.
You previously processed an utterance and decided where its information
belonged. Below you will see (1) the utterance and your original verdict,
and (2) the current contents of the memory key your output would have
landed on -- including rival values other statements already placed there.

Explain, in 2-4 sentences: why you chose that key; whether your choice
still holds given what the key already contains; and if it does not hold,
what went wrong in your reading. Be concrete and honest. Do not propose
edits -- this ledger records explanations only."""


def build_explain_prompt(item: dict, slot_contents: dict) -> str:
    verdict_line = json.dumps(item["verdict"])
    contents = "; ".join(f"{v} (mass {m:.2f})"
                         for v, m in sorted(slot_contents.items(),
                                            key=lambda kv: -kv[1])) or "(empty)"
    return (f"UTTERANCE: {item['text']}\n"
            f"YOUR VERDICT: {verdict_line}\n"
            f"FRAGMENTS YOU SAW: {item.get('spans', [])}\n"
            f"THE KEY NOW CONTAINS: {contents}\n"
            "EXPLANATION:")


def call_explain_v2(item: dict, slot_contents: dict,
                    model: str = MODEL_PRIMARY,
                    host: str = "http://localhost:11434") -> tuple[str, str]:
    prompt = EXPLAIN_SYSTEM_V2 + "\n\n" + build_explain_prompt(
        item, slot_contents)
    raw = _ollama_generate(model, prompt, host=host, temperature=0.0)
    text = (raw or "").strip()
    if not text:
        text = "[no explanation produced]"
    return text, raw
