"""RESOLVER — the vocabulary question, answered locally at zero calls.

Design frozen in PREREGISTRATION_RESOLVER.md before this file existed and before any
scored number on the KP-LIVE oracle had been computed by this lane.

    py -3 experiments/frontier/fr_resolver.py

ZERO metered calls. This module must never import urllib.request, and must never read
`experiments/fragments/f2d_cache.json` -- a PAID artifact (~80% of a monthly Tavily quota)
under an explicit warning in docs/COORDINATION_NOTICE.md.

WHY. KP-LIVE spent ~380 Tavily calls to reach K1 = 4/14 = 0.29 on value->key, and its own
closing line says: "next cycle starts with a VOCABULARY question (what keys does Mercy
actually hold), not another retrieval run." This is that. Tavily answered a question about
the world; Mercy's question is about THIS PERSON'S language -- `logs` is work-artifacts to
Alex and firewood to someone else.

THE CONTRACT. Positive-only. `is_known_value` returns a COUNT, and absence is UNKNOWN,
never "junk" -- `cocoa`, `briefings`, `manuals` and `audits` all score 0 and are all real.
A resolver that suppresses on absence has rebuilt the adverb blacklist the coverage packet
already killed (see R4).
"""
from __future__ import annotations

import collections
import glob
import json
import math
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for _p in (REPO / "src", HERE, REPO / "experiments" / "residue_bank"):
    sys.path.insert(0, str(_p))

from sg1_shadow_guesser import ORACLE_KEY  # noqa: E402

KPLIVE = (REPO / "experiments" / "residue_bank" / "out"
          / "kplive-20260919T173709Z" / "receipt.json")

#: PAID artifact. Never read. Named so the exclusion is checkable, not implicit.
FORBIDDEN = "f2d_cache.json"

#: Files whose pairs are MERCY'S OWN OUTPUT rather than frozen gold. R5 measures how much
#: of the index rests on these -- an index built from its own errors is E021,
#: "repeated derivatives counted as independent sources".
_RECEIPT_MARKERS = ("/out/", "\\out\\", "receipt", "turns.jsonl", "runs/", "runs\\")

_W = re.compile(r"[a-z0-9']+")

#: Seen during exploration and disclosed in the prereg. Excluded from the headline.
SEEN = {"tea", "gardening", "leeds"}


def is_receipt(path: str) -> bool:
    low = path.replace("\\", "/").lower()
    return any(m.replace("\\", "/") in low for m in _RECEIPT_MARKERS)


# --------------------------------------------------------------------------- index

class Index:
    """value-token -> key counts, split by provenance. Positive evidence only."""

    def __init__(self):
        self.gold = collections.defaultdict(collections.Counter)
        self.receipt = collections.defaultdict(collections.Counter)
        self.as_key = collections.Counter()
        self.files = 0
        self.pairs = 0
        self.texts = []          # raw utterances, for tier 2

    def _add(self, key: str, value: str, receipt: bool):
        kk = key.strip().lower()
        vv = value.strip().lower()
        if not kk or not vv:
            return
        self.pairs += 1
        self.as_key[kk] += 1
        tgt = self.receipt if receipt else self.gold
        tgt[vv][kk] += 1
        for w in _W.findall(vv):
            if len(w) > 2:
                tgt[w][kk] += 1

    def walk(self, obj, receipt: bool):
        if isinstance(obj, dict):
            k, v = obj.get("key"), obj.get("value")
            if isinstance(k, str) and isinstance(v, str):
                self._add(k, v, receipt)
            for t in ("input", "them", "text", "content", "utterance"):
                s = obj.get(t)
                if isinstance(s, str) and len(s) > 8:
                    self.texts.append(s)
            for x in obj.values():
                self.walk(x, receipt)
        elif isinstance(obj, list):
            for x in obj:
                self.walk(x, receipt)

    def build(self):
        pats = ["**/*.jsonl", "**/*.json"]
        seen = set()
        for pat in pats:
            for f in glob.glob(str(REPO / pat), recursive=True):
                if "__pycache__" in f or FORBIDDEN in os.path.basename(f):
                    continue
                if f in seen:
                    continue
                seen.add(f)
                rec = is_receipt(f)
                try:
                    if f.endswith(".jsonl"):
                        with open(f, encoding="utf-8", errors="ignore") as fh:
                            for line in fh:
                                if line.strip():
                                    self.walk(json.loads(line), rec)
                    else:
                        with open(f, encoding="utf-8", errors="ignore") as fh:
                            self.walk(json.load(fh), rec)
                    self.files += 1
                except Exception:
                    pass
        return self

    # -- the typed interface ------------------------------------------------
    def keys_for(self, token: str, gold_only: bool = False):
        """TIER 1. Ranked candidate keys. Returns [] for UNKNOWN -- never 'junk'."""
        t = token.strip().lower()
        c = collections.Counter()
        c.update(self.gold.get(t, {}))
        if not gold_only:
            c.update(self.receipt.get(t, {}))
        return c.most_common()

    def is_known_value(self, token: str) -> int:
        """Positive count ONLY. A zero means UNKNOWN. See R4."""
        t = token.strip().lower()
        return sum(self.gold.get(t, {}).values()) + sum(self.receipt.get(t, {}).values())


