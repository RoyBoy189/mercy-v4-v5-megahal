"""E2 step 1 — natural utterances with the value pin REMOVED.

    py -3 experiments/normalisation/generate.py --model gemma4:31b-cloud --n 6

**This file and its output are committed BEFORE any normaliser exists.** That
ordering is the entire methodological point. The corpus's `value ⊂ utterance`
rate of 1.000 is not a discovered property of language — it is enforced twice,
by the paraphrase prompt (*"Keep these exact strings unchanged"*) and again by
`corpus_build._vet_paraphrase` (`slot-mutation`). Measuring escape from that with
a normaliser written after seeing the utterances would reproduce the circularity
in a fifth doorway. So: generate, freeze, commit, and only then build the thing
being tested.

TWO ARMS, and the control is what makes the result interpretable:

  awkward  the 28 canonical pool values a speaker would not utter verbatim --
           articles ("a cat", "two cats"), prepositions ("by tram", "on foot"),
           spelled numbers ("forty two"), multiword forms ("orange juice").
  control  ordinary values ("blue", "sushi", "oslo") where verbatim mention is
           natural.

Without the control arm a low substring rate could just mean the generator got
creative; with it, the awkward-vs-control gap is the measurement.

The prompt deliberately does NOT name the canonical form as a string to preserve.
It asks for how a person would actually say it. Anything else measures the pin
again.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.parser import schemata  # noqa: E402
from mercy_v4.parser.paraphrase import _ollama_generate, _parse_numbered  # noqa: E402

#: Values a speaker plausibly would not utter verbatim, detected structurally
#: (not hand-picked) so the inventory is reproducible from the pools.
_AWKWARD = (
    (r"^(a|an|two|the) ", "article-or-quantifier"),
    (r"^(by|on|in) ", "preposition"),
    (r"\b(forty|thirty|twenty|ten|nine|eight|seven|six|five)\b", "spelled-number"),
)

_PROMPT = """Write {n} different ways a real person might mention this in casual chat.

The fact: the speaker's {key} is {value}.

Rules:
- Say it the way someone actually talks. Do not quote the fact back.
- Do NOT force any particular wording. If a person would naturally shorten it,
  abbreviate it, drop a word, or say it a completely different way, do that.
- Each line must still make the fact clear to a reader.
- Output exactly {n} lines, numbered 1-{n}, nothing else.
"""


def inventory() -> Tuple[List[Tuple[str, str, str]], List[Tuple[str, str, str]]]:
    """(key, value, why) for the awkward arm, and (key, value, 'control')."""
    awkward: List[Tuple[str, str, str]] = []
    ordinary: List[Tuple[str, str, str]] = []
    pools = list(schemata.KEY_POOLS.items()) + list(schemata.UNSEEN_KEY_POOLS.items())
    for key, pool in pools:
        for v in pool:
            why = next((w for pat, w in _AWKWARD if re.search(pat, v)), None)
            (awkward if why else ordinary).append((key, v, why or "control"))
    return awkward, ordinary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="gemma4:31b-cloud")
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--control-size", type=int, default=17,
                    help="ordinary values sampled for the control arm")
    ap.add_argument("--seed", type=int, default=20260818)
    ap.add_argument("--out", type=Path,
                    default=Path(__file__).resolve().parent / "unpinned.jsonl")
    args = ap.parse_args(argv)

    awkward, ordinary = inventory()
    rng = random.Random(args.seed)
    control = rng.sample(ordinary, min(args.control_size, len(ordinary)))
    targets = [(k, v, w, "awkward") for k, v, w in awkward] + \
              [(k, v, w, "control") for k, v, w in control]
    print(f"awkward values: {len(awkward)}   control sample: {len(control)}   "
          f"n={args.n} each -> up to {len(targets) * args.n} utterances")

    done = set()
    if args.out.exists():                                    # resumable
        for line in args.out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                done.add((r["key"], r["value"]))
        print(f"resuming: {len(done)} (key,value) pairs already generated")

    written = 0
    with args.out.open("a", encoding="utf-8") as fh:
        for key, value, why, arm in targets:
            if (key, value) in done:
                continue
            prompt = _PROMPT.format(n=args.n, key=key, value=value)
            try:
                raw = _ollama_generate(args.model, prompt, host=args.host,
                                       temperature=0.9)
            except Exception as exc:                          # skip, never abort
                print(f"  !! {key}={value}: {type(exc).__name__}", flush=True)
                continue
            for text in _parse_numbered(raw, args.n):
                fh.write(json.dumps({
                    "key": key, "value": value, "arm": arm, "why": why,
                    "text": text,
                    "bootstrap": {"model": args.model, "prompt": "unpinned-v1",
                                  "pinned": False},
                }, ensure_ascii=True, sort_keys=True) + "\n")
                written += 1
            fh.flush()
            print(f"  {arm:8s} {key:14s} {value!r}", flush=True)

    print(f"\nwrote {written} utterances -> {args.out.relative_to(REPO)}")
    print("COMMIT THIS BEFORE WRITING ANY NORMALISER.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
