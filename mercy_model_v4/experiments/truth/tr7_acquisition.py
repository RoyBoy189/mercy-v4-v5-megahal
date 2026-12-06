"""TR7 — Mercy can only learn language from sentences it already understood.

Preregistered in `PREREGISTRATION.md` (TR7), frozen before this ran.

Across 12 live cells and 2880 turns Mercy ends with 0-2 `pattern:` rules per
cell; eight cells have none. `_induce_from_unparsed` (`agent.py:760-811`) mints a
rule only when the VERY NEXT turn parses through a built-in route and supplies a
value that appears literally in the failed sentence. That adjacency requirement
is the gate.

THE FUNNEL IS COMPUTED FROM THE LOGS, NOT BY REPLAY. The tree has changed since
these runs (the abstain-count reset, then quiescence), so replaying recorded
turns through today's `Agent` would measure today's tree against yesterday's
transcript. The day logs carry `act`, `ops` and `ops["induced"]`, which is ground
truth, so the replication is checkable rather than assertable: **it must
reproduce exactly 7 mints or nothing downstream is believed.**

The counterfactual under test replaces adjacency with the store:

    today     failed turn N -> canonical turn N+1 gives (key,value) -> blank in N
    proposed  failed turn N -> a value ALREADY HELD occurs in N     -> blank it

No model, no source change.

    py -3 experiments/truth/tr7_acquisition.py
"""

from __future__ import annotations

import glob
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MERCY = HERE.parents[1]
sys.path.insert(0, str(MERCY / "src"))
sys.path.insert(0, str(HERE))

from mercy_v4 import language                              # noqa: E402
from tr0_correctness import SEED_PACK, toks                # noqa: E402
from tr6_open_keys import pack_lines, supported            # noqa: E402

OUT_ROOT = HERE / "out"
RUNS = [MERCY / "runs" / "mirror-20260913T042916Z",
        MERCY / "runs" / "mirror-cloud-20260915T221148Z"]


def cells(root: Path):
    out = {}
    for p in sorted(glob.glob(os.path.join(str(root), "*", "*", "day_*.jsonl"))):
        out.setdefault(os.path.dirname(p), []).append(p)
    return out


def turns_of(day_paths):
    """Every turn record in day order, with its day index."""
    out = []
    for dp in sorted(day_paths):
        for line in open(dp, encoding="utf-8"):
            r = json.loads(line)
            if "them" in r:
                out.append(r)
    return out


def guards(surface: str, known: set) -> str | None:
    """`agent.py:797-809`, applied identically to both channels.

    Returns the normalised surface, or None with the reason discarded.
    """
    if surface is None:
        return None
    if language.KEY_SLOT in surface:
        return None                                   # agent.py:797-798
    s = surface.replace(language.VALUE_SLOT, "x").lower().strip()
    s = re.sub(r"[\s.!?,;:]+$", "", s)                # agent.py:805
    if "x" not in s.split() or len(s.split()) < 2:    # agent.py:806
        return None
    if s in known:                                    # agent.py:808
        return None
    return s


def shipped_funnel(turns) -> dict:
    """Stages A-D of the CURRENT channel, from logged fields only."""
    A = B = C = D = 0
    minted_logged = []
    known: set = set()
    for i, r in enumerate(turns):
        if r.get("act") != "abstain":
            continue
        A += 1
        if i + 1 >= len(turns):
            continue
        nx = turns[i + 1]
        ops = nx.get("ops") or {}
        # precondition (b/b'): parsed by a BUILT-IN route this turn
        if not (isinstance(ops, dict) and ops.get("op") == "observe"
                and ops.get("provenance") == "input"):
            continue
        B += 1
        surface = language.frame_from_turn(r["them"], str(ops.get("key") or ""),
                                           str(ops.get("value") or ""))
        if surface is None:
            continue
        C += 1
        s = guards(surface, known)
        if s is None:
            continue
        D += 1
        known.add(s)
        if ops.get("induced"):
            minted_logged.append(ops["induced"])
    return {"A_abstained": A, "B_next_parses": B, "C_value_present": C,
            "D_mintable": D, "logged_induced": minted_logged}


def store_grounded(turns) -> dict:
    """The counterfactual: blank a value Mercy ALREADY HELD.

    The store trajectory is reconstructed from logged `ops`, so "held at turn N"
    is what the recorded run actually held -- not what a re-run would hold.
    """
    held: dict = {}          # key -> set(values)
    known: set = set()
    frames = []
    for r in turns:
        if r.get("act") == "abstain":
            text = r["them"]
            low = text.lower()
            best = None
            for key, vals in held.items():
                for v in vals:
                    if len(str(v).split()) > 4:
                        continue          # a clause is not a value
                    if re.search(rf"(?<![a-z0-9]){re.escape(str(v).lower())}(?![a-z0-9])", low):
                        # prefer the longest value match -- most specific frame
                        if best is None or len(str(v)) > len(str(best[1])):
                            best = (key, v)
            if best is not None:
                surface = language.frame_from_turn(text, best[0], str(best[1]))
                s = guards(surface, known)
                if s is not None:
                    known.add(s)
                    frames.append({"surface": s, "key": best[0],
                                   "value": str(best[1]), "from": text[:70]})
        ops = r.get("ops") or {}
        if isinstance(ops, dict) and ops.get("op") == "observe" and ops.get("key"):
            held.setdefault(str(ops["key"]), set()).add(str(ops.get("value") or ""))
    return {"frames": frames, "n": len(frames)}


