"""INQ — did asking work? Scored with NO gold, by what the conversation did next.

    py -3 experiments/frontier/fr_inquiry_outcome.py <run_dir>

WHY THIS EXISTS. The inquiry loop was developed against sentences I wrote and answered
myself. That is a gold set — I just never called it one, which is worse than using one
openly, because nothing flagged that five successive fixes to the span picker were being
fitted to my own intuitions. This instrument replaces that habit. It reads a live
transcript and never consults `seed_pack.json`, an adjudicated sheet, or any answer key.

THE ONLY SIGNAL IS THE PARTNER. Taxonomy taken unchanged from `fr_calibration.py`, which
established it for confidence:

    superseded by a later statement on the same slot   -> the reading was WRONG
    explicitly corrected ("no, it's X")                -> WRONG
    reaffirmed, or re-observed on the same slot        -> RIGHT
    never revisited                                    -> UNINFORMATIVE, excluded

The partner is the oracle, and a wrong binding is not a scoring error to be hidden — it
is an event the partner will usually correct, and the correction IS the label. That is
available online, which a gold file is not.

THREE THINGS IT REPORTS, none of which needs an answer key:

  A  Did the question get ANSWERED? Did the turn after it produce a binding at all.
  B  Did the binding SURVIVE the rest of the conversation, by the taxonomy above.
  C  What happened to FRUSTRATION around the question — the rate in the N turns
     before versus the N turns after. Asking is an intervention on a partner, and a
     mechanism that buys a proposition at the cost of the conversation has not paid
     for itself.

Read-only. Zero API calls. Nothing under `src/` touched.
"""
from __future__ import annotations

import glob
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: Same lexicon as the live runner, so the two are comparable. Drawn from the recorded
#: 31B transcript, therefore guaranteed to fire on it — only DIFFERENCES within a run
#: mean anything, never the level.
FRUSTRATED = re.compile(
    r"loop|looping|circles|going nowhere"
    r"|weird|werid|wierd|strange|broken|glitch"
    r"|already (told|said|explained)"
    r"|stop (it|with|explaining|asking)"
    r"|don'?t (explain|understand|get it)"
    r"|manual|menu|template|format"
    r"|forget it|never ?mind|give up|pointless|useless", re.I)

#: A reply that asked about something rather than recording it. Matched on the reply
#: TEXT because an inquiry deliberately carries no ops (a question is not a
#: comprehension, and `understood` is derived from that field).
_ASKED = re.compile(r"\?\s*$")

WINDOW = 8


def turns(path):
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if "them" in r:
            out.append(r)
    return out


def bindings(rows):
    """(index, key, value) for every write the run produced."""
    out = []
    for i, r in enumerate(rows):
        ops = r.get("ops") or {}
        if ops.get("op") == "observe" and ops.get("key"):
            out.append((i, str(ops["key"]), str(ops.get("value", ""))))
    return out


def outcome(rows, i, key, value):
    """What the REST OF THE CONVERSATION did to this binding. Never an answer key."""
    for j in range(i + 1, len(rows)):
        later = rows[j]
        ops = later.get("ops") or {}
        act = later.get("act", "")
        if ops.get("key") != key:
            continue
        if act in ("supersede_active", "retract"):
            return "CORRECTED"          # the partner replaced it
        if str(ops.get("value", "")) != value:
            return "CORRECTED"          # same slot, different filler
        return "REAFFIRMED"             # said again and held
    return "UNTESTED"                   # never revisited — excluded, not counted right


def frustration_around(rows, i, window=WINDOW):
    before = [r for r in rows[max(0, i - window):i] if FRUSTRATED.search(r["them"])]
    after = [r for r in rows[i + 1:i + 1 + window] if FRUSTRATED.search(r["them"])]
    n_b = len(rows[max(0, i - window):i]) or 1
    n_a = len(rows[i + 1:i + 1 + window]) or 1
    return len(before) / n_b, len(after) / n_a


def rho_eta(rows):
    """E3 — the two knobs `experiments/curiosity` Q1 could only simulate.

        q_eff = q_passive + (1 - q_passive) * alpha * rho * eta

    Q1's own limit: "The oracle is simulated. rho and eta are knobs; no real person has
    been measured on either." These are still not a person — they are a 1B model playing a
    persona — but they are measured rather than assumed.

    rho (RELUCTANCE): of the questions asked, how many does the next turn actually answer
    with something usable. Split by question SHAPE, because Q1 assumed a single rho and a
    yes/no is a different ask from "what would you call it?".

    eta (FALLIBILITY): of the answers that did produce a binding, how many survive the rest
    of the conversation. Gold-free -- the partner's own later turns are the label.
    """
    asked = [i for i, r in enumerate(rows) if r.get("asked")]
    binds = {i for i, _k, _v in bindings(rows)}
    out = {}
    for shape in ("open", "closed", "all"):
        sel = [i for i in asked if shape == "all" or rows[i].get("asked") == shape]
        answered = [i for i in sel if (i + 1) in binds]
        out["rho_" + shape] = (len(answered) / float(len(sel))) if sel else None
        out["asked_" + shape] = len(sel)
        out["answered_" + shape] = len(answered)
    # eta over the bindings that came from an answer, scored by survival
    from_answer = [(i, k, v) for i, k, v in bindings(rows)
                   if (i - 1) in set(asked)]
    verdicts = [outcome(rows, i, k, v) for i, k, v in from_answer]
    tested = [v for v in verdicts if v != "UNTESTED"]
    out["eta"] = (verdicts.count("REAFFIRMED") / float(len(tested))) if tested else None
    out["eta_tested"] = len(tested)
    out["eta_untested"] = verdicts.count("UNTESTED")
    return out


