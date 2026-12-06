"""B1 — can Mercy speak the constructions it learned by failing?

Preregistered in `PREREGISTRATION.md` (frozen 2026-09-12, before the source
change and before this file existed).

Mercy has both halves of a bidirectional construction grammar. A5 measured the
speaking half working (diversity ~6.1 bits, flat). I1/I2 measured the
comprehension half working (86.7% family repair, 127 rules, 21% -> 70%). They
write to the same `pattern:` namespace in the same store.

They do not share slot syntax. `frame_from_turn` emits `{value}` for speaking;
`perception.try_learned` splits on a bare `x`; `agent._induce_from_unparsed`
translates one way only, comprehension-ward. So every rule learned from a real
conversational failure is invisible to `speak()`.

This script runs IDENTICALLY before and after the fix. The BEFORE run is the
control and is read first: if it does not score ~0% speakable, the premise is
wrong and nothing here is readable.

    py -3 experiments/bidirectional/b1_speakable.py [--tag before|after]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import language                     # noqa: E402
from mercy_v4.agent import Agent                  # noqa: E402
from mercy_v4.store import BeliefStore            # noqa: E402
from mercy_v4.subject import SELF                 # noqa: E402

OUT_ROOT = Path(__file__).resolve().parent / "out"
SEED = 20260912
#: How many families to teach. Enough rules to measure over, small enough that a
#: run is seconds rather than minutes.
N_FAMILIES = 40
#: B1c mirrors A5's condition: MANY phrasings for ONE key. With a distinct label
#: per family there is exactly one frame per key and entropy is 0 by
#: construction, which would measure the harness rather than the being.
SHARED_KEY = "city"
ROUNDS = 12


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, MERCY / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AFFIRMATION = re.compile(
    r"\b(yeah|yep|yes|right|ok|okay|sure|actually|still|again|anyway|well)\b", re.I)


def residual_slot(text: str) -> bool:
    """A slot marker that survived realization — the defect, made checkable."""
    return ("{value}" in text or "{key}" in text or "x" in text.split())


def is_discourse_fragment(surface: str, function_words: set) -> bool:
    """B1d: a frame whose literal part carries no content.

    `yeah x, that's right` realizes fluently and means nothing. Detected without
    a judge: every non-slot token is a closed-class word, or the frame opens on
    an affirmation.
    """
    toks = [t for t in re.findall(r"[a-z']+", surface.lower()) if t != "x"]
    if not toks:
        return True
    if AFFIRMATION.search(surface):
        return True
    return all(t in function_words for t in toks)


def teach(a: Agent, sentence: str, key: str, value: str):
    """I1's repair shape: the being fails, the speaker rephrases, a rule lands."""
    a.handle(sentence)
    r = a.handle(f"my {key} is {value}")
    return (r.ops or {}).get("induced")


