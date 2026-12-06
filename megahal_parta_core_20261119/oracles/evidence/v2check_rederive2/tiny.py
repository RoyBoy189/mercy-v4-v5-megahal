import math, itertools
from collections import defaultdict
from core import Tables, START, END, words

EX = [("do you like dogs", "i love my dog"),
      ("do you like cats", "i love my cat"),
      ("what is your name", "my name is hal"),
      ("do you like tea", "i like green tea")]

fw, bw = Tables(False), Tables(True)
for lid, (cue, rep) in enumerate(EX, 1):
    fw.learn(lid, words(rep))
    bw.learn(lid, words(rep))

print("=== 3.5 ===")
print("n0", fw.n(0, ()), "V", fw.V, "q0", fw.q(0, ()), "floor", 1 / (fw.V + 1))
print("P0(dog)", fw.P("dog", ()))
print("P1(dog|my)", fw.P("dog", ("my",)))
print("P2(dog|love my)", fw.P("dog", ("love", "my")))
print("P2(name|love my)", fw.P("name", ("love", "my")))
print("P2(zebra|love my)", fw.P("zebra", ("love", "my")))
types = list(fw.c[0][()].keys())
tot = sum(fw.P(w, ("love", "my")) for w in types) + fw.P("zebra", ("love", "my"))
print("sum types+bucket", tot, "ntypes", len(types))
# normalisation at every seen context
worst = 0
for k in (0, 1, 2):
    for ctx in fw.c[k]:
        t = sum(fw.P(w, ctx) for w in types) + fw.P("zzz", ctx)
        worst = max(worst, abs(t - 1))
print("worst |sum-1| over all seen contexts", worst)
for line in ["i love my dog", "i love my name is hal", "my dog is green"]:
    print("H", line, round(fw.H(words(line)), 4))

print("=== 3.6 G at love my ===")
for tau in (0, 0.5, 1):
    g = fw.G(("love", "my"), tau)
    print(tau, {w: round(v, 4) for w, v in g.items()}, "sum", sum(g.values()))


def fwd_prob(ws, tau):
    """forward walk from START producing ws then END"""
    s = [START] + ws + [END]
    p = 1.0
    steps = []
    for i in range(1, len(s)):
        ctx = tuple(s[max(0, i - 2):i])
        g = fw.G(ctx, tau)
        steps.append(g.get(s[i], 0.0))
        p *= g.get(s[i], 0.0)
    return p, steps


target = words("i love my name is hal")
for tau in (0, 0.5, 1):
    print("forward from START tau", tau, fwd_prob(target, tau))


def seeded_prob(ws, j, tau):
    """prob of producing ws given seed is ws[j] (0-based), per walk procedure steps 2-3."""
    s = [START] + ws + [END]
    si = j + 1
    p = 1.0
    # forward: context (v), then slide
    ctx = (s[si],)
    for i in range(si + 1, len(s)):
        g = fw.G(ctx, tau)
        p *= g.get(s[i], 0.0)
        ctx = (ctx + (s[i],))[-2:]
    # backward: context (f1, v)
    f1 = s[si + 1]
    ctx = (f1, s[si])
    for i in range(si - 1, -1, -1):
        g = bw.G(ctx, tau)
        p *= g.get(s[i], 0.0) if g else 0.0
        ctx = (ctx + (s[i],))[-2:]
    return p


for tau in (0, 1):
    print("seeded tau", tau, {target[j]: round(seeded_prob(target, j, tau), 4) for j in range(len(target))})

# brute force check: enumerate all walks by seed at tau=1 and confirm probabilities sum to 1
def enum_forward(ctx, tau, maxlen=12):
    """yield (list of words up to END exclusive, prob)"""
    out = []
    def rec(ctx, acc, p):
        if len(acc) > maxlen:
            return
        g = fw.G(ctx, tau)
        for w, v in g.items():
            if w == END:
                out.append((acc, p * v))
            else:
                rec((ctx + (w,))[-2:], acc + [w], p * v)
    rec(ctx, [], 1.0)
    return out

def enum_backward(ctx, tau, maxlen=12):
    out = []
    def rec(ctx, acc, p):
        if len(acc) > maxlen:
            return
        g = bw.G(ctx, tau)
        for w, v in g.items():
            if w == START:
                out.append((acc, p * v))
            else:
                rec((ctx + (w,))[-2:], acc + [w], p * v)
    rec(ctx, [], 1.0)
    return out

