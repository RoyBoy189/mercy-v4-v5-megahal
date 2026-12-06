import sys, os, math, random, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import *

EX = [("do you like dogs", "i love my dog"),
      ("do you like cats", "i love my cat"),
      ("what is your name", "my name is hal"),
      ("do you like tea", "i like green tea")]
voice = [tok(r) for _, r in EX]
f, b = build(voice)

print("== 3.5")
print("n_0", f.n(0, ()), "V", f.V, "q_0", f.q(0, ()), "floor", 1 / (f.V + 1))
print("P_0(dog)            %.6f" % f.P("dog", ()))
print("P_1(dog|my)         %.6f" % f.P("dog", ("my",)))
print("P_2(dog|love my)    %.6f" % f.P("dog", ("love", "my")))
print("P_2(name|love my)   %.6f" % f.P("name", ("love", "my")))
print("P_2(zebra|love my)  %.6f" % f.P("zebra", ("love", "my")))
tot = sum(f.P(w, ("love", "my")) for w in f.vocab()) + f.P("zebra", ("love", "my"))
print("sum 12 types + unknown %.6f  (%.12f)" % (tot, tot))
print("my ->", dict(f.c[1][("my",)]), " love my ->", dict(f.c[2][("love", "my")]))

print("== 3.6 G at 'love my'")
for tau in (0, 1):
    print("tau", tau, {w: round(f.G(w, ("love", "my"), tau), 4) for w in ("dog", "cat", "name")},
          "sum", sum(f.Gdist(("love", "my"), tau).values()))

target = tok("i love my name is hal")


def prob_forward_from_start(words, tau):
    s = [START] + words + [END]
    p = 1.0
    steps = []
    for i in range(1, len(s)):
        ctx = tuple(s[max(0, i - 2):i])
        g = f.G(s[i], ctx, tau)
        steps.append((s[i], round(g, 4)))
        p *= g
    return p, steps


p, steps = prob_forward_from_start(target, 1)
print("P(START-forward walk -> 'i love my name is hal'), tau=1: %.4f" % p, steps)
print("  same at tau=0: %.4f" % prob_forward_from_start(target, 0)[0])


def prob_seeded(words, seed_idx, tau, end_ctx="mapped"):
    """probability that the section-3.6 seeded walk yields exactly `words`, given the seed is words[seed_idx]"""
    v = words[seed_idx]
    fw = words[seed_idx + 1:] + [END]
    p = 1.0
    ctx = (v,)
    for w in fw:
        p *= f.G(w, ctx, tau)
        ctx = (ctx[-1], w)
    if len(fw) > 1:
        bctx = (fw[0], v)
    else:
        bctx = (START, v) if end_ctx == "mapped" else (END, v)
    bw = list(reversed(words[:seed_idx])) + [END]
    for w in bw:
        p *= b.G(w, bctx, tau)
        bctx = (bctx[-1], w)
    return p


for i, w in enumerate(target):
    print("  seeded walk, seed=%-5s tau=1: %.4f" % (w, prob_seeded(target, i, 1)))

print("== 3.6 ledger (forward-from-START reading)")
for line in ("i love my name is hal", "i love my dog"):
    led = ledger_forward(f, tok(line))
    for w, depth, ctx, lines in led:
        print("   %-5s depth %d  ctx %-22s lines %s" % (w, depth, ctx, lines))
    for rd in ("notsuperset", "disjoint"):
        print("   switch points [%s, first word skipped]:" % rd, switch_points(led, rd))
    # first word treated with previous = START (no supporting lines)
    first = led[0]
    print("   first word depth", first[1], "lines", first[3],
          "| prev lines = {} -> notsuperset reading: switch =", not (set() <= set(first[3])),
          "; disjoint reading: switch =", not (set() & set(first[3])))

print("== 4.4 tiny example, kappa=1")
R = Rel(kappa=1.0, mu=0.3)
for c, r in EX:
    R.see_line(tok(c)); R.see_line(tok(r))
    R.add_pair(tok(c), tok(r))