# --------------------------------------------------------------------------- tier 2

_COORD = re.compile(r"((?:[a-z]+(?:\s*,\s*)){1,6}(?:and\s+|or\s+)?[a-z]+)")
_COORD_STOP = {"and", "or", "the", "a", "an", "some", "my", "your", "of", "to", "for"}


def coordination(index: Index, token: str, top: int = 3):
    """TIER 2. `X, Y and Z` asserts those are the same kind of thing, so one KNOWN
    list-mate types the whole list. This is where the dynamism lives: it places a token
    the index has never seen, with no network and no model, because the SPEAKER already
    grouped it."""
    t = token.strip().lower()
    votes = collections.Counter()
    via = None
    for text in index.texts:
        low = text.lower()
        if t not in low:
            continue
        for m in _COORD.finditer(low):
            span = m.group(1)
            words = [w for w in re.findall(r"[a-z]+", span) if w not in _COORD_STOP]
            if t not in words or len(words) < 2:
                continue
            mates = [w for w in words if w != t and index.is_known_value(w)]
            if not mates:
                continue
            for w in mates:
                for k, n in index.keys_for(w)[:top]:
                    votes[k] += n
            if via is None:
                via = (span[:56], mates[:4])
    return votes.most_common(), via


def resolve(index: Index, token: str):
    """The cascade. Returns (tier, ranked, evidence). tier 0 == UNKNOWN -> ask."""
    t1 = index.keys_for(token)
    if t1:
        return 1, t1, None
    t2, via = coordination(index, token)
    if t2:
        return 2, t2, via
    return 0, [], None


# --------------------------------------------------------------------------- main

def pct(a, b):
    return 100.0 * a / b if b else 0.0


