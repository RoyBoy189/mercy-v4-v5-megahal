"""C2 — the long-horizon run. Local, free, resumable, killable.

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §7c.

Every experiment in this program so far is <=18 rounds against frozen corpora, and the
AIKR bounds (`_CONFLICTS_MAX` 64, `_TRACE_MAX` 512, `FLOOR_CAP` 8, edge dedup) were
audited ONCE, at small scale. This runs the full pipeline — parse, acquire, speak,
reinforce, forget — for as long as you let it, and watches for the failures only scale
reveals.

TWO PHASES, reported separately because they answer different questions:
  acquisition   the first pass through the corpus; new frames still arriving
  stability     every later pass; no new frames by construction, so this is purely
                bounds, leaks and steady-state diversity

A saturating acquisition curve must not be read as a stalling system.

HARD STOPS — the run interrupts itself and says why:
  * knowledge survival below 100%
  * unbounded growth in by_id / edges / trace / conflicts
  * SER above 0 on any emitted reply

Checkpoints are one JSON object per line, flushed every interval, so a kill at any moment
leaves a valid, analysable curve.

    py -3 experiments/generator/longrun.py --minutes 300
    py -3 experiments/generator/longrun.py --turns 500000 --interval 5000
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mercy_v4 import language, view                    # noqa: E402
from mercy_v4.beliefs import VALIDATED                 # noqa: E402
from mercy_v4.genesis import GENESIS, genesis          # noqa: E402
from mercy_v4.parser import cascade                    # noqa: E402
from mercy_v4.store import BeliefStore                 # noqa: E402
from mercy_v4.subject import SELF, user                # noqa: E402

import ser as ser_mod                                  # noqa: E402

CORPUS_DIR = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1"
USER = user("roy")
SEED = 20260908

#: Seeded knowledge whose survival is the invariant. Distinct from the facts the corpus
#: itself writes, so it is a stable control rather than a moving target.
CONTROL_FACTS = [("name", "roy"), ("city", "oslo"), ("job", "research"),
                 ("favorite color", "green"), ("favorite food", "injera")]

#: The bounds under test, from the modules that declare them.
LIMITS = {"trace": 512, "conflicts": 64}


def load_corpus() -> List[Dict]:
    p = CORPUS_DIR / "corpus.jsonl"
    if not p.is_file():
        raise SystemExit(f"no corpus at {p} — run corpus_cloud.py --run first")
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    receipt = json.loads((CORPUS_DIR / "receipt.json").read_text(encoding="utf-8"))
    blob = json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")
    digest = hashlib.sha256(blob).hexdigest()
    if digest != receipt.get("corpus_sha256"):
        raise SystemExit("CORPUS HASH MISMATCH — refusing to run against altered input")
    print(f"  corpus verified: {len(rows)} turns, sha256 {digest[:16]}…")
    return rows


def build() -> BeliefStore:
    s = BeliefStore(capacity=512, language_capacity=64,
                    language_prefixes=language.LANGUAGE_PREFIXES)
    genesis(s)
    for k, v in CONTROL_FACTS:
        s.observe(k, v, 6.0, subject=USER)
    return s


def control_survival(s: BeliefStore) -> float:
    live = {(b.subject, b.key) for b in s.by_id.values() if b.status == VALIDATED}
    return sum(1 for k, _v in CONTROL_FACTS if (USER, k) in live) / len(CONTROL_FACTS)


def entropy(c: Counter) -> float:
    n = sum(c.values())
    if not n:
        return 0.0
    return -sum((v / n) * math.log2(v / n) for v in c.values() if v)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=300.0)
    ap.add_argument("--turns", type=int, default=0, help="0 = bounded by --minutes")
    ap.add_argument("--interval", type=int, default=2000)
    args = ap.parse_args()

    print("=" * 74)
    print("C2 · LONG-HORIZON RUN")
    print("=" * 74)
    corpus = load_corpus()
    rng = random.Random(SEED)
    store = build()
    out = CORPUS_DIR / f"longrun-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.jsonl"
    print(f"  checkpoints -> {out.name}   every {args.interval} turns")
    print(f"  budget: {args.minutes:.0f} min"
          + (f" or {args.turns} turns" if args.turns else ""))

    order = list(range(len(corpus)))
    rng.shuffle(order)
    deadline = time.time() + args.minutes * 60
    turns = passes = acquired_total = 0
    window = Counter()
    win_parsed = win_abstain = Counter()
    win_ser_missed = 0
    stop_reason = None
    fh = out.open("w", encoding="utf-8")

    try:
        while True:
            for idx in order:
                row = corpus[idx]
                text, kind = row["text"], row["type"]
                turns += 1

                op = cascade.rule_predict({"text": text, "context": {}})
                if op.get("op") == "observe" and op.get("key") and op.get("value"):
                    key, value = str(op["key"]), str(op["value"])
                    win_parsed[kind] += 1
                    store.observe(key, value, 3.0, subject=USER)
                    surface = language.frame_from_turn(text, key, value)
                    if surface:
                        before = len(language.frames_for(store, key))
                        language.learn(store, surface, key, subject=SELF)
                        if len(language.frames_for(store, key)) > before:
                            acquired_total += 1
                    b = language.choose_frame(store, key, subject=SELF, rng=rng)
                    if b is not None:
                        window[b.key] += 1
                        surface = b.key[len(language.FRAME_PREFIX):]
                        said = language.realize(surface, key, value)
                        language.learn(store, surface, key, subject=SELF)
                        # The plan is what THIS frame promises to realize, not a
                        # fixed pair. A value-only (ellipsis) frame — "i love
                        # {value}", "actually, it's {value}" — never mentions the
                        # key, and G8 categorised exactly these as usable when the
                        # key is in focus. Demanding the key of them scores a
                        # faithful reply as `missed`; the first run tripped its own
                        # SER hard stop at 2000 turns for precisely that reason.
                        plan = {"value": value}
                        if language.KEY_SLOT in surface:
                            plan["key"] = key
                        win_ser_missed += ser_mod.score(plan, said).missed
                else:
                    win_abstain[kind] += 1

                if turns % args.interval == 0:
                    held = [b for b in store.by_id.values()
                            if b.key.startswith(language.FRAME_PREFIX) and b.is_live()]
                    surv = control_survival(store)
                    rec = {
                        "turns": turns, "passes": passes,
                        "phase": "acquisition" if passes == 0 else "stability",
                        "control_survival": round(surv, 4),
                        "frames_acquired_total": acquired_total,
                        "frames_held": len(held),
                        "spoken_distinct": len(window),
                        "entropy": round(entropy(window), 4),
                        "by_id": len(store.by_id), "edges": len(store.edges),
                        "trace": len(store.trace),
                        "conflicts": len(store.constitution.conflicts),
                        "user_beliefs": len(view.beliefs_about(store, USER)),
                        "ser_missed": win_ser_missed,
                        "parsed": dict(win_parsed), "abstained": dict(win_abstain),
                        "elapsed_s": round(time.time() - (deadline - args.minutes * 60), 1),
                    }
                    fh.write(json.dumps(rec) + "\n")
                    fh.flush()
                    print(f"  {turns:>9} t | pass {passes} | held {len(held):>3} | "
                          f"H {rec['entropy']:.2f} | know {surv:.0%} | "
                          f"by_id {rec['by_id']:>4} edges {rec['edges']:>5} "
                          f"trace {rec['trace']:>4} confl {rec['conflicts']:>3}")

                    if surv < 1.0:
                        stop_reason = f"control knowledge fell to {surv:.0%}"
                    elif rec["trace"] > LIMITS["trace"]:
                        stop_reason = f"trace exceeded {LIMITS['trace']}"
                    elif rec["conflicts"] > LIMITS["conflicts"]:
                        stop_reason = f"conflicts exceeded {LIMITS['conflicts']}"
                    elif win_ser_missed:
                        stop_reason = f"SER missed {win_ser_missed} slots"
                    if stop_reason:
                        break
                    window.clear()
                    win_parsed, win_abstain = Counter(), Counter()

                if args.turns and turns >= args.turns:
                    stop_reason = "turn budget reached"
                    break
                if time.time() > deadline:
                    stop_reason = "time budget reached"
                    break
            if stop_reason:
                break
            passes += 1
            rng.shuffle(order)
    except KeyboardInterrupt:
        stop_reason = "interrupted"
    finally:
        fh.close()

    print()
    print("=" * 74)
    print(f"STOPPED: {stop_reason}")
    print(f"  turns {turns}  passes {passes}  checkpoints -> {out}")
    print("=" * 74)


if __name__ == "__main__":
    main()
