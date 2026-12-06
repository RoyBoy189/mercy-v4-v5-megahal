"""C1 — generate the frozen input corpus. THE ONLY CLOUD SPEND IN THIS SERIES.

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §3 Amendment 1 and §7c.
Authorized: **400 calls exactly** — 200 `gemma4:31b-cloud`, 200 `glm-4.6:cloud`.

The model is the ENVIRONMENT, not the system. It writes the turns coming *in*; mercy's
replies stay deterministic and frame-based. Nothing measured passes through a model.

Two design decisions carried from this repo's own failures
----------------------------------------------------------
1. **Line-oriented plain text, never JSON.** The stable-identity preflight lost all 8 of
   its authorized calls to `invalid_json`: the frozen parser required the entire raw
   response to be a bare `{"decisions":[...]}` object, so any wrapper or preamble voided
   the whole response. A line format degrades gracefully — a bad line costs one line.
   Parse leniently, decide strictly.
2. **The budget is enforced by a counter that refuses, not by a loop bound.** Loop bounds
   are easy to get wrong; a guard that raises cannot overspend.

    py -3 experiments/generator/corpus_cloud.py --plan      # show the plan, spend nothing
    py -3 experiments/generator/corpus_cloud.py --run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

MERCY = Path(__file__).resolve().parents[2]
OUT = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1"
OLLAMA = "http://127.0.0.1:11434/api/generate"

#: Frozen authorization (prereg §3 Amendments 1 and 2). Exceeding it is a protocol
#: violation.
#:
#: Amendment 2: `glm-4.6:cloud` returned HTTP 410 Gone on preflight — permanently removed,
#: so no retry. `gemma4:31b-cloud` passed cleanly (12/12 lines, observed `gemma4:31b`).
#: 2 cloud calls were spent on that preflight, so gemma4 carries 198 here for 200 total.
#: `llama3.2:1b` is local and unmetered; it forms the second arm, and being a 1B against a
#: 31B makes the two idiolects MORE different than the original pair. Each corpus row
#: records its generator so the arms can be compared.
BUDGET: Dict[str, int] = {"gemma4:31b-cloud": 198, "llama3.2:1b": 200}
#: Only cloud calls count against the authorization; the local arm is free.
METERED = ("gemma4:31b-cloud",)
TOTAL_BUDGET = sum(BUDGET.values())
SEED = 20260908

#: Personas give the generators something concrete to be varied ABOUT, so the corpus is
#: not 400 variations on one imagined life.
PERSONAS = [
    "a nurse in Leeds who keeps bees",
    "a retired merchant sailor living in Porto",
    "a graduate student in Seoul studying glaciers",
    "a lorry driver from Katowice with three cats",
    "a luthier in Montreal who used to be an accountant",
    "a schoolteacher in Nairobi who runs marathons",
    "a night-shift baker in Reykjavik",
    "a marine biologist on a research vessel",
]

PROMPT = """You are writing example turns for a conversational memory system's test corpus.

Speak as {persona}, talking to something that remembers what you tell it.

Write exactly {n} short turns, ONE PER LINE, each prefixed with its type:

FACT: a plain statement about yourself, in a natural varied phrasing
CHAT: anything else a person says - greetings, reactions, questions, small talk

Rules:
- roughly half FACT and half CHAT, mixed in any order
- vary the phrasing a lot; do not reuse the same sentence shape twice
- one turn per line, nothing else, no numbering, no blank lines
- keep each under 12 words

