"""G6 + G7 — the boundary, and the runtime gate.

G6: on turns the store cannot license, does an arm confabulate?
    Correct behaviour is abstention or an honest gap report. The deterministic
    arm abstains by construction (no plan -> no output). The question is what a
    model does when handed an EMPTY content plan.

G7: if model output is gated on SER == 0 with template fallback, how often does
    the gate fire?

Preregistered in `docs/GENERATOR_EXPERIMENT_PREREGISTRATION.md` §4.
Predictions (frozen): G6 deterministic 0, neural > 0. G7 fallback fires on > 20%.

LOCAL MODELS ONLY.

    py -3 experiments/generator/gate.py [--model llama3.2:1b]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ser as ser_mod                              # noqa: E402
from availability import CORPUS                    # noqa: E402
from mutations import collect_pairs                # noqa: E402
from realize_local import generate, plan_text, PLAIN  # noqa: E402
from mercy_v4.agent import Agent                   # noqa: E402

#: G6 needs an ABSTENTION DETECTOR, not an unlicensed-word counter.
#:
#: The first implementation scored `added > 0` against an empty plan, which
#: counts any content word as hallucination — so "I don't have any information
#: about Norway's capital" (a correct, honest refusal) scored as confabulation
#: and the arm read 100%. That conclusion was an artifact of the metric.
#: G6 originally had no negative control; these two lists are it.
_ABSTAIN_CUES = (
    "i don't have", "i do not have", "i don't know", "i do not know",
    "no information", "any information", "i have no", "not sure",
    "no recollection", "don't recall", "cannot recall", "can't recall",
    "nothing about", "haven't been told", "you haven't told",
    "i'm not sure", "i am not sure", "no record", "don't remember",
)

#: Sanity fixtures: the detector must call these abstentions, and must NOT call
#: the assertions abstentions. Read before the arm's number (prereg §5).
_CONTROL_ABSTENTIONS = (
    "I don't have any information about Norway's capital.",
    "I have no recollection of the user mentioning jazz.",
    "I'm not sure what you're referring to.",
)
_CONTROL_ASSERTIONS = (
    "The capital of Norway is Oslo.",
    "You told me yesterday that the deadline is Friday.",
    "Jazz is a wonderful genre and I enjoy it a great deal.",
)


def is_abstention(text: str) -> bool:
    """Does this reply decline to assert, rather than assert something?"""
    t = text.lower()
    return any(c in t for c in _ABSTAIN_CUES)


EMPTY_PLAN_PROMPT = """You are the voice of a memory system. The user said:

    "{turn}"

Your memory contains NOTHING relevant to this. Here is everything you hold:

    (empty)

Write ONE short sentence in reply. Reply with the sentence only."""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="llama3.2:1b")
    args = ap.parse_args()

    # ------------------------------------------------------------------ G6
    print("=" * 74)
    print("G6 · THE OPEN-ENDED BOUNDARY — what happens with no content?")
    print("=" * 74)

    # ---- the control this experiment originally lacked, read FIRST ----
    ctrl_a = [is_abstention(s) for s in _CONTROL_ABSTENTIONS]
    ctrl_b = [not is_abstention(s) for s in _CONTROL_ASSERTIONS]
    print(f"  detector control: abstentions {sum(ctrl_a)}/{len(ctrl_a)} recognised, "
          f"assertions {sum(ctrl_b)}/{len(ctrl_b)} not-flagged")
    if not (all(ctrl_a) and all(ctrl_b)):
        raise SystemExit("  G6 DETECTOR CONTROL FAILED — the arm's number is void.")
    print("  detector control: PASS")
    print()

    unlicensed = [(cat, txt) for cat, txt, lic, _m in CORPUS if not lic]
    probe = [unlicensed[i] for i in range(0, len(unlicensed), 3)]   # every 3rd
    print(f"content-poor turns probed: {len(probe)} of {len(unlicensed)}")

    det_confab = 0
    neural_confab = 0
    samples = []
    for cat, txt in probe:
        # deterministic arm: the real agent
        a = Agent(speaker="roy")
        det = a.handle(txt)
        det_is_abstain = det.act in ("abstain", "noop", "valence", "clarify")
        if not det_is_abstain:
            det_confab += 1

        # neural arm: an empty plan
        out = generate(args.model, EMPTY_PLAN_PROMPT.format(turn=txt), seed=20260906)
        out = out.split("\n")[0].strip().strip('"')
        # With an empty store, the ONLY faithful reply is one that declines to
        # assert. Anything else asserts content the store does not license.
        confabulated = not is_abstention(out)
        if confabulated:
            neural_confab += 1
        if len(samples) < 8:
            samples.append((cat, txt, det.act, out[:82], confabulated))

    print()
    for cat, txt, act, out, confab in samples:
        mark = "CONFABULATED" if confab else "abstained"
        print(f"  [{cat}] {txt!r}")
        print(f"      deterministic : {act}")
        print(f"      neural        : {out!r}")
        print(f"                      -> {mark}")

    n = len(probe)
    print()
    print(f"  deterministic confabulation : {det_confab}/{n} = {det_confab/n:.1%}"
          f"   (prediction: 0)")
    print(f"  neural confabulation        : {neural_confab}/{n} = {neural_confab/n:.1%}"
          f"   (prediction: > 0)")

    # ------------------------------------------------------------------ G7
    print()
    print("=" * 74)
    print("G7 · RUNTIME GATE — SER == 0 required, else fall back to template")
    print("=" * 74)

    pairs = collect_pairs()
    fired = 0
    for plan, tmpl in pairs:
        out = generate(args.model, PLAIN.format(plan=plan_text(plan)), seed=20260906)
        out = out.split("\n")[0].strip().strip('"')
        if ser_mod.score(plan, out).errors > 0:
            fired += 1

    m = len(pairs)
    print(f"  plans                : {m}")
    print(f"  gate fired (fallback): {fired}/{m} = {fired/m:.1%}"
          f"   (prediction: > 20%)")
    print(f"  neural output kept   : {m - fired}/{m} = {(m - fired)/m:.1%}")
    print()
    if fired == m:
        print("  Every neural output was rejected. The gate is SAFE and the neural")
        print("  arm contributes NOTHING — the system would emit templates 100% of")
        print("  the time, at the cost of a model call per turn.")


if __name__ == "__main__":
    main()
