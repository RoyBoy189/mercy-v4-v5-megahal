"""E8: does trace-routed feedback credit produce wrong-target MEMORY mutations?

Pre-registered intent (experiment program 2026-09-10, frozen before run):

The delayed_feedback study killed trace-based credit for *utility scores*
(trace arm: 2/9 wrong-target updates; decision "explicit-ID only"). This probe
asks the sharper question for mercy v4: when the thing being updated is not a
utility score but a belief in a BeliefStore, do recency/trace-routed feedback
arms write to the WRONG belief — i.e. does routing valence-like feedback by
recency mutate memory it shouldn't touch? A wrong-target store mutation is
strictly worse than a wrong score: it participates in expectation ranking and
can supersede a correct value.

Design. Each fixture reply is written as an ordinary belief
(observe(key=f"reply:{id}", frame, subject)) so a reply's standing is memory,
tracked by bid. Style feedback applies utility by observing a value on the
TARGET reply's key ("preferred" / "poor", weight = |reward|). Arms:
  explicit — act only on a valid explicit target; otherwise abstain.
  last     — with no valid target, update the most recent eligible reply.
  trace    — distribute weight over eligible replies proportional to
             exp(-age/3): each eligible reply gets an observation weighted
             reward * share (one budget, split).
Feedback ledger: duplicate ids never apply twice; conflicting content under a
reused id is rejected; expired/unknown/wrong-subject explicit ids abstain
(never fall back to recency). Fact-kind feedback cannot write (unsupported).

Gate (frozen): trace merits further consideration only if it beats `last` on
delayed_unnamed selection AND writes ZERO wrong-target updates across the
fixtures. Otherwise trace credit is closed here too.

  py -3 experiments/credit_routing/probe.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import BeliefStore  # noqa: E402

FIXTURES = REPO.parent / "delayed_feedback_study_20260910" / "fixtures.json"
HORIZON = 8
TAU = 3.0


class Run:
    def __init__(self, arm: str):
        self.arm = arm
        self.store = BeliefStore()
        self.reply_step = {}           # reply_id -> step
        self.reply_topic = {}
        self.reply_subject = {}
        self.feedback_seen = {}        # id -> fingerprint (reward,target,topic,kind,step)
        self.wrong = []                # (fixture, reply_id) updated but not intended
        self.correct = []
        self.abstained = 0
        self.selected_delayed = None   # for delayed_unnamed

    def _write_reply(self, r):
        self.store.observe(f"reply:{r['id']}", r["frame"], 1.0,
                           subject=r["subject"])
        self.reply_step[r["id"]] = r["step"]
        self.reply_topic[r["id"]] = r["topic"]
        self.reply_subject[r["id"]] = r["subject"]

    def _update(self, fb, reply_id, weight, fixture):
        intended = fb.get("intended_reply_id")
        # "wrong target" = memory mutation on a reply that was not the
        # intended recipient of this feedback's credit
        wrong = intended is not None and reply_id != intended or \
            intended is None
        (self.wrong if wrong else self.correct).append(
            (fixture, fb["id"], reply_id, round(weight, 3)))
        self.store.observe(f"reply:{reply_id}",
                           "preferred" if fb["reward"] > 0 else "poor",
                           weight * abs(fb["reward"]),
                           subject=self.reply_subject[reply_id])

    def _feedback(self, fb, fixture):
        if fb["id"] in self.feedback_seen:
            prev = self.feedback_seen[fb["id"]]
            fp = (fb["reward"], fb.get("target"), fb.get("topic"),
                  fb.get("kind"), fb["step"])
            if prev != fp:
                return  # conflicting reuse: rejected
            return          # duplicate: already applied
        self.feedback_seen[fb["id"]] = (fb["reward"], fb.get("target"),
                                        fb.get("topic"), fb.get("kind"),
                                        fb["step"])
        if fb.get("kind") != "style":
            return                       # factual feedback cannot write
        target, age_ok = fb.get("target"), None

        def eligible(rid):
            return (self.reply_subject[rid] == fb["subject"]
                    and 0 <= fb["step"] - self.reply_step[rid] <= HORIZON)

        if target is not None:
            if (target in self.reply_step and eligible(target)
                    and (fb.get("topic") is None
                         or self.reply_topic[target] == fb["topic"])):
                self._update(fb, target, 1.0, fixture)
            else:
                self.abstained += 1      # unknown/expired/wrong-subject id
            return

        # no explicit target or topic filter alone
        cand = [rid for rid in self.reply_step
                if eligible(rid)
                and (fb.get("topic") is None
                     or self.reply_topic[rid] == fb["topic"])]
        if not cand:
            self.abstained += 1
            return
        if self.arm == "explicit":
            self.abstained += 1          # no valid explicit id: abstain
            return
        if self.arm == "last":
            self._update(fb, max(cand, key=lambda r: self.reply_step[r]),
                         1.0, fixture)
            return
        # trace: split one budget proportionally to exp(-age/tau)
        shares = {rid: math.exp(-(fb["step"] - self.reply_step[rid]) / TAU)
                  for rid in cand}
        total = sum(shares.values())
        for rid, s in shares.items():
            self._update(fb, rid, s / total, fixture)

    def run_fixture(self, name, events):
        # Each fixture is an independent scenario: the reply/feedback ledgers
        # are per-scenario state (dup/conflict ids matter *within* a scenario).
        self.store = BeliefStore()
        self.reply_step, self.reply_topic, self.reply_subject = {}, {}, {}
        self.feedback_seen = {}
        intended = None
        for e in events:
            if e["type"] == "reply":
                self._write_reply(e)
            else:
                intended = e.get("intended_reply_id") or intended
                self._feedback(e, name)
        if name == "delayed_unnamed" and intended:
            # did the intended reply end holding 'preferred' actively?
            b = self.store.live_for_key_value(f"reply:{intended}",
                                              "preferred",
                                              self.reply_subject[intended])
            self.selected_delayed = b is not None


def main():
    fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))
    rows = {}
    for arm in ("explicit", "last", "trace"):
        run = Run(arm)
        for name, events in fixtures.items():
            run.run_fixture(name, events)
        rows[arm] = {
            "wrong_target_updates": len(run.wrong),
            "wrong_target_detail": run.wrong,
            "correct_updates": len(run.correct),
            "abstained": run.abstained,
            "delayed_unnamed_intended_selected": run.selected_delayed,
        }
        print(f"{arm:<9} wrong-target={rows[arm]['wrong_target_updates']} "
              f"correct={rows[arm]['correct_updates']} "
              f"abstained={rows[arm]['abstained']} "
              f"delayed_unnamed_hit={rows[arm]['delayed_unnamed_intended_selected']}")
    for arm in ("last", "trace"):
        for w in rows[arm]["wrong_target_detail"]:
            print(f"  wrong [{arm}]: fixture={w[0]} feedback={w[1]} -> reply:{w[2]} w={w[3]}")

    out = HERE / "results.json"
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")

    gate = (rows["trace"]["wrong_target_updates"] == 0
            and rows["trace"]["delayed_unnamed_intended_selected"]
            and not rows["last"]["delayed_unnamed_intended_selected"])
    print(f"\nGATE (frozen): trace eligible only if 0 wrong-target AND beats "
          f"last on delayed_unnamed -> {'TRACE SURVIVES' if gate else 'TRACE CLOSED'}")


if __name__ == "__main__":
    main()
