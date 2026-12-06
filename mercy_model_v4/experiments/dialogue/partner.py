"""The other end of the conversation — pluggable, so the model is a flag.

Credentials are read from the ENVIRONMENT only and never written to disk: this
tree may be pushed to GitHub, and a hardcoded key would leak publicly.
The local ollama daemon handles its own cloud auth, so `ollama:*` needs nothing.
"""

from __future__ import annotations

import json
import re
import os
import urllib.error
import urllib.request
from typing import List, Optional

OLLAMA_URL = "http://localhost:11434/api/chat"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENCODE_URL = "https://opencode.ai/zen/v1/chat/completions"
#: opencode.ai sits behind a WAF that 403s a request with no User-Agent. This is
#: not optional politeness -- without it every call fails with a status that
#: looks like an auth problem and sends you hunting for the wrong bug.
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


class Partner:
    """Holds its own conversation history, so it can react to Mercy's replies."""

    def __init__(self, system: str, name: str = "partner",
                 seed: "Optional[int]" = None) -> None:
        self.system = system
        self.name = name
        #: Sampling seed. Recorded and forwarded where the backend supports it;
        #: without one no run at temperature is reproducible, which made every
        #: earlier transcript a one-off.
        self.seed = seed
        self.history: List[dict] = []
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def _messages(self, incoming: Optional[str]) -> List[dict]:
        msgs = [{"role": "system", "content": self.system}] + self.history
        if incoming is not None:
            msgs.append({"role": "user", "content": incoming})
        return msgs

    def say(self, incoming: Optional[str] = None) -> str:
        raise NotImplementedError

    def _record(self, incoming: Optional[str], reply: str) -> None:
        if incoming is not None:
            self.history.append({"role": "user", "content": incoming})
        self.history.append({"role": "assistant", "content": reply})
        # keep the window modest; these are one-line turns
        self.history = self.history[-40:]


class OllamaPartner(Partner):
    """Local daemon (also proxies `*-cloud` models with its own stored auth)."""

    def __init__(self, model: str, system: str,
                 seed: "Optional[int]" = None) -> None:
        super().__init__(system, name=f"ollama:{model}", seed=seed)
        self.model = model

    def say(self, incoming: Optional[str] = None) -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "messages": self._messages(incoming),
            "options": {"temperature": 0.9, "num_predict": 80},
        }
        if self.seed is not None:
            payload["options"]["seed"] = self.seed
        req = urllib.request.Request(
            OLLAMA_URL, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.loads(r.read())
        if "error" in data:
            raise RuntimeError(f"ollama: {data['error']}")
        reply = data.get("message", {}).get("content", "").strip()
        self.prompt_tokens += data.get("prompt_eval_count", 0)
        self.completion_tokens += data.get("eval_count", 0)
        self._record(incoming, reply)
        return reply


class OpenRouterPartner(Partner):
    """Reasoning models need care: several return `content: None` because the whole
    token budget went to `reasoning`, and some leak chain-of-thought into `content`.
    Both failure modes silently poisoned earlier runs, so both are handled here."""

    def __init__(self, model: str, system: str) -> None:
        super().__init__(system, name=f"openrouter:{model}")
        self.model = model
        self.key = os.environ.get("OPENROUTER_API_KEY")
        if not self.key:
            raise RuntimeError("OPENROUTER_API_KEY is not set in the environment")

    def say(self, incoming: Optional[str] = None) -> str:
        payload = {
            "model": self.model, "messages": self._messages(incoming),
            "temperature": 0.9,
            # generous budget so a reasoning model still has room to EMIT after thinking
            "max_tokens": 700,
            "reasoning": {"effort": "low"},
        }
        req = urllib.request.Request(
            OPENROUTER_URL, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.key}"})
        with urllib.request.urlopen(req, timeout=240) as r:
            data = json.loads(r.read())
        msg = data["choices"][0]["message"]
        reply = (msg.get("content") or "").strip()      # NEVER fall back to `reasoning`
        usage = data.get("usage", {}) or {}
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)
        if not reply:
            raise RuntimeError("empty content (model spent its budget on reasoning)")
        self._record(incoming, reply)
        return reply


