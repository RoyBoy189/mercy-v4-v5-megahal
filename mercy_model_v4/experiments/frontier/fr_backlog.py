"""BACKLOG — pressure accumulates on unresolved material; past a threshold it discharges.

Roy's proposal 2026-09-19. Named for what it does, NOT "crystallization": that word
names a FALSIFIED token-dynamics result (`CRYSTALLIZATION_NOTE_20260911.md` §1a) and
`MERCY_TO_PRESENT_HISTORY_THESIS` lists "naming reuse that hid architectural breaks"
as a recurring drift in this line.

WHAT IT IS. Every abstention leaves content spans that never became beliefs. Today they
vanish. Here they accumulate per (value) with a count, and when enough distinct items have
recurred enough times, Mercy says so — once — naming the things it keeps hearing and
cannot place.

WHY THIS MIGHT WORK WHERE _maybe_ask DID NOT:

  _maybe_ask   reactive, per-turn, gated on the KEY WORD appearing in the text --
               structurally blind to the ~75% of utterances that carry only a value.
               Measured: fires on 1.8% of failures; AL5 42 asks -> 6 writes -> 0 correct.
  backlog      the trigger is ACCUMULATED RECURRENCE, not a token match. Ranking by
               "came up N times and never resolved" surfaced `leeds`(11) `cat`(7)
               `ollama`(6) as the top three of 1,038 candidates in one session.

AND THE ANSWER SHAPE IS THE POINT. Asking "you keep mentioning leeds -- what is it to
you?" invites "leeds is my city" / "my city is leeds" -- the ONE frame the parser
already handles. The shape hint gets the same structure by reciting the manual, which
the 31B partner rejected explicitly twice ("don't explain the manual", "stop with the
help menu") before frustration set in at turn 5.

NOT VALIDATED OFFLINE, AND CANNOT BE. The discharge changes Mercy's reply, so the
partner's next turn differs; non-adaptive replay is blind to it (AL3's recorded limit).
Offline can only check the blurt's CONTENT is sane. Effect requires a live run.

NOTHING under src/ is touched. This is an Agent subclass -- the WP3/CB5 device.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "fragments"))

from mercy_v4 import perception  # noqa: E402
from mercy_v4.agent import Agent, Reply  # noqa: E402

from f1_f3_candidates import candidates  # noqa: E402

# --- what counts as pressure ------------------------------------------------
#: A span must recur at least this often before it can enter the backlog. From the
#: PIPE-2 finding that a span seen once in 2,880 turns is near-zero evidence.
#: Swept per cell at 3 and 4 AFTER the referentiality filter: 4 fires in 1-2 of 6
#: cells, 3 fires in 3 of 6 and additionally surfaces `bus` `tea` `roaster` `home`.
#: Chosen at 3 because a mechanism that fires in a sixth of sessions cannot be
#: measured live, and the cost is bounded by MIN_REFERENTIAL below.
MIN_RECUR = 3
#: Distinct qualifying items needed before the pressure discharges.
THRESHOLD = 3
#: How many to name. More than this reads as a dump rather than a question.
NAME_AT_MOST = 3
#: At most this many discharges per session. ONE, not two, and the dry run is the
#: reason: on BOTH corpora the second discharge was visibly worse than the first --
#: `leeds/cat/time` then `leeds probably/york/days`; `leeds/coffee/work` then
#: `format/glitch/anaylzer`. The first discharge consumes the real content, so what
#: re-accumulates is debris from a conversation that has already gone bad. Asking
#: twice spends the partner's patience on the weaker question.
MAX_DISCHARGES = 1

#: Closed-class residue. `candidates()` is "dumb on purpose"; the measured backlog
#: surfaced `probably` `that's` `dont` `u r` `know` above real content on one corpus.
_STOP = {
    "probably", "thats", "that", "dont", "don", "know", "something", "some", "worry",
    "wasnt", "matter", "really", "actually", "right", "okay", "sure", "mean", "said",
    "tell", "told", "want", "need", "give", "take", "make", "look", "keep", "let",
    "put", "come", "went", "lets", "move", "drop", "whatever", "stuff", "thing",
    "help", "all", "now", "here", "there", "back", "done", "whats", "lyk", "u", "ur",
    "im", "ive", "its", "youre", "cant", "wont", "isnt", "just", "yeah", "one",
    # Discourse adverbs -- the same closed class as `whatever`/`now`/`here`/`back`
    # above, which the list simply did not finish. Added after the dry run emitted
    # the span `anaylzer instead`. None of the real items (leeds, cat, coffee, bus,
    # tea, roaster, home, logs, ollama) is a discourse adverb, so this cannot cost one.
    "instead", "anyway", "then", "next", "also", "still", "again", "mostly",
    "usually", "ever", "never", "quite", "pretty", "kinda", "sorta", "maybe",
}
_CONTRACTION = re.compile(r"^(that|you|don|wasn|isn|doesn|didn|u|i|it)('|\s)?(s|re|t|r|m|ve)?$", re.I)

#: Meta markers: the partner talking about the interaction rather than their world.
#: Measured at 38.8% of abstentions, and the 31B corpus's backlog was dominated by
#: them (`move` 59x, `lets just drop` 19x) because that is what recurs once Mercy
#: has already failed.
_META = re.compile(r"\b(you|your|ur|u r|loop|drop|move on|listen|manual|menu|point)\b", re.I)

# --- referentiality ---------------------------------------------------------
# A first dry run produced "you keep mentioning 'anyway', 'instead' and 'weird'",
# which is exactly what earned "you're being werid" from the 31B partner. The
# surviving junk is all NON-REFERENTIAL -- it names no thing. Without a POS tagger
# (and a model is excluded), the available syntactic cue is whether the span ever
# occurs after a determiner or preposition. Measured on the live corpora:
#
#   leeds 100%/94%   cat 100%/100%   ollama 67%   coffee 57%     <- real
#   anyway 0%   instead 0%/1%   leave 0%   next 0%   "don't worry" 0%   <- junk
#
# Known cost, stated: `logs` scores 0%/22% and is dropped, because it occurs as
# "reading logs" / "experiment logs" -- modified by a NOUN, not a determiner. One
# real item lost for five junk items dropped.
#
# The threshold is NOT tuned: 0.4 and 0.5 give byte-identical ripe sets on all 12
# cells. The separation is binary on this data, so 0.5 is a statement about the
# split, not a fitted parameter.
#
# A FIRST-PERSON filter was tested here and REJECTED, measured: `looping` 31/31,
# `we're` 33/33, `werid` 20/22 and `instead` 44/53 all score high, while the real
# `cat` scores 1/6. It rejects facts and admits junk -- worse than no filter.
_DETPREP = (r"(?:the|a|an|my|your|this|that|some|more|another|"
            r"in|at|to|from|with|of|about|on|near|by)")
MIN_REFERENTIAL = 0.5


def _referential_hits(text: str, span: str) -> int:
    return len(re.findall(r"\b%s\s+%s\b" % (_DETPREP, re.escape(span)), text, re.I))


# --- recurrence is counted over NEAR-DUPLICATE CLUSTERS ---------------------
# Amendment 3. The first live run counted OCCURRENCES and the 1B partner collapsed
# into repeating one sentence 199 times, so the only discharge fired on three spans
# from a single repeated sentence. Counting distinct utterance STRINGS (Amendment 2)
# fixes that partner and NOT the cloud one: measured on the recorded corpora, the 31B
# never repeats verbatim (0 of 487 turns under abstention pressure) but paraphrase-
# loops at 32.0%. Every paraphrase is a distinct string, so string-counting leaves the
# trigger just as inflated by another route.
#
# So an utterance joins a cluster if it shares >=0.6 token Jaccard with one already
# seen, and a span's recurrence is the number of distinct CLUSTERS it appeared in.
# Measured effect (see STATE_BACKLOG.md):
#
#   1B  rep1 collapsed   leeds 54 -> 4        degenerate repetition deflated
#   31B rep0 healthy     work 12 -> 11        real content preserved
#   31B rep2 junk        format 5 -> below 3  the known junk blurt no longer fires
JACCARD_SAME = 0.6

_WORD = re.compile(r"[a-z']+")


def _toks(s: str):
    return set(_WORD.findall((s or "").lower()))


def worth_asking(span: str) -> bool:
    s = span.strip().lower()
    if len(s) < 3 or s in _STOP or _CONTRACTION.match(s):
        return False
    w = s.split()
    if all(x in _STOP for x in w):
        return False
    # A name does not begin or end in a hedge. `candidates()` is a sliding window, so
    # it emits `leeds probably` and `working york probably` alongside `leeds` -- the
    # edge stop word is an extraction artifact, and the clean span is already in the
    # backlog on its own. Only ALL-stop spans were rejected before, so these survived.
    if w[0] in _STOP or w[-1] in _STOP:
        return False
    if not perception.canonical_key(s):
        return False
    return True


class BacklogAgent(Agent):
    """Mercy, plus a backlog that discharges under pressure.

    Everything else is the shipped agent: the discharge only ever replaces the text
    of a reply that was ALREADY an abstention, so no belief path changes and no
    utterance that Mercy understood is affected.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.backlog: dict = {}                 # span -> set of cluster ids
        self.occurrences: Counter = Counter()   # span -> raw count (referentiality base)
        self.referential: Counter = Counter()   # of those, how many named a thing
        self.clusters: list = []                # token sets, one per near-duplicate group
        self.meta_pressure = 0
        self.discharges = 0
        self.discharged_items: list = []

    def _cluster_of(self, text: str) -> int:
        """Which near-duplicate group this utterance belongs to (Amendment 3)."""
        tt = _toks(text)
        if not tt:
            return -1
        for i, ct in enumerate(self.clusters):
            u = tt | ct
            if u and len(tt & ct) / float(len(u)) >= JACCARD_SAME:
                return i
        self.clusters.append(tt)
        return len(self.clusters) - 1

    # -- what Mercy already holds, so the backlog never asks about a known value --
    def _known_values(self):
        out = set()
        for b in self.store.by_id.values():
            if b.subject.startswith("user:") and b.status in ("VALIDATED", "PROVISIONAL"):
                cv = perception.canonical_key(str(b.value))
                if cv:
                    out.add(cv)
        return out

    def ripe(self):
        """Backlog items that have recurred enough, still name a thing, and are unresolved."""
        known = self._known_values()
        out = []
        for s, cl in self.backlog.items():
            n = len(cl)                       # DISTINCT near-duplicate clusters
            if n < MIN_RECUR:
                continue
            if self.referential[s] / float(self.occurrences[s]) < MIN_REFERENTIAL:
                continue                      # recurs, but names nothing
            if perception.canonical_key(s) in known:
                continue
            out.append((n, s))
        out.sort(reverse=True)
        return out

    def compose(self, items):
        """The discharge. Asks what the THING is to the speaker, which invites
        `X is my Y` -- the frame the parser handles -- without reciting a manual."""
        names = [s for _n, s in items[:NAME_AT_MOST]]
        if len(names) == 1:
            body = "%r" % names[0]
        else:
            body = ", ".join(repr(n) for n in names[:-1]) + " and %r" % names[-1]
        return ("Something I should say: you keep mentioning %s and I've never worked "
                "out what they are to you. Could you tell me — what is each one?" % body)

    def handle(self, text: str) -> Reply:
        reply = super().handle(text)
        if reply.act != "abstain":
            return reply                      # only ever replaces an abstention

        low = (text or "").lower()
        if _META.search(low):
            self.meta_pressure += 1           # counted, never asked about
        else:
            cid = self._cluster_of(text or "")
            for span in set(candidates(text or "")):
                if worth_asking(span):
                    self.backlog.setdefault(span, set()).add(cid)
                    self.occurrences[span] += 1
                    if _referential_hits(text or "", span):
                        self.referential[span] += 1

        if self.discharges >= MAX_DISCHARGES:
            return reply
        items = self.ripe()
        if len(items) < THRESHOLD:
            return reply

        self.discharges += 1
        self.discharged_items.append([s for _n, s in items[:NAME_AT_MOST]])
        for _n, s in items[:NAME_AT_MOST]:
            self.backlog.pop(s, None)         # discharged; do not re-ask
            self.referential.pop(s, None)
            self.occurrences.pop(s, None)
        return Reply(self.compose(items), "abstain", ops=reply.ops)


