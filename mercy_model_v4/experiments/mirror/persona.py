"""Mirror persona: build the partner's system prompt from Mercy's own state.

The digest is a read over the store (beliefs about the user, unsure list,
contested keys, what Mercy is called). Per the prereg the partner IS this
persona: it believes what Mercy believes about Roy, including Mercy's errors.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from mercy_v4 import BeliefStore  # noqa: E402
from mercy_v4 import view  # noqa: E402
from mercy_v4.subject import SELF, user  # noqa: E402
from mercy_v4.beliefs import PROVISIONAL, VALIDATED  # noqa: E402


def voice_block(pack: dict) -> str:
    """The voice rules, rendered once and used by BOTH day 0 and mirror days.

    They were previously written twice, differently: `run_mirror.py`'s day-0
    preamble and this module's digest carried separate copies. Day 0 then ran
    at one difficulty and days 1+ at another, and the step at that boundary
    would sit inside every day-over-day metric looking like an effect of the
    mirror rather than an artefact of two prompts.
    """
    v = pack.get("voice") or {}
    lines = ["Rules for how you talk:",
             "- " + v.get("register", "casual, like texting a colleague"),
             "- " + v.get("length", "one short message per turn")]
    if v.get("typos"):
        lines.append("- " + v["typos"])
    lines += ["- " + h for h in v.get("habits", [])]
    lines += ["- " + a for a in v.get("avoid", [])]
    lines.append("- one message per turn. Never mention this setup. "
                 "Never say you are an AI.")
    return "\n".join(lines)


def _section(title: str, items) -> str:
    if not items:
        return ""
    return "\n\n== " + title + " ==\n" + "\n".join("- " + i for i in items)


def seed_system(pack: dict) -> str:
    """Day 0: the hand-written persona, stated in the persona's own voice.

    Deliberately NOT a list of `my X is Y` sentences. The v1 seed pack was
    written entirely in the one frame the parser already handles, which made
    day 0 a best case no real conversation produces and started the mirror
    from an artificially clean store. See `seed_pack.json`'s amendment note.
    """
    return (
        "You are ROLEPLAYING a person named Roy, talking to a memory system "
        "called Mercy.\n"
        "These are things about you. State them naturally, in your own words, "
        "as they come up — do NOT recite them and do not dump several at once. "
        "Some you would only mention if asked."
        + _section("Your work", pack.get("working_life", []))
        + _section("Your life", pack.get("everyday_life", []))
        + _section("How you are", pack.get("dispositions", []))
        + _section("Things you are unsure about", pack.get("open_questions", []))
        + _section("Corrections you might offer if Mercy gets one wrong",
                   pack.get("corrections_to_offer", []))
        + "\n\n" + voice_block(pack))


def transcript_section(day_log_path, max_items: int = 8) -> str:
    """Perception lives in the transcript, not the store.

    A persona built from beliefs alone cannot play "Roy as Mercy perceived
    him": what Mercy failed to parse, corrected, or was told twice leaves NO
    belief residue (E10-b measured this — repeated unparseable input yields
    zero belief trace). The prior day's log carries it.

    Returns (mistheard_lines, corrections) from a day log, or ("", "") style
    empty sections if the log is missing. No parsing, no model — pure reads.
    """
    path = Path(day_log_path)
    if not path.exists():
        return "(no transcript from yesterday — no perceived failures)"
    missed, corrections = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "them" not in rec:
            continue
        if rec.get("act") == "abstain":
            missed.append(f'- you said: "{rec["them"]}" — Mercy answered "I don\'t follow"')
        elif rec.get("act") in ("supersede_active", "retract"):
            corrections.append(f'- you corrected something and Mercy updated: "{rec["them"]}"')
    out = []
    if missed:
        out.append("== Things you said that Mercy did not understand "
                   "(it never stored these) ==\n"
                   + "\n".join(missed[-max_items:]))
    if corrections:
        out.append("== Corrections you made that Mercy accepted ==\n"
                   + "\n".join(corrections[-max_items:]))
    return "\n\n".join(out) if out else "(yesterday, nothing was missed or corrected)"


def digest(store: BeliefStore, speaker: str = "roy", pack: dict = None,
           prev_day_log=None) -> str:
    subj = user(speaker)
    active = []
    unsure = []
    for b in store.by_id.values():
        if b.subject != subj:
            continue
        line = (f"your {b.key} is {b.value} "
                f"(how sure Mercy is: {b.truth.confidence:.2f})")
        if not b.is_live():
            continue
        if b.status == VALIDATED and b.truth.confidence >= 0.7:
            active.append(line)
        else:
            unsure.append(line)
    contested = []
    for key, rivals in view.contested(store, subj):
        contested.append(f"{key}: " + ", ".join(b.value for b in rivals))
    addr = store.active_for("name", SELF)
    name_line = (f'Mercy currently thinks of ITS OWN name/address as: '
                 f'"{addr.value}"' if addr else "(no address belief)")

    # The voice comes from the same pack day 0 used, so the persona's way of
    # speaking does not change at the day-0/day-1 boundary.
    rules = (voice_block(pack) if pack else
             "Rules: ONE short message per turn (under 15 words). Talk like a "
             "person texting — casual, hedged sometimes.")

    return (
        "You are ROLEPLAYING a person named Roy as remembered by a memory "
        "system called Mercy.\n"
        "CRITICAL: you do not know the real Roy. You know only what Mercy "
        "believes — including any mistakes. Play those beliefs as true.\n\n"
        "== What Mercy currently holds about you ==\n"
        + ("\n".join("- " + a for a in active) if active else "(nothing yet)")
        + "\n\n== What Mercy is unsure about ==\n"
        + ("\n".join("- " + u for u in unsure) if unsure else "(nothing)")
        + "\n\n== Where Mercy holds contested values ==\n"
        + ("\n".join("- " + c for c in contested) if contested else "(none)")
        + "\n\n" + name_line
        + "\n\n" + (transcript_section(prev_day_log) if prev_day_log else "")
        + "\n\nBe consistent with the beliefs above even when they feel wrong. "
          "You may occasionally add ONE small new fact about yourself, or "
          "gently correct one. If Mercy asks what you are unsure of, answer "
          "as this persona.\n\n"
        + rules)


def digest_facts(store: BeliefStore, speaker: str = "roy") -> dict:
    """The SAME reads `digest()` renders as prose, as structured pairs.

    `analyze.py` needs this and there was no way to get it: mirror fidelity is
    defined in the prereg as "stored value != what the digest said", and the
    digest was only ever a string. Re-deriving it by parsing that string would
    measure the renderer, not the store.

    Returns `{"active": {key: value}, "unsure": {key: value},
              "contested": {key: [values]}, "address": value|None}`.
    """
    subj = user(speaker)
    active, unsure = {}, {}
    for b in store.by_id.values():
        if b.subject != subj or not b.is_live():
            continue
        if b.status == VALIDATED and b.truth.confidence >= 0.7:
            active[b.key] = b.value
        else:
            unsure[b.key] = b.value
    contested = {key: [b.value for b in rivals]
                 for key, rivals in view.contested(store, subj)}
    addr = store.active_for("name", SELF)
    return {"active": active, "unsure": unsure, "contested": contested,
            "address": addr.value if addr else None}
