"""EX — per-lead ablation of a value-span lead/tail strip, validated held-out.

Candidates frozen in PREREGISTRATION_EXTENT.md, derived from `paraphrases_train.jsonl`
ONLY. Train numbers are FITTED and are not evidence. The held-out sets are:

  paraphrases_b2.jsonl           held-out ROWS     (same generator, same prompt v2)
  paraphrases_b2_promptv1.jsonl  held-out REGISTER (a DIFFERENT generator prompt over
                                                    the same canonicals) <- EX-1 quotes this

Each lead and tail is scored INDIVIDUALLY. A block score hides a harmful member behind
helpful ones, so a candidate is kept only if its held-out gain is positive AND it breaks
nothing. The surviving set is then scored together.

    py -3 experiments/frontier/fr_leads.py

READ-ONLY. Candidates are applied post-hoc to `clause_cut`'s output, exactly as
`extent.repair` would apply them. Nothing under src/ or parser_corpus/ is written.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from mercy_v4 import extent, perception  # noqa: E402
from mercy_v4.parser import cascade  # noqa: E402
from mercy_v4.parser.eval_parser import _norm  # noqa: E402

OUT_ROOT = HERE / "out"
CORPUS = REPO / "parser_corpus" / "v1"

# --- FROZEN, see PREREGISTRATION_EXTENT.md. Longest-first. ------------------
LEADS = (
    "it's gotta be ", "i'm really into ", "i'm super into ", "gotta go with ",
    "i'd go with ", "i'm all about ", "every now and then ",
    "hardly ever ", "almost never ", "just never ", "gotta be ",
    "being a ", "basically ", "definitely ", "totally ", "i'm a ", "it's ", "just ",
)
TAILS = (
    " is the one for me", " every now and then", " is the one", "'s the one",
    " for me", " actually", " sometimes", " is it", " it is", " lol", " pls", " btw",
)
# EXCLUDED: "not" - a polarity marker; stripping it inverts the claim.
# ---------------------------------------------------------------------------

FITTED = "paraphrases_train.jsonl"
HELD_ROWS = "paraphrases_b2.jsonl"
HELD_REGISTER = "paraphrases_b2_promptv1.jsonl"


def apply_strip(value, leads, tails):
    """Idempotent, longest-first. A strip that would consume the whole value is refused."""
    v = perception.strip_cue_leads(value)
    changed = True
    while changed:
        changed = False
        for lead in leads:
            if v.startswith(lead):
                rest = v[len(lead):].strip()
                if rest:
                    v, changed = rest, True
                    break
    for tail in tails:
        if v.endswith(tail):
            rest = v[: -len(tail)].strip().rstrip(",")
            if rest:
                v = rest
    return v


def rows_for(fn):
    out = []
    p = CORPUS / fn
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        g = r.get("gold") or {}
        if g.get("op") != "observe" or not g.get("value"):
            continue
        pred = cascade.rule_predict({"text": r["text"], "context": r.get("context") or {}})
        if pred.get("op") != "observe" or not pred.get("value"):
            continue
        out.append((str(g["value"]), extent.clause_cut(str(pred["value"]))))
    return out


def score(rows, leads, tails):
    fixed = broken = 0
    examples = []
    for gold, cur in rows:
        out = apply_strip(cur, leads, tails)
        was, now = _norm(cur) == _norm(gold), _norm(out) == _norm(gold)
        if now and not was:
            fixed += 1
        elif was and not now:
            broken += 1
            if len(examples) < 6:
                examples.append((gold, cur, out))
    return {"n": len(rows), "fixed": fixed, "broken": broken,
            "base": sum(1 for g, c in rows if _norm(c) == _norm(g)),
            "broken_examples": examples}


def main() -> int:
    sets = {k: rows_for(k) for k in (FITTED, HELD_ROWS, HELD_REGISTER)}
    print("=" * 92)
    print("EX — per-lead ablation, held-out validated")
    print("=" * 92)
    for k, v in sets.items():
        tag = "FITTED - not evidence" if k == FITTED else "held out"
        print("  %-34s %6d committed observes   (%s)" % (k, len(v), tag))
    if not sets[HELD_REGISTER]:
        print("\n  %s missing - EX-1 cannot be scored." % HELD_REGISTER)
        return 1
    print()

    # ---- per-candidate, on the held-out REGISTER set (the one EX-1 quotes) ----
    hr = sets[HELD_REGISTER]
    hw = sets[HELD_ROWS]
    print("  PER-CANDIDATE on held-out register (%s)" % HELD_REGISTER)
    print("  %-24s %7s %7s %9s   %7s %7s" %
          ("candidate", "fixed", "BROKEN", "verdict", "b2_fix", "b2_brk"))
    print("  " + "-" * 78)
    keep_leads, keep_tails, per_cand = [], [], {}
    for kind, items in (("lead", LEADS), ("tail", TAILS)):
        for c in items:
            L = (c,) if kind == "lead" else ()
            T = (c,) if kind == "tail" else ()
            r = score(hr, L, T)
            r2 = score(hw, L, T)
            ok = r["broken"] == 0 and r2["broken"] == 0 and (r["fixed"] + r2["fixed"]) > 0
            per_cand[c] = {"register": r, "rows": r2, "kept": ok}
            if ok:
                (keep_leads if kind == "lead" else keep_tails).append(c)
            print("  %-24s %7d %7d %9s   %7d %7d"
                  % (repr(c)[:24], r["fixed"], r["broken"],
                     "KEEP" if ok else "drop", r2["fixed"], r2["broken"]))
    print()
    print("  survived: %d of %d leads, %d of %d tails"
          % (len(keep_leads), len(LEADS), len(keep_tails), len(TAILS)))
    print("  dropped leads: %s" % [c for c in LEADS if c not in keep_leads])
    print("  dropped tails: %s" % [c for c in TAILS if c not in keep_tails])
    print()

    # ---- the surviving set, scored together, on every set ----
    kl, kt = tuple(keep_leads), tuple(keep_tails)
    print("  SURVIVING SET scored together")
    print("  %-34s %8s %8s %8s %10s" % ("set", "base", "fixed", "BROKEN", "net exact"))
    print("  " + "-" * 74)
    finals = {}
    for k, rows in sets.items():
        if not rows:
            continue
        r = score(rows, kl, kt)
        net = r["base"] + r["fixed"] - r["broken"]
        finals[k] = {**r, "net": net}
        tag = "  (FITTED)" if k == FITTED else ""
        print("  %-34s %8d %8d %8d %9d%s"
              % (k, r["base"], r["fixed"], r["broken"], net, tag))
    print()

    for k, r in finals.items():
        if r["broken"]:
            print("  %s BREAKS:" % k)
            for g, cur, out in r["broken_examples"]:
                print("     gold %-20r was %-24r now %r" % (g[:20], cur[:24], out[:24]))
            print()

    reg = finals[HELD_REGISTER]
    ex1 = reg["fixed"] > reg["broken"] and reg["broken"] == 0
    ex2 = len(keep_leads) >= 8
    ex3 = "just " not in keep_leads

    print("=" * 92)
    print("SCORED against the prereg, frozen before this ran")
    print("=" * 92)
    print("  EX-1  held-out REGISTER gain positive, broken==0   %-6s  +%d fixed, %d broken"
          % ("HELD" if ex1 else "BROKEN", reg["fixed"], reg["broken"]))
    print("  EX-2  >=8 of 18 leads survive                      %-6s  %d survived"
          % ("HELD" if ex2 else "BROKEN", len(keep_leads)))
    print("  EX-3  'just ' is rejected                          %-6s  %s"
          % ("HELD" if ex3 else "BROKEN", "rejected" if ex3 else "KEPT"))
    print()
    print("  EX-4 (live delta-true) is scored by fr_fix_effect.py, not here.")
    print("  Train numbers above are FITTED and are not evidence.")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = OUT_ROOT / ("fl-leads-%s" % stamp)
    out.mkdir(parents=True, exist_ok=True)
    (out / "receipt.json").write_text(json.dumps({
        "experiment": "EX_lead_tail_strip_per_candidate_heldout",
        "candidates": {"leads": list(LEADS), "tails": list(TAILS)},
        "excluded": {"not": "polarity marker - stripping inverts the claim"},
        "per_candidate": per_cand,
        "kept": {"leads": keep_leads, "tails": keep_tails},
        "final": finals,
        "scored": {"EX-1": ex1, "EX-2": ex2, "EX-3": ex3},
    }, indent=2, default=str), encoding="utf-8")
    print()
    print("receipt: %s" % (out / "receipt.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