__all__ = ["BacklogAgent", "worth_asking", "MIN_RECUR", "THRESHOLD",
           "NAME_AT_MOST", "MAX_DISCHARGES", "MIN_REFERENTIAL"]


# ---------------------------------------------------------------------------
# Offline dry run. NOT a result and cannot be one: replaying a recorded partner
# is blind to the discharge's effect, because the discharge changes Mercy's reply
# and a recording cannot answer it (AL3's recorded limit). This checks ONE thing
# -- that the blurt names sane content -- before anything is spent live.
#
#     py -3 experiments/frontier/fr_backlog.py
# ---------------------------------------------------------------------------
#: PER CELL, never pooled. A pooled replay runs one agent over 720 turns and 12
#: repetitions of the same partner script, which inflates every count and fires
#: discharges a single 120-turn cell would never reach. The live topology is one
#: agent per cell; the dry run must match it or it measures a different mechanism.
_CORPORA = {
    "mirror-20260913 (1B)": "runs/mirror-20260913T042916Z/mirror/*",
    "mirror-cloud   (31B)": "runs/mirror-cloud-20260915T221148Z/mirror/*",
}


def _dry() -> int:
    import glob
    import json

    print("=" * 78)
    print("BACKLOG dry run — content sanity only. Zero API calls. No src/ writes.")
    print("MIN_RECUR=%d THRESHOLD=%d NAME_AT_MOST=%d MIN_REFERENTIAL=%.2f"
          % (MIN_RECUR, THRESHOLD, NAME_AT_MOST, MIN_REFERENTIAL))
    print("=" * 78)

    for label, pat in _CORPORA.items():
        cells = sorted(glob.glob(str(REPO / pat)))
        if not cells:
            print("\n  %s — no transcripts found" % label)
            continue
        print("\n  %s — %d cells" % (label, len(cells)))
        fired = 0
        for cell in cells:
            ag = BacklogAgent(hint=False)
            turns = 0
            for p in sorted(glob.glob(str(Path(cell) / "day_*.jsonl"))):
                for line in Path(p).read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    if r.get("kind") or not r.get("them"):
                        continue
                    turns += 1
                    before = ag.discharges
                    out = ag.handle(r["them"])
                    if ag.discharges > before:
                        fired += 1
                        print("      %-6s turn %3d/%d  %s"
                              % (Path(cell).name, turns, turns, out.text.split(": ", 1)[-1]))
            if not ag.discharges:
                top = sorted(((len(c), s) for s, c in ag.backlog.items()
                              if len(c) >= MIN_RECUR), reverse=True)[:3]
                print("      %-6s turns %3d  NO DISCHARGE  ripe=%d  top=%s"
                      % (Path(cell).name, turns, len(ag.ripe()),
                         ", ".join("%s(%d)" % (s, n) for n, s in top) or "-"))
        print("      -> fired in %d of %d cells" % (fired, len(cells)))
    return 0


if __name__ == "__main__":
    raise SystemExit(_dry())
