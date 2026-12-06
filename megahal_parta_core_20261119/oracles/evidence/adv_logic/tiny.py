"""Hand-walk of one turn on the document's own four-exchange corpus (sections 3.3-3.8, 4.3-4.6)."""
import math
from collections import defaultdict
START, END = "<s>", "</s>"
EX = [("do you like dogs", "i love my dog"), ("do you like cats", "i love my cat"),
      ("what is your name", "my name is hal"), ("do you like tea", "i like green tea")]
class Tab:
    def __init__(self): self.seed = [defaultdict(lambda: defaultdict(int)) for _ in range(3)]; self.self_ = [defaultdict(lambda: defaultdict(int)) for _ in range(3)]
    def learn(self, words, cls="seed"):
        t = self.seed if cls == "seed" else self.self_
        s = [START] + words + [END]
        for i in range(1, len(s)):
            for k in range(0, min(i, 2) + 1): t[k][tuple(s[i - k:i])][s[i]] += 1
    def row(self, k, x, own):
        d = dict(self.seed[k].get(x, {}))
        if own:
            for w, c in self.self_[k].get(x, {}).items():
                d[w] = d.get(w, 0) + min(c, 1 + d.get(w, 0))        # c_V = c_seed + min(c_self, 1 + c_seed)
        return d
    def G(self, ctx, tau, own):
        d1 = self.row(1, tuple(ctx[-1:]), own); n1 = sum(d1.values())
        if not n1: return {}
        g = {w: c / n1 for w, c in d1.items()}
        if len(ctx) >= 2:
            d2 = self.row(2, tuple(ctx[-2:]), own)
            if d2:
                n2 = sum(d2.values()); q2 = len(d2)
                g = {w: (d2.get(w, 0) + tau * q2 * g[w]) / (n2 + tau * q2) for w in g}
        return {w: p for w, p in g.items() if p > 0}
fw, bw = Tab(), Tab()
def learn(words, cls="seed"): fw.learn(words, cls); bw.learn(words[::-1], cls)
for _, r in EX: learn(r.split())
VOC = {w for _, r in EX for w in r.split()}
def ext(tab, ctx, tau, own, p=1.0, depth=0):
    """all continuations from ctx until END, with probability"""
    if depth > 12: return
    for w, pw in tab.G(ctx, tau, own).items():
        if w == END: yield [], p * pw
        else:
            for tail, q in ext(tab, ctx + [w], tau, own, p * pw, depth + 1): yield [w] + tail, q
def walks_from_seed(v, tau, own):
    out = defaultdict(float)
    for f, pf in ext(fw, [v], tau, own):
        line = [v] + f
        ctx = [line[1], v] if len(line) > 1 else [v]         # backward context (f_1, v); (v) alone if the forward part is empty
        for bk, pb in ext(bw, ctx, tau, own):
            out[" ".join(bk[::-1] + line)] += pf * pb
    return out
def walks_from_start(tau, own):
    out = defaultdict(float)
    for f, pf in ext(fw, [START], tau, own): out[" ".join(f)] += pf
    return out
# relevance
T = defaultdict(lambda: defaultdict(float)); df = defaultdict(int); nl = 0
for c, r in EX:
    c, r = c.split(), r.split()
    for L in (c, r):
        nl += 1
        for w in set(L): df[w] += 1
    for u in c:
        for v in r: T[u][v] += 1.0 / (len(c) * len(r))
row = {u: sum(d.values()) for u, d in T.items()}; col = defaultdict(float)
for u, d in T.items():
    for v, x in d.items(): col[v] += x
tot = sum(col.values()); VR = len(col)
P0 = lambda v: (col.get(v, 0.0) + 1.0 / VR) / (tot + 1.0)
idf = lambda u: math.log((nl + 1) / (df.get(u, 0) + 1))
def L(v, b, kappa):
    z = sum(idf(u) for u in b); o = 0.0
    for u in b:
        o += idf(u) / z * ((T[u].get(v, 0.0) if u in T else 0.0) + kappa * P0(v)) / (row.get(u, 0.0) + kappa) / P0(v)
    return o
def S(y, b, kappa, mu=0.3):
    ys = [v for v in y if v not in b]
    return sum(math.log(1 - mu + mu * L(v, b, kappa)) for v in ys) / len(ys) if ys else 0.0
def turn(btxt, tau=1.0, kappa=1.0, own=False, show=True):
    b = btxt.split(); known = [v for v in b if v in VOC]
    # section 4.5 seed weights, fall back to 3.7
    w45 = {v: max(L(v, b, kappa) - 1, 0) for v in VOC}; w45 = {v: x for v, x in w45.items() if x > 0}
    w37 = {v: idf(v) for v in known if idf(v) > 0}
    sw = w45 or w37
    menu = defaultdict(float)
    if sw:
        z = sum(sw.values())
        for v, x in sw.items():
            for y, p in walks_from_seed(v, tau, own).items(): menu[y] += x / z * p
    else: menu = walks_from_start(tau, own)
    sc = sorted(((S(y.split(), b, kappa), p, y) for y, p in menu.items()), reverse=True)
    if show:
        print(f"\npartner: '{btxt}'   seeds: " + ("4.5 " if w45 else "3.7 " if w37 else "START ") + str({v: round(x, 3) for v, x in sorted(sw.items(), key=lambda kv: -kv[1])}))
        for s, p, y in sc: print(f"   S {s:+.4f}   P(one walk) {p:.4f}   P(on a K=50 menu) {1-(1-p)**50:.4f}   {y}" + ("   <-- EXACT ECHO of the partner line" if y == btxt else ""))
    return sc
for btxt in ("do you like birds", "do you like dogs", "my name is hal", "i love my dog", "hal"):
    turn(btxt)
print("\n--- section 3.8 cap with the argmax (partner repeats 'do you like dogs'; tau=1, K=50)")
for n in (0, 1, 2, 5, 100):
    fw.self_ = [defaultdict(lambda: defaultdict(int)) for _ in range(3)]; bw.self_ = [defaultdict(lambda: defaultdict(int)) for _ in range(3)]
    sc0 = turn("do you like dogs", own=False, show=False); top = sc0[0][2]
    for _ in range(n): learn(top.split(), "self")
    sc = turn("do you like dogs", own=True, show=False)
    ptop = [p for s, p, y in sc if y == top][0]
    oth = turn("what is your name", own=True, show=False)
    pin = sum(p for s, p, y in oth if y == top)
    print(f"   own line '{top}' said {n:3d} times: P(one walk) {ptop:.4f}  P(on K=50 menu) {1-(1-ptop)**50:.6f}  argmax still '{sc[0][2]}'")
