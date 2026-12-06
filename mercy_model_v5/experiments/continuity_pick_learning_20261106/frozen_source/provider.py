"""Explicit metered calls, strict envelopes, durable retries. Import is network-free."""
from __future__ import annotations

import base64
import copy
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from core import PICKER_PROMPT, PARTNER_PROMPT, canonical, digest, utc

ENDPOINT = "http://127.0.0.1:11434/api/chat"
MODEL = "gemma4:31b-cloud"
CAP = 150


class Suspended(RuntimeError):
    pass


class ProtocolError(ValueError):
    pass


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ProtocolError("duplicate JSON field")
        obj[key] = value
    return obj


def strict_json(text):
    if not isinstance(text, str):
        raise ProtocolError("response content is not text")
    text = text.strip()
    if text.startswith("```"):
        match = re.fullmatch(r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```", text, re.S)
        if not match:
            raise ProtocolError("not exactly one complete JSON fence")
        text = match.group(1)
    def reject(value):
        raise ProtocolError("nonfinite JSON constant")
    try:
        value = json.loads(text, object_pairs_hook=unique_object, parse_constant=reject)
    except (ValueError, TypeError) as error:
        raise ProtocolError(str(error)) from error
    if not isinstance(value, dict):
        raise ProtocolError("response is not an object")
    return value


def validate_content(text, role, allowed):
    value = strict_json(text)
    if role == "partner":
        if set(value) != {"text"} or not isinstance(value["text"], str) or not value["text"].strip():
            raise ProtocolError("partner schema")
    elif set(value) != {"pick_id"} or (value["pick_id"] is not None and
             (not isinstance(value["pick_id"], str) or value["pick_id"] not in allowed)):
        raise ProtocolError("picker schema or undisplayed ID")
    return value


def seed_for(phase, profile, session, decision, role):
    return int(digest(["pilot-seed/1", phase, profile, session, decision, role])[:8], 16) & 0x7fffffff


def partner_body(profile, profile_text, session, phase, decision, length, public):
    return body("partner", seed_for(phase, profile, session, decision, "partner"), PARTNER_PROMPT,
                {"private_profile": {"id": profile, "description": profile_text},
                 "exchange": decision, "session_exchanges": length, "conversation": public})


def picker_body(menu):
    by_id = {c["candidate_id"]: c for c in menu["candidates"]}
    options = [{"candidate_id": key, "text": by_id[key]["text"]} for key in menu["display_order"]]
    return body("picker", seed_for(menu["phase"], menu["profile"], menu["session"], menu["decision"], "picker"),
                PICKER_PROMPT, {"conversation": menu["context"], "options": options})


def reversed_body(original):
    result = copy.deepcopy(original)
    public = json.loads(result["messages"][1]["content"])
    public["options"].reverse()
    result["messages"][1]["content"] = canonical(public)
    return result


def body(role, seed, system, public):
    picker = role == "picker"
    return {"model": MODEL, "stream": False, "think": False, "format": "json", "options": {
        "temperature": 0 if picker else 0.7, "top_p": 1 if picker else 0.9,
        "top_k": 1 if picker else 40, "num_ctx": 16384,
        "num_predict": 128 if picker else 256, "seed": seed},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": canonical(public)}]}


class HTTPTransport:
    def __call__(self, payload):
        req = urllib.request.Request(ENDPOINT, data=canonical(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as response:
                return {"status": response.status, "headers": dict(response.headers), "raw": response.read()}
        except urllib.error.HTTPError as error:
            return {"status": error.code, "headers": dict(error.headers), "raw": error.read()}


class Caller:
    def __init__(self, journal, transport, *, cap=CAP, sleep=time.sleep, clock=time.time):
        self.journal, self.transport, self.cap = journal, transport, cap
        self.sleep, self.clock = sleep, clock

    def used(self):
        return len(self.journal.of_kind("attempt"))

    def suspend(self, request_id, reason):
        # A suspension is an observation, not a semantic refusal or completed logical stage.
        key = f"suspension:{request_id}:{len(self.journal.of_kind('suspension'))}"
        self.journal.append(key, "suspension", {"request_id": request_id, "reason": reason, "utc": utc()})
        raise Suspended(reason)

    def call(self, request_id, payload, role, allowed=()):
        request = {"request_id": request_id, "role": role, "body": payload, "body_sha256": digest(payload),
                   "allowed": list(allowed)}
        self.journal.append("request:" + request_id, "request", request)
        complete = self.journal.get("complete:" + request_id)
        if complete:
            return complete
        last_error = "transport failure"
        for number in range(1, 4):
            result_key = f"result:{request_id}:{number}"
            result = self.journal.get(result_key)
            started = self.journal.get(f"attempt:{request_id}:{number}")
            if number > 1 and result is None and started is None:
                prior = self.journal.get(f"result:{request_id}:{number - 1}")
                delay = (10, 30)[number - 2]
                retry_after = float(prior.get("retry_after", 0))
                not_before = float(prior["finished_unix"]) + max(delay, retry_after)
                remaining = not_before - self.clock()
                if retry_after > delay and remaining > 0:
                    self.suspend(request_id, f"service retry delay; resume after Unix {not_before}")
                if remaining > 0:
                    self.sleep(remaining)
            if result is None and started is not None:
                result = self.journal.append(result_key, "call_result", {
                    "request_id": request_id, "attempt": number, "kind": "uncertain",
                    "error": "started attempt has no durable response after interruption",
                    "finished_unix": self.clock(), "retry_after": 0})
            if result is None:
                if self.used() >= self.cap:
                    self.suspend(request_id, f"hard attempt cap {self.cap} reached")
                self.journal.append(f"attempt:{request_id}:{number}", "attempt", {
                    "request_id": request_id, "attempt": number, "global_attempt": self.used() + 1,
                    "body_sha256": digest(payload), "started_utc": utc()})
                start = time.perf_counter()
                try:
                    response = self.transport(payload)
                    headers = {k.lower(): v for k, v in response.get("headers", {}).items()}
                    retry_after = headers.get("retry-after", "0")
                    try:
                        retry_after = float(retry_after)
                    except ValueError:
                        from email.utils import parsedate_to_datetime
                        try:
                            retry_after = max(0, parsedate_to_datetime(retry_after).timestamp() - self.clock())
                        except (ValueError, TypeError, OverflowError):
                            retry_after = 0
                    import math
                    if not math.isfinite(retry_after):
                        retry_after = 0
                    result = {"request_id": request_id, "attempt": number, "kind": "http",
                              "http_status": response["status"], "headers": headers,
                              "raw_b64": base64.b64encode(response["raw"]).decode("ascii"),
                              "elapsed_seconds": time.perf_counter() - start,
                              "finished_unix": self.clock(), "retry_after": max(0, retry_after)}
                except (OSError, TimeoutError, urllib.error.URLError) as error:
                    result = {"request_id": request_id, "attempt": number, "kind": "transport_error",
                              "error": repr(error), "elapsed_seconds": time.perf_counter() - start,
                              "finished_unix": self.clock(), "retry_after": 0}
                self.journal.append(result_key, "call_result", result)
            if result["kind"] in ("transport_error", "uncertain"):
                last_error = result["error"]
                continue
            status = result["http_status"]
            raw = base64.b64decode(result["raw_b64"])
            raw_text = raw.decode("utf-8", errors="replace")
            if status in (401, 402, 403) or (status != 200 and any(
                    word in raw_text.lower() for word in ("billing", "payment", "quota", "usage limit", "credits"))):
                pause_key = f"service_pause:{request_id}:{number}"
                if self.journal.get(pause_key) is None:
                    self.journal.append(pause_key, "service_pause", {"request_id": request_id, "attempt": number})
                    self.suspend(request_id, f"authentication/billing/service limit: HTTP {status}")
                if number == 3:
                    self.suspend(request_id, "service suspended after maximum attempts for this request")
                last_error = f"HTTP {status} after service suspension"
                continue
            if status == 429 or 500 <= status <= 599:
                last_error = f"HTTP {status}"
                continue
            metadata = {}
            try:
                if status != 200:
                    raise ProtocolError(f"nonretryable HTTP {status}")
                envelope = strict_json(raw_text)
                metadata = {k: v for k, v in envelope.items() if k != "message"}
                returned = envelope.get("model")
                identity = self.journal.get("model_identity")
                if returned and identity and returned != identity["model"]:
                    self.suspend(request_id, f"observable model changed: {identity['model']} -> {returned}")
                if returned and not identity:
                    self.journal.append("model_identity", "model_identity", {"model": returned})
                if envelope.get("error"):
                    if any(s in str(envelope["error"]).lower() for s in ("billing", "quota", "auth", "credit")):
                        self.suspend(request_id, "service error: " + str(envelope["error"]))
                    raise ProtocolError(str(envelope["error"]))
                if envelope.get("done") is False:
                    raise ProtocolError("incomplete model envelope")
                value = validate_content(envelope["message"]["content"], role, allowed)
                outcome = {"request_id": request_id, "status": "valid", "value": value,
                           "metadata": metadata, "attempt": number}
            except (ValueError, TypeError, KeyError) as error:
                outcome = {"request_id": request_id, "status": "parse_failure", "error": str(error),
                           "metadata": metadata, "attempt": number}
            return self.journal.append("complete:" + request_id, "request_complete", outcome)
        return self.journal.append("complete:" + request_id, "request_complete", {
            "request_id": request_id, "status": "transport_failed", "error": last_error, "attempt": 3})


class FakeTransport:
    """Deterministic synthetic fixtures; explicitly distinguished in run identity."""
    def __call__(self, payload):
        public = json.loads(payload["messages"][1]["content"])
        if "private_profile" in public:
            value = {"text": f"My {public['private_profile']['id']} story, exchange {public['exchange']}."}
        else:
            options = sorted(public["options"], key=lambda x: x["candidate_id"])
            value = {"pick_id": options[0]["candidate_id"]}
        envelope = {"model": "synthetic_test", "done": True, "message": {"content": canonical(value)},
                    "eval_count": 10, "prompt_eval_count": 20}
        return {"status": 200, "headers": {}, "raw": canonical(envelope).encode("utf-8")}
