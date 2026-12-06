"""FR-B — what does the inert value->key path in `_maybe_ask` cost?

VERIFIED BEFORE THE PREREG WAS FROZEN (so not scored): `agent.py:677-684` adds a key to
`known` when a stored VALUE appears in the turn - its own comment uses "i have a cat" as
the worked example - and `_match()` at `:689` then re-tests the KEY WORD against turn
tokens and discards it. Store `pet='a cat'`; `'i have a cat'` -> abstain.

One Agent subclass, one change: value-matched keys join `candidates` AFTER `_match`
instead of being filtered by it. Nothing else moves. `src/mercy_v4/**` is read, never
written - the device is method replacement (tr5_correction_arms.py:121).

    py -3 experiments/frontier/fr_ask_path.py

ANCHOR FIRST: AL3 measured the shipped firing rate. Its STATE.md says 24/1.8%, but 4 of
its 5 receipts say 22/1317 = 1.67%; the A0 arm must land on the receipts, not the prose.

THE METRIC IS TRUE BELIEFS, NOT FIRING RATE (DO_NOT_REPEAT §7). Firing rate is the
process metric that put eleven predecessors on that list. So the partner's ACTUAL next
turn is replayed against each question and scored for what would have landed.

Prereg: experiments/frontier/PREREGISTRATION_LEARN.md
  FR-B1  the firing rate rises above 5% (from 1.67%)
  FR-B2  and it buys <=2 additional TRUE beliefs
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "experiments" / "truth"))

from mercy_v4 import genesis, perception  # noqa: E402
from mercy_v4.agent import Agent, Reply  # noqa: E402
from mercy_v4.store import BeliefStore  # noqa: E402

import tr0_correctness as tr0  # noqa: E402
from tr6_open_keys import classify, pack_lines  # noqa: E402

OUT_ROOT = HERE / "out"
TRUE_CLASSES = ("declared-correct", "open-key-true-strict", "open-key-true-loose")
_TOK = re.compile(r"[a-z][a-z'-]{2,}")


class ValuePathAgent(Agent):
    """A1 - the value->key path made live.

    Reimplements `_maybe_ask` with ONE difference from `agent.py:646-701`: keys admitted
    because a stored VALUE appeared in the turn bypass `_match`, which tests the key word.
    Everything else - budget, exclusions, asked_keys, alphabetical pick, the reply text
    and the slot arming - is copied unchanged so the arms differ in exactly one place.
    """

    def _maybe_ask(self, text):
        if self.session.ask_count >= self.ASK_BUDGET:
            return None
        tokens = set(_TOK.findall(text.lower()))
        known = {b.key for b in self.store.by_id.values()
                 if b.subject.startswith("user:")
                 and not b.key.startswith(("pattern:", "identity:", "value:", "bound:"))}
        known |= {"name", "city", "hobby", "favorite color", "favorite coffee",
                  "job", "work", "pet", "birthday"}

        def _match(k):
            head = k.split()[-1]
            if k in tokens or head in tokens:
                return True
            return any(len(t) >= 4 and t.startswith(head) for t in tokens)

        # THE ONE CHANGE: collect value-matched keys separately, and union them into
        # candidates AFTER the key-word filter instead of before it.
        by_value = set()
        for b in self.store.by_id.values():
            if not b.subject.startswith("user:") or not b.is_live():
                continue
            if b.key.startswith(("pattern:", "identity:", "value:", "bound:")):
                continue
            for vt in b.value.lower().split():
                if len(vt) >= 4 and vt in tokens:
                    by_value.add(b.key)

        asked = getattr(self.session, "asked_keys", None) or set()
        candidates = sorted(({k for k in known if _match(k)} | by_value) - asked)
        hit = candidates[0] if candidates else None
        if hit is None:
            return None
        self.session.asked_keys = set(asked) | {hit}
        self.session.ask_count += 1
        self.awaiting_value_for = hit
        self.session.awaiting_subject = self.about
        self.session.awaiting_source = text.strip().lower()
        self._ask_via_value = hit in by_value and not _match(hit)
        return Reply(f"I'm not sure I follow — what should I put down as your {hit}?",
                     "clarify", ops={"op": "clarify", "key": hit, "asked": True})


def cells():
    out = {}
    for p in sorted(REPO.glob("runs/mirror-20260913T042916Z/*/*/day_*.jsonl")):
        out.setdefault(p.parent, []).append(p)
    return out


def turns_of(paths):
    rows = []
    for p in sorted(paths):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if "turn" in r:
                    rows.append(r)
    return rows


def run_arm(cls, turns, declared, lines):
    store = BeliefStore(capacity=4096)
    genesis(store)
    a = cls(store, speaker="roy")
    a.session.ask_count = 0
    reached = fired = 0
    asks = []
    for i, r in enumerate(turns):
        before = a.session.ask_count
        reply = a.handle(str(r.get("them") or ""))
        if reply.act == "abstain" or (reply.ops or {}).get("asked"):
            reached += 1
        if a.session.ask_count > before:
            fired += 1
            nxt = turns[i + 1] if i + 1 < len(turns) else None
            asks.append({"turn": i, "key": (reply.ops or {}).get("key"),
                         "them": str(r.get("them") or "")[:80],
                         "next_them": str((nxt or {}).get("them") or "")[:80],
                         "via_value": bool(getattr(a, "_ask_via_value", False))})
        a._ask_via_value = False
    final = [b for b in store.by_id.values()
             if b.subject.startswith("user:") and b.status in ("VALIDATED", "PROVISIONAL")]
    true_n = sum(1 for b in final
                 if classify(b.key, b.value, declared, lines) in TRUE_CLASSES)
    return {"reached": reached, "fired": fired, "asks": asks,
            "held": len(final), "true": true_n,
            "beliefs": sorted((b.key, b.value) for b in final)}


def main() -> int:
    pack = json.loads(tr0.SEED_PACK.read_text(encoding="utf-8"))
    declared, _ = tr0.parse_declared(pack["facts"])
    lines = pack_lines(pack)

    tot = {"A0-SHIPPED": Counter(), "A1-VALUEPATH": Counter()}
    all_asks = {"A0-SHIPPED": [], "A1-VALUEPATH": []}
    for cell, paths in sorted(cells().items()):
        turns = turns_of(paths)
        for name, cls in (("A0-SHIPPED", Agent), ("A1-VALUEPATH", ValuePathAgent)):
            res = run_arm(cls, turns, declared, lines)
            for k in ("reached", "fired", "held", "true"):
                tot[name][k] += res[k]
            all_asks[name].extend(res["asks"])

    print("=" * 84)
    print("FR-B  the inert value->key path, counterfactual")
    print("=" * 84)
    print("  %-14s %9s %7s %9s %7s %7s" %
          ("arm", "reached", "fired", "rate", "held", "TRUE"))
    print("  " + "-" * 64)
    for name in ("A0-SHIPPED", "A1-VALUEPATH"):
        t = tot[name]
        rate = t["fired"] / t["reached"] if t["reached"] else 0.0
        print("  %-14s %9d %7d %8.2f%% %7d %7d"
              % (name, t["reached"], t["fired"], 100 * rate, t["held"], t["true"]))
    print()
    print("  AL3 anchor: 22 fired / 1317 reached = 1.67%% (4 of 5 receipts;")
    print("  asking_live/STATE.md's 24 / 1.8%% is the single first run)")
    print()

    via = [a for a in all_asks["A1-VALUEPATH"] if a["via_value"]]
    print("  asks A1 fires that A0 cannot (value-matched, %d):" % len(via))
    for a in via[:12]:
        print("     t%-4d ask about %-14s <- %r" % (a["turn"], a["key"], a["them"][:52]))
        print("            next turn: %r" % a["next_them"][:60])
    print()

    a0, a1 = tot["A0-SHIPPED"], tot["A1-VALUEPATH"]
    rate0 = a0["fired"] / a0["reached"] if a0["reached"] else 0.0
    rate1 = a1["fired"] / a1["reached"] if a1["reached"] else 0.0
    d_true = a1["true"] - a0["true"]
    fr_b1 = rate1 > 0.05
    fr_b2 = d_true <= 2

    print("=" * 84)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 84)
    print("  FR-B1  firing rate >5%%                 %-6s   %.2f%% -> %.2f%%"
          % ("HELD" if fr_b1 else "BROKEN", 100 * rate0, 100 * rate1))
    print("  FR-B2  buys <=2 additional TRUE beliefs %-6s  true %d -> %d (delta %+d)"
          % ("HELD" if fr_b2 else "BROKEN", a0["true"], a1["true"], d_true))
    print()
    print("  NON-ADAPTIVE REPLAY: the logged turns answered the shipped tree, so they are")
    print("  off-policy for A1. This measures what each tree would ASK, never what the")
    print("  conversation would become. A question's answer is whatever the partner")
    print("  happened to say next, not what they would have said to this question.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-askpath-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "FR_B_inert_value_key_path",
        "arms": {k: dict(v) for k, v in tot.items()},
        "rates": {"A0": rate0, "A1": rate1},
        "al3_anchor": {"fired": 22, "reached": 1317, "rate": 0.0167},
        "asks_via_value": via, "all_asks": all_asks,
        "scored": {"FR-B1": fr_b1, "FR-B2": fr_b2},
        "caveat": "non-adaptive replay; off-policy for A1",
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
