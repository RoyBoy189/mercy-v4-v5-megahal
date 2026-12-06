"""Self-explanation ledger (charter Amendment D, mechanism 2).

Every PENDING_CAPTURE / trust-violation queues an explanation pass: the
judge is shown its original verdict plus a SEARCH of the key where its
output would have landed (full slot contents incl. rivals), and explains
its output. Explanations are generated once, cached to
out/explanations_v2.jsonl (Amendment A contract), attached to hold records,
and NEVER modify memory.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent / "out"


class ExplanationLedger:
    def __init__(self) -> None:
        self.items: list[dict] = []
        self.explained = 0

    def queue(self, *, session_idx: int, row_idx: int, item: dict,
              key: str, slot_contents: dict, reason: str) -> None:
        self.items.append({
            "session_idx": session_idx, "row_idx": row_idx,
            "item": item, "key": key, "slot_contents": dict(slot_contents),
            "reason": reason,
        })

    def run(self, call_fn, model: str) -> Path:
        """call_fn(item, slot_contents) -> (explanation_text, raw)."""
        cache_path = OUT / "explanations_v2.jsonl"
        done = {}
        if cache_path.exists():
            for line in cache_path.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                done[(r["session_idx"], r["row_idx"], r["key"])] = \
                    r["explanation"]
        with cache_path.open("a", encoding="utf-8") as fh:
            for it in self.items:
                k = (it["session_idx"], it["row_idx"], it["key"])
                if k in done:
                    it["explanation"] = done[k]
                    self.explained += 1
                    continue
                text, _raw = call_fn(it["item"], it["slot_contents"])
                it["explanation"] = text
                done[k] = text
                self.explained += 1
                fh.write(json.dumps({
                    "session_idx": it["session_idx"],
                    "row_idx": it["row_idx"], "key": it["key"],
                    "reason": it["reason"],
                    "model": model, "prompt_version": "explain-v2",
                    "recorded_at_utc": datetime.now(
                        timezone.utc).isoformat(),
                    "explanation": text,
                }) + "\n")
        return cache_path

    def journal_markdown(self) -> str:
        lines = ["# Self-explanation ledger", "",
                 "One entry per mislanding: the judge's account of its own",
                 "output against the key where it landed.", ""]
        for it in self.items:
            lines += [f"## s{it['session_idx']}r{it['row_idx']} — "
                      f"`{it['key']}` ({it['reason']})",
                      f"- utterance: {it['item']['text']}",
                      f"- verdict: `{json.dumps(it['item']['verdict'])}`",
                      f"- key contents at audit: "
                      f"{json.dumps(it['slot_contents'])}",
                      f"- explanation: {it.get('explanation', '')}", ""]
        return "\n".join(lines)
