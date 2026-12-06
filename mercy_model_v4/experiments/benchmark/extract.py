"""Offline LLM extractor: LongMemEval turns -> cached ops.

One generation per question (all user turns batched). Reuses the ollama HTTP
client pattern from mercy_v4.parser.paraphrase (retries + throttle).

    py -3 -m experiments.benchmark.extract \\
        --subset experiments/benchmark/data/knowledge_update.jsonl \\
        --cache experiments/benchmark/cache/extractions.jsonl \\
        --model gemma4:31b-cloud
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from util import load_jsonl, user_turns, write_jsonl  # noqa: E402

PROMPT_VERSION = "v1"

_PROMPT = """You extract durable personal facts from USER turns for a belief store.

For EACH numbered turn below, emit exactly one JSON object on its own line:
{{"turn_id":"<id>","op":"observe","subject":"user","key":"<short lowercase noun phrase>","value":"<concise value>","strength":"confirmed"}}
or
{{"turn_id":"<id>","op":"abstain"}}

Rules:
- Extract only durable facts about the user (attributes, records, dates, preferences, scores).
- Skip thanks, advice requests, and turns with no new fact -> abstain.
- If the user revises an earlier fact about the SAME attribute, use strength "correction" and reuse the same key string.
- strength may also be "weak" when the user hedges (maybe, I think, not sure).
- Keep values short; preserve numbers and units.

After all turn lines, emit ONE query line for the question:
{{"op":"query","subject":"user","key":"<key that would answer the question>"}}

Use a key that matches one you assigned to the relevant fact turns when possible.

USER TURNS:
{turns}

QUESTION: {question}