#: Chain-of-thought that leaked into `content`. A silent version of this poisoned an
#: earlier hold-out set (utterances like "We need to produce a short message...").
COT_LEAK = re.compile(
    r"^\s*(we need to|we should|the user (says|wants|asked)|i need to respond|"
    r"let'?s (respond|produce|answer)|okay,? so|first,? i|as an ai|"
    r"i'?m (chatgpt|an ai|a language model))", re.IGNORECASE)


def looks_like_dialogue(text: str) -> bool:
    """Reject meta-commentary so it never reaches a test set."""
    t = (text or "").strip()
    if not t or len(t.split()) > 40:
        return False
    return not COT_LEAK.search(t)


class ManualPartner(Partner):
    """You are the other end — for relaying to a chat UI by hand."""

    def __init__(self, system: str) -> None:
        super().__init__(system, name="manual")
        print("\n--- give this to the other model as its instructions ---")
        print(system)
        print("--- then paste its replies below ---\n")

    def say(self, incoming: Optional[str] = None) -> str:
        if incoming is not None:
            print(f"[mercy said] {incoming}")
        reply = input("[their reply] ").strip()
        self._record(incoming, reply)
        return reply


class OpencodePartner(Partner):
    """opencode.ai zen gateway (OpenAI-compatible).

    Exists to give E1 a partner from a DIFFERENT model family than
    gemma4:31b-cloud. E1's 48.8% clustering is measured on gemma-dominated data,
    so it cannot distinguish "parser failures cluster" from "one model's phrasing
    habits cluster". A second family is the robustness check.

    Free-tier tags measured 2026-08-19: nemotron-3-ultra-free answers cleanly;
    nemotron-3.5-lightning-free leaks chain-of-thought into `content`;
    laguna-s-2.1-free ignores the persona; hy3-free returns empty;
    deepseek-v4-flash-free and mimo-v2.5-free are quota-exhausted (HTTP 429).
    The empty-content guard below is what keeps the leaky ones from silently
    poisoning a transcript.
    """

    def __init__(self, model: str, system: str) -> None:
        super().__init__(system, name=f"opencode:{model}")
        self.model = model
        self.key = os.environ.get("OPENCODE_API_KEY")
        if not self.key:
            raise RuntimeError("OPENCODE_API_KEY is not set in the environment")

    def say(self, incoming: Optional[str] = None) -> str:
        payload = {"model": self.model, "messages": self._messages(incoming),
                   "temperature": 0.9, "max_tokens": 200}
        req = urllib.request.Request(
            OPENCODE_URL, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.key}", "User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read())
        # The gateway returns HTTP 200 with an ERROR BODY and no `choices` key
        # when the upstream provider is down -- measured 2026-08-20:
        #   {"error":{"type":"server_error","message":"Upstream request failed:
        #     [502] Upstream error from Nvidia: Service temporarily overloaded"}}
        # Without this, the caller sees KeyError: 'choices' and goes hunting for
        # a bug in its own code. A 200 is not a success here.
        if "choices" not in data:
            err = (data.get("error") or {}).get("message") or str(data)[:200]
            raise RuntimeError(f"provider returned 200 with no choices: {err}")
        msg = data["choices"][0]["message"]
        reply = (msg.get("content") or "").strip()   # never fall back to reasoning
        usage = data.get("usage", {}) or {}
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)
        if not reply:
            raise RuntimeError("empty content (model spent its budget on reasoning)")
        self._record(incoming, reply)
        return reply


def make_partner(spec: str, system: str, seed: Optional[int] = None) -> Partner:
    """spec: 'ollama:<m>' | 'openrouter:<m>' | 'opencode:<m>' | 'manual'

    `seed` is forwarded to backends that accept one (ollama) and recorded on the
    partner either way, so a transcript can say what produced it.
    """
    if spec == "manual":
        return ManualPartner(system)
    if spec.startswith("ollama:"):
        return OllamaPartner(spec.split(":", 1)[1], system, seed=seed)
    if spec.startswith("opencode:"):
        return OpencodePartner(spec.split(":", 1)[1], system)
    if spec.startswith("openrouter:"):
        return OpenRouterPartner(spec.split(":", 1)[1], system)
    raise ValueError(f"unknown partner spec: {spec!r}")