def induced(rows):
    """E4 — what the learning loop actually produced, observationally.

    `_induce_from_unparsed` already runs and already reports its surface in
    `ops["induced"]`; nothing here forces or changes it. Q3's expectation is that these
    are junk: "`yeah leeds, that's right` would induce the surface `yeah x, that's
    right`", and `try_learned` anchors at `^` so a surface induced mid-conversation
    mostly cannot fire.
    """
    surfaces = [r["induced"] for r in rows if r.get("induced")]
    # A surface is "contentful" if it has a content word besides the slot -- a bare
    # scaffold of function words can match anything and means nothing.
    scaffold = set("""a an the and or but if then that this these those there here
        i you your we they it its is are was were be been am do does did have has had
        can could will would should of to in on at for from with about as no not
        what which who when where why how just only really so too very my me""".split())
    contentful = [s for s in surfaces
                  if [w for w in re.findall(r"[a-z']+", s.lower())
                      if w not in scaffold and w != "x"]]
    return {"induced_total": len(surfaces),
            "induced_contentful": len(contentful),
            "surfaces": surfaces[:12]}


def main(run_dir) -> int:
    paths = sorted(glob.glob(str(Path(run_dir) / "*.jsonl")))
    if not paths:
        print("no transcripts in %s" % run_dir)
        return 1

    print("=" * 76)
    print("INQ — gold-free. No seed pack, no adjudicated sheet, no answer key.")
    print("The partner's own later turns are the only label.")
    print("=" * 76)

    tot = Counter()
    fr_b, fr_a = [], []
    for p in paths:
        rows = turns(p)
        if not rows:
            continue
        asked = [i for i, r in enumerate(rows) if _ASKED.search(r.get("mercy", ""))]
        binds = bindings(rows)
        bound_after_ask = sum(
            1 for i in asked if any(bi == i + 1 for bi, _k, _v in binds))
        per = Counter(outcome(rows, i, k, v) for i, k, v in binds)
        for i in asked:
            b, a = frustration_around(rows, i)
            fr_b.append(b)
            fr_a.append(a)
        tot["turns"] += len(rows)
        tot["asked"] += len(asked)
        tot["answered"] += bound_after_ask
        tot["bindings"] += len(binds)
        for k, v in per.items():
            tot[k] += v
        print()
        print("  %s" % Path(p).name)
        print("     turns %3d   questions asked %3d   answered next turn %3d"
              % (len(rows), len(asked), bound_after_ask))
        print("     bindings %3d   %s" % (len(binds), dict(per) or "-"))

    tested = tot["CORRECTED"] + tot["REAFFIRMED"]
    print()
    print("=" * 76)
    print("  A  answered        %d of %d questions" % (tot["answered"], tot["asked"]))
    print("  B  survived        %d of %d TESTED bindings   (%d untested, excluded)"
          % (tot["REAFFIRMED"], tested, tot["UNTESTED"]))
    if fr_b:
        mb = sum(fr_b) / len(fr_b)
        ma = sum(fr_a) / len(fr_a)
        print("  C  frustration     %.2f before a question -> %.2f after  (%+.2f)"
              % (mb, ma, ma - mb))
    print()
    print("  UNTESTED is not a pass. A binding the partner never returned to carries")
    print("  no evidence either way, and on a partner that mostly talks about Mercy")
    print("  it will be most of them — which is itself worth reporting.")

    # --- E3 / E4, added for PREREGISTRATION_ASK.md. The A/B/C block above is
    # unchanged on purpose, so the 31B numbers already published stay comparable.
    allrows = []
    for p in paths:
        allrows.extend(turns(p))
    if not any(r.get("asked") for r in allrows):
        return 0                       # an older run without the ASK fields
    k = rho_eta(allrows)
    ind = induced(allrows)
    print()
    print("=" * 76)
    print("  E3 — rho and eta, the knobs Q1 could only simulate")
    print("=" * 76)
    for shape in ("open", "closed", "all"):
        r = k["rho_" + shape]
        print("     rho %-7s %s   (%d of %d questions answered usefully)"
              % (shape, "  n/a" if r is None else "%.3f" % r,
                 k["answered_" + shape], k["asked_" + shape]))
    print("     eta         %s   (%d tested, %d untested)"
          % ("  n/a" if k["eta"] is None else "%.3f" % k["eta"],
             k["eta_tested"], k["eta_untested"]))
    if k["rho_all"] is not None and k["eta"] is not None:
        prod = k["rho_all"] * k["eta"]
        print("     rho*eta     %.3f   vs Q1b's alpha*rho*eta >= 0.714 at p=0.3" % prod)
        print("     -> with alpha = 1.0 (ask every failure), %s"
              % ("CLEARS the retirement threshold" if prod >= 0.714
                 else "does NOT clear it"))
    print()
    print("     E3d was PREDICTED TO FAIL: these are properties of a 1B model playing")
    print("     a persona, not of a person. They calibrate Q1 on this partner only.")
    print()
    print("=" * 76)
    print("  E4 — the induction shadow (Q3), observational")
    print("=" * 76)
    print("     surfaces induced      %d" % ind["induced_total"])
    print("     of those, contentful  %d" % ind["induced_contentful"])
    for s in ind["surfaces"]:
        print("        %r" % s[:72])
    print()
    print("     Q3 expected junk: try_learned anchors at ^, so a surface induced")
    print("     mid-conversation mostly cannot fire. Firing junk would be the")
    print("     consequential failure — wrong-key rules are near-permanent (FR-A).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