def main() -> int:
    if not KPLIVE.exists():
        print("missing KP-LIVE receipt: %s" % KPLIVE)
        return 1
    pool = json.load(open(KPLIVE, encoding="utf-8"))["terms"]
    covered = [r for r in pool if r.get("is_persona")]
    junk = [r for r in pool if not r.get("is_persona")]

    print("=" * 78)
    print("RESOLVER — PREREGISTRATION_RESOLVER.md, frozen before this instrument and")
    print("before any scored number on the KP-LIVE oracle was computed by this lane.")
    print("baseline to beat: KP-LIVE K1 = 4/14 = 0.29 at ~380 metered Tavily calls")
    print("this run: ZERO calls, no src/ change, f2d_cache.json NOT read")
    print("=" * 78)

    index = Index().build()

    # -- VERIFICATION 3: provenance split BEFORE any precision number
    gmass = sum(sum(c.values()) for c in index.gold.values())
    rmass = sum(sum(c.values()) for c in index.receipt.values())
    print()
    print("  PROVENANCE SPLIT — printed before any rate, per R5")
    print("     files parsed          %6d" % index.files)
    print("     (key,value) pairs     %6d" % index.pairs)
    print("     index mass from FROZEN GOLD corpora  %8d  (%.0f%%)"
          % (gmass, pct(gmass, gmass + rmass)))
    print("     index mass from MERCY'S OWN RECEIPTS %8d  (%.0f%%)"
          % (rmass, pct(rmass, gmass + rmass)))
    print("     raw utterances harvested for tier 2  %8d" % len(index.texts))
    if rmass > gmass:
        print("     WARNING — receipts outweigh gold; every rate below is partly")
        print("     self-referential (E021, corroboration laundering).")

    # -- the scored table
    print()
    print("  ORACLE TERMS (%d covered of %d pooled).  * = SEEN during exploration,"
          % (len(covered), len(pool)))
    print("  disclosed in the prereg and EXCLUDED from the headline.")
    print()
    print("     %-12s %-16s %-16s %-5s %-6s %s"
          % ("term", "oracle", "resolver top-1", "tier", "kplive", "ok"))
    print("     " + "-" * 74)
    rows = []
    for r in sorted(covered, key=lambda x: x["term"]):
        term, ok_key = r["term"], r["oracle_key"]
        tier, ranked, via = resolve(index, term)
        pick = ranked[0][0] if ranked else "<UNKNOWN>"
        ok = (pick == ok_key)
        kp_ok = (r.get("pick") == ok_key)
        mark = "*" if term in SEEN else " "
        rows.append({"term": term, "oracle": ok_key, "pick": pick, "tier": tier,
                     "ok": ok, "kp_ok": kp_ok, "seen": term in SEEN, "via": via})
        print("   %s %-12s %-16s %-16s %-5s %-6s %s"
              % (mark, term[:12], str(ok_key)[:16], str(pick)[:16], tier,
                 "OK" if kp_ok else "-", "OK" if ok else ".."))

    unseen = [r for r in rows if not r["seen"]]
    n_un = sum(1 for r in unseen if r["ok"])
    n_all = sum(1 for r in rows if r["ok"])
    kp_all = sum(1 for r in rows if r["kp_ok"])

    print()
    print("  HEADLINE — the %d UNSEEN oracle terms" % len(unseen))
    print("     resolver top-1 correct   %2d/%2d = %.2f   (zero calls)"
          % (n_un, len(unseen), n_un / max(1, len(unseen))))
    print("  SECONDARY — all %d, including the 3 seen" % len(rows))
    print("     resolver top-1 correct   %2d/%2d = %.2f"
          % (n_all, len(rows), n_all / max(1, len(rows))))
    print("     KP-LIVE top-1 correct    %2d/%2d = %.2f   (~380 metered calls)"
          % (kp_all, len(rows), kp_all / max(1, len(rows))))

    # -- per-tier attribution, never pooled (VERIFICATION 4)
    print()
    print("  PER-TIER — coverage and precision as a pair, never merged")
    for t in (1, 2, 0):
        sel = [r for r in rows if r["tier"] == t]
        good = sum(1 for r in sel if r["ok"])
        name = {1: "tier 1 direct lookup", 2: "tier 2 coordination",
                0: "tier 0 UNKNOWN -> ask"}[t]
        print("     %-24s fired %2d/%2d   correct %2d  (precision %s)"
              % (name, len(sel), len(rows), good,
                 "%.2f" % (good / len(sel)) if sel else "n/a"))

    # -- R3: does coordination reach what lookup misses?
    miss1 = [r["term"] for r in rows if not index.keys_for(r["term"])]
    reach = []
    for term in miss1:
        v, via = coordination(index, term)
        if v:
            reach.append((term, v[0][0], via))
    print()
    print("  R3 — terms tier 1 misses: %d ; coordination reaches %d"
          % (len(miss1), len(reach)))
    for term, k, via in reach[:8]:
        print("        %-12s -> %-16s via %r" % (term, k, (via or ("", ""))[0]))

    # -- R2: separation
    cov_known = sum(1 for r in covered if index.is_known_value(r["term"]))
    jnk_known = sum(1 for r in junk if index.is_known_value(r["term"]))
    a, b = pct(cov_known, len(covered)) / 100, pct(jnk_known, len(junk)) / 100
    print()
    print("  R2 — is_known_value separation")
    print("     oracle-covered   %2d/%2d = %.2f" % (cov_known, len(covered), a))
    print("     non-covered      %2d/%2d = %.2f" % (jnk_known, len(junk), b))
    print("     lift %.2fx   (KP-LIVE K2 consensus lift was 2.4x: 0.50 vs 0.21)"
          % (a / b if b else float("inf")))

    # -- R5 second reading: gold-only precision
    gold_ok = 0
    gold_fired = 0
    for r in rows:
        ranked = index.keys_for(r["term"], gold_only=True)
        if ranked:
            gold_fired += 1
            gold_ok += (ranked[0][0] == r["oracle"])
    print()
    print("  R5 — tier 1 recomputed with MERCY'S RECEIPTS EXCLUDED")
    print("     fired %2d/%2d   correct %2d  (precision %s)"
          % (gold_fired, len(rows), gold_ok,
             "%.2f" % (gold_ok / gold_fired) if gold_fired else "n/a"))

    # -- scored
    r1 = n_un / max(1, len(unseen))
    print()
    print("=" * 78)
    print("  R1  unseen top-1 >= 0.29            %s   (%.2f on %d terms)"
          % ("HELD  " if r1 >= 0.29 else "BROKEN", r1, len(unseen)))
    print("  R2  separation lift >= 2x           %s   (%.2fx)"
          % ("HELD  " if (b and a / b >= 2.0) else "BROKEN", a / b if b else 0.0))
    print("  R3  coordination reaches >= 3       %s   (%d)"
          % ("HELD  " if len(reach) >= 3 else "BROKEN", len(reach)))
    print()
    print("  R4 was PREDICTED TO FAIL: that a zero means junk. `cocoa`, `briefings`,")
    print("     `manuals`, `audits` all score 0 and are all real content. Absence is")
    print("     UNKNOWN. Suppression-by-absence would rebuild the adverb blacklist the")
    print("     coverage packet already killed (`reading` = 3001 -> hobby).")
    print()
    print("  R5 is reported above, not scored: the provenance split and the")
    print("     receipts-excluded precision are the measurement of self-laundering.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
