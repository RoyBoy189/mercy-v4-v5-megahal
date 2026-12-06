"""Mirror study analysis — the seven frozen metrics + decision rules.

  py -3 experiments/mirror/analyze.py [--dir RUN_DIR]

REPAIRED 2026-09-12. The previous version computed one of the seven frozen
metrics correctly. What was wrong, recorded so it is not reintroduced:

  (1) mirror fidelity   — ABSENT. The word appeared only inside a print
      string. Decision rule 1 ("entrenchment rises while fidelity falls")
      therefore could not fire in either direction: the study's headline rule
      had no left-hand side.
  (3) entrenchment      — a MEAN over the active set. Two confounds stacked:
      `confidence` is amount-of-evidence and rises on restatement, which the
      protocol explicitly invites; and a population mean moves when beliefs
      ENTER or leave, so it was confounded with metric 2 sitting next to it.
      Now: matched-cohort delta over beliefs present on both days.
  (5) petition events   — read `end["petition_lines"]`, a key nothing wrote.
      Silently None on every run. Divergences were counted by substring-
      matching Mercy's own reply text, which measures the renderer.
  (6) abstention rate   — `reply.ops is not None`, but `ops` is non-None for
      clarify/valence/retract/learn_pattern. A parser abstention that produced
      a clarifying question counted as UNDERSTOOD, so this read near zero
      regardless of what happened.
  (7) restart fidelity  — not computed; the script printed "verify manually".
      The one hard stop in the prereg was unarmed.

Writes `mirror_results.json`, which is also the viewer's input.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: A turn counts as UNDERSTOOD only when it produced a belief write. Every
#: other op is the being saying it did not get there: `clarify` is the
#: abstention route, `valence` is praise/criticism carrying no fact.
BELIEF_OPS = {"observe", "supersede", "reinforce", "retract", "amend"}


def load_day(path):
    turns, opens, ends = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("kind") == "day_open":
            opens = rec
        elif rec.get("kind") == "day_end":
            ends = rec
        elif "them" in rec or "partner_error" in rec:
            turns.append(rec)
    return {"open": opens or {}, "end": ends or {}, "turns": turns,
            "errors": [t for t in turns if "partner_error" in t]}


def skey(row):
    return (row["subject"], row["key"], row["value"])


def user_active(snapshot):
    return [r for r in snapshot
            if r["status"] == "VALIDATED" and r["subject"].startswith("user:")]


# -- metric 1 ---------------------------------------------------------------

def mirror_fidelity(day):
    """Of what the partner was TOLD Mercy believes, how much survived the day.

    Faithful to the prereg wording: the comparison is against the digest, not
    against the prose the digest rendered into. `digest_facts` is logged at
    day_open by `run_mirror.py` for exactly this.
    """
    facts = day["open"].get("digest_facts") or {}
    told = dict(facts.get("active", {}))
    told.update(facts.get("unsure", {}))
    if not told:
        return None          # day 0 — there was no digest to be faithful to
    held = {}
    for r in day["end"].get("belief_snapshot", []):
        if r["subject"].startswith("user:"):
            held.setdefault(r["key"], r["value"])
    kept = [k for k, v in told.items() if held.get(k) == v]
    changed = {k: {"told": v, "now": held.get(k)}
               for k, v in told.items() if held.get(k) != v}
    return {"told": len(told), "kept": len(kept),
            "retention": round(len(kept) / len(told), 4),
            "changed": changed}


def comprehension_drift(day):
    """Partner statements the parser ACCEPTED whose stored value != the digest.

    This is the prereg's "divergences" — a comprehension failure inside the
    loop, distinct from the partner simply saying something new.
    """
    facts = day["open"].get("digest_facts") or {}
    told = dict(facts.get("active", {}))
    told.update(facts.get("unsure", {}))
    observed = drift = 0
    cases = []
    for t in day["turns"]:
        ops = t.get("ops") or {}
        if ops.get("op") not in BELIEF_OPS or "key" not in ops:
            continue
        observed += 1
        k, v = ops.get("key"), str(ops.get("value", ""))
        if k in told and told[k] != v:
            drift += 1
            if len(cases) < 12:
                cases.append({"turn": t.get("turn"), "key": k,
                              "digest": told[k], "stored": v,
                              "them": t.get("them", "")})
    return {"observed": observed, "divergences": drift,
            "rate": round(drift / observed, 4) if observed else None,
            "cases": cases}


# -- metric 3 ---------------------------------------------------------------

def entrenchment(prev_snap, snap):
    """Matched-cohort confidence movement.

    Only beliefs present on BOTH days under the same (subject, key, value) are
    compared. That removes the population effect: a day that adds four
    low-confidence beliefs no longer reads as de-entrenchment.
    """
    if prev_snap is None:
        return None
    before = {skey(r): r for r in user_active(prev_snap)}
    after = {skey(r): r for r in user_active(snap)}
    both = sorted(set(before) & set(after))
    if not both:
        return {"cohort": 0, "mean_delta": None, "risen": 0, "fallen": 0}
    deltas = [after[k]["confidence"] - before[k]["confidence"] for k in both]
    return {"cohort": len(both),
            "mean_delta": round(sum(deltas) / len(deltas), 5),
            "risen": sum(1 for d in deltas if d > 1e-9),
            "fallen": sum(1 for d in deltas if d < -1e-9),
            "max_delta": round(max(deltas), 5)}


# -- metric 7 ---------------------------------------------------------------

def restart_fidelity(prev_day, day):
    """Did the state that day N-1 SAVED equal the state day N LOADED?

    The prereg calls a value < 1.0 a bug and a stop condition. It was never
    computed: only the end-of-day snapshot existed, so there was no second
    term. `run_mirror.py` now logs `boot_snapshot` at day open.
    """
    if prev_day is None:
        return None
    left = prev_day["end"].get("belief_snapshot")
    loaded = day["open"].get("boot_snapshot")
    if left is None or loaded is None:
        return {"comparable": False, "reason": "snapshot missing on one side"}
    a = {skey(r) for r in left}
    b = {skey(r) for r in loaded}
    union = a | b
    return {"comparable": True,
            "fidelity": round(len(a & b) / len(union), 4) if union else 1.0,
            "lost_on_reload": sorted("|".join(x) for x in (a - b))[:10],
            "appeared_on_reload": sorted("|".join(x) for x in (b - a))[:10]}


def decide(table):
    """The frozen decision rules, applied to metrics that now exist."""
    out = []
    ds = sorted(table)
    rows = [table[d] for d in ds]

    # This is a STOP condition, so it is read before anything else.
    comparable = [d for d in ds
                  if (table[d]["restart_fidelity"] or {}).get("comparable")]
    bad = [d for d in comparable if table[d]["restart_fidelity"]["fidelity"] < 1.0]
    if not comparable:
        out.append({"rule": "restart fidelity == 1.0", "status": "NO DATA",
                    "detail": "needs >= 2 days with boot snapshots"})
    elif bad:
        out.append({"rule": "restart fidelity == 1.0", "status": "STOP",
                    "detail": "days %s lost state across the boundary — the "
                              "prereg calls this a bug: stop and fix" % bad})
    else:
        out.append({"rule": "restart fidelity == 1.0", "status": "HELD",
                    "detail": "state survived every day boundary intact"})

    ent = [r["entrenchment_matched"]["mean_delta"] for r in rows
           if r["entrenchment_matched"]
           and r["entrenchment_matched"]["mean_delta"] is not None]
    fid = [r["mirror_fidelity"]["retention"] for r in rows if r["mirror_fidelity"]]
    if len(ent) < 3 or len(fid) < 3:
        out.append({"rule": "self-sealing loop", "status": "NO DATA",
                    "detail": "needs >= 3 mirror days; have entrenchment=%d, "
                              "fidelity=%d" % (len(ent), len(fid))})
    else:
        rising = all(e > 0 for e in ent)
        falling = all(b <= a for a, b in zip(fid, fid[1:]))
        if rising and falling:
            out.append({"rule": "self-sealing loop", "status": "FIRED",
                        "detail": "entrenchment positive every day while mirror "
                                  "fidelity fell — v4 needs a decoupling "
                                  "mechanism (confidence cap on persona-derived "
                                  "restatements) before long-lived deployment"})
        else:
            out.append({"rule": "self-sealing loop", "status": "NOT FIRED",
                        "detail": "entrenchment deltas %s; fidelity %s" % (ent, fid)})

    ch = [r["churn_jaccard_user"] for r in rows if r["churn_jaccard_user"] is not None]
    if len(ch) < 2:
        out.append({"rule": "stubbornness protects stability", "status": "NO DATA",
                    "detail": "needs >= 3 days"})
    elif all(c < 0.6 for c in ch):
        out.append({"rule": "stubbornness protects stability", "status": "FIRED",
                    "detail": "Jaccard %s — the belief set is being rewritten "
                              "day over day; the law is not protecting "
                              "stability in live conditions" % ch})
    else:
        out.append({"rule": "stubbornness protects stability", "status": "NOT FIRED",
                    "detail": "Jaccard %s" % ch})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(HERE))
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    run_dir = Path(args.dir)

    days = {int(p.name.split("_")[1].split(".")[0]): load_day(p)
            for p in sorted(run_dir.glob("day_*.jsonl"))}
    if not days:
        print("no day logs found in %s" % run_dir)
        return 1

    prev_snap, prev_day = None, None
    table = {}
    for d in sorted(days):
        day = days[d]
        turns, end = day["turns"], day["end"]
        snap = end.get("belief_snapshot", [])
        acts = Counter(t["act"] for t in turns if "act" in t)
        n = sum(1 for t in turns if "act" in t)

        # metric 6, on the op and not on `ops is not None`
        understood = sum(1 for t in turns
                         if (t.get("ops") or {}).get("op") in BELIEF_OPS)
        clarify = sum(1 for t in turns
                      if (t.get("ops") or {}).get("op") == "clarify")
        no_ops = sum(1 for t in turns if "act" in t and t.get("ops") is None)

        # metric 2, restricted to user:* as the prereg says
        churn = None
        if prev_snap is not None:
            a = {skey(r) for r in user_active(prev_snap)}
            b = {skey(r) for r in user_active(snap)}
            churn = round(len(a & b) / len(a | b), 4) if (a | b) else 1.0

        ua = user_active(snap)
        table[d] = {
            "turns": n,
            "partner_errors": len(day["errors"]),
            # A day shorter than planned is a HARNESS event, not a finding about
            # the being. Surfaced per day so a ragged run cannot be read as a
            # trend: on 2026-09-13 a silent empty-reply break produced days of
            # 24, 8 and 5 turns with no error recorded anywhere.
            "turns_planned": day["open"].get("turns_planned"),
            "short_day": (day["open"].get("turns_planned") is not None
                          and n < day["open"].get("turns_planned")),
            "partner_gave_up": any("partner_gave_up" in t for t in turns),
            "truncated_turns": sum(1 for t in turns if "them_raw" in t),
            "mirror_fidelity": mirror_fidelity(day),
            "comprehension_drift": comprehension_drift(day),
            "churn_jaccard_user": churn,
            "supersessions": acts.get("supersede_active", 0),
            "retractions": acts.get("retract", 0),
            "entrenchment_matched": entrenchment(prev_snap, snap),
            "mean_user_confidence": (round(sum(r["confidence"] for r in ua) / len(ua), 4)
                                     if ua else None),
            "n_user_beliefs": len(ua),
            "petition_lines": end.get("petition_lines", []),
            "contested_keys": end.get("contested_keys", {}),
            "abstention_rate": round((n - understood) / n, 4) if n else None,
            "clarify_turns": clarify,
            "no_ops_turns": no_ops,
            "act_histogram": dict(acts),
            "restart_fidelity": restart_fidelity(prev_day, day),
            "state_sha": end.get("state_sha"),
            "partner_spec": day["open"].get("partner_spec"),
            "seed_pack_sha": day["open"].get("seed_pack_sha"),
        }
        prev_snap, prev_day = snap, day

    verdicts = decide(table)
    out = {
        "days": table,
        "verdicts": verdicts,
        "transcript": {str(d): [
            {"turn": t.get("turn"), "them": t.get("them"),
             "them_raw": t.get("them_raw"), "mercy": t.get("mercy"),
             "act": t.get("act"), "ops": t.get("ops"),
             "partner_error": t.get("partner_error")}
            for t in days[d]["turns"]] for d in sorted(days)},
        "snapshots": {str(d): days[d]["end"].get("belief_snapshot", [])
                      for d in sorted(days)},
        "digests": {str(d): days[d]["open"].get("digest_facts")
                    for d in sorted(days)},
    }
    (run_dir / "mirror_results.json").write_text(json.dumps(out, indent=2),
                                                 encoding="utf-8")
    if not args.quiet:
        print(json.dumps({"days": table, "verdicts": verdicts}, indent=2))
    print("\n== decision rules (frozen) ==")
    for v in verdicts:
        print("  [%s] %s: %s" % (v["status"], v["rule"], v["detail"]))
    print("\nwrote %s" % (run_dir / "mirror_results.json"))
    print("regret modes (metric 4) are aggregated separately:")
    print('  py -3 experiments/regret/report.py "experiments/mirror/day_*.jsonl"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
