"""GAP — does the expectation gap mark a contested slot? Held-out test on LongMemEval.

Design frozen in PREREGISTRATION_GAP.md before this file existed and before any gap on this
corpus had been computed. ZERO metered calls; this module must never import urllib.request.

    py -3 experiments/frontier/fr_gap.py

WHAT IS BEING TESTED. The store holds a counterfactual -- a parked PROVISIONAL rival with
its own (f, c) -- and nothing reads it. Uncertainty today is `self:unsure` = the WINNER's
`confidence < 0.7`, which agent.py:1629-1635 documents against itself at AUROC 0.178, worse
than chance. The gap to the runner-up is a different quantity and is free.

WHY A THIRD CORPUS. Two rounds looked at this and both are small and both are mine: 4
recoverable cases total, and the ~0.07 threshold was read off them. Testing it on the same
data would be tuning wearing a lab coat. LongMemEval's knowledge-update subset is a third
source -- different domain, human-written dialogue, extracted by someone else's frozen
model run -- with 77 contested slots and gold about which value is CURRENT.

THIS TESTS ARBITRATION, NOT MERCY. Feeding `history_ops` into the store bypasses the parser
entirely. That is correct for this question, because the gap is a property of
`_select_apply` -- but it means the result says nothing about intake, which is where Mercy's
real failures (`cat`, `dog`, `log` as keys) live.
"""
from __future__ import annotations

import json
import re
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import genesis  # noqa: E402
from mercy_v4.agent import WEIGHT  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

OPS = REPO / "experiments" / "benchmark" / "data" / "extractions_ops.jsonl"
QS = REPO / "experiments" / "benchmark" / "data" / "knowledge_update.jsonl"

#: Frozen: read off rounds 1 and 2, not adjusted for this corpus.
THRESHOLD = 0.07

_W = re.compile(r"[a-z0-9']+")
_STOP = set("""a an the and or but if then that this these those there here i you your my me
is are was were be been am do does did have has had of to it its on in at for from with as
not no so too very just only now still my our their his her you're i'm""".split())


def toks(s):
    return [w for w in _W.findall(str(s).lower()) if len(w) >= 2 and w not in _STOP]


def matches_gold(value, answer):
    """FROZEN RULE: every content token of the stored value appears in the gold answer.

    Gold is free text ("25", "you lead 5 engineers"), so substring-of-answer is the only
    rule covering both numeric and phrasal answers. Imprecise on long answers by
    construction; unmatched slots are reported separately, never counted as either class.
    """
    t = toks(value)
    if not t:
        return False
    low = str(answer).lower()
    return all(w in low for w in t)


def main() -> int:
    if not OPS.exists():
        print("missing %s" % OPS)
        return 1
    gold = {}
    for line in QS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            gold[r["question_id"]] = r.get("answer", "")

    print("=" * 78)
    print("GAP — PREREGISTRATION_GAP.md, frozen before this instrument and before any")
    print("gap on this corpus was computed.  THRESHOLD = %.2f (from rounds 1-2)" % THRESHOLD)
    print("tests the STORE'S ARBITRATION, not Mercy end to end — ops bypass the parser")
    print("=" * 78)

    tally = Counter()
    rec_gaps, junk_gaps = [], []
    examples = []
    for line in OPS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        qid = row["question_id"]
        ans = gold.get(qid, "")
        s = BeliefStore(capacity=512)
        genesis(s)
        for o in (row.get("history_ops") or []):
            if o.get("op") != "observe" or not o.get("key"):
                continue
            s.observe(str(o["key"]), str(o.get("value", "")),
                      WEIGHT["confirmed"], subject="user:roy")
        byslot = defaultdict(list)
        for b in s.by_id.values():
            if b.subject == "user:roy" and b.status in ("VALIDATED", "PROVISIONAL"):
                byslot[b.key].append(b)
        for k, bs in byslot.items():
            if len(bs) < 2:
                continue
            tally["contested"] += 1
            bs.sort(key=lambda b: -b.truth.expectation())
            gap = bs[0].truth.expectation() - bs[1].truth.expectation()
            win_gold = matches_gold(bs[0].value, ans)
            any_gold = any(matches_gold(b.value, ans) for b in bs)
            if not any_gold:
                tally["no value matches gold"] += 1
                junk_gaps.append(gap)
            elif win_gold:
                tally["gold IS the winner"] += 1
            else:
                tally["gold is a RUNNER-UP"] += 1
                rec_gaps.append(gap)
                if len(examples) < 8:
                    examples.append((gap, k, str(bs[0].value)[:30],
                                     str(bs[1].value)[:24]))

    n = tally["contested"] or 1
    tested = tally["gold IS the winner"] + tally["gold is a RUNNER-UP"]
    print()
    print("  contested slots                 %4d" % tally["contested"])
    print("     gold IS the winner           %4d" % tally["gold IS the winner"])
    print("     gold is a RUNNER-UP          %4d   <- recoverable" % tally["gold is a RUNNER-UP"])
    print("     no value matches gold        %4d   (excluded, matching-rule limit)"
          % tally["no value matches gold"])

    print()
    print("=" * 78)
    if not tested:
        print("  L1-L3 VOID — the matching rule resolved no slot into either class.")
        print("  That is a limit of the rule or of the corpus, not a null result.")
        return 0
    loser_rate = tally["gold is a RUNNER-UP"] / float(tested)
    print("  L1  gold NOT the winner in >=60%%   %s   (%.0f%% of %d resolved)"
          % ("HELD  " if loser_rate >= 0.60 else "BROKEN", 100 * loser_rate, tested))
    if rec_gaps:
        med = st.median(rec_gaps)
        print("  L2  recoverable median gap < %.2f  %s   (median %.3f, n=%d)"
              % (THRESHOLD, "HELD  " if med < THRESHOLD else "BROKEN", med, len(rec_gaps)))
    else:
        print("  L2  VOID — no recoverable cases")
    if rec_gaps and junk_gaps:
        mj = st.median(junk_gaps)
        print("  L3  junk-slot gap > recoverable    %s   (%.3f vs %.3f)"
              % ("HELD  " if mj > st.median(rec_gaps) else "BROKEN", mj, st.median(rec_gaps)))
    else:
        print("  L3  VOID — one class empty")
    print()
    print("  L4 was PREDICTED TO FAIL: a small gap says the slot is UNDECIDED, not that")
    print("     the runner-up is right. If gold is systematically the loser, the fix is")
    print("     RECENCY (first_step/last_step now exist on Belief), not the gap.")
    if examples:
        print()
        print("  recoverable examples (gold present, not winning):")
        for g, k, w, r in sorted(examples):
            print("     gap %.3f  %-26s winner %-30s runner-up %s" % (g, k[:26], w, r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
