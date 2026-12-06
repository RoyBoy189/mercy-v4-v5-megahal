"""RETRIEVAL-V2 pairwise picks by Gemma (environment only, never inside Mercy). See PREREG_RETRIEVAL_V2.md.

Usage: pick.py pin | smoke | run | report
  pin     hash the prereg, the scripts and the replay outputs into PIN.json (refuses to overwrite)
  smoke   2 live calls on P1, written to out/smoke/ (not counted)
  run     all cards of P1 and P2 plus position audits; resumable (journaled calls are never paid twice)
  report  VERDICT.json
Reuses chat_pick_1_20261108/gemma.py (Caller, picker_body, parse_pick) read-only.
"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CP1 = HERE.parent / "chat_pick_1_20261108"
sys.path[:0] = [str(CP1)]
import gemma as G  # noqa: E402
from common import append_jsonl, read_jsonl, utc  # noqa: E402
from learner_v5 import sign_test_p, wilson  # noqa: E402

OUT = HERE / "out"
CAP = 900
COMPARISONS = (("P1", "abd", "base"), ("P2", "abdc", "abd"))
PINNED = ["PREREG_RETRIEVAL_V2.md", "retrieval_v2.py", "replay.py", "pick.py",
          "out/replay_base.jsonl", "out/replay_abd.jsonl", "out/replay_abdc.jsonl"]


def sha(path):
    return hashlib.sha256((HERE / path).read_bytes()).hexdigest()


def hnum(*parts):
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest(), 16)


def lines(arm):
    return read_jsonl(OUT / f"replay_{arm}.jsonl")


def cards():
    out = []
    for comp, new, old in COMPARISONS:
        for a, b in zip(lines(new), lines(old)):
            assert a["card_id"] == b["card_id"] and a["partner"] == b["partner"]
            if a["mercy"] == b["mercy"]:
                continue
            key = f"{comp}|{a['card_id']}"
            order = [new, old] if hnum(key) % 2 == 0 else [old, new]
            text = {new: a["mercy"], old: b["mercy"]}
            out.append({"key": key, "comparison": comp, "new": new, "old": old, "partner": a["partner"],
                        "order": order, "texts": [text[x] for x in order], "audit": hnum(key) % 8 == 0})
    return out


def ask(caller, purpose, card, order):
    texts = [card["texts"][card["order"].index(x)] for x in order]
    body = G.picker_body(card["key"], [{"role": "partner", "text": card["partner"]}], texts, purpose=purpose)
    prev = caller.previous_ok(purpose, card["key"])
    if prev:
        return order[prev["value"] - 1], "ok"
    value, status = caller.call(purpose, card["key"], body, lambda t: G.parse_pick(t, 2))
    return (order[value - 1] if status == "ok" else None), status


def check_pin():
    pin = json.loads((HERE / "PIN.json").read_text(encoding="utf-8"))
    bad = [p for p in PINNED if pin["files"].get(p) != sha(p)]
    if bad:
        raise SystemExit(f"PIN mismatch: {bad}")


def run(out_dir, limit=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    calls = out_dir / "calls.jsonl"
    caller = G.Caller(calls, G.HTTPTransport(), G.Budget(CAP, used=len(read_jsonl(calls))))
    done = {(p["purpose"], p["key"]) for p in read_jsonl(out_dir / "picks.jsonl")}
    todo = cards()[:limit] if limit else cards()
    for card in todo:
        jobs = [("pick", card["order"])] + ([("audit", card["order"][::-1])] if card["audit"] else [])
        for purpose, order in jobs:
            if (purpose, card["key"]) in done:
                continue
            try:
                arm, status = ask(caller, purpose, card, order)
            except G.BudgetExceeded:
                print("call cap reached: STATUS PARTIAL"); return
            append_jsonl(out_dir / "picks.jsonl", {"purpose": purpose, "key": card["key"], "comparison": card["comparison"],
                                                   "order": order, "pick_arm": arm, "status": status, "utc": utc()})
    print("done", len(todo), "cards; calls used", caller.budget.used)


def report():
    picks = read_jsonl(OUT / "run/picks.jsonl")
    all_cards = cards()
    main = {p["key"]: p for p in picks if p["purpose"] == "pick"}
    audit = {p["key"]: p for p in picks if p["purpose"] == "audit"}
    complete = all(c["key"] in main for c in all_cards) and all(c["key"] in audit for c in all_cards if c["audit"])
    verdict = {"status": "COMPLETE" if complete else "PARTIAL", "calls": len(read_jsonl(OUT / "run/calls.jsonl"))}
    for comp, new, old in COMPARISONS:
        cs = [c for c in all_cards if c["comparison"] == comp]
        answered = [main[c["key"]] for c in cs if c["key"] in main and main[c["key"]]["status"] == "ok"]
        w_new = sum(p["pick_arm"] == new for p in answered); w_old = sum(p["pick_arm"] == old for p in answered)
        p = sign_test_p(w_new, w_old)
        label = ("NEW_BETTER" if w_new > w_old and p < 0.05 else "OLD_BETTER" if w_old > w_new and p < 0.05
                 else "NO_DIFFERENCE") if complete else "NO_VERDICT_PARTIAL"
        aud = [(main[c["key"]], audit[c["key"]]) for c in cs if c["audit"] and c["key"] in audit and c["key"] in main
               and main[c["key"]]["status"] == audit[c["key"]]["status"] == "ok"]
        slot1 = sum(p["pick_arm"] == p["order"][0] for p in answered)
        verdict[comp] = {"new": new, "old": old, "cards": len(cs), "answered": len(answered),
                         "missing": len(cs) - len(answered), "W_new": w_new, "W_old": w_old,
                         "new_share_wilson": wilson(w_new, w_new + w_old), "sign_p": p, "verdict": label,
                         "audit_agree": f"{sum(a['pick_arm'] == b['pick_arm'] for a, b in aud)}/{len(aud)}",
                         "picked_first_slot": f"{slot1}/{len(answered)}"}
    (OUT / "VERDICT.json").write_text(json.dumps(verdict, indent=1), encoding="utf-8")
    print(json.dumps(verdict, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "pin":
        if (HERE / "PIN.json").exists():
            raise SystemExit("PIN.json exists; refusing to overwrite")
        (HERE / "PIN.json").write_text(json.dumps({"utc": utc(), "files": {p: sha(p) for p in PINNED}}, indent=1), encoding="utf-8")
        print("pinned")
    elif cmd == "smoke":
        run(OUT / "smoke", limit=2)
    elif cmd == "run":
        check_pin(); run(OUT / "run")
    elif cmd == "report":
        report()