Output JSON lines only. No commentary.
"""


def _ollama_generate(model: str, prompt: str, *, host: Optional[str] = None,
                     timeout: int = 600, retries: int = 4, temperature: float = 0.0) -> str:
    """Generate via ollama HTTP API.

    Auth: if ``OLLAMA_API_KEY`` is set, send ``Authorization: Bearer …`` and
    default host to ``https://ollama.com`` (cloud). Never hard-code keys.
    """
    import os
    api_key = os.environ.get("OLLAMA_API_KEY") or os.environ.get("OLLAMA_API_TOKEN")
    if host is None:
        host = "https://ollama.com" if api_key else "http://localhost:11434"
    body = json.dumps({
        "model": model, "prompt": prompt, "stream": False,
        "options": {"temperature": temperature},
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                host.rstrip("/") + "/api/generate", data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))["response"]
        except Exception as exc:
            last = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"generation failed after {retries} attempts: {last}")


def _parse_json_lines(text: str) -> List[Dict]:
    out = []
    for line in text.splitlines():
        line = line.strip().lstrip("`").strip()
        if not line.startswith("{"):
            # tolerate "1. {...}" prefixes
            m = re.search(r"\{.*\}", line)
            if not m:
                continue
            line = m.group(0)
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _validate_observe(obj: Dict) -> Optional[Dict]:
    if obj.get("op") == "abstain":
        return {"op": "abstain", "turn_id": obj.get("turn_id")}
    if obj.get("op") != "observe":
        return None
    key = (obj.get("key") or "").strip().lower()
    value = (obj.get("value") or "").strip()
    strength = obj.get("strength") or "confirmed"
    if strength not in ("weak", "confirmed", "correction"):
        strength = "confirmed"
    subject = obj.get("subject") or "user"
    if subject not in ("user", "agent"):
        subject = "user"
    if not key or not value:
        return {"op": "abstain", "turn_id": obj.get("turn_id")}
    return {
        "op": "observe", "turn_id": obj.get("turn_id"),
        "subject": subject, "key": key, "value": value,
        "strength": strength, "frequency": obj.get("frequency"),
    }


def _validate_query(obj: Dict) -> Optional[Dict]:
    if obj.get("op") != "query":
        return None
    key = (obj.get("key") or "").strip().lower()
    if not key:
        return None
    subject = obj.get("subject") or "user"
    if subject not in ("user", "agent"):
        subject = "user"
    return {"op": "query", "subject": subject, "key": key}


def extract_question(row: Dict, *, model: str, backend: str,
                     host: Optional[str] = None) -> Dict:
    turns = user_turns(row)
    numbered = "\n".join(
        f"{i+1}. [{t['turn_id']}] {t['content']}" for i, t in enumerate(turns))
    prompt = _PROMPT.format(turns=numbered, question=row["question"])
    if backend == "echo":
        # deterministic smoke: abstain everything, query key = "unknown"
        history = [{"turn_id": t["turn_id"], "op": "abstain"} for t in turns]
        return {
            "question_id": row["question_id"],
            "prompt_version": PROMPT_VERSION,
            "model": "echo",
            "history_ops": history,
            "query": {"op": "query", "subject": "user", "key": "unknown"},
            "raw": "",
        }
    raw = _ollama_generate(model, prompt, host=host)
    parsed = _parse_json_lines(raw)
    by_turn = {t["turn_id"]: {"turn_id": t["turn_id"], "op": "abstain"} for t in turns}
    query = {"op": "query", "subject": "user", "key": "unknown"}
    for obj in parsed:
        if "turn_id" in obj or obj.get("op") in ("observe", "abstain"):
            # map by turn_id when present; otherwise skip malformed
            tid = obj.get("turn_id")
            vo = _validate_observe(obj)
            if vo is not None and tid in by_turn:
                by_turn[tid] = vo
        if obj.get("op") == "query":
            vq = _validate_query(obj)
            if vq is not None:
                query = vq
    history = [by_turn[t["turn_id"]] for t in turns]
    return {
        "question_id": row["question_id"],
        "prompt_version": PROMPT_VERSION,
        "model": model,
        "history_ops": history,
        "query": query,
        "raw": raw,
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--subset", type=Path, required=True)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--model", default="gemma4:31b-cloud")
    ap.add_argument("--backend", choices=["ollama", "echo"], default="ollama")
    ap.add_argument("--host", default=None,
                    help="ollama host (default: https://ollama.com if "
                         "OLLAMA_API_KEY set, else localhost:11434)")
    ap.add_argument("--throttle", type=float, default=1.5)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--resume", action="store_true", default=True)
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args(argv)
    resume = args.resume and not args.no_resume

    rows = load_jsonl(args.subset)
    if args.limit is not None:
        rows = rows[: args.limit]

    done: Dict[str, Dict] = {}
    if resume and args.cache.exists():
        for rec in load_jsonl(args.cache):
            done[rec["question_id"]] = rec
        print(f"resume: {len(done)} already cached", flush=True)

    out_rows = list(done.values())
    pending = [r for r in rows if r["question_id"] not in done]
    print(f"extracting {len(pending)} / {len(rows)} "
          f"(model={args.model} backend={args.backend})", flush=True)

    for i, row in enumerate(pending):
        try:
            rec = extract_question(row, model=args.model, backend=args.backend,
                                   host=args.host)
        except Exception as exc:
            print(f"SKIP {row['question_id']}: {exc}", flush=True)
            continue
        out_rows.append(rec)
        # rewrite full cache each time so a crash keeps progress
        write_jsonl(args.cache, sorted(out_rows, key=lambda r: r["question_id"]))
        n_obs = sum(1 for o in rec["history_ops"] if o["op"] == "observe")
        print(f"[{i+1}/{len(pending)}] {row['question_id']}: "
              f"{n_obs} observes, query_key={rec['query']['key']}", flush=True)
        if args.backend == "ollama" and i + 1 < len(pending):
            time.sleep(args.throttle)

    h = write_jsonl(args.cache, sorted(out_rows, key=lambda r: r["question_id"]))
    print(f"cache hash {h} ({len(out_rows)} rows) -> {args.cache}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