for seed in ["i", "love", "my", "name", "is", "hal"]:
    dist = defaultdict(float)
    for f, pf in enum_forward((seed,), 1.0):
        f1 = f[0] if f else END
        for b, pb in enum_backward((f1, seed), 1.0):
            dist[" ".join(b[::-1] + [seed] + f)] += pf * pb
    print("seed", seed, "total", round(sum(dist.values()), 6), "P(target)", round(dist["i love my name is hal"], 4),
          "n distinct", len(dist))

print("=== ledgers ===")

def lines_of(sup):
    return sorted(set(l for l, _ in sup))

def ledger_forward_from_start(ws, literal=False):
    s = [START] + ws + [END]
    rows = []
    for i in range(1, len(s)):
        w = s[i]
        if i >= 2 and fw.c[2].get((s[i - 2], s[i - 1]), {}).get(w, 0) > 0:
            depth, ctx = 2, (s[i - 2], s[i - 1])
        else:
            depth, ctx = 1, (s[i - 1],)
        sup = fw.src[depth][ctx][w]
        rows.append([w, depth, ctx, list(sup), "fwd"])
    # switch points
    for r_i, r in enumerate(rows):
        if r_i == 0:
            r.append(False); continue
        prev = set(rows[r_i - 1][3])
        r.append(not any((l, i - 1) in prev for l, i in r[3]))
    return rows

def ledger_seeded(ws, j, literal=False):
    s = [START] + ws + [END]
    si = j + 1
    rows = {}
    # seed row: every voice (line, position) that holds it
    seedsup = []
    for lid, (cue, rep) in enumerate(EX, 1):
        for p, w in enumerate(words(rep), 1):
            if w == s[si]:
                seedsup.append((lid, p))
    rows[si] = [s[si], 0, "seed", seedsup, "seed"]
    ctx = (s[si],)
    for i in range(si + 1, len(s)):
        w = s[i]
        if len(ctx) == 2 and fw.c[2].get(ctx, {}).get(w, 0) > 0:
            depth, c = 2, ctx
        else:
            depth, c = 1, ctx[-1:]
        rows[i] = [w, depth, c, list(fw.src[depth][c][w]), "fwd"]
        ctx = (ctx + (w,))[-2:]
    ctx = (s[si + 1], s[si])
    S = bw.src_literal if literal else bw.src
    for i in range(si - 1, -1, -1):
        w = s[i]
        if len(ctx) == 2 and bw.c[2].get(ctx, {}).get(w, 0) > 0:
            depth, c = 2, ctx
        else:
            depth, c = 1, ctx[-1:]
        rows[i] = [w, depth, c, list(S[depth][c][w]), "bwd"]
        ctx = (ctx + (w,))[-2:]
    out = []
    for i in sorted(rows):
        r = rows[i]
        if r[4] == "seed":
            sw = False
        elif r[4] == "fwd":
            prev = set(rows[i - 1][3])
            sw = not any((l, p - 1) in prev for l, p in r[3])
        else:
            nxt = set(rows[i + 1][3])
            sw = not any((l, p + 1) in nxt for l, p in r[3])
        out.append(r + [sw])
    return out

def show(rows):
    for r in rows:
        print("  %-6s depth %d  ctx %-22s lines %-10s sup %-28s %s" % (r[0], r[1], str(r[2]), lines_of(r[3]), r[3], "SWITCH" if r[5] else ""))
    print("  switch points:", sum(r[5] for r in rows), " at depth1:", sum(r[5] for r in rows if r[1] == 1))

print("forward from START: i love my name is hal")
show(ledger_forward_from_start(target))
print("forward from START: i love my dog")
show(ledger_forward_from_start(words("i love my dog")))
print("seeded name (original positions in backward src):")
show(ledger_seeded(target, 3))
print("seeded name (LITERAL s' positions in backward src):")
show(ledger_seeded(target, 3, literal=True))
for j, w in enumerate(target):
    rows = ledger_seeded(target, j)
    rowsL = ledger_seeded(target, j, literal=True)
    print("seed", w, "switch points (orig pos):", sum(r[5] for r in rows), " (literal s' pos):", sum(r[5] for r in rowsL))
dog = words("i love my dog")
for j, w in enumerate(dog):
    rows = ledger_seeded(dog, j)
    rowsL = ledger_seeded(dog, j, literal=True)
    print("i love my dog, seed", w, "switch (orig):", sum(r[5] for r in rows), " (literal):", sum(r[5] for r in rowsL))
