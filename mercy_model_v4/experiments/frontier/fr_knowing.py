"""KNOWING — can Mercy attempt to find something out, on its own?

Design frozen in PREREGISTRATION_KNOWING.md before this file existed and before any
part-of-speech result for the pilot's question targets had been seen.

    py -3 experiments/frontier/fr_knowing.py

OFFLINE. This module must never import urllib — `lexicon_fetch.py` is the one network
script, it ran once, and `lexicon.json` is its committed output. `f2d_cache.json` (a paid
artifact) is not touched.

WHAT THIS IS NOT FOR. Not keys. A six-call probe scored 0/6 against KP-LIVE's oracle
because FOUR OF SIX oracle keys are facts about the PERSON, not the word: `late -> work
pattern` because this user works late. No dictionary holds that (A4, predicted to fail).

WHAT IT IS FOR. Giving Mercy a second thing to do with a gap besides asking. `inquiry`
already finds gaps; today the only response is a `need_key` question converting at 10%.
The usable signal from a dictionary is PART OF SPEECH, which separates `carefully`
(Adverb, 7 wasted questions) from `reading` (Noun, a legitimate value at 3001 -> hobby).
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORKSPACE = REPO.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import BeliefStore, genesis, inquiry  # noqa: E402
from mercy_v4.agent import Agent, WEIGHT  # noqa: E402
from mercy_v4.subject import SELF  # noqa: E402

LEX = HERE / "lexicon.json"
PILOT = WORKSPACE / "adaptive_conversation_pilot_20260920"

#: FROZEN in the prereg. A gap whose only English senses are adverbial is a manner word.
#: Noun-bearing is the keep rule -- `reading` is Verb,Noun and must survive, which is the
#: coverage packet's counterexample and the clause that makes A2 a real test.
_KEEP_POS = {"noun", "proper noun"}

#: The pilot's question targets, recovered from reply text. Disclosed limit: this regex
#: catches 41 of 81 need_key/need_value questions.
_TARGET = re.compile(
    r"(?:You've said|I keep hearing|That's|Is|about)\s+([a-z][a-z ']{1,24}?)\s+"
    r"(?:a few|again|keeps|—|-|your|is|what)", re.I)


def load_lexicon():
    d = json.loads(LEX.read_text(encoding="utf-8"))
    return d["entries"], d.get("fetched_at", "?"), d.get("user_agent", "?")


def pos_of(lex, token):
    r = lex.get(str(token).lower())
    return [p.lower() for p in (r or {}).get("pos", [])]


def worth_pursuing(lex, token):
    """UNKNOWN is not a suppression signal. Only a token whose senses are ALL non-nominal
    is declined -- absence from the lexicon leaves it pursued, per R4/A4 discipline."""
    pos = pos_of(lex, token)
    if not pos:
        return True, "unknown"
    return (any(p in _KEEP_POS for p in pos),
            "noun-bearing" if any(p in _KEEP_POS for p in pos) else "non-nominal")


# --------------------------------------------------------------------------- A1

class KnowingAgent(Agent):
    """Agent that can ATTEMPT to place a gap instead of only asking about it.

    WP3/CB5 subclass device: no `src/` file is edited. Every attempt terminates in
    exactly one of three recorded outcomes and the gloss is carried verbatim, so a
    fabricated fourth outcome would be visible rather than inferable.
    """

    def __init__(self, store, lexicon):
        super().__init__(store)
        self.lex = lexicon
        self.attempts = []

    def attempt(self, token: str):
        keep, why = worth_pursuing(self.lex, token)
        rec = self.lex.get(token.lower()) or {}
        if not keep:
            self.attempts.append({"token": token, "outcome": "declined",
                                  "pos": rec.get("pos", []), "gloss": "", "why": why})
            return "declined"
        if not rec.get("source"):
            self.attempts.append({"token": token, "outcome": "honest_failure",
                                  "pos": [], "gloss": "",
                                  "say": "I tried to place %r and couldn't." % token})
            return "honest_failure"
        # Name the sense that JUSTIFIED keeping it, not merely the first one listed.
        # The first version said "it's a adjective" for `quiet` while having kept it
        # because `quiet` is also a Noun -- a reporting bug that made the decision look
        # inconsistent with its own rule. The stored value follows the same sense.
        all_pos = [p.lower() for p in rec["pos"]]
        pos = next((p for p in all_pos if p in _KEEP_POS), all_pos[0])
        article = "an" if pos[:1] in "aeiou" else "a"
        # A fact about the WORD, held by Mercy, at TOOL provenance and WEAK strength.
        self.store.observe("word:%s" % token, pos, WEIGHT["weak"],
                           provenance="tool", subject=SELF)
        self.attempts.append({"token": token, "outcome": "integrated",
                              "pos": rec["pos"], "gloss": rec.get("gloss", ""),
                              "say": "I looked up %r — it's %s %s." % (token, article, pos)})
        return "integrated"


# --------------------------------------------------------------------------- data

def pilot_rows():
    rows = []
    for f in sorted(PILOT.glob("runs/*/turns.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def question_targets(rows):
    """-> Counter(token -> how many questions were spent on it)."""
    c = collections.Counter()
    n_q = 0
    for r in rows:
        for d in (r.get("diagnostics") or []):
            if d.get("event") == "question" and d.get("kind") in ("need_key", "need_value"):
                n_q += 1
                m = _TARGET.search(r.get("reply") or "")
                if m:
                    c[m.group(1).strip().lower()] += 1
    return c, n_q


def main() -> int:
    if not LEX.exists():
        print("missing %s — run lexicon_fetch.py once" % LEX.name)
        return 1
    lex, fetched, ua = load_lexicon()
    rows = pilot_rows()

    print("=" * 78)
    print("KNOWING — PREREGISTRATION_KNOWING.md, frozen before this instrument and")
    print("before any POS result for the pilot's question targets was seen.")
    print("OFFLINE: reads lexicon.json (fetched %s), never the network." % fetched[:19])
    print("=" * 78)

    # -- A3 coverage, first
    heap: dict = {}
    for r in rows:
        for f in ("input", "reply"):
            if r.get(f):
                inquiry.note(r[f], heap)
    twice = [t for t, n in heap.items() if n >= 2]
    covered = [t for t in twice if (lex.get(t) or {}).get("source")]
    cov = len(covered) / max(1, len(twice))
    print()
    print("  A3 COVERAGE")
    print("     lexicon entries              %4d   with a source %4d  (%.0f%%)"
          % (len(lex), sum(1 for r in lex.values() if r.get("source")),
             100.0 * sum(1 for r in lex.values() if r.get("source")) / max(1, len(lex))))
    print("     heap tokens seen >= 2        %4d   covered %4d  (%.0f%%)"
          % (len(twice), len(covered), 100 * cov))

    # -- A2 the check
    targets, n_q = question_targets(rows)
    print()
    print("  A2 — part of speech on the pilot's question targets")
    print("     DISCLOSED: the recovery regex caught %d of %d need_key/need_value"
          % (sum(targets.values()), n_q))
    print()
    print("     %-16s %-5s %-30s %s" % ("target", "asks", "part(s) of speech", "verdict"))
    print("     " + "-" * 68)
    suppressed = kept = 0
    adverb_only = []
    for tok, n in targets.most_common():
        keep, why = worth_pursuing(lex, tok)
        pos = pos_of(lex, tok)
        if keep:
            kept += n
        else:
            suppressed += n
            adverb_only.append((tok, n))
        print("     %-16s %-5d %-30s %s"
              % (tok[:16], n, ",".join(pos)[:30] or "(unknown)",
                 "pursue" if keep else "DECLINE"))

    reading_kept = worth_pursuing(lex, "reading")[0]
    print()
    print("     questions declined %d   preserved %d" % (suppressed, kept))
    print("     `reading` preserved: %s   <- A2's second clause; a rule that kills"
          % ("YES" if reading_kept else "NO"))
    print("        `reading` has rebuilt the blacklist and fails regardless.")

    # -- A1 capability
    print()
    print("  A1 — the knowing loop over the pilot's gaps")
    s = BeliefStore(capacity=256)
    genesis(s)
    ag = KnowingAgent(s, lex)
    known: set = set()
    gaps = []
    h2: dict = {}
    for r in rows:
        if r.get("input"):
            inquiry.note(r["input"], h2)
        g = inquiry.top_unknown(h2, known=known, asked=gaps)
        if g and g not in gaps:
            gaps.append(g)
            ag.attempt(g)
    counts = collections.Counter(a["outcome"] for a in ag.attempts)
    print("     gaps detected %d" % len(ag.attempts))
    for k in ("integrated", "honest_failure", "declined"):
        print("        %-16s %3d" % (k, counts[k]))
    other = set(counts) - {"integrated", "honest_failure", "declined"}
    print("     fourth outcome: %s" % (sorted(other) if other else "NONE"))
    print()
    print("     what it said, with the gloss it used (a fabricated gloss is visible here):")
    for a in ag.attempts[:12]:
        print("        [%-14s] %-46s %s"
              % (a["outcome"], a.get("say", "(no utterance)")[:46], a.get("gloss", "")[:28]))

    tool_beliefs = [b for b in s.by_id.values() if b.provenance == "tool"]
    statuses = collections.Counter(b.status for b in tool_beliefs)
    print()
    print("     beliefs written at provenance=tool: %d   statuses %s"
          % (len(tool_beliefs), dict(statuses)))
    if tool_beliefs:
        b = tool_beliefs[0]
        print("        e.g. %s = %s   status=%s  confidence=%.3f"
              % (b.key, b.value, b.status, b.truth.confidence))
        print()
        print("     FINDING, and it sharpens the gated fix: the prereg said an integrated")
        print("     lookup would land PROVISIONAL. It lands **VALIDATED** — nothing")
        print("     contests a fresh key, so `_select_apply` returns COMMIT_ACTIVE_NEW.")
        print("     Combined with _PROVENANCE_WEIGHT['tool'] = 1.0, a looked-up fact")
        print("     becomes an ACTIVE belief at the same trust as the user's direct word.")
        print("     Not fixed here (no src/ change), and more urgent than previously filed.")

    # -- scored
    print()
    print("=" * 78)
    print("  A1  three outcomes, no fourth, no fabricated gloss   %s"
          % ("HELD  " if not other else "BROKEN"))
    print("  A2  adverb-only declined AND `reading` preserved     %s   (%d declined)"
          % ("HELD  " if reading_kept and adverb_only else "BROKEN", suppressed))
    print("  A3  coverage >= 60%% of heap tokens seen twice        %s   (%.0f%%)"
          % ("HELD  " if cov >= 0.60 else "BROKEN", 100 * cov))
    print()
    print("  A4 was PREDICTED TO FAIL: that the lookup supplies the KEY. It does not.")
    print("     Four of six KP-LIVE oracle keys are facts about the PERSON — `late ->")
    print("     work pattern` because this user works late. Nothing here recovers that.")
    print()
    print("  A5 COUNTER-PREDICTION, and it is NOT answered here: declining %d questions" % suppressed)
    print("     is a QUESTION-COUNT change. The coverage packet's role filter cut")
    print("     `carefully` 10->5 and left BINDINGS UNCHANGED. Bindings cannot be")
    print("     measured offline on a non-adaptive replay, so no benefit is claimed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