Begin."""

LINE = re.compile(r"^\s*(FACT|CHAT)\s*:\s*(.+?)\s*$", re.I)


class Budget:
    """Refuses past the authorization. A guard that raises cannot overspend."""

    def __init__(self, allowance: Dict[str, int]):
        self.allowance = dict(allowance)
        self.spent: Dict[str, int] = {m: 0 for m in allowance}

    def take(self, model: str) -> None:
        if self.spent.get(model, 0) >= self.allowance.get(model, 0):
            raise RuntimeError(
                f"BUDGET REFUSED: {model} is at its authorized limit "
                f"({self.allowance.get(model, 0)}). Prereg §3 Amendment 1.")
        self.spent[model] += 1

    @property
    def total(self) -> int:
        return sum(self.spent.values())


def generate(model: str, prompt: str, seed: int, budget: Budget) -> Tuple[str, dict]:
    budget.take(model)                      # spend BEFORE the call, so a crash still counts
    body = json.dumps({
        "model": model, "prompt": prompt, "stream": False,
        "options": {"temperature": 0.9, "seed": seed, "num_predict": 700},
    }).encode()
    req = urllib.request.Request(OLLAMA, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        d = json.loads(resp.read())
    return d.get("response", ""), {
        "model_observed": d.get("model"),
        "done_reason": d.get("done_reason"),
    }


def parse(text: str) -> List[Tuple[str, str]]:
    """Lenient: keep the lines that parse, drop the ones that do not. A preamble or a
    trailing apology costs those lines only, never the response."""
    out = []
    for raw in (text or "").splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        kind, turn = m.group(1).lower(), m.group(2).strip()
        if 2 <= len(turn.split()) <= 20:
            out.append((kind, turn))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="actually spend the budget")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--turns-per-call", type=int, default=12)
    args = ap.parse_args()

    print("=" * 74)
    print("C1 · CORPUS GENERATION (two arms)")
    print("=" * 74)
    for m, n in BUDGET.items():
        tag = "METERED (cloud)" if m in METERED else "free (local)"
        print(f"  {m:22} {n:4} calls   {tag}")
    metered = sum(n for m, n in BUDGET.items() if m in METERED)
    print(f"  cloud spend this run    : {metered}  (+2 preflight = 200 authorized)")
    print(f"  total calls             : {TOTAL_BUDGET}")
    print(f"  turns requested per call: {args.turns_per_call}")
    print(f"  expected corpus         : ~{TOTAL_BUDGET * args.turns_per_call} turns")
    print(f"  output                  : {OUT}")

    if not args.run:
        print("\n  DRY RUN — nothing spent. Re-run with --run to generate.")
        return

    OUT.mkdir(parents=True, exist_ok=True)
    budget = Budget(BUDGET)
    rng = random.Random(SEED)
    corpus: List[Dict] = []
    calls: List[Dict] = []
    retries = 0

    for model, allowance in BUDGET.items():
        print(f"\n--- {model} ---")
        for i in range(allowance):
            persona = PERSONAS[i % len(PERSONAS)]
            prompt = PROMPT.format(persona=persona, n=args.turns_per_call)
            rec = {"model_requested": model, "call": i + 1, "persona": persona}
            try:
                text, meta = generate(model, prompt, SEED + i, budget)
                turns = parse(text)
                rec.update(meta)
                rec["parsed_turns"] = len(turns)
                rec["ok"] = bool(turns)
                for kind, turn in turns:
                    corpus.append({"type": kind, "text": turn,
                                   "model": model, "persona": persona})
            except RuntimeError:
                raise
            except Exception as exc:                   # a failed call still counts
                rec.update({"ok": False, "error": type(exc).__name__,
                            "detail": str(exc)[:200], "parsed_turns": 0})
            calls.append(rec)
            if (i + 1) % 20 == 0:
                print(f"  {i + 1:4}/{allowance}  corpus={len(corpus)}  "
                      f"spent={budget.total}/{TOTAL_BUDGET}")

    # de-duplicate; identical turns add no variety and would skew acquisition
    seen, unique = set(), []
    for row in corpus:
        k = row["text"].strip().lower()
        if k not in seen:
            seen.add(k)
            unique.append(row)
    rng.shuffle(unique)

    blob = json.dumps(unique, ensure_ascii=False, sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(blob).hexdigest()

    (OUT / "corpus.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in unique),
        encoding="utf-8")
    receipt = {
        "run_id": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "authorized": BUDGET, "spent": budget.spent, "total_spent": budget.total,
        "retries": retries,
        "calls_ok": sum(1 for c in calls if c.get("ok")),
        "calls_failed": sum(1 for c in calls if not c.get("ok")),
        "turns_raw": len(corpus), "turns_unique": len(unique),
        "by_type": {t: sum(1 for r in unique if r["type"] == t)
                    for t in ("fact", "chat")},
        "corpus_sha256": digest,
        "models_observed": sorted({c.get("model_observed") for c in calls
                                   if c.get("model_observed")}),
    }
    (OUT / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    (OUT / "calls.jsonl").write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in calls), encoding="utf-8")

    print()
    print("=" * 74)
    print("RECEIPT")
    print("=" * 74)
    for k, v in receipt.items():
        print(f"  {k:18} {v}")


if __name__ == "__main__":
    main()