bq = tok("do you like birds")
print("N", R.N, "V_r", R.Vr, "T total", R.tot)
print("idf", {u: round(R.idf(u), 3) for u in bq}, "share on birds %.4f" % (R.idf("birds") / sum(R.idf(u) for u in bq)))
for v in ("love", "dog", "name", "hal", "i", "my", "like", "green", "tea", "is", "cat"):
    print("   L(%s|b) = %.4f   P0=%.5f" % (v, R.L(v, bq), R.P0(v)))
for y in ("i love my dog", "i like green tea", "i love my name is hal", "my name is hal", "i love my cat"):
    print("   S(%-24s) masked %+.4f   unmasked %+.4f" % (y, R.S(tok(y), bq, True), R.S(tok(y), bq, False)))
print("sum_v P0(v) over reply vocab:", sum(R.P0(v) for v in R.col))
print("sum_v P0(v) L(v|b):", sum(R.P0(v) * R.L(v, bq) for v in R.col))

# alternative idf conventions, to see which reproduces the printed idf row
print("-- alt idf conventions")
cues = [tok(c) for c, _ in EX]; reps = [tok(r) for _, r in EX]
for name, pool in (("cues only", cues), ("replies only", reps), ("all 8 lines", cues + reps)):
    N = len(pool)
    print("   ", name, {u: round(math.log((N + 1) / (sum(1 for l in pool if u in l) + 1)), 3) for u in bq})

# alternative V_r conventions for P0 and their effect
print("-- kappa sensitivity of the printed values")
for kap in (0.5, 1, 2):
    R.kappa = kap
    print("   kappa", kap, "L(love)=%.3f L(dog)=%.3f L(name)=%.3f L(hal)=%.3f" % tuple(R.L(v, bq) for v in ("love", "dog", "name", "hal")),
          " S: " + " ".join("%+.3f" % R.S(tok(y), bq) for y in ("i love my dog", "i like green tea", "i love my name is hal", "my name is hal")))
R.kappa = 1.0

print("== (f) edge cases on tiny example")
print("S(any | only-unknown-word line):", [R.S(tok(y), tok("zebra quux")) for y in ("i love my dog", "my name is hal")],
      "L:", R.L("dog", tok("zebra quux")))
print("S(empty candidate):", R.S([], bq))
print("S(fully masked candidate 'do you like'):", R.S(tok("do you like"), bq))
print("S(echo candidate 'do you like dogs' | 'do you like dogs') masked:", R.S(tok("do you like dogs"), tok("do you like dogs")),
      "  vs 'my name is hal':", R.S(tok("my name is hal"), tok("do you like dogs")),
      "  vs 'i love my dog':", R.S(tok("i love my dog"), tok("do you like dogs")))
# candidate word unknown to T (never a reply word) with known cue
print("L(zebra | 'do you like dogs') [candidate word never seen in any reply]: %.4f" % R.L("zebra", tok("do you like dogs")),
      " S('zebra'| b) = %+.4f" % R.S(["zebra"], tok("do you like dogs")))
print("L(zebra | 'do you like birds'): %.4f  S = %+.4f" % (R.L("zebra", bq), R.S(["zebra"], bq)))
# wordless partner line
try:
    print("S('i love my dog' | '' (wordless line)):", R.S(tok("i love my dog"), []), " L:", R.L("dog", []))
except Exception as e:
    print("wordless b error:", repr(e))
# empty T
R0 = Rel(kappa=1.0)
for r in reps:
    R0.see_line(r)
try:
    print(R0.S(tok("i love my dog"), tok("i like tea")))
except Exception as e:
    print("empty T (voice seed with no exchanges): error:", repr(e))
# idf all zero
R1 = Rel(kappa=1.0)
R1.see_line(tok("hello there")); R1.see_line(tok("hello there")); R1.add_pair(tok("hello there"), tok("hello there"))
try:
    print(R1.idf("hello"), R1.S(tok("there you"), tok("hello")))
except Exception as e:
    print("all-idf-zero line: idf(hello)=%s error: %r" % (R1.idf("hello"), e))
# fresh system
R2 = Rel()
try:
    print(R2.idf("x"), R2.L("a", ["x"]))
except Exception as e:
    print("N=0: idf=%s error %r" % (R2.idf("x"), e))