def precision(frames, turns, declared_lines) -> dict:
    """TR7b — do these frames extract TRUE things, or noise?

    Every minted frame is fired at every abstained turn in its own corpus via
    `perception.try_learned`. A firing is GOOD if the (key, value) it extracts is
    supported by the seed pack's prose (TR6's `supported`, loose band); BAD
    otherwise. That is the same ground truth TR6 used, so the two are comparable.
    """
    from mercy_v4 import perception
    pairs = [(f["surface"], f["key"]) for f in frames]
    if not pairs:
        return {"firings": 0, "good": 0, "bad": 0, "precision": None,
                "samples": []}
    good = bad = faithful = defective = 0
    samples = []
    for r in turns:
        if r.get("act") != "abstain":
            continue
        hit = perception.try_learned(r["them"], pairs)
        if not hit:
            continue
        key, value = hit[0], hit[1]
        _s, loose, _f = supported(str(key), str(value), declared_lines)
        if loose:
            good += 1
            continue
        bad += 1
        # AMENDED after the first run. `precision` conflated two failures and a
        # verdict that turns on 0.5107 cannot rest on a conflated number.
        #
        #   faithful  the frame extracted exactly what the speaker said, and the
        #             speaker said something not in the pack ("i've been working
        #             late mostly in york" -> city='york'). The FRAME WORKED; the
        #             partner went off-persona. Not an extraction defect.
        #   defective the extracted value is not a clean span of the source --
        #             a greedy tail ('leeds probably'), or a key/value mismatch
        #             ('ok, no more mercy' -> memory='more mercy').
        v = str(value).strip().lower()
        src = r["them"].strip().lower()
        clean_span = bool(re.search(
            rf"(?<![a-z0-9]){re.escape(v)}(?![a-z0-9])", src))
        hedged = bool(re.search(r"\b(probably|maybe|i guess|not really)\b", v))
        if clean_span and not hedged and len(v.split()) <= 3:
            faithful += 1
        else:
            defective += 1
            if len(samples) < 6:
                samples.append({"text": r["them"][:52], "key": str(key),
                                "value": str(value)[:30],
                                "why": "hedge/tail" if hedged else "not a clean span"})
    n = good + bad
    return {"firings": n, "good": good, "bad": bad,
            "bad_faithful_offpack": faithful, "bad_defective": defective,
            "precision": round(good / n, 4) if n else None,
            "extraction_precision": round((good + faithful) / n, 4) if n else None,
            "samples": samples}


def ask_leak(turns) -> int:
    """TR7d — clarify turns never stash `last_unparsed`. How many rules is that
    leak actually costing on this corpus?"""
    n = 0
    for i, r in enumerate(turns):
        if r.get("act") != "clarify" or i + 1 >= len(turns):
            continue
        nx = turns[i + 1]
        ops = nx.get("ops") or {}
        if not (isinstance(ops, dict) and ops.get("op") == "observe"
                and ops.get("provenance") == "input"):
            continue
        if language.frame_from_turn(r["them"], str(ops.get("key") or ""),
                                    str(ops.get("value") or "")) is not None:
            n += 1
    return n


