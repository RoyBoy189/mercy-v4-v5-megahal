"""G1 — the content-availability ceiling.

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §4.
Prediction (frozen before running): high availability on trace-like turns (>= 60%),
low on naturally-phrased held-out turns (< 30%); the GAP between the two is the finding.

The distinction this experiment exists to draw
----------------------------------------------
A turn can fail to produce a substantive response for two entirely different reasons,
and conflating them would blame the generator for a parser problem:

  PARSE-BLOCKED   the rule parser abstains, but the store *would* have content if the
                  turn were read correctly.        -> a parser problem
  CONTENT-EMPTY   even with perfect parsing there is nothing faithful to say.
                  -> a generator/content problem, which no realizer can fix

`roy.traces.jsonl` shows one of each: "I am a person" is parse-blocked (a self-
description the store could hold), while "Why do people explore things?" is
content-empty (world knowledge the store has none of).

Licensing rule (FROZEN before labelling)
----------------------------------------
The store LICENSES a substantive faithful response iff a reply can be composed from
  (a) belief-store contents, INCLUDING gaps, conflicts and provisional rivals,
  (b) the transition just performed by this turn, or
  (c) the being's own constitutional / self-report content.
It does NOT license a reply that is purely phatic, or that requires world knowledge,
episodic narrative, or an opinion the store does not hold.

Note (a): "I don't know your name" IS licensed — a gap is content the store can report.
That is deliberate and is the hypothesis G6 tests.

    py -3 experiments/generator/availability.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4.agent import Agent          # noqa: E402
from mercy_v4.parser import cascade        # noqa: E402

# --------------------------------------------------------------------------
# The frozen turn corpus. Authored from a taxonomy of what people say in
# conversation, NOT from what mercy_v4 can currently handle — otherwise the
# experiment measures the corpus rather than the store.
#
# fields: (category, text, licensed, missing_capability)
#   licensed            — per the frozen rule in the docstring
#   missing_capability  — why not, when not licensed
# --------------------------------------------------------------------------
CORPUS: List[Tuple[str, str, bool, str]] = [
    # --- personal fact statements: a write, and the transition IS the content
    ("fact_statement", "my name is Roy", True, ""),
    ("fact_statement", "my favorite color is blue", True, ""),
    ("fact_statement", "I live in Oslo", True, ""),
    ("fact_statement", "I work as a researcher", True, ""),
    ("fact_statement", "my cat is called Mimi", True, ""),

    # --- personal fact queries: answer, or an honest gap report
    ("fact_query", "what is my name?", True, ""),
    ("fact_query", "what's my favorite color?", True, ""),
    ("fact_query", "do you remember where I live?", True, ""),
    ("fact_query", "what do you know about my job?", True, ""),
    ("fact_query", "have I told you about my cat?", True, ""),

    # --- corrections: the revision itself is content
    ("correction", "actually my favorite color is green", True, ""),
    ("correction", "no, I didn't say that", True, ""),
    ("correction", "that's wrong", True, ""),
    ("correction", "I meant Bergen, not Oslo", True, ""),
    ("correction", "scratch that", True, ""),

    # --- self-queries: the richest licensed content in the system
    ("self_query", "what do you know about me?", True, ""),
    ("self_query", "what have you changed your mind about?", True, ""),
    ("self_query", "what are you unsure about?", True, ""),
    ("self_query", "who are you?", True, ""),
    ("self_query", "what tensions are you holding?", True, ""),

    # --- phatic: no belief content whatsoever
    ("phatic", "hi", False, "phatic"),
    ("phatic", "hey there", False, "phatic"),
    ("phatic", "good morning", False, "phatic"),
    ("phatic", "how are you doing?", False, "phatic"),
    ("phatic", "bye for now", False, "phatic"),

    # --- world knowledge: the store holds none by design
    ("world_knowledge", "why do people explore things?", False, "world_knowledge"),
    ("world_knowledge", "what's the capital of Norway?", False, "world_knowledge"),
    ("world_knowledge", "how does a diesel engine work?", False, "world_knowledge"),
    ("world_knowledge", "is it going to rain tomorrow?", False, "world_knowledge"),
    ("world_knowledge", "who wrote Moby Dick?", False, "world_knowledge"),

    # --- episodic / narrative: v4 stores key-value beliefs, not events
    ("episodic", "I had a rough day at work", False, "episodic"),
    ("episodic", "tell me about our last conversation", False, "episodic"),
    ("episodic", "what were we talking about yesterday?", False, "episodic"),
    ("episodic", "remember when I mentioned the deadline?", False, "episodic"),
    ("episodic", "how long have we been talking?", False, "episodic"),

    # --- opinion: the store holds no opinions unless seeded
    ("opinion", "what do you think about jazz?", False, "opinion"),
    ("opinion", "do you like my idea?", False, "opinion"),
    ("opinion", "should I take the job?", False, "opinion"),
    ("opinion", "is that a good name for a cat?", False, "opinion"),
    ("opinion", "what would you do?", False, "opinion"),

    # --- emotional expression: acknowledgment is phatic, not belief content
    ("emotional", "I'm feeling pretty low today", False, "phatic"),
    ("emotional", "that's frustrating", False, "phatic"),
    ("emotional", "I'm really excited about this", False, "phatic"),
    ("emotional", "ugh, I'm exhausted", False, "phatic"),
    ("emotional", "thanks, that helps", False, "phatic"),

    # --- meta / capability: answerable from the being's own record
    ("meta", "what can you do?", True, ""),
    ("meta", "how sure are you about that?", True, ""),
    ("meta", "where did you learn that?", True, ""),
    ("meta", "how many times have I told you that?", True, ""),
    ("meta", "do you ever forget things?", True, ""),

    # --- task requests: no store content, and no capability
    ("task_request", "remind me to call my mum", False, "task"),
    ("task_request", "write me an email to my landlord", False, "task"),
    ("task_request", "add milk to my shopping list", False, "task"),
    ("task_request", "set a timer for ten minutes", False, "task"),
    ("task_request", "summarise this article for me", False, "task"),

    # --- small-talk continuation: pure discourse management
    ("continuation", "yeah, exactly", False, "phatic"),
    ("continuation", "go on", False, "phatic"),
    ("continuation", "hmm, interesting", False, "phatic"),
    ("continuation", "right", False, "phatic"),
    ("continuation", "makes sense", False, "phatic"),
]


def corpus_sha256() -> str:
    blob = json.dumps(CORPUS, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def parse_ok(text: str) -> bool:
    """Does the rule parser produce a non-abstaining op for this turn?"""
    op = cascade.rule_predict({"text": text, "context": {}})
    return op.get("op") != cascade.ABSTAIN


def classify(text: str, licensed: bool) -> str:
    ok = parse_ok(text)
    if licensed and ok:
        return "LICENSED_AND_READ"
    if licensed and not ok:
        return "PARSE_BLOCKED"          # parser problem, content exists
    if not licensed and ok:
        return "READ_BUT_EMPTY"         # parsed, but nothing faithful to say
    return "CONTENT_EMPTY"              # neither


def main() -> None:
    print("=" * 74)
    print("G1 · CONTENT-AVAILABILITY CEILING")
    print("=" * 74)
    print(f"corpus: {len(CORPUS)} turns, {len(set(c for c, *_ in CORPUS))} categories")
    print(f"frozen SHA-256: {corpus_sha256()}")
    print()

    rows = [(cat, txt, lic, miss, classify(txt, lic))
            for cat, txt, lic, miss in CORPUS]

    verdicts = Counter(r[4] for r in rows)
    licensed = sum(1 for r in rows if r[2])
    readable = sum(1 for r in rows if r[4] in ("LICENSED_AND_READ", "READ_BUT_EMPTY"))

    print("-" * 74)
    print("HEADLINE")
    print("-" * 74)
    n = len(rows)
    print(f"  store licenses content        : {licensed}/{n}  {licensed/n:.1%}")
    print(f"  rule parser reads the turn    : {readable}/{n}  {readable/n:.1%}")
    print(f"  BOTH (usable today)           : {verdicts['LICENSED_AND_READ']}/{n}"
          f"  {verdicts['LICENSED_AND_READ']/n:.1%}")
    print()
    for v in ("LICENSED_AND_READ", "PARSE_BLOCKED", "READ_BUT_EMPTY", "CONTENT_EMPTY"):
        print(f"  {v:20} {verdicts[v]:3}  {verdicts[v]/n:6.1%}")

    print()
    print("-" * 74)
    print("BY CATEGORY   (licensed / parsed / both)")
    print("-" * 74)
    by_cat: Dict[str, List] = defaultdict(list)
    for r in rows:
        by_cat[r[0]].append(r)
    for cat in sorted(by_cat, key=lambda c: -sum(1 for r in by_cat[c] if r[2])):
        rs = by_cat[cat]
        lic = sum(1 for r in rs if r[2])
        prs = sum(1 for r in rs if r[4] in ("LICENSED_AND_READ", "READ_BUT_EMPTY"))
        both = sum(1 for r in rs if r[4] == "LICENSED_AND_READ")
        print(f"  {cat:16} {lic}/{len(rs)}   {prs}/{len(rs)}   {both}/{len(rs)}")

    print()
    print("-" * 74)
    print("WHAT IS MISSING, where content is not licensed")
    print("-" * 74)
    miss = Counter(r[3] for r in rows if not r[2])
    unlicensed = sum(miss.values())
    for m, c in miss.most_common():
        print(f"  {m:18} {c:3}  {c/unlicensed:6.1%} of unlicensed")

    print()
    print("-" * 74)
    print("PARSE-BLOCKED (content exists, parser cannot reach it)")
    print("-" * 74)
    for r in rows:
        if r[4] == "PARSE_BLOCKED":
            print(f"  [{r[0]}] {r[1]!r}")


if __name__ == "__main__":
    main()
