"""Reference implementation of the proposal's formulas on a tiny corpus (worked examples)."""
import math
from collections import defaultdict
START, END = "<s>", "</s>"
EX = [("do you like dogs", "i love my dog"),
      ("do you like cats", "i love my cat"),
      ("what is your name", "my name is hal"),
      ("do you like tea", "i like green tea")]
ORDER = 2
class Counts:
    def __init__(self):
        self.c = [defaultdict(lambda: defaultdict(int)) for _ in range(ORDER + 1)]
        self.vocab = set()
    def learn(self, words):
        seq = [START] + words + [END]
        for i in range(1, len(seq)):
            self.vocab.add(seq[i])
            for k in range(0, min(i, ORDER) + 1):
                self.c[k][tuple(seq[i - k:i])][seq[i]] += 1
    def n(self, k, x): return sum(self.c[k][x].values()) if x in self.c[k] else 0
    def q(self, k, x): return len(self.c[k][x]) if x in self.c[k] else 0
    def score(self, w, ctx):            # full blend, proper distribution, floor 1/(V+1)
        V = len(self.vocab)
        p = 1.0 / (V + 1)
        for k in range(0, min(len(ctx), ORDER) + 1):
            x = tuple(ctx[len(ctx) - k:])
            if x not in self.c[k]: continue
            p = (self.c[k][x].get(w, 0) + self.q(k, x) * p) / (self.n(k, x) + self.q(k, x))
        return p
    def gen(self, w, ctx, tau=1.0):     # generation estimator, floored at one word of context
        x1 = tuple(ctx[-1:])
        if x1 not in self.c[1]: return None
        g = self.c[1][x1].get(w, 0) / self.n(1, x1)
        if len(ctx) >= 2:
            x2 = tuple(ctx[-2:])
            if x2 in self.c[2]:
                g = (self.c[2][x2].get(w, 0) + tau * self.q(2, x2) * g) / (self.n(2, x2) + tau * self.q(2, x2))
        return g
voice = Counts()
for _, r in EX: voice.learn(r.split())
V = len(voice.vocab)
print("voice vocab size V (incl END):", V, "floor 1/(V+1) =", 1 / (V + 1))
print("n0 =", voice.n(0, ()), "q0 =", voice.q(0, ()))
for w, ctx in [("dog", []), ("dog", ["my"]), ("dog", ["love", "my"]), ("name", ["love", "my"]), ("zebra", ["love", "my"])]:
    print(f"score P({w} | {' '.join(ctx) or '-'}) = {voice.score(w, ctx):.6f}")
tot = sum(voice.score(w, ["love", "my"]) for w in voice.vocab) + voice.score("<unk>", ["love", "my"])
print("sum over vocab + unknown bucket at context 'love my' =", round(tot, 12))
for tau in (0.0, 0.5, 1.0):
    d = {w: voice.gen(w, ["love", "my"], tau) for w in sorted(voice.vocab)}
    d = {w: round(p, 6) for w, p in d.items() if p}
    print(f"gen tau={tau} after 'love my':", d, "sum", round(sum(d.values()), 12))
print("gen after 'my name':", {w: round(voice.gen(w, ["my", "name"]), 6) for w in voice.vocab if voice.gen(w, ["my", "name"])})
# probability of the recombined line "i love my name is hal" under gen tau=1
def line_p(words, tau=1.0):
    seq = [START] + words + [END]; p = 1.0; steps = []
    for i in range(1, len(seq)):
        g = voice.gen(seq[i], seq[max(0, i - 2):i], tau); steps.append((seq[i], round(g, 6))); p *= g
    return p, steps
for line in ("i love my dog", "i love my name is hal"):
    p, steps = line_p(line.split()); print(line, "->", round(p, 6), steps)
# ---------------- relevance: cross-turn lift
T = defaultdict(lambda: defaultdict(float)); df = defaultdict(int); nl = 0
for c, r in EX:
    c, r = c.split(), r.split()
    for L in (c, r):
        nl += 1
        for w in set(L): df[w] += 1
    for u in c:
        for v in r: T[u][v] += 1.0 / (len(c) * len(r))
row = {u: sum(d.values()) for u, d in T.items()}
col = defaultdict(float)
for u, d in T.items():
    for v, x in d.items(): col[v] += x
tot = sum(col.values()); VR = len(col)
P0 = lambda v: (col.get(v, 0.0) + 1.0 / VR) / (tot + 1.0)
idf = lambda u: math.log((nl + 1) / (df.get(u, 0) + 1))
print("lines", nl, "T total", round(tot, 6), "reply types", VR)
print("row totals:", {u: round(x, 4) for u, x in row.items()})
def L(v, b, kappa):
    z = sum(idf(u) for u in b); out = 0.0
    for u in b:
        tv = T[u].get(v, 0.0) if u in T else 0.0
        ru = row.get(u, 0.0)
        cond = (tv + kappa * P0(v)) / (ru + kappa) if (ru + kappa) > 0 else P0(v)
        out += idf(u) / z * cond / P0(v)
    return out
def S(y, b, kappa, mu=0.3, mask=True):
    ys = [v for v in y if not (mask and v in b)]
    if not ys: return 0.0
    return sum(math.log(1 - mu + mu * L(v, b, kappa)) for v in ys) / len(ys)
b = "do you like birds".split()
print("idf:", {u: round(idf(u), 4) for u in b}, "P0(dog)", round(P0("dog"), 6), "P0(i)", round(P0("i"), 6))
for kappa in (1.0,):
    print("kappa", kappa, "L(dog|b)", round(L("dog", b, kappa), 4), "L(love|b)", round(L("love", b, kappa), 4), "L(name|b)", round(L("name", b, kappa), 4), "L(hal|b)", round(L("hal", b, kappa), 4))
    for y in ("i love my dog", "my name is hal", "i like green tea", "i love my name is hal"):
        print(f"  S({y!r}) masked {S(y.split(), b, kappa):+.4f}  unmasked {S(y.split(), b, kappa, mask=False):+.4f}")
