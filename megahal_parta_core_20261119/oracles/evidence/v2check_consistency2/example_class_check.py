"""Checker: the 4.4 'learning, before and after' example under the 3.1 class rule.
3.1: each seed dialogue names ONE speaker as the system; that speaker's lines are class seed (voice), the other's are partner:human.
The example says the replying speaker is NOT the system -> the cue 'do you like birds' is then a seed (voice) line."""
import sys, io, contextlib
sys.path.insert(0, r"C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/proposal_ref")
with contextlib.redirect_stdout(io.StringIO()):
    import ref2
from ref2 import F, B, END, build, EX
R1 = build(EX + [("do you like birds", "my cat likes birds")])
b = "do you like birds".split()
voice_as_doc = set(F.vocab) - {END}
voice_per_31 = voice_as_doc | set(b)           # the cue line joins the voice
w = lambda vocab: dict(sorted({v: round(max(R1.L(v, b) - 1, 0), 3) for v in vocab}.items(), key=lambda t: -t[1]))
print("after, seed weights, voice unchanged (as the document shows):", {k: v for k, v in w(voice_as_doc).items() if v > 0})
print("after, seed weights, cue line in the voice (3.1 rule):       ", {k: v for k, v in w(voice_per_31).items() if v > 0})
print("L after:", {v: round(R1.L(v, b), 3) for v in ("birds", "do", "you", "like", "cat", "my")})
print("voice types incl END: document", len(F.vocab), " under 3.1:", len(voice_per_31) + 1)
