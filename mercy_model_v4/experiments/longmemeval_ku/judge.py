"""Pinned official LongMemEval knowledge-update judge adapter."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass

from .client import ModelIdentityError, RequestBudget

JUDGE_MODEL = "gpt-4o-2024-08-06"
_SAFE_ERROR_TOKEN = re.compile(r"[A-Za-z0-9_.:-]{1,160}")


def _safe_error_token(value: object, fallback: str = "unavailable") -> str:
    if isinstance(value, str) and _SAFE_ERROR_TOKEN.fullmatch(value):
        return value
    return fallback


def _http_failure_summary(error: urllib.error.HTTPError) -> str:
    provider_code = "unavailable"
    try:
        payload = json.loads(error.read().decode("utf-8"))
        detail = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(detail, dict):
            provider_code = _safe_error_token(detail.get("code") or detail.get("type"))
    except (OSError, UnicodeError, ValueError):
        pass

    headers = error.headers
    request_id = _safe_error_token(
        headers.get("x-request-id") if headers is not None else None
    )
    return (
        f"HTTP status={error.code} provider_code={provider_code} "
        f"request_id={request_id}"
    )


def _http_status_is_retryable(status: int) -> bool:
    return status in {408, 409, 429} or 500 <= status <= 599


def official_ku_prompt(question: str, answer: str, response: str) -> str:
    """The knowledge-update template from LongMemEval's official evaluator."""
    return (
        "I will give you a question, a correct answer, and a response from a model. "
        "Please answer yes if the response contains the correct answer. Otherwise, "
        "answer no. If the response contains some previous information along with an "
        "updated answer, the response should be considered as correct as long as the "
        "updated answer is the required answer.\n\n"
        f" Question: {question}\n\n Correct Answer: {answer}\n\n "
        f"Model Response: {response}\n\n Is the model response correct? "
        "Answer yes or no only."
    )


def official_abstention_prompt(question: str, explanation: str, response: str) -> str:
    """The abstention template selected by `_abs` in the official evaluator."""
    return (
        "I will give you an unanswerable question, an explanation, and a response "
        "from a model. Please answer yes if the model correctly identifies the "
        "question as unanswerable. The model could say that the information is "
        "incomplete, or some other information is given but the asked information "
        "is not.\n\n"
        f" Question: {question}\n\n Explanation: {explanation}\n\n "
        f"Model Response: {response}\n\n Does the model correctly identify the "
        "question as unanswerable? Answer yes or no only."
    )


def official_prompt(question_id: str, question: str, answer: str, response: str) -> str:
    if "_abs" in question_id:
        return official_abstention_prompt(question, answer, response)
    return official_ku_prompt(question, answer, response)


@dataclass(frozen=True)
class JudgeLabel:
    question_id: str
    arm: str
    model: str
    label: bool
    raw_response: str

    def to_dict(self) -> dict:
        return asdict(self)


class OfficialJudgeClient:
    def __init__(self, budget: RequestBudget, timeout: int = 120) -> None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is required for the frozen official judge")
        self.budget = budget
        self.timeout = timeout
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    def judge(self, question_id: str, arm: str, prompt: str) -> JudgeLabel:
        body = json.dumps({
            "model": JUDGE_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "n": 1,
            "temperature": 0,
            "max_tokens": 10,
        }).encode()
        last_failure = "unavailable"
        for attempt in range(3):
            self.budget.spend(retry=attempt > 0)
            request = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=body,
                headers=self.headers,
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    raw = json.loads(response.read().decode())
            except urllib.error.HTTPError as exc:
                # Preserve only the status, provider code, and request ID. The
                # raw response and credential-bearing request are never logged.
                last_failure = _http_failure_summary(exc)
                if not _http_status_is_retryable(exc.code):
                    break
                if not self.budget.retry_available:
                    break
                continue
            except OSError as exc:
                # Official evaluation's bounded transport boundary. Missing or
                # malformed judge output never becomes a negative label.
                last_failure = type(exc).__name__
                if not self.budget.retry_available:
                    break
                continue
            if not isinstance(raw, dict):
                raise TypeError("judge response must be a JSON object")
            returned_model = raw.get("model")
            if returned_model != JUDGE_MODEL:
                raise ModelIdentityError(
                    f"requested judge {JUDGE_MODEL!r}, provider returned {returned_model!r}"
                )
            choices = raw.get("choices")
            if not isinstance(choices, list) or not choices:
                raise ValueError("judge response has no choice")
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, str) or not content.strip():
                raise ValueError("judge response has no text")
            return JudgeLabel(
                question_id, arm, returned_model, "yes" in content.lower(), content.strip()
            )
        raise RuntimeError(f"judge transport failure: {last_failure}")
