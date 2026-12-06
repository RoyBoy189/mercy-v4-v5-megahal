"""CAL — is Mercy's confidence honest? Measured with NO gold file.

Every instrument in this repo scores against `seed_pack.json['facts']`, which is also the
partner's persona instruction — so "correct" has meant "conformed to the script". This one
uses no gold, no seed pack, no adjudicated corpus. The only signal is what the CONVERSATION
does to a belief after it is formed:

    superseded by a later statement on the same slot  -> the earlier reading was WRONG
    explicitly corrected ("actually it's X")          -> WRONG
    reaffirmed / revised upward                       -> RIGHT
    never revisited                                   -> UNINFORMATIVE, excluded

That is an outcome, not a label. It permits — requires — being wrong, and it is available
online, which a gold file is not.

Two questions, both gold-free:

  Q1  How often does `perception.strength` FALL THROUGH to its default? Its default is
      "confirmed" (weight 3.0), so a fall-through asserts strong evidence from NO cue.
      `corpus_build._vet_paraphrase`'s docstring already names this: "'parsed=confirmed'
      is ignorance, not a reading." It was fixed in corpus vetting, never in the runtime.

  Q2  Is entry confidence CALIBRATED against that outcome? A reliability diagram: among
      beliefs entering in confidence band [c, c+d), what fraction survive contact with
      the rest of the conversation? A calibrated system's curve tracks the diagonal. A
      system that asserts ignorance as confidence is flat and high.

    py -3 experiments/frontier/fr_calibration.py

READ-ONLY. Nothing under src/ is written; `strength` is observed through a counting
wrapper that delegates to the shipped function and changes no behaviour.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "tca"))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import Agent  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

from tca1_replay import complete_cells, transcript  # noqa: E402

OUT_ROOT = HERE / "out"

_real_strength = perception.strength
CUE_USE = Counter()


def counting_strength(text: str) -> str:
    """Delegates to the shipped `strength`; records WHICH branch produced the
    answer. A "confirmed" with no STRONG cue present is the fall-through — the
    branch where ignorance is returned as confidence."""
    low = (text or "").lower()
    out = _real_strength(text)
    if any(c in low for c in perception.CORRECTION_CUES):
        CUE_USE["correction (cued)"] += 1
    elif any(c in low for c in perception.WEAK_CUES):
        CUE_USE["weak (cued)"] += 1
    elif any(c in low for c in perception.STRONG_CUES):
        CUE_USE["confirmed (cued)"] += 1
    else:
        CUE_USE["confirmed (FALL-THROUGH, no cue)"] += 1
    return out


def main() -> int:
    perception.strength = counting_strength
    try:
        # bid -> entry truth; (subject,key) -> [bids in order]
        entry = {}
        slot_hist = defaultdict(list)
        outcome = {}
        born_cued = {}          # was the utterance that DISPLACED this one a marked correction?

        for root in sorted(REPO.glob("runs/mirror*")):
            for cell, days in sorted(complete_cells(root).items()):
                store = BeliefStore(capacity=512)
                genesis(store)
                a = Agent(store, speaker="roy")
                seen = set()
                for r in transcript(days):
                    text = str(r.get("them") or "")
                    low = text.lower()
                    cued = any(c in low for c in perception.CORRECTION_CUES)
                    a.handle(text)
                    for bid, b in store.by_id.items():
                        if bid in seen or not b.subject.startswith("user:"):
                            continue
                        seen.add(bid)
                        key = (root.name, cell, b.subject, b.key)
                        entry[(root.name, cell, bid)] = (b.truth.frequency,
                                                         b.truth.confidence,
                                                         b.truth.expectation())
                        # this new belief was born on a turn; if that turn was a
                        # MARKED correction, whatever it displaced was an ERROR
                        # the speaker flagged, not a change of mind.
                        born_cued[(root.name, cell, bid)] = cued
                        slot_hist[key].append((root.name, cell, bid))
                # end of cell: resolve each belief's fate from the final store
                for key, bids in slot_hist.items():
                    if key[0] != root.name or key[1] != cell:
                        continue
                    for i, k in enumerate(bids):
                        b = store.by_id[k[2]]
                        later = bids[i + 1:]
                        if later or b.status in ("SUPERSEDED", "REJECTED"):
                            # AGM: contraction (never valid -> MERCY ERRED) vs
                            # revision (world changed -> legitimate). The marker
                            # is whether the SUPERSEDING turn carried a
                            # correction cue: "actually it's X" flags an error,
                            # a bare restatement does not.
                            nxt = later[0] if later else None
                            outcome[k] = ("erred" if (nxt and born_cued.get(nxt))
                                          or b.status == "REJECTED"
                                          else "revised")
                        elif b.status in ("VALIDATED", "PROVISIONAL"):
                            # survived, but only INFORMATIVE if the slot was
                            # revisited at all; an untouched belief is untested
                            outcome[k] = "survived" if len(bids) > 1 else "untested"
                        else:
                            outcome[k] = "untested"

        print("=" * 90)
        print("CAL — is Mercy's confidence honest? NO GOLD FILE USED.")
        print("=" * 90)

        # ---- Q1 -----------------------------------------------------------
        tot = sum(CUE_USE.values())
        print()
        print("  Q1  Where does evidence weight actually come from?")
        print("  %-38s %8s %8s" % ("strength() branch", "calls", "share"))
        print("  " + "-" * 58)
        for k, n in CUE_USE.most_common():
            print("  %-38s %8d %7.1f%%" % (k, n, 100.0 * n / tot))
        ft = CUE_USE["confirmed (FALL-THROUGH, no cue)"]
        print()
        print("  %.1f%% of all strength readings are the FALL-THROUGH." % (100.0 * ft / tot))
        print("  Every one asserts weight 3.0 (`confirmed`) from no cue at all.")

        # ---- Q2 -----------------------------------------------------------
        bands = [(0.0, 0.55), (0.55, 0.65), (0.65, 0.75), (0.75, 0.85),
                 (0.85, 0.95), (0.95, 1.01)]
        rel = {b: Counter() for b in bands}
        for k, (f, c, e) in entry.items():
            o = outcome.get(k, "untested")
            for b in bands:
                if b[0] <= e < b[1]:
                    rel[b][o] += 1
                    break
        print()
        print("  Q2  Reliability — scored ONLY by what the conversation did next.")
        print("  `erred`   = displaced by a MARKED correction, or retracted -> Mercy was wrong")
        print("  `revised` = displaced by a plain restatement -> may be a change of mind")
        print("  Only `survived` vs `erred` is scored; `revised` is set aside as ambiguous.")
        print()
        print("  %-14s %9s %7s %8s %9s %11s %9s"
              % ("entry e band", "survived", "erred", "revised", "untested",
                 "observed", "claimed"))
        print("  " + "-" * 78)
        pts = []
        for b in bands:
            c = rel[b]
            n = c["survived"] + c["erred"]
            if not (n or c["untested"] or c["revised"]):
                continue
            obs = (c["survived"] / n) if n else float("nan")
            mid = (b[0] + min(b[1], 1.0)) / 2
            print("  [%.2f,%.2f)   %9d %7d %8d %9d %10s %9.3f"
                  % (b[0], b[1], c["survived"], c["erred"], c["revised"],
                     c["untested"], ("%.3f" % obs) if n else "   —", mid))
            if n:
                pts.append((mid, obs, n))

        tested = sum(rel[b]["survived"] + rel[b]["erred"] for b in bands)
        untested = sum(rel[b]["untested"] for b in bands)
        revised = sum(rel[b]["revised"] for b in bands)
        print()
        print("  beliefs formed %d   testable %d   never revisited %d (%.1f%%)"
              % (len(entry), tested, untested,
                 100.0 * untested / max(1, len(entry))))
        print("  set aside as ambiguous (plain restatement): %d" % revised)
        if pts:
            ece = sum(n * abs(m - o) for m, o, n in pts) / sum(n for _, _, n in pts)
            print("  expected calibration error (evidence-weighted): %.3f" % ece)
            print()
            print("  A calibrated system's observed column tracks its claimed column.")
            print("  A system that returns ignorance as confidence puts nearly every")
            print("  belief in one high band, which makes the question unanswerable")
            print("  rather than answered well — check the band spread above.")

        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        out = OUT_ROOT / ("fl-cal-%s" % stamp)
        out.mkdir(parents=True, exist_ok=True)
        (out / "receipt.json").write_text(json.dumps({
            "experiment": "CAL_confidence_honesty_no_gold",
            "strength_branches": dict(CUE_USE),
            "beliefs": len(entry), "tested": tested, "untested": untested,
            "bands": {str(b): dict(rel[b]) for b in bands},
        }, indent=2, default=str), encoding="utf-8")
        print()
        print("receipt: %s" % (out / "receipt.json"))
    finally:
        perception.strength = _real_strength
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
