"""Checker's tiny-corpus probes on top of ref2.py (imported; it prints its own output first)."""
import sys, io, math, contextlib
sys.path.insert(0, r"C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/proposal_ref")
with contextlib.redirect_stdout(io.StringIO()):
    import ref2
from ref2 import F, B, START, END, Rel, build, EX, ledger_seeded, p_seeded

ws = "i love my name is hal".split()
print("== switch points of the SAME reply 'i love my name is hal' (tau=1) by seed, as the printed definition counts them")
for j in range(len(ws)):
    rows, sw = ledger_seeded(ws, j)
    print(f"  seed={ws[j]:5s} P={p_seeded(ws, j, 1):.4f} switch points={sw}  flagged rows={[r[0] for r in rows if r[4]]}")

# backward positions: what the document's wording gives ("the same rule applied to s'": position index in s') versus ref2 (original-line position)
print("== backward src for (my -> love) in ref2 (original positions):", B.src[1][("my",)]["love"])
m = 4
print("   the same entries if the index in s' were appended instead (line 1: END dog my love i START):",
      [(l, (m + 1) - p) for l, p in B.src[1][("my",)]["love"]])

# alpha with a repeated cue word: ref2's dict form
R0 = build(EX)
b = "birds birds".split()
print("== ref2 alpha on 'birds birds' (unknown word twice):", R0.alpha(b), " L(dog|b) =", R0.L("dog", b), "(document: a line of only unknown words gives L = 1)")
b2 = "do do like".split()
al = R0.alpha(b2); print("   ref2 alpha on 'do do like':", {u: round(a, 4) for u, a in al.items()}, "sum =", round(sum(al.values()), 4))

# S with T empty: is it 0 for every candidate?
E = Rel(); E.fin()
bb = "do you like dogs".split()
for y in ("i like dogs", "dogs", "you like dogs"):
    print(f"== empty T, b='do you like dogs', S({y!r}) = {E.S(y.split(), bb):+.4f}")

# seed weights in the 'before' state with the partner's words NOT excluded (formula as printed in 4.5)
bq = "do you like birds".split()
print("== 4.5 weights before, partner words allowed:", {v: round(max(R0.L(v, bq) - 1, 0), 3) for v in sorted(F.vocab - {END})})

# masked S lower bound and whether mu is ever needed with lambda > 0
print("== smallest per-cue-word ratio possible with lambda: lam/(row*Pr+lam) > 0 always; e.g. L(hal|b) =", round(R0.L('hal', bq), 3))

# H(y) at i=1: context is (START) only
print("== P(i | START) used at position 1 of H:", round(F.P('i', [START]), 6))

# tau=0 seeded: is the two-word backward context (END, v) always present when the forward half is empty?
for v in sorted(F.vocab - {END}):
    g1 = F.G([v], 0)
    if END in g1:
        print(f"   seed {v}: forward may be empty (G1(END|{v})={g1[END]:.3f}); backward ctx (END,{v}) seen: {(END, v) in B.c[2]}")
