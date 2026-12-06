"""G5 — local realization ladder.

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §4.
Prediction (frozen): llama3.2:1b scores SER > 0, dominated by `added`
(embellishment) rather than `missed`.

LOCAL MODELS ONLY. A `:cloud` tag anywhere here voids the run (prereg §3) — that
is the authorization regime this whole set exists to avoid.

Arms
----
  template     the current inline realizer            (G2 baseline, SER 0)
  plain        the model, told to write a reply from the plan
  constrained  the model, additionally instructed to use ONLY the plan's values

The `constrained` arm tests the prereg's Finding-4b correction: an INSTRUCTION to
copy is not decoder-level enforcement, so it should not eliminate `added`.

    py -3 experiments/generator/realize_local.py [--model llama3.2:1b] [--reps 2]
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ser as ser_mod                       # noqa: E402
from mutations import collect_pairs         # noqa: E402

OLLAMA = "http://127.0.0.1:11434/api/generate"

PLAIN = """You are the voice of a memory system. Write ONE short, natural sentence \
reporting this update to the user. Use only the information given.

{plan}

Reply with the sentence only."""

CONSTRAINED = """You are the voice of a memory system. Write ONE short, natural \
sentence reporting this update to the user.

{plan}

Rules:
- Use ONLY the values given above. Do not add any fact, name, place or number \
that does not appear above.
- Every value above must appear in your sentence.

Reply with the sentence only."""


def generate(model: str, prompt: str, seed: int) -> str:
    if ":cloud" in model:
        raise SystemExit(f"REFUSED: {model!r} is a cloud-proxied tag (prereg §3)")
    body = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.0, "seed": seed, "num_predict": 80},
    }).encode()
    req = urllib.request.Request(OLLAMA, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read())["response"].strip()


def plan_text(plan: Dict) -> str:
    return "\n".join(f"- {k}: {v}" for k, v in plan.items()
                     if k != "act" and v not in (None, ""))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="llama3.2:1b")
    ap.add_argument("--reps", type=int, default=1)
    args = ap.parse_args()

    pairs = collect_pairs()
    print("=" * 74)
    print("G5 · LOCAL REALIZATION LADDER")
    print("=" * 74)
    print(f"model : {args.model}   (local only)")
    print(f"plans : {len(pairs)}   reps: {args.reps}")

    try:
        generate(args.model, "say ok", 1)
    except (urllib.error.URLError, OSError) as exc:
        raise SystemExit(f"ollama unreachable at {OLLAMA}: {exc}")

    arms = {"template": None, "plain": PLAIN, "constrained": CONSTRAINED}
    results: Dict[str, List] = {a: [] for a in arms}
    samples: Dict[str, List[str]] = {a: [] for a in arms}

    for i, (plan, tmpl_text) in enumerate(pairs):
        pt = plan_text(plan)
        for arm, template in arms.items():
            for rep in range(args.reps if template else 1):
                if template is None:
                    out = tmpl_text
                else:
                    out = generate(args.model, template.format(plan=pt),
                                   seed=20260906 + rep)
                    out = out.split("\n")[0].strip().strip('"')
                r = ser_mod.score(plan, out)
                results[arm].append(r)
                if i < 3 and rep == 0:
                    samples[arm].append(f"[{plan['act']}] {out}")

    print()
    print("-" * 74)
    print("SAMPLES (first 3 plans)")
    print("-" * 74)
    for arm in arms:
        print(f"\n  {arm.upper()}")
        for s in samples[arm]:
            print(f"    {s}")

    print()
    print("-" * 74)
    print("SER, DECOMPOSED")
    print("-" * 74)
    print(f"  {'arm':14} {'SER':>7} {'slots':>6} {'missed':>7} {'added':>6} "
          f"{'val_err':>8} {'rep':>5}")
    for arm in arms:
        a = ser_mod.aggregate(results[arm])
        print(f"  {arm:14} {a.ser:7.3f} {a.slots:6} {a.missed:7} {a.added:6} "
              f"{a.value_errors:8} {a.repetitions:5}")

    print()
    print("-" * 74)
    print("DOMINANT FAILURE MODE")
    print("-" * 74)
    for arm in ("plain", "constrained"):
        a = ser_mod.aggregate(results[arm])
        if a.errors == 0:
            print(f"  {arm:14} no errors")
            continue
        dom = max([("missed", a.missed), ("added", a.added),
                   ("value_errors", a.value_errors),
                   ("repetitions", a.repetitions)], key=lambda x: x[1])
        print(f"  {arm:14} {dom[0]} ({dom[1]}/{a.errors} = {dom[1]/a.errors:.0%})")
        top = {}
        for w in a.added_words:
            top[w] = top.get(w, 0) + 1
        if top:
            common = sorted(top.items(), key=lambda x: -x[1])[:12]
            print(f"      most-added words: {[w for w, _ in common]}")


if __name__ == "__main__":
    main()
