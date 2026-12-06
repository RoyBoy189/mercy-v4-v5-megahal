"""Bounded stdlib clients used only by the explicitly authorized cloud run."""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass

from experiments.boundary_judge.ollama_telemetry import (
    GenerationTelemetry,
    build_generate_payload,
    parse_generation_response,
)


class RequestBudgetExhausted(RuntimeError):
    pass


class ModelIdentityError(RuntimeError):
    pass


class TransportFailure(RuntimeError):
    pass


OLLAMA_DIRECT_TRANSPORT = "ollama_direct_cloud_v1"
OLLAMA_DESKTOP_TRANSPORT = "ollama_desktop_proxy_v1"
OLLAMA_DESKTOP_HOST = "http://localhost:11434"
DESKTOP_MODEL_ALIASES = {
    "gemma4:31b-cloud": frozenset({"gemma4:31b"}),
}


@dataclass
class RequestBudget:
    max_requests: int = 624
    max_retries: int = 12
    requests: int = 0
    retries: int = 0

    def spend(self, *, retry: bool) -> None:
        if self.requests >= self.max_requests:
            raise RequestBudgetExhausted("total request budget exhausted")
        if retry and self.retries >= self.max_retries:
            raise RequestBudgetExhausted("retry request budget exhausted")
        self.requests += 1
        if retry:
            self.retries += 1

    @property
    def retry_available(self) -> bool:
        return self.retries < self.max_retries and self.requests < self.max_requests


class OllamaCloudClient:
    """Ollama generate client with exact identity checks and bounded retries."""

    def __init__(
        self,
        budget: RequestBudget,
        *,
        host: str | None = None,
        timeout: int = 600,
        use_environment_auth: bool = True,
        model_aliases: dict[str, frozenset[str]] | None = None,
    ) -> None:
        api_key = None
        if use_environment_auth:
            api_key = os.environ.get("OLLAMA_API_KEY") or os.environ.get(
                "OLLAMA_API_TOKEN"
            )
        self.host = (host or ("https://ollama.com" if api_key else "http://localhost:11434")).rstrip("/")
        self.timeout = timeout
        self.budget = budget
        self.model_aliases = model_aliases or {}
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"

    def generate(
        self,
        model: str,
        prompt: str,
        *,
        temperature: float,
        max_tokens: int,
        seed: int,
        top_logprobs: int = 5,
    ) -> GenerationTelemetry:
        payload = build_generate_payload(
            model,
            prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            top_logprobs=top_logprobs,
            seed=seed,
        )
        body = json.dumps(payload).encode()
        last_error: Exception | None = None
        for attempt in range(3):
            self.budget.spend(retry=attempt > 0)
            request = urllib.request.Request(
                self.host + "/api/generate",
                data=body,
                headers=self.headers,
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    raw = json.loads(response.read().decode())
            except OSError as exc:
                # This is the experiment's network failure boundary. Only
                # transport failures retry; parser/model failures are frozen.
                last_error = exc
                if not self.budget.retry_available:
                    break
                continue
            if not isinstance(raw, dict):
                raise TypeError("Ollama response must be a JSON object")
            telemetry = parse_generation_response(raw, model)
            accepted_aliases = self.model_aliases.get(model, frozenset())
            if telemetry.model != model and telemetry.model not in accepted_aliases:
                raise ModelIdentityError(
                    f"requested model {model!r}, provider returned {telemetry.model!r}"
                )
            return telemetry
        raise TransportFailure(f"generation transport failure: {type(last_error).__name__}")


def require_cloud_authorization(authorized: bool) -> None:
    if not authorized:
        raise PermissionError(
            "cloud calls require the explicit --authorize-cloud flag after researcher approval"
        )


def require_cloud_credentials() -> None:
    missing = []
    if not (os.environ.get("OLLAMA_API_KEY") or os.environ.get("OLLAMA_API_TOKEN")):
        missing.append("OLLAMA_API_KEY or OLLAMA_API_TOKEN")
    if not os.environ.get("OPENAI_API_KEY"):
        missing.append("OPENAI_API_KEY")
    if missing:
        raise RuntimeError("missing cloud credentials: " + ", ".join(missing))


def require_ollama_cloud_credentials() -> None:
    if not (os.environ.get("OLLAMA_API_KEY") or os.environ.get("OLLAMA_API_TOKEN")):
        raise RuntimeError(
            "missing cloud credentials: OLLAMA_API_KEY or OLLAMA_API_TOKEN"
        )


def validate_ollama_transport(transport: str) -> None:
    if transport not in {OLLAMA_DIRECT_TRANSPORT, OLLAMA_DESKTOP_TRANSPORT}:
        raise ValueError(f"unsupported Ollama transport: {transport}")


def build_ollama_client(
    budget: RequestBudget,
    *,
    transport: str,
) -> OllamaCloudClient:
    """Build the frozen direct or signed-in Desktop transport."""
    validate_ollama_transport(transport)
    if transport == OLLAMA_DESKTOP_TRANSPORT:
        return OllamaCloudClient(
            budget,
            host=OLLAMA_DESKTOP_HOST,
            use_environment_auth=False,
            model_aliases=DESKTOP_MODEL_ALIASES,
        )
    return OllamaCloudClient(budget)


def model_identity_match(
    requested: str,
    observed: str,
    *,
    transport: str,
) -> str | None:
    """Return the frozen identity match kind, or None when disallowed."""
    validate_ollama_transport(transport)
    if observed == requested:
        return "exact"
    if (
        transport == OLLAMA_DESKTOP_TRANSPORT
        and observed in DESKTOP_MODEL_ALIASES.get(requested, frozenset())
    ):
        return "desktop_alias"
    return None


def accepted_model_identities(
    requested: str,
    *,
    transport: str,
) -> tuple[str, ...]:
    """Return the complete frozen identity allowlist for an artifact."""
    validate_ollama_transport(transport)
    accepted = {requested}
    if transport == OLLAMA_DESKTOP_TRANSPORT:
        accepted.update(DESKTOP_MODEL_ALIASES.get(requested, frozenset()))
    return tuple(sorted(accepted))