def entropy(counter: Counter) -> float:
    n = sum(counter.values())
    if not n:
        return 0.0
    return -sum((c / n) * math.log2(c / n) for c in counter.values() if c)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="run", help="before | after")
    args = ap.parse_args()

    i2 = _load("i2", "experiments/induction/i2_compounding.py")
    e1 = _load("e1", "experiments/abstention_taxonomy/cluster.py")
    rng = random.Random(SEED)

    facts, fams = i2.load()
    picked = sorted(fams.items(), key=lambda kv: -len(kv[1]))[:N_FAMILIES]

    print("=" * 78)
    print(f"B1 - CAN MERCY SPEAK WHAT IT LEARNED?   [{args.tag}]")
    print("=" * 78)
    print(f"seed={SEED}  families taught={len(picked)}  "
          f"realize() supports bare-x: "
          f"{language.realize('a x b', 'k', 'V') == 'a V b'}")

    # -- teach: every rule comes from a real failure + a rephrasing ---------
    a = Agent(BeliefStore(capacity=4096), hint=False, speaker="roy")
    labels = i2.slot_labels(dict(picked))
    held_out = {}
    for opening, members in picked:
        seed_sentence = members[0]
        teach(a, seed_sentence, labels[opening], i2.tail_of(seed_sentence))
        held_out[labels[opening]] = [i2.tail_of(m) for m in members[1:]] or ["porto"]

    rules = a.learned_patterns()
    print(f"rules induced from failures: {len(rules)}")
    if not rules:
        print("  nothing induced — cannot measure")
        return 1

    # -- B1a / B1b ---------------------------------------------------------
    speakable, round_ok, rows = 0, 0, []
    listener = Agent(BeliefStore(capacity=4096), hint=False, speaker="roy")
    for surface, key in rules:
        listener.learn_pattern(surface, key, provenance="taught")

    for surface, key in rules:
        value = rng.choice(held_out.get(key) or ["porto"])
        spoken = language.speak(a.store, key, value, subject=SELF,
                                rng=random.Random(SEED), reinforce=False)
        ok = bool(spoken) and value.lower() in (spoken or "").lower() \
            and not residual_slot(spoken or "")
        speakable += ok
        back_k = back_v = None
        if ok:
            r = listener.handle(spoken)
            ops = r.ops or {}
            back_k, back_v = ops.get("key"), str(ops.get("value", "")).lower()
            if back_k == key and back_v == value.lower():
                round_ok += 1
        rows.append({"surface": surface, "key": key, "value": value,
                     "spoken": spoken, "speakable": ok,
                     "back_key": back_k, "back_value": back_v})

    b1a = speakable / len(rules)
    b1b = round_ok / max(speakable, 1)
    print()
    print("B1a SPEAKABLE      : %d/%d = %.1f%%   (bar: >= 90%%)"
          % (speakable, len(rules), 100 * b1a))
    print("B1b ROUNDTRIP      : %d/%d = %.1f%%   (bar: >= 80%%, stop below 50%%)"
          % (round_ok, speakable, 100 * b1b))

    # -- B1c: many phrasings, one key (A5's condition) ---------------------
    b = Agent(BeliefStore(capacity=4096), hint=False, speaker="roy")
    for opening, members in picked:
        teach(b, members[0], SHARED_KEY, i2.tail_of(members[0]))
    shared_frames = [s for s, k in b.learned_patterns() if k == SHARED_KEY]
    spoken_counter = Counter()
    srng = random.Random(SEED)
    for _ in range(ROUNDS):
        for v in ("porto", "lisbon", "leeds", "seoul"):
            said = language.speak(b.store, SHARED_KEY, v, subject=SELF,
                                  rng=srng, mode="sample", reinforce=True)
            if said and not residual_slot(said):
                spoken_counter[said.replace(v, "<V>")] += 1
    ent = entropy(spoken_counter)
    print("B1c DIVERSITY      : %d frames for %r -> %d distinct spoken, "
          "entropy %.3f bits" % (len(shared_frames), SHARED_KEY,
                                 len(spoken_counter), ent))

    # -- B1d: discourse fragments ------------------------------------------
    fw = e1.FUNCTION_WORDS
    frag = [r for r in rows if r["speakable"]
            and is_discourse_fragment(r["surface"], fw)]
    b1d = len(frag) / max(speakable, 1)
    print("B1d FRAGMENTS      : %d/%d = %.1f%%   (predicted >= 15%% - a PROBLEM)"
          % (len(frag), speakable, 100 * b1d))
    for r in frag[:5]:
        print("      %r -> %r" % (r["surface"], r["spoken"]))

    # -- B1f: is any of this GENERATION?  (added 2026-09-12, Amendment 1) ---
    # B1a/B1b as preregistered draw the value from a HELD-OUT MEMBER OF THE SAME
    # FAMILY the frame came from. Family membership is a shared 3-word opening,
    # so frame + tail reassembles the held-out sentence itself. A 100% speakable
    # score measured under that condition is RECONSTRUCTION, not composition, and
    # the preregistered metrics cannot tell the difference. This is the same
    # circularity this program has now been bitten by three times: validating
    # against a corpus that manufactures the answer.
    corpus_set = {f.lower().strip(" .!?") for f in facts}

    def novel(s):
        return bool(s) and s.lower().strip(" .!?") not in corpus_set

    within_novel = sum(1 for r in rows if r["speakable"] and novel(r["spoken"]))
    cross_rows = []
    xrng = random.Random(SEED + 1)
    by_key = {labels[op]: members for op, members in picked}
    for surface, key in rules:
        others = [k for k in by_key if k != key]
        if not others:
            continue
        donor = xrng.choice(others)
        value = i2.tail_of(xrng.choice(by_key[donor]))
        said = language.realize(surface, key, value)
        r = listener.handle(said)
        ops = r.ops or {}
        cross_rows.append({
            "surface": surface, "key": key, "donor_key": donor, "value": value,
            "spoken": said, "novel": novel(said),
            "roundtrip": ops.get("key") == key
            and str(ops.get("value", "")).lower() == value.lower()})

    x_novel = sum(1 for r in cross_rows if r["novel"])
    x_round = sum(1 for r in cross_rows if r["roundtrip"])
    print()
    print("B1f NOVELTY  (added after the run - see Amendment 1)")
    print("-" * 78)
    print("  within-family (what B1a/B1b measured): %d/%d novel = %.1f%%"
          % (within_novel, speakable, 100 * within_novel / max(speakable, 1)))
    print("     -> a value drawn from the same 3-word-opening family REASSEMBLES")
    print("        the held-out sentence. Fluent because it was already fluent.")
    print("  cross-family (frame from A, value from B): %d/%d novel = %.1f%%, "
          "roundtrip %d/%d"
          % (x_novel, len(cross_rows), 100 * x_novel / max(len(cross_rows), 1),
             x_round, len(cross_rows)))
    print("     -> genuinely composed. NO INSTRUMENT HERE SCORES THEIR GRAMMAR;")
    print("        read the sample below and judge it yourself.")
    print()
    print("  cross-family sample (the actual generativity question):")
    for r in cross_rows[:10]:
        print("      %s" % r["spoken"])

    # -- B1e: read the output ----------------------------------------------
    print()
    print("B1e - WHAT MERCY ACTUALLY SAYS  (50 sampled; no metric replaces reading these)")
    print("-" * 78)
    sample = [r for r in rows if r["speakable"]]
    rng.shuffle(sample)
    for r in sample[:50]:
        mark = "ok " if r["back_key"] == r["key"] and r["back_value"] == r["value"].lower() else "RT!"
        print("  [%s] %s" % (mark, r["spoken"]))
    if not sample:
        print("  (nothing speakable — this is the BEFORE control's expected output)")

    print()
    print("=" * 78)
    print("B1a >= 90%%        : %s (%.1f%%)" % ("HELD" if b1a >= 0.90 else "BROKEN", 100 * b1a))
    print("B1b >= 80%%        : %s (%.1f%%)" % ("HELD" if b1b >= 0.80 else "BROKEN", 100 * b1b))
    print("B1d >= 15%%        : %s (%.1f%%)  [predicting a problem]"
          % ("HELD" if b1d >= 0.15 else "BROKEN", 100 * b1d))
    print("stop (B1b < 50%%)  : %s"
          % ("TRIGGERED - do not ship" if speakable and b1b < 0.50 else "not triggered"))
    print("=" * 78)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("b1-%s-%s" % (args.tag, stamp))
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "B1_speakable", "tag": args.tag, "seed": SEED,
        "realize_supports_bare_x": language.realize("a x b", "k", "V") == "a V b",
        "families_taught": len(picked), "rules": len(rules),
        "B1a_speakable": round(b1a, 4), "B1b_roundtrip": round(b1b, 4),
        "B1c_frames_for_shared_key": len(shared_frames),
        "B1c_distinct_spoken": len(spoken_counter),
        "B1c_entropy_bits": round(ent, 4),
        "B1d_fragment_rate": round(b1d, 4),
        "B1f_within_family_novel": within_novel,
        "B1f_within_family_novel_rate": round(within_novel / max(speakable, 1), 4),
        "B1f_cross_family_novel": x_novel,
        "B1f_cross_family_total": len(cross_rows),
        "B1f_cross_family_roundtrip": x_round,
        "rows": rows, "cross_rows": cross_rows,
    }, indent=2), encoding="utf-8")
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
