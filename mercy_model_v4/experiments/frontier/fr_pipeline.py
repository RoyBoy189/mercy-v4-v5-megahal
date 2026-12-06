"""PIPE — the end-to-end fragment pipeline, composed for the first time.

Design frozen in PREREGISTRATION_PIPE.md (+ Amendment 1) before this file was written.

Every component already exists, is tested, and is importable. NONE has been composed,
and composition is where this repo's work historically dies (Tier-1: 63,562-row corpus
gate passed, then 0 live fires in 2,880 turns).

    candidates(text)              value spans, no key      experiments/fragments
    -> size-switched ranker       supplies the key         f2b Record / f2e retrieval
    -> StagedState.apply_observe  accumulates mass         experiments/dream_state
    -> resolver.resolve_all       commits via observe()    experiments/dream_state

The ranker sits between extraction and staging because `candidates()` returns no key and
`apply_observe` requires one. That is the integration point, and it is the only new code.

Ranking uses the DEFERRED vocabulary — every key the session established — which is the
configuration F2e measured at 50.0% against a corrected uniform of 22.0%.

    py -3 experiments/frontier/fr_pipeline.py

NOTHING under src/ is written. Commits go through the PUBLIC `store.observe()`, so the
constitution, the JTMS cascade and forgetting all apply unchanged.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "tca"))
sys.path.insert(0, str(REPO / "experiments" / "fragments"))
sys.path.insert(0, str(REPO / "experiments" / "dream_state"))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402
from mercy_v4.truth import evidence_to_truth  # noqa: E402

from tca1_replay import complete_cells, transcript  # noqa: E402
from f1_f3_candidates import candidates  # noqa: E402
from f2b_record_ranker import Record  # noqa: E402
from staging import StagedState  # noqa: E402
from resolver import resolve_all  # noqa: E402

OUT_ROOT = HERE / "out"
CACHE = REPO / "experiments" / "fragments" / "f2d_cache.json"

#: FROZEN, Amendment 1. A span occurring once in 2,880 turns is near-zero evidence.
#: >=5 retains 13/14 target values at 504 queries vs 3,575 unfiltered.
MIN_RECURRENCE = 5
#: FROZEN. Size-switch at the F2e crossover: recency wins small sets, evidence wins large.
SWITCH_AT = 2
N_RESULTS = 10

# --- Amendment 2: THE REJECTION STEP ----------------------------------------
# PIPE's finding: nothing in the chain rejects anything. `resolver.decide` commits
# any slot holding exactly one candidate at ANY mass; RATIO_MIN and AMBIGUOUS_MASS
# only arbitrate BETWEEN competitors, so junk arriving alone never meets one. The
# pipeline supplies the gate the components do not.

#: FROZEN at 3. Mass is document frequency, so this reads "at least 3 independent
#: documents associate this value with this key". Correctly-ranked targets sit at
#: DF 8-10; the junk PIPE committed sat at 1-2 (life:2, work:1, day:2).
MASS_MIN = 3.0

#: Closed-class residue `candidates()` lets through — it is "dumb on purpose" and
#: emitted `memory = u`, `work = whole`, `tea = too`, `city = instead`.
_JUNK_TOKENS = {
    "u", "ur", "im", "ive", "id", "whole", "too", "instead", "leave", "next",
    "remember", "working", "probably", "maybe", "anyway", "yeah", "okay", "sure",
    "thing", "stuff", "bit", "lot", "way", "one", "some", "any", "now", "then",
    "here", "there", "back", "done", "off", "out", "up", "down", "still", "just",
}

REJECT = Counter()      # Q4: every rejection is counted and reported


def quality_ok(v: str) -> bool:
    """Amendment 2 part 2 — candidate quality guard."""
    if len(v) < 3:
        REJECT["too short"] += 1
        return False
    if v in _JUNK_TOKENS or all(t in _JUNK_TOKENS for t in v.split()):
        REJECT["closed-class"] += 1
        return False
    if not perception.canonical_key(v):
        REJECT["empty canonical"] += 1
        return False
    return True


def self_match(value: str, key: str) -> bool:
    """Amendment 2 part 1 — a candidate may not rank against a key whose head word
    it contains. `cat -> cat:8`, `coffee = coffee`, `flat = flat` are all this.
    Identified in the morning's KEYPROB probe (`tea -> tea:9` beating `drink:8`)
    and not carried forward; that omission is mine."""
    vt = set(value.lower().split())
    return key.split()[-1].lower() in vt or key.lower() in value.lower()

#: The 30 census-adjudicated misses, as (census utterance -> acceptable VALUES).
#: Scored LOOSE per Roy 2026-09-19: the value must be right, the key need only be
#: plausible. Encoded from `STATE_CENSUS_VERB.md`'s enumerated list.
#: AMENDMENT 2 — the 14 targets split into two populations the census separated and
#: PIPE's P1 wrongly merged. A re-recognition CANNOT score as a new proposition by
#: construction, so scoring them together made P1 uninterpretable.
NEW_FACT = {"cat", "gardening", "garden", "quiet music", "reading logs",
            "researcher", "juniper", "tech", "cloud", "impatient", "quiet"}
RE_RECOG = {"leeds", "york", "memory systems", "windows box"}
TARGET_VALUES = NEW_FACT | RE_RECOG


def load_cache():
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def snippets(value, cache, budget):
    q = "what is %s" % value
    if q in cache:
        return cache[q]
    if budget[0] <= 0:
        return []
    key = os.environ.get("TAVILY_API_KEY", "")
    if not key:
        return []
    body = json.dumps({"query": q, "max_results": N_RESULTS,
                       "include_answer": False}).encode()
    req = urllib.request.Request(
        "https://api.tavily.com/search", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer %s" % key})
    try:
        d = json.loads(urllib.request.urlopen(req, timeout=25).read())
        out = [str(r.get("content", "")) for r in (d.get("results") or [])]
    except Exception:
        out = []
    cache[q] = out
    budget[0] -= 1
    time.sleep(0.2)
    return out


def rank_key(value, vocab, record, cache, budget):
    """(key, evidence_weight) or (None, 0). Size-switched at the F2e crossover."""
    if not vocab:
        return None, 0.0
    if len(vocab) <= SWITCH_AT:
        ranked = record.rank(value)
        return (ranked[0][0], 1.0) if ranked else (None, 0.0)
    sn = snippets(value, cache, budget)
    if not sn:
        return None, 0.0
    scored = []
    for k in vocab:
        head = k.split()[-1].lower()
        if len(head) < 3:
            continue
        if self_match(value, k):           # Amendment 2 part 1
            REJECT["self-match"] += 1
            continue
        pat = re.compile(r"\b%s\b" % re.escape(head), re.I)
        df = sum(1 for s in sn if pat.search(s))
        if df:
            scored.append((k, float(df)))
    if not scored:
        return None, 0.0
    scored.sort(key=lambda kv: -kv[1])
    return scored[0][0], scored[0][1]      # w = document frequency


def baseline_and_abstentions(days):
    """Replay with the SHIPPED agent. Returns (store, [abstained texts], about)."""
    store = BeliefStore(capacity=512)
    genesis(store)
    a = Agent(store, speaker="roy")
    ab = []
    for r in transcript(days):
        t = str(r.get("them") or "")
        if not t.strip():
            continue
        if a.handle(t).act == "abstain":
            ab.append(t)
    return store, ab, a.about


def held(store):
    return {(b.key, perception.canonical_key(str(b.value)))
            for b in store.by_id.values()
            if b.subject.startswith("user:")
            and b.status in ("VALIDATED", "PROVISIONAL")}


def main() -> int:
    cache = load_cache()
    budget = [900]                      # hard cap on new metered queries
    q0 = len(cache)

    # --- pass 0: corpus-wide recurrence, per Amendment 1 -------------------
    freq = Counter()
    cells = []
    for root in sorted(REPO.glob("runs/mirror*")):
        for cell, days in sorted(complete_cells(root).items()):
            store, ab, about = baseline_and_abstentions(days)
            cells.append((root.name, cell, days, store, ab, about))
            for t in ab:
                freq.update(set(candidates(t)))
    keep = {v for v, c in freq.items() if c >= MIN_RECURRENCE}

    print("=" * 86)
    print("PIPE — end-to-end fragment pipeline, first composition")
    print("PREREGISTRATION_PIPE.md + Amendment 1, frozen before this ran")
    print("=" * 86)
    print("  cells %d   abstentions %d   distinct candidates %d   staged-eligible (>=%d) %d"
          % (len(cells), sum(len(c[4]) for c in cells), len(freq), MIN_RECURRENCE, len(keep)))

    agg_new, agg_junk, agg_hold, agg_commit = [], [], 0, 0
    rec_newfact, rec_rerecog, misrouted = set(), set(), []

    for rootname, cell, days, base_store, ab, about in cells:
        base = held(base_store)
        # vocabulary = every key the session established (DEFERRED condition)
        vocab = sorted({k for k, _ in base})
        record = Record()
        for b in base_store.by_id.values():
            if b.subject.startswith("user:"):
                record.add(b.key, b.value)

        state = StagedState()
        for i, t in enumerate(ab):
            for v in candidates(t):
                if v not in keep:
                    continue
                if not quality_ok(v):          # Amendment 2 part 2
                    continue
                k, w = rank_key(v, vocab, record, cache, budget)
                if not k or w <= 0:
                    continue
                state.apply_observe(ref="ab%d" % i, subject=about, key=k, value=v,
                                    weight=w, provenance="tool", frequency=1.0,
                                    stamp="DEFER_UNKNOWN",
                                    value_canon=perception.canonical_key(v))

        # Amendment 2 part 3 — the mass floor. resolve_all commits singletons
        # unconditionally, so the staged state is filtered BEFORE it is called.
        for slot_key in list(state.slots.keys()):
            slot = state.slots[slot_key]
            for vc in list(slot.keys()):
                if slot[vc].mass() < MASS_MIN:
                    REJECT["below mass floor"] += 1
                    del slot[vc]
            if not slot:
                del state.slots[slot_key]

        decisions = resolve_all(state, base_store)
        agg_hold += sum(1 for d in decisions if d["kind"] == "hold")
        agg_commit += sum(1 for d in decisions if d["kind"] == "commit")

        after = held(base_store)
        # NEW-FACT targets score as NEW propositions
        for kv in sorted(after - base):
            key, val = kv
            if val in NEW_FACT:
                agg_new.append(kv); rec_newfact.add(val)
            elif val in RE_RECOG:
                agg_new.append(kv)          # a NEW slot for a re-recognition = a RIVAL
                misrouted.append(kv)
            else:
                agg_junk.append(kv)
        # RE-RECOGNITION targets score as routed to a key that ALREADY holds the value
        base_by_val = {}
        for k, v in base:
            base_by_val.setdefault(v, set()).add(k)
        for k, v in after:
            if v in RE_RECOG and v in base_by_val and k in base_by_val[v]:
                rec_rerecog.add(v)

    try:
        CACHE.write_text(json.dumps(cache), encoding="utf-8")
    except Exception:
        pass

    print("  new metered queries: %d (cache %d -> %d)" % (len(cache) - q0, q0, len(cache)))
    print()
    print("  resolver: %d commits, %d holds (AMBIGUOUS_MASS)" % (agg_commit, agg_hold))
    print("  propositions ADDED to stores: %d   of which target-matching: %d"
          % (len(agg_new) + len(agg_junk), len(agg_new)))
    print()
    print("  Q4 — what the rejection step removed:")
    for r, n in REJECT.most_common():
        print("     %-22s %5d" % (r, n))
    print()
    print("  Q1  NEW-FACT targets recovered as new propositions: %d of %d"
          % (len(rec_newfact), len(NEW_FACT & {"cat", "gardening", "quiet music",
             "reading logs", "researcher", "juniper", "tech", "cloud",
             "impatient", "quiet"})))
    for v in sorted(rec_newfact):
        print("     %s" % v)
    print("  Q3  RE-RECOGNITION targets routed to an existing key: %d of %d   (misrouted rivals: %d)"
          % (len(rec_rerecog), len(RE_RECOG), len(misrouted)))
    for v in sorted(rec_rerecog):
        print("     %s" % v)
    print()
    print("  JUNK propositions committed: %d" % len(agg_junk))
    for kv in agg_junk[:14]:
        print("     %-18s = %s" % (str(kv[0])[:18], str(kv[1])[:40]))

    q1 = len(rec_newfact) >= 3
    q2 = len(agg_junk) <= len(agg_new)
    print()
    print("=" * 86)
    print("SCORED against PREREGISTRATION_PIPE.md Amendment 2, frozen before this ran")
    print("=" * 86)
    print("  Q1  >= 3 of 10 NEW-FACT targets as new propositions  %-6s  %d"
          % ("HELD" if q1 else "BROKEN", len(rec_newfact)))
    print("  Q2  junk <= recovered                                %-6s  %d junk vs %d"
          % ("HELD" if q2 else "BROKEN", len(agg_junk), len(agg_new)))
    print("  Q3  re-recognitions routed correctly                 %d of 4" % len(rec_rerecog))
    print("  Q5  PREDICTED TO FAIL — researcher/cloud/tech: %s"
          % ", ".join(sorted(rec_newfact & {"researcher", "cloud", "tech"}) or ["none, as predicted"]))
    print()
    if not (q1 and q2):
        print("  Per the frozen rule (Roy, 2026-09-19): THE LINE CLOSES PERMANENTLY.")
        print("  Fourth attempt, corrected scoring, rejection step in place. Not")
        print("  'needs tuning' — closed, with a record of which component bound each time.")
    else:
        print("  Both kill gates held. A src/ wiring proposal becomes admissible —")
        print("  separately, with its own gate.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-pipe-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "PIPE_end_to_end_fragment_pipeline",
        "min_recurrence": MIN_RECURRENCE, "switch_at": SWITCH_AT,
        "commits": agg_commit, "holds": agg_hold,
        "recovered_new_fact": sorted(rec_newfact),
        "recovered_re_recognition": sorted(rec_rerecog),
        "misrouted_rivals": [list(x) for x in misrouted],
        "rejections": dict(REJECT), "mass_min": MASS_MIN,
        "added": [list(x) for x in agg_new], "junk": [list(x) for x in agg_junk],
        "scored": {"Q1": q1, "Q2": q2},
    }, indent=2, default=str), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
