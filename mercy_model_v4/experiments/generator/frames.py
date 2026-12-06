"""G8 — frame inventory: how much generation lexicon can we harvest today?

A generation FRAME is a surface form with its content removed:

    "I'm really into injera, probably"   +  key=favorite food, value=injera
      ->  "i'm really into {value}, probably"          (value-only frame)
    "my favorite food is injera"
      ->  "my {key} is {value}"                        (GENERAL frame)

A general frame carries both slots and therefore serves every key. A value-only
frame is an ellipsis form usable only when the key is already in focus.

Sources, all already in the repo:
  * `parser_corpus/v1/train.jsonl`               recombination-built
  * `parser_corpus/v1/batteries/b2_...jsonl`     held-out paraphrases
  * `parser_corpus/v1/batteries/b1_...jsonl`     scaffold replays
  * `roy.traces.jsonl`                           real use (imitation)
  * taught `pattern:` beliefs in a saved store   (inverted; see §"inversion")

Soundness is CHECKED, not assumed: each frame is re-instantiated with a fresh
(key, value) pair and fed back through the rule parser. A frame that does not
round-trip is not a usable frame. That reuses the parser as the verifier —
correcting generation with what already exists.

    py -3 experiments/generator/frames.py
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.parser import cascade          # noqa: E402

CORPUS = REPO / "parser_corpus" / "v1"
SOURCES = [
    ("train", CORPUS / "train.jsonl"),
    ("b2_paraphrase", CORPUS / "batteries" / "b2_paraphrase_holdout.jsonl"),
    ("b1_scaffold", CORPUS / "batteries" / "b1_scaffold_replay.jsonl"),
    ("b4_unseen_key", CORPUS / "batteries" / "b4_unseen_key.jsonl"),
]

VALUE = "{value}"
KEY = "{key}"

#: A held-out pair used only to test that a harvested frame still parses.
PROBE_KEY, PROBE_VALUE = "favorite drink", "ristretto"


def _rows(path: Path) -> Iterable[Dict]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def _sub_once(text: str, needle: str, slot: str) -> Optional[str]:
    """Replace `needle` in `text` with `slot`, on a word boundary, once."""
    if not needle:
        return None
    m = re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", text, re.I)
    if not m:
        return None
    return text[:m.start()] + slot + text[m.end():]


def frame_of(row: Dict) -> Optional[Tuple[str, str]]:
    """(frame, kind) or None when the surface does not contain its own value."""
    if row.get("gold_op") != "observe":
        return None
    g = row.get("gold_fields") or {}
    key, value = g.get("key"), g.get("value")
    text = (row.get("text") or "").strip().lower()
    if not text or not value:
        return None
    f = _sub_once(text, str(value).lower(), VALUE)
    if f is None:
        return None                       # value not present in the surface
    g2 = _sub_once(f, str(key).lower(), KEY) if key else None
    return (g2, "general") if g2 else (f, "value_only")


def round_trips(frame: str, kind: str) -> bool:
    """Instantiate the frame with a fresh pair and re-parse it.

    A frame is usable only if the parser recovers the value it was given — that
    is the deterministic check that the frame is still a well-formed utterance
    rather than a mangled substring.
    """
    text = frame.replace(VALUE, PROBE_VALUE)
    ctx: Dict = {}
    if kind == "general":
        text = text.replace(KEY, PROBE_KEY)
    else:
        ctx = {"focus_key": PROBE_KEY}     # ellipsis frames need a topic
    op = cascade.rule_predict({"text": text, "context": ctx})
    if op.get("op") != "observe":
        return False
    return str(op.get("value", "")).lower().strip() == PROBE_VALUE


def main() -> None:
    print("=" * 74)
    print("G8 · FRAME INVENTORY")
    print("=" * 74)

    frames: Dict[Tuple[str, str], Set[str]] = defaultdict(set)   # (frame,kind)->sources
    per_source = Counter()
    yielded = Counter()
    considered = Counter()
    strengths: Dict[Tuple[str, str], Set[str]] = defaultdict(set)

    for name, path in SOURCES:
        for row in _rows(path):
            considered[name] += 1
            fr = frame_of(row)
            if fr is None:
                continue
            yielded[name] += 1
            frames[fr].add(name)
            per_source[name] += 1
            st = (row.get("gold_fields") or {}).get("strength")
            if st:
                strengths[fr].add(st)

    # real-use imitation from the trace log
    traces = REPO / "roy.traces.jsonl"
    for row in _rows(traces):
        ops = row.get("ops") or {}
        considered["traces"] += 1
        if ops.get("op") != "observe":
            continue
        fr = frame_of({"gold_op": "observe", "text": row.get("input", ""),
                       "gold_fields": {"key": ops.get("key"),
                                       "value": ops.get("value")}})
        if fr:
            yielded["traces"] += 1
            frames[fr].add("traces")

    print()
    print("-" * 74)
    print("HARVEST YIELD  (a row yields a frame only if its value appears in it)")
    print("-" * 74)
    print(f"  {'source':16} {'rows':>7} {'frames':>8} {'yield':>8}")
    for name, _p in SOURCES + [("traces", traces)]:
        c, y = considered[name], yielded[name]
        if c:
            print(f"  {name:16} {c:7} {y:8} {y/c:7.1%}")

    general = {f for f in frames if f[1] == "general"}
    value_only = {f for f in frames if f[1] == "value_only"}
    print()
    print(f"  DISTINCT frames      : {len(frames)}")
    print(f"    general (key+value): {len(general)}")
    print(f"    value-only (ellipsis): {len(value_only)}")

    # ------------------------------------------------------- soundness check
    print()
    print("-" * 74)
    print("SOUNDNESS — does the frame still parse when re-instantiated?")
    print("-" * 74)
    ok_gen = [f for f in general if round_trips(*f)]
    ok_val = [f for f in value_only if round_trips(*f)]
    print(f"  general    {len(ok_gen):5}/{len(general):5} round-trip"
          f"   {len(ok_gen)/max(len(general),1):6.1%}")
    print(f"  value-only {len(ok_val):5}/{len(value_only):5} round-trip"
          f"   {len(ok_val)/max(len(value_only),1):6.1%}")
    print(f"  USABLE FRAMES TODAY: {len(ok_gen) + len(ok_val)}")

    # ---- CONTROL: is the check measuring frame validity, or parser coverage?
    # b1 is the in-pattern scaffold battery, where the rule parser scores 1.000.
    # Frames from b1 MUST round-trip at a high rate. b2 is the paraphrase
    # holdout, where the rule parser scores ~0.110 by its own prereg. If the
    # rates track those two numbers, the check is sound and the low yield is a
    # PARSER-coverage fact, not a bug in this experiment.
    print()
    print("  CONTROL — round-trip rate by source battery")
    ok_all = set(ok_gen) | set(ok_val)
    for name, _p in SOURCES:
        mine = [f for f, srcs in frames.items() if name in srcs]
        if not mine:
            continue
        good = sum(1 for f in mine if f in ok_all)
        print(f"    {name:16} {good:5}/{len(mine):5}  {good/len(mine):6.1%}")
    print("    expectation: b1_scaffold HIGH (parser 1.000 on B1),")
    print("                 b2_paraphrase LOW (parser ~0.110 on B2)")

    # -------------------------------------------------------------- variety
    print()
    print("-" * 74)
    print("VARIETY — usable general frames by strength")
    print("-" * 74)
    by_strength: Dict[str, int] = Counter()
    for f in ok_gen:
        for st in (strengths.get(f) or {"?"}):
            by_strength[st] += 1
    for st, c in by_strength.most_common():
        print(f"  {st:14} {c:5} frames")

    print()
    print("-" * 74)
    print("SAMPLE — 15 usable general frames")
    print("-" * 74)
    for f, _k in sorted(ok_gen)[:15]:
        print(f"  {f}")
    print()
    print("-" * 74)
    print("SAMPLE — 10 usable ellipsis frames")
    print("-" * 74)
    for f, _k in sorted(ok_val)[:10]:
        print(f"  {f}")


if __name__ == "__main__":
    main()
