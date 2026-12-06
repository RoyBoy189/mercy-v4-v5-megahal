"""Minimal local port of the v4 Partner/Ollama harness used only by E1."""

from __future__ import annotations

import json
import urllib.request
from typing import Any

OLLAMA_URL = "http://localhost:11434/api/chat"
GEMMA_SPEC = "ollama:gemma4:31b-cloud"


class Partner:
    def __init__(self, system: str, seed: int) -> None:
        self.system, self.seed = system, seed
        self.history: list[dict[str, str]] = []

    def say(self, incoming: str) -> str:
        raise NotImplementedError

    def _record(self, incoming: str, reply: str) -> None:
        self.history.extend(({"role": "user", "content": incoming}, {"role": "assistant", "content": reply}))
        self.history = self.history[-40:]


class OllamaGemmaPartner(Partner):
    """Network access occurs only in ``say`` after runner authorization checks."""

    def say(self, incoming: str) -> str:
        messages: list[dict[str, Any]] = [{"role": "system", "content": self.system}, *self.history]
        messages.append({"role": "user", "content": incoming})
        payload = {
            "model": GEMMA_SPEC.split(":", 1)[1],
            "stream": False,
            "messages": messages,
            "options": {"temperature": 0.9, "num_predict": 80, "seed": self.seed},
        }
        request = urllib.request.Request(
            OLLAMA_URL,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=180) as response:
            data = json.loads(response.read())
        if "error" in data:
            raise RuntimeError(f"ollama: {data['error']}")
        reply = str(data.get("message", {}).get("content", "")).strip()
        if not reply:
            raise RuntimeError("empty Gemma reply")
        self._record(incoming, reply)
        return reply


def make_partner(spec: str, system: str, seed: int) -> Partner:
    if spec != GEMMA_SPEC:
        raise ValueError(f"E1 permits only {GEMMA_SPEC!r}")
    return OllamaGemmaPartner(system, seed)

