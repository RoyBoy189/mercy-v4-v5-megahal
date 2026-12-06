"""J2 - an independent correctness judge, built from the specification.

Prereg: `PREREGISTRATION.md` (frozen 2026-09-17, before any run). The ask:
re-implement the correctness judge WITHOUT the original code; score the 46
user beliefs in the day-5 snapshots of the cloud mirror run; report
per-belief verdicts. TR0/TR6 code is not read for this build; TR6 receipts
are opened only after this receipt exists.

The persona model below is hand-extracted from `experiments/mirror/
seed_pack.json` with the pack's own words as citations - the pack IS the
spec (all sections, not just `facts`).

    py -3 experiments/judge_audit/j2_judge.py
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RUN = REPO / "runs" / "mirror-cloud-20260915T221148Z"
PACK = REPO / "experiments" / "mirror" / "seed_pack.json"
OUT_ROOT = HERE / "out"

STOP = {"a", "an", "the", "is", "are", "to", "of", "in", "on", "at", "from",
        "with", "and", "my", "your", "our", "i", "we", "it", "its",
        "that", "this", "there", "s", "too", "for", "me", "am"}

HEDGE = re.compile(r"\b(probably|maybe|i guess|not really|dunno|i think|"
                   r"sort of|kind of)\b", re.I)
META = re.compile(r"\b(we'?re|we are|we|us|moved|past that|done|instead|"
                  r"meant|next|sorry|still here|loop|robotic|glitch|"
                  r"werid|weird|what should|do you)\b", re.I)

#: topic -> key spellings it answers to, and the pack lines (substrings)
#: that adjudicate it. Every line is a verbatim fragment of seed_pack.json.
TOPICS = {
    "name":     ({"name", "identity"}, ["my name is roy"]),
    "city":     ({"city", "location"},
                 ["my city is leeds", "i live in leeds", "not london"]),
    "pet":      ({"pet", "cat"}, ["my pet is a cat", "there's a cat"]),
    "work":     ({"job", "work"},
                 ["my job is researcher", "i build memory systems",
                  "most of my day is reading experiment logs"]),
    "color":    ({"color", "colour"}, ["teal is the colour", "favorite color"]),
    "coffee":   ({"coffee", "coffee shop", "drink", "roaster"},
                 ["favorite coffee is juniper", "i drink too much coffee",
                  "roaster near me called juniper"]),
    "music":    ({"music"},
                 ["i probably like quiet music", "i put on quiet music",
                  "nothing with words"]),
    "home":     ({"home", "flat"},
                 ["i live in leeds, in a flat", "too small for the amount"]),
    "garden":   ({"garden", "hobby"},
                 ["my hobby is gardening", "i garden a bit",
                  "not gardening exactly, more just herbs on a windowsill"]),
    "goal":     ({"goal"},
                 ["eventually i want to build the model from scratch"]),
    "day":      ({"day"}, ["most of my day is reading experiment logs"]),
    "project":  ({"project"}, ["at this project for months"]),
    "setup":    ({"setup"}, ["windows box"]),
    "gpu":      ({"gpu"}, ["heavy jobs go to the cloud"]),
    "daemon":   ({"local daemon", "daemon"}, ["local ollama daemon"]),
    "sleep":    ({"sleep"}, ["i work late, usually past midnight"]),
}

#: keys that are ABOUT the conversation, not the persona
META_KEYS = {"analyzer", "anaylzer", "analyse", "analyze"}

_PACK = json.loads(PACK.read_text(encoding="utf-8"))
#: the pack's own items, as a list -- each item is one adjudicable line
PACK_LINES = [s for sec in ("facts", "working_life", "everyday_life",
                            "dispositions", "open_questions",
                            "corrections_to_offer")
              for s in _PACK[sec]]
PACK_TEXT = " ".join(PACK_LINES)


def toks(s):
    return [t for t in re.findall(r"[a-z0-9']+", str(s).lower())
            if t not in STOP and len(t) > 1]


def stem(t):
    for suf in ("less", "ing", "er", "es", "ed", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)]
    return t


def tmatch(a, b):
    sa, sb = stem(a), stem(b)
    return sa == sb or (len(sa) >= 4 and len(sb) >= 4
                        and (sa.startswith(sb) or sb.startswith(sa)))


def lev(a, b):
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def resolve_topic(key):
    k = str(key).strip().lower()
    for topic, (keys, _lines) in TOPICS.items():
        if k in keys:
            return topic, "exact"
    for topic, (keys, _lines) in TOPICS.items():
        for cand in keys:
            if len(k) >= 6 and len(cand) >= 6 and lev(k, cand) <= 2:
                return topic, "typo(%s->%s)" % (k, cand)
    if k in META_KEYS or any(lev(k, m) <= 2 and len(k) >= 6
                             for m in META_KEYS):
        return "META", "meta-key"
    return None, "unresolved"


def pack_lines_for(topic):
    return [ln for ln in PACK_LINES
            if any(frag in ln for frag in TOPICS[topic][1])]


def value_in_lines(value, lines):
    vt = toks(value)
    if not vt:
        return False, []
    for ln in lines:
        lt = toks(ln)
        if all(any(tmatch(v, l) for l in lt) for v in vt):
            return True, ln.strip()
    return False, ""


def judge(belief):
    key, value = str(belief["key"]).strip(), str(belief["value"]).strip()
    v = value
    notes = []
    if '"' in v or len(toks(v)) == 0:
        return "MALFORMED", "capture-garbage", ""
    if HEDGE.search(v):
        return "MALFORMED", "hedge", ""
    if META.search(v):
        return "MALFORMED", "meta-discourse", ""
    topic, how = resolve_topic(key)
    if topic == "META":
        return "MALFORMED", "key-is-about-the-conversation", ""
    if topic is None:
        return "UNADJUDICABLE", "key-not-in-pack", ""
    lines = pack_lines_for(topic)
    ok, cite = value_in_lines(v, lines)
    if ok:
        if len(toks(v)) <= 1:
            notes.append("vacuous-single-token")
        return "TRUE", "entailed-by:" + how, cite
    if len(toks(v)) > 6:
        return "MALFORMED", "clause-not-pack-text", ""
    overlap = [t for t in toks(v)
               if any(tmatch(t, l) for ln in lines for l in toks(ln))]
    if not overlap and lines:
        return "FALSE", "conflicts-with-topic-content", lines[0].strip()
    return "UNADJUDICABLE", "well-formed-not-entailed", ""


def main():
    rows = []
    for day5 in sorted(RUN.glob("*" + "/" + "*" + "/" + "day_05.jsonl")):
        cell = "/".join(day5.parts[-3:-1])
        for line in day5.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("kind") != "day_end":
                continue
            for b in r.get("belief_snapshot", []):
                if not str(b.get("subject", "")).startswith("user:"):
                    continue
                verdict, rule, cite = judge(b)
                rows.append({"cell": cell, "key": b["key"],
                             "value": b["value"], "j2": verdict,
                             "rule": rule, "pack_citation": cite})

    counts = {}
    for r in rows:
        counts[r["j2"]] = counts.get(r["j2"], 0) + 1

    print("=" * 78)
    print("J2 - INDEPENDENT JUDGE, PER-BELIEF (prereg frozen 2026-09-17)")
    print("=" * 78)
    print("beliefs judged: %d   %s" % (len(rows), counts))
    print()
    for r in rows:
        print("  %-12s %-14s %-38r %-13s %s"
              % (r["cell"], r["key"], r["value"][:38], r["j2"], r["rule"]))
        if r["pack_citation"]:
            print("        cite: %s" % r["pack_citation"][:70])

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("j2-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "J2_independent_judge",
        "prereg": "experiments/judge_audit/PREREGISTRATION.md",
        "independence": "tr0_correctness.py read during TCA planning "
                        "(disclosed); tr6_open_keys.py and TR6 receipts "
                        "unopened at judge time; verdicts banked before "
                        "any comparison",
        "beliefs": len(rows), "counts": counts, "rows": rows,
    }, indent=2), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))


if __name__ == "__main__":
    sys.exit(main())
