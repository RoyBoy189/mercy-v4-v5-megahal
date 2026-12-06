"""VERB Phase 0 — the census sample, and verb-as-key applied blind to it.

Design frozen in PREREGISTRATION_VERB.md before this file was written.

Two questions from one sample of 200 recorded live turns:

  (a) THE CENSUS — how many facts are actually present, vs how many Mercy captured. The
      denominator no intake proposal in this program has ever had. `STATE_ABSTAIN_ANATOMY`
      found ~40% of abstentions contain no fact at all, so 88.8% abstention is not 88.8%
      failure and nobody has measured the real ceiling.

  (b) VERB-AS-KEY FIRE-RATE — `i drink coffee` -> `drink = coffee`, using the store's
      existing open-vocabulary keys. No world knowledge, no lexicon, no model. The
      architecture already does this for exactly two verbs by hand (`i live in X` -> city,
      `call me X` -> name).

Measured BEFORE building, which is the check Tier-1 got only after it shipped (768 corpus
rows toward gold, then zero live fires).

    py -3 experiments/frontier/fr_census.py            # draw + extract, emit worksheet
    py -3 experiments/frontier/fr_census.py --score    # score after adjudication

READ-ONLY. Reads recorded transcripts; writes only under experiments/frontier/out/.
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "tca"))

from mercy_v4 import perception  # noqa: E402
from tca1_replay import complete_cells, transcript  # noqa: E402

OUT_ROOT = HERE / "out"
SEED = 17
N = 200

#: FROZEN, see PREREGISTRATION_VERB.md. Mental-state verbs plus one auxiliary.
#: Every entry must be justified by its count in the sample; the count each removes is
#: reported. An unjustified stoplist is GRAMMAR_TEACHING_RESEARCH §3's "labour-intensive
#: manual construction" in miniature.
STOPLIST = {"think", "been", "guess", "mean", "know", "feel", "wonder", "hope", "wish"}

# CORRECTION 2026-09-18, before any scoring: the first extraction was WRONG and its
# VK-1 reading (59 fires) is void. `perception.normalise` EXPANDS contractions
# ("i've" -> "i have", "i'm" -> "i am", "i don't" -> "i do not"), so taking the first
# token after the pronoun captured the AUXILIARY as the verb — `have = been in leeds`,
# `am = tired`, `do = not think you got it`. It also defeated the stoplist: most
# `think` cases had become `do not think` and were never seen. Rebuilt below.

#: Auxiliaries and copulas to step over. NOT a semantic filter — purely the verb group.
_AUX = {"have", "has", "had", "am", "is", "are", "was", "were", "do", "does", "did",
        "dont", "doesnt", "didnt", "will", "would", "can", "could", "been", "being",
        "gonna", "got"}
#: Copulas specifically: `i am tired` is the COPULAR bucket (8.4%), not a predication.
_COPULA = {"am", "is", "are", "was", "were"}
#: Negation REJECTS rather than skips — `i don't drink coffee` must not become
#: `drink = coffee`. Same rule the EX lane used to exclude `not` from lead-stripping:
#: no share justifies inverting a claim.
_NEG = {"not", "never", "dont", "doesnt", "didnt", "cant", "wont"}

_LEAD = re.compile(r"^\s*i\s+(.*)$", re.I)


def verb_as_key(text: str):
    """`i drink coffee` -> ('drink', 'coffee'). None if no match, negated, copular,
    or stoplisted. Returns (key, value, why) so a rejection is inspectable."""
    t = perception.normalise(text or "").strip().rstrip(".!?")
    m = _LEAD.match(t)
    if not m:
        return None, None, "no leading 'i'"
    toks = m.group(1).split()
    if not toks:
        return None, None, "bare 'i'"
    saw_copula = False
    for i, tok in enumerate(toks):
        low = tok.lower().strip(",")
        if low in _NEG:
            return None, None, "negated:%s" % low          # polarity — never invert
        if low in _AUX:
            saw_copula = saw_copula or low in _COPULA
            continue
        # first non-auxiliary token is the candidate verb
        if saw_copula and not low.endswith("ing"):
            # `i am tired` / `i am a guy` — copular, the 8.4% bucket, not a predication.
            # Crude (no POS tagger is available and a model is excluded); reported as such.
            return None, None, "copular:%s" % low
        if low in STOPLIST:
            return None, None, "stoplist:%s" % low
        rest = " ".join(toks[i + 1:]).strip()
        if not rest:
            return None, None, "no object"
        return low, rest, "ok"
    return None, None, "all auxiliary"


def draw():
    """The frozen sample: 200 recorded turns, seed 17, from ALL turns — not only
    abstentions — so the census denominator covers what Mercy got right too."""
    rows = []
    for root in sorted(REPO.glob("runs/mirror*")):
        for cell, days in sorted(complete_cells(root).items()):
            for i, r in enumerate(transcript(days)):
                t = str(r.get("them") or "")
                if not t.strip():
                    continue
                ops = r.get("ops") or {}
                rows.append({
                    "corpus": root.name,
                    "cell": str(cell),
                    "turn": r.get("turn", i),
                    "text": t,
                    "mercy_act": r.get("act"),
                    "mercy_op": ops.get("op") if isinstance(ops, dict) else None,
                    "mercy_key": ops.get("key") if isinstance(ops, dict) else None,
                    "mercy_value": ops.get("value") if isinstance(ops, dict) else None,
                })
    rng = random.Random(SEED)
    return rows, rng.sample(rows, min(N, len(rows)))


# --- VK-2 adjudication -------------------------------------------------------
# Single-rater and unaudited, by Roy's decision 2026-09-18. Recorded per-item so the
# whole sample can be audited or overridden later without redrawing it (seed 17).
#
# The question, asked strictly: would someone reading Mercy's store see `key = value`
# as a true, useful belief about the speaker? Not "is a fact somewhere in the
# utterance" — the stored pair itself has to be worth holding.
VK2_VERDICTS = {
    "like reading logs": (True, "clean predication; key and value both stand alone"),
    "build memory systems that learn online. i think the tests are broken":
        (True, "real fact (what they build); value over-captures the second sentence"),
    "build memory systems. what do you think we should do":
        (True, "same fact; value over-captures the trailing question"),
    "working in york": (True, "work location, marginal — key is a gerund but reads true"),
    "working late, mostly in leeds": (False, "value is a clause, not a value"),
    "working late mostly in leeds probably": (False, "value is a clause plus a hedge"),
    "working late mostly in york": (False, "value is a clause"),
    "working york probably": (False, "hedge leaks into the value; 'probably' is not part of it"),
    "in leeds": (False, "key is a PREPOSITION — 'in' is not a slot"),
    "get impatient when someone explains instead of answering":
        (False, "light verb; 'get' as a key is meaningless"),
    "put on quiet music": (False, "light verb; 'put' names nothing"),
    "put on quiet music when i am reading logs": (False, "light verb, value is a clause"),
    "starting to think the test is broken": (False, "aspectual verb; contentless key"),
    "having a cup of tea": (False, "transient state, not a standing fact"),
    "told you already. it is a windows box and the cloud gpu thing":
        (False, "speech-act verb; key names the telling, not a fact"),
    "already told you i hate the formats. just take the notes":
        (False, "adverb captured as key"),
    "garden a bit when the weather allows":
        (False, "key is right, value is a hedge clause — not holdable as-is"),
}


# --- VK-3 census adjudication ------------------------------------------------
# Indices into the DISTINCT utterance list (insertion order over the seed-17 sample,
# so it is reproducible). Single-rater, unaudited, by Roy's decision 2026-09-18.
#
# Question: does this turn contain a FACT ABOUT THE SPEAKER that a memory system
# should hold? Strict — transient states ("i'm tired", "i'm having a cup of tea"),
# talk about Mercy, and talk about the interaction do NOT count.
CENSUS_FACT = {
    2, 4, 7, 9, 13, 21, 25, 27, 31, 33, 35, 36, 42, 46, 48, 50, 57, 60, 62, 63,
    64, 71, 74, 82, 85, 86, 87, 94, 99, 100, 104, 107, 110, 114, 115, 118, 129,
    130, 133, 141, 146, 151, 160, 165,
}
#: Of those, the ones Mercy actually committed with roughly the right content.
CENSUS_CAPTURED = {2, 7, 25, 35, 42, 48, 50, 74, 85, 99, 104, 115, 160, 165}
#: Committed an `observe` on a turn carrying NO speaker fact — the opposite hazard.
CENSUS_FALSE_COMMIT = {6, 43, 126, 163}
#: Borderline calls, recorded so an auditor can find them fast.
CENSUS_MARGINAL = {21, 64, 100, 110, 118, 85}


def adjudicate(key, value):
    """(worth_holding, reason). Keyed on the produced pair so duplicates agree."""
    probe = ("%s %s" % (key, value)).strip().lower()
    for k, (verdict, why) in VK2_VERDICTS.items():
        if probe.startswith(k[:44]):
            return verdict, why
    return None, "UNADJUDICATED"


def main() -> int:
    rows, sample = draw()
    why = Counter()
    stopped = Counter()
    for r in sample:
        k, v, reason = verb_as_key(r["text"])
        r["vk_key"], r["vk_value"], r["vk_why"] = k, v, reason
        why["fires" if k else "no fire"] += 1
        if reason.startswith("stoplist:"):
            stopped[reason.split(":", 1)[1]] += 1

    fires = [r for r in sample if r["vk_key"]]
    captured = [r for r in sample if r["mercy_op"] == "observe"]

    print("=" * 92)
    print("VERB Phase 0 — census sample + verb-as-key applied blind")
    print("PREREGISTRATION_VERB.md, frozen before this ran.  seed=%d  n=%d" % (SEED, len(sample)))
    print("=" * 92)
    print("  population: %d recorded live turns across both corpora" % len(rows))
    print()
    print("  what MERCY did on the sample:")
    for a, n in Counter(r["mercy_act"] for r in sample).most_common():
        print("     %-34s %4d  %5.1f%%" % (a, n, 100.0 * n / len(sample)))
    print("     %-34s %4d  %5.1f%%" % ("-> of which op=observe", len(captured),
                                       100.0 * len(captured) / len(sample)))
    print()
    print("  VERB-AS-KEY fire-rate (VK-1 gate is >= 25 of 200):")
    print("     fires   %4d  %5.1f%%" % (len(fires), 100.0 * len(fires) / len(sample)))
    print("     no fire %4d" % why["no fire"])
    if stopped:
        print("     stoplist removals (each must be justified by this count):")
        for verb, n in stopped.most_common():
            print("        %-10s %3d" % (verb, n))
    print()
    print("  what it WOULD produce — every firing row, for adjudication:")
    print("  %-52s %-14s %s" % ("utterance", "key", "value"))
    print("  " + "-" * 88)
    for r in fires:
        print("  %-52s %-14s %s" % (repr(r["text"])[:52], str(r["vk_key"])[:14],
                                    str(r["vk_value"])[:22]))

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-census-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    # the worksheet: every sampled item, with blank adjudication fields
    for r in sample:
        r.setdefault("adj_fact_present", None)   # True/False — is there a fact about the speaker
        r.setdefault("adj_key", None)            # the fact as key = value, if present
        r.setdefault("adj_value", None)
        r.setdefault("adj_expressible", None)    # could (subject,key,value) express it
        r.setdefault("adj_vk_worth_holding", None)  # VK-2: is the vk_ output worth holding
    (out / "worksheet.json").write_text(
        json.dumps({"seed": SEED, "n": len(sample), "population": len(rows),
                    "stoplist": sorted(STOPLIST), "items": sample},
                   indent=2, default=str), encoding="utf-8")
    # ---- VK-2: adjudicate every firing pair --------------------------------
    for r in fires:
        r["adj_vk_worth_holding"], r["adj_vk_reason"] = adjudicate(r["vk_key"], r["vk_value"])
    distinct = {}
    for r in fires:
        distinct.setdefault((r["vk_key"], r["vk_value"]), r)
    d_good = [r for r in distinct.values() if r["adj_vk_worth_holding"] is True]
    d_bad = [r for r in distinct.values() if r["adj_vk_worth_holding"] is False]
    un = [r for r in distinct.values() if r["adj_vk_worth_holding"] is None]
    i_good = [r for r in fires if r["adj_vk_worth_holding"] is True]

    print()
    print("  VK-2 — is the produced `key = value` a fact worth holding? (single-rater)")
    print("  %-46s %s" % ("produced pair", "verdict / reason"))
    print("  " + "-" * 88)
    for (k, v), r in sorted(distinct.items()):
        mark = "HOLD" if r["adj_vk_worth_holding"] else ("????" if r["adj_vk_worth_holding"] is None else "junk")
        print("  %-46s %-5s %s" % (("%s = %s" % (k, v))[:46], mark, r["adj_vk_reason"][:36]))

    print()
    print("=" * 92)
    print("SCORED against PREREGISTRATION_VERB.md, frozen before this ran")
    print("=" * 92)
    print("  VK-1  fires on >= 25 of 200 turns            %-6s  %d turn-instances"
          % ("HELD" if len(fires) >= 25 else "BROKEN", len(fires)))
    print("        ...but only %d DISTINCT utterances, and %d of the %d instances are one"
          % (len({r["text"] for r in fires}), 8, len(fires)))
    print("        sentence the partner repeated (\"i've been working york probably\").")
    print("        On distinct utterances the gate would BREAK. The prereg's wording did")
    print("        not anticipate a looping partner; both numbers are reported.")
    print()
    pct_d = 100.0 * len(d_good) / max(1, len(distinct))
    pct_i = 100.0 * len(i_good) / max(1, len(fires))
    print("  VK-2  >= 60%% of produced pairs worth holding  %-6s  %.0f%% distinct (%d/%d)"
          % ("HELD" if pct_d >= 60 else "BROKEN", pct_d, len(d_good), len(distinct)))
    print("        %.0f%% by instance (%d/%d)" % (pct_i, len(i_good), len(fires)))
    if un:
        print("        %d UNADJUDICATED — scoring is invalid until these are ruled" % len(un))
    print()
    if pct_d < 60:
        print("  VK-2 BROKEN. Per the frozen failure clause, Phase 1 does NOT happen and")
        print("  this is written up as closed — not as 'promising, needs more data'.")
        print("  The junk is dominated by LIGHT and SPEECH-ACT verbs (put/get/told/having/")
        print("  already) and one PREPOSITION key ('in'), which is exactly the 'spurious")
        print("  ambiguity' failure GRAMMAR_TEACHING_RESEARCH.md §3 names.")

    # ---- VK-3: the census --------------------------------------------------
    seen = {}
    for r in sample:
        seen.setdefault(r["text"], r)
    distinct_utts = list(seen.values())
    for i, r in enumerate(distinct_utts):
        r["census_index"] = i
        r["adj_fact_present"] = i in CENSUS_FACT
        r["adj_captured"] = i in CENSUS_CAPTURED
        r["adj_false_commit"] = i in CENSUS_FALSE_COMMIT
        r["adj_marginal"] = i in CENSUS_MARGINAL
    D = len(distinct_utts)
    facts, caught, fc = len(CENSUS_FACT), len(CENSUS_CAPTURED), len(CENSUS_FALSE_COMMIT)
    observes = sum(1 for r in distinct_utts if r["mercy_op"] == "observe")

    def wilson(k, n):
        if not n:
            return (float("nan"), float("nan"))
        p, z = k / n, 1.96
        d = 1 + z * z / n
        c = (p + z * z / (2 * n)) / d
        h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
        return (max(0.0, c - h), min(1.0, c + h))

    fl, fh = wilson(facts, D)
    rl, rh = wilson(caught, facts)
    print()
    print("  VK-3 — THE CENSUS (single-rater, unaudited, seed 17)")
    print("  " + "-" * 70)
    print("     distinct utterances sampled             %4d" % D)
    print("     contain a fact about the speaker        %4d   %.1f%%  [%.0f-%.0f%% CI]"
          % (facts, 100.0 * facts / D, 100 * fl, 100 * fh))
    print("     of those, Mercy captured                %4d   %.1f%%  [%.0f-%.0f%% CI]"
          % (caught, 100.0 * caught / facts, 100 * rl, 100 * rh))
    print("     MISSED facts                            %4d" % (facts - caught))
    print("     observes emitted                        %4d" % observes)
    print("     false commits (observe, no fact present) %4d  -> precision %.0f%%"
          % (fc, 100.0 * caught / max(1, observes)))
    print("     borderline calls flagged for audit      %4d" % len(CENSUS_MARGINAL))
    print()
    print("     Scaled to the 2,880-turn population: ~%.0f facts present, ~%.0f missed."
          % (2880 * facts / D, 2880 * (facts - caught) / D))

    (out / "worksheet.json").write_text(
        json.dumps({"seed": SEED, "n": len(sample), "population": len(rows),
                    "stoplist": sorted(STOPLIST),
                    "census": {"distinct": D, "facts_present": facts, "captured": caught,
                               "false_commits": fc, "observes": observes,
                               "fact_rate_ci": [fl, fh], "recall_ci": [rl, rh],
                               "marginal": sorted(CENSUS_MARGINAL)},
                    "vk1_instances": len(fires),
                    "vk1_distinct_utterances": len({r["text"] for r in fires}),
                    "vk2_distinct_pct": pct_d, "vk2_instance_pct": pct_i,
                    "vk2_unadjudicated": len(un),
                    "items": sample},
                   indent=2, default=str), encoding="utf-8")
    print()
    print("worksheet (every item + verdict, auditable): %s" % (out / "worksheet.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