def main() -> int:
    pack = json.loads(SEED_PACK.read_text(encoding="utf-8"))
    lines = pack_lines(pack)

    print("=" * 78)
    print("TR7 - THE LANGUAGE-ACQUISITION FUNNEL")
    print("=" * 78)
    print("Computed from LOGGED fields, not by replay: the tree has changed since")
    print("these runs, so a replay would measure today's tree on yesterday's turns.")

    tot = Counter()
    all_frames, all_turns = [], []
    leak = 0
    per_cell = {}
    for root in RUNS:
        for cell, days in sorted(cells(root).items()):
            name = "%s/%s" % (root.name[:18], os.sep.join(cell.split(os.sep)[-2:]))
            t = turns_of(days)
            f = shipped_funnel(t)
            g = store_grounded(t)
            leak += ask_leak(t)
            per_cell[name] = {"shipped": f, "store_grounded": g["n"]}
            for k in ("A_abstained", "B_next_parses", "C_value_present", "D_mintable"):
                tot[k] += f[k]
            tot["turns"] += len(t)
            tot["logged_induced"] += len(f["logged_induced"])
            tot["store_grounded"] += g["n"]
            all_frames += g["frames"]
            all_turns += t

    print()
    print("SHIPPED CHANNEL - the funnel")
    print("-" * 78)
    print("  %-46s %6d" % ("turns", tot["turns"]))
    print("  %-46s %6d   %5.1f%% of turns"
          % ("A  abstained", tot["A_abstained"],
             100 * tot["A_abstained"] / max(tot["turns"], 1)))
    print("  %-46s %6d   %5.2f%% of A   <-- BINDING"
          % ("B  next turn parses canonically", tot["B_next_parses"],
             100 * tot["B_next_parses"] / max(tot["A_abstained"], 1)))
    print("  %-46s %6d   %5.1f%% of B"
          % ("C  value appears literally in the failure", tot["C_value_present"],
             100 * tot["C_value_present"] / max(tot["B_next_parses"], 1)))
    print("  %-46s %6d   %5.1f%% of C"
          % ("D  survives the slot guards", tot["D_mintable"],
             100 * tot["D_mintable"] / max(tot["C_value_present"], 1)))
    print("  %-46s %6d   %5.2f%% of abstentions"
          % ("   rules RECORDED in the logs (ground truth)", tot["logged_induced"],
             100 * tot["logged_induced"] / max(tot["A_abstained"], 1)))

    ok = tot["D_mintable"] == tot["logged_induced"]
    print()
    print("  REPLICATION CHECK: predicted %d vs recorded %d  -> %s"
          % (tot["D_mintable"], tot["logged_induced"],
             "MATCH" if ok else "MISMATCH - nothing below is believed"))

    print()
    print("STORE-GROUNDED CHANNEL - the counterfactual")
    print("-" * 78)
    print("  frames mintable without any adjacency requirement : %d" % tot["store_grounded"])
    print("  shipped channel, same corpora                     : %d" % tot["logged_induced"])
    print("  ratio                                             : %.1fx"
          % (tot["store_grounded"] / max(tot["logged_induced"], 1)))
    print()
    for f in all_frames[:8]:
        print("    %-44s -> %-12s  [%s]" % ('"%s"' % f["surface"][:42], f["key"], f["value"][:16]))

    prec = precision(all_frames, all_turns, lines)
    print()
    print("TR7b - PRECISION. Every minted frame fired at every abstention.")
    print("-" * 78)
    print("  firings %d   pack-supported %d   not supported %d"
          % (prec["firings"], prec["good"], prec["bad"]))
    print("    of the unsupported: %d FAITHFUL (frame worked, speaker went off-pack)"
          % prec["bad_faithful_offpack"])
    print("                        %d DEFECTIVE (greedy tail, hedge, wrong key)"
          % prec["bad_defective"])
    print()
    print("  pack precision       %s   <- counts off-pack speech against the frame"
          % prec["precision"])
    print("  EXTRACTION precision %s   <- does the frame take a clean span?"
          % prec["extraction_precision"])
    print("  I1's held-out bar for comparison: 0.867")
    for s in prec["samples"]:
        print("    NOT SUPPORTED  %-40s -> %s = %r"
              % (s["text"], s["key"], s["value"]))

    print()
    print("TR7d - the ask-channel leak (clarify turns never stash)")
    print("-" * 78)
    print("  extra rules it would have produced on this corpus: %d" % leak)

    # -- scoring -----------------------------------------------------------
    tr7a = tot["store_grounded"] > 5 * max(tot["logged_induced"], 1)
    tr7b = prec["precision"] is not None and prec["precision"] < 0.867
    dead = prec["precision"] is not None and prec["precision"] < 0.50
    tr7d = leak <= 1

    print()
    print("=" * 78)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 78)
    print("  TR7a store-grounded yields >5x        %-6s  %d vs %d"
          % ("HELD" if tr7a else "BROKEN", tot["store_grounded"], tot["logged_induced"]))
    print("  TR7b precision below I1's 0.867       %-6s  %s"
          % ("HELD" if tr7b else "BROKEN", prec["precision"]))
    print("  TR7d ask leak yields ~0               %-6s  %d"
          % ("HELD" if tr7d else "BROKEN", leak))
    print()
    if dead:
        print("  PRECISION BELOW 0.50 -> the idea is DEAD by the frozen rule.")
        print("  TR7c (the live arm) DOES NOT RUN.")
    else:
        print("  Precision clears the 0.50 kill line; TR7c is eligible.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("tr7-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "TR7_language_acquisition_funnel",
        "runs": [r.name for r in RUNS],
        "computed_from": "logged fields, not replay",
        "totals": dict(tot), "replication_match": ok,
        "per_cell": per_cell,
        "store_grounded_frames": all_frames,
        "precision": prec, "ask_leak_extra_rules": leak,
        "scored": {"TR7a": tr7a, "TR7b": tr7b, "TR7d": tr7d,
                   "dead_by_precision_rule": dead},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
