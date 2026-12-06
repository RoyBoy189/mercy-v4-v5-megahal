"""Reference implementation of the REVISED document (v2) on the tiny corpus. Every worked number in the file comes from here."""
import math
from collections import defaultdict
START, END = "<s>", "</s>"
EX = [("do you like dogs", "i love my dog"), ("do you like cats", "i love my cat"),
      ("what is your name", "my name is hal"), ("do you like tea", "i like green tea")]


class Tab:
    """One direction. fwd: s = START w1..wm END, START context only.
    bwd: s' = END wm..w1 START, END context only."""

    def __init__(self, backward=False):
        self.bw = backward
        self.c = [defaultdict(lambda: defaultdict(int)) for _ in range(3)]
        self.src = [defaultdict(lambda: defaultdict(list)) for _ in range(3)]
        self.vocab = set()

    def learn(self, words, lid):
        m = len(words)
        seq = ([END] + words[::-1] + [START]) if self.bw else ([START] + words + [END])
        for i in range(1, len(seq)):
            pos = (m + 1 - i) if self.bw else i  # position in the original line (START=0, END=m+1)
            self.vocab.add(seq[i])
            for k in range(0, min(i, 2) + 1):
                x = tuple(seq[i - k:i])
                self.c[k][x][seq[i]] += 1
                self.src[k][x][seq[i]].append((lid, pos))

    def n(self, k, x):
        return sum(self.c[k][x].values()) if x in self.c[k] else 0

    def q(self, k, x):
        return len(self.c[k][x]) if x in self.c[k] else 0

    def P(self, w, ctx):
        p = 1.0 / (len(self.vocab) + 1)
        for k in range(0, min(len(ctx), 2) + 1):
            x = tuple(ctx[len(ctx) - k:])
            if x in self.c[k]:
                p = (self.c[k][x].get(w, 0) + self.q(k, x) * p) / (self.n(k, x) + self.q(k, x))
        return p

    def G(self, ctx, tau):  # distribution over the next symbol; ctx = most recent last
        x1 = tuple(ctx[-1:])
        if x1 not in self.c[1]:
            return None
        g = {w: c / self.n(1, x1) for w, c in self.c[1][x1].items()}
        if len(ctx) >= 2 and tuple(ctx[-2:]) in self.c[2]:
            x2 = tuple(ctx[-2:])
            n2, q2 = self.n(2, x2), self.q(2, x2)
            g = {w: (self.c[2][x2].get(w, 0) + tau * q2 * g[w]) / (n2 + tau * q2) for w in g}
        return {w: p for w, p in g.items() if p > 0}

    def depth_src(self, w, ctx):
        if len(ctx) >= 2 and self.c[2].get(tuple(ctx[-2:]), {}).get(w, 0) > 0:
            return 2, self.src[2][tuple(ctx[-2:])][w]
        return 1, self.src[1][tuple(ctx[-1:])][w]


F, B = Tab(), Tab(True)
for i, (_, r) in enumerate(EX, 1):
    F.learn(r.split(), i)
    B.learn(r.split(), i)
V = len(F.vocab)
print("V", V, "n0", F.n(0, ()), "q0", F.q(0, ()), "floor", 1 / (V + 1))
for w, ctx in [("dog", []), ("dog", ["my"]), ("dog", ["love", "my"]), ("name", ["love", "my"]), ("zebra", ["love", "my"])]:
    print(f"P({w}|{' '.join(ctx) or '-'}) = {F.P(w, ctx):.6f}")
tot = sum(F.P(w, ["love", "my"]) for w in F.vocab) + F.P("<unk>", ["love", "my"])
print("sum P at 'love my' incl unknown bucket:", round(tot, 12))
for tau in (0, 0.5, 1):
    print("G fwd 'love my' tau", tau, {w: round(p, 4) for w, p in F.G(["love", "my"], tau).items()})


def bits_per_word(words):
    seq = [START] + words + [END]
    return -sum(math.log2(F.P(seq[i], seq[max(0, i - 2):i])) for i in range(1, len(seq))) / (len(seq) - 1)


for y in ("i love my dog", "i love my name is hal", "my dog is green"):
    print("bits/word", y, round(bits_per_word(y.split()), 3))


def p_fwd_from_start(words, tau):
    seq = [START] + words + [END]
    p = 1.0
    steps = []
    for i in range(1, len(seq)):
        g = F.G(seq[max(0, i - 2):i], tau).get(seq[i], 0.0)
        steps.append(round(g, 4))
        p *= g
    return round(p, 4), steps


for tau in (0, 1):
    print("fwd-from-START P(i love my name is hal) tau", tau, p_fwd_from_start("i love my name is hal".split(), tau))


def p_seeded(words, j, tau):  # seed = words[j]; forward from (seed), then backward given (f1, seed)
    seq = words + [END]
    p = 1.0
    for i in range(j + 1, len(seq)):
        p *= F.G(seq[max(j, i - 2):i], tau).get(seq[i], 0.0)
    rseq = [END] + words[::-1] + [START]
    m = len(words)
    js = m - j  # index of the seed in rseq
    for i in range(js + 1, len(rseq)):
        g = B.G(rseq[i - 2:i], tau)
        p *= (g or {}).get(rseq[i], 0.0)
    return p


for tau in (0, 1):
    ws = "i love my name is hal".split()
    print("seeded tau", tau, {ws[j]: round(p_seeded(ws, j, tau), 4) for j in range(len(ws))})
ws = "i love my dog".split()
print("seeded 'i love my dog' tau1", {ws[j]: round(p_seeded(ws, j, 1), 4) for j in range(len(ws))})


def ledger_fwd(words):
    """Per-word ledger rows (symbol, depth, supporting lines) and the number of words sampled at depth 1.
    Source switches are NOT computed here: see min_switches below (v3)."""
    seq = [START] + words + [END]
    rows = []
    d1 = 0
    for i in range(1, len(seq)):
        d, s = F.depth_src(seq[i], seq[max(0, i - 2):i])
        d1 += (d == 1)
        rows.append((seq[i], d, sorted(set(l for l, _ in s))))
    return rows, "depth-1 words", d1


for y in ("i love my name is hal", "i love my dog"):
    print("ledger fwd", y, ledger_fwd(y.split()))


def ledger_seeded(words, j):
    """Per-word ledger rows of a seeded walk. Source switches are computed on the finished reply (min_switches)."""
    m = len(words)
    seq = words + [END]
    rows = {}
    seed_src = list(F.src[0][()][words[j]])
    rows[j] = (words[j], 0, "seed", sorted(set(l for l, _ in seed_src)))
    for i in range(j + 1, len(seq)):
        d, s = F.depth_src(seq[i], seq[max(j, i - 2):i])
        rows[i] = (seq[i], d, "fwd", sorted(set(l for l, _ in s)))
    rseq = [END] + words[::-1] + [START]
    js = m - j
    for i in range(js + 1, len(rseq)):
        d, s = B.depth_src(rseq[i], rseq[i - 2:i])
        rows[m - i] = (rseq[i], d, "bwd", sorted(set(l for l, _ in s)))
    return [rows[k] for k in sorted(rows)]


for _j in (2, 3):
    print("ledger seeded (seed=%s)" % "i love my name is hal".split()[_j], ledger_seeded("i love my name is hal".split(), _j))

# ------------------------------------------------ relevance (lambda form)
MU, LAM = 0.3, 0.02


class Rel:
    def __init__(self):
        self.T = defaultdict(lambda: defaultdict(float))
        self.df = defaultdict(int)
        self.N = 0

    def line(self, ws):
        self.N += 1
        for w in set(ws):
            self.df[w] += 1

    def pair(self, c, r):
        for u in c:
            for v in r:
                self.T[u][v] += 1.0 / (len(c) * len(r))

    def fin(self):
        self.row = {u: sum(d.values()) for u, d in self.T.items()}
        self.col = defaultdict(float)
        for d in self.T.values():
            for v, x in d.items():
                self.col[v] += x
        self.tot = sum(self.col.values())
        self.VR = len(self.col)

    def idf(self, u):
        return math.log((self.N + 1) / (self.df.get(u, 0) + 1))

    def Pr(self, v):
        return (self.col.get(v, 0.0) + 1.0 / (self.VR + 1)) / (self.tot + 1.0)

    def alpha(self, b):
        z = sum(self.idf(u) for u in b)
        return [(u, self.idf(u) / z if z > 0 else 1 / len(b)) for u in b]  # one weight per token

    def L(self, v, b):
        if not b:
            return 1.0
        pv = self.Pr(v)
        out = 0.0
        for u, a in self.alpha(b):
            out += a * (self.T[u].get(v, 0.0) + LAM) / (self.row[u] * pv + LAM) if u in self.row else a
        return out

    def S(self, y, b, mask=True):
        ys = [v for v in y if not (mask and v in b)]
        if not ys:
            return math.log(1 - MU)
        return sum(math.log(1 - MU + MU * self.L(v, b)) for v in ys) / len(ys)


def build(ex):
    R = Rel()
    for c, r in ex:
        c, r = c.split(), r.split()
        R.line(c)
        R.line(r)
        R.pair(c, r)
    R.fin()
    return R


b = "do you like birds".split()
cands = ["i love my dog", "i love my cat", "i like green tea", "i love my name is hal", "my name is hal"]


def show(R, tag):
    print(f"--- {tag}: N {R.N}, T total {R.tot:.4f}, V_r {R.VR}, T[like,dog] {R.T['like'].get('dog', 0):.4f}, "
          f"row(like) {R.row.get('like', 0):.4f}, row(do) {R.row.get('do', 0):.4f}, row(birds) {R.row.get('birds', 0):.4f}")
    print("  idf", {u: round(R.idf(u), 3) for u in b}, "alpha", {u: round(a, 3) for u, a in R.alpha(b)})
    print("  Pr", {v: round(R.Pr(v), 4) for v in ("i", "love", "dog", "cat", "name", "hal", "zebra")})
    print("  L ", {v: round(R.L(v, b), 3) for v in ("i", "love", "my", "dog", "cat", "green", "tea", "name", "is", "hal", "zebra")})
    for y in cands:
        print(f"  S({y}) masked {R.S(y.split(), b):+.4f}  unmasked {R.S(y.split(), b, False):+.4f}")
    sw = {v: round(max(R.L(v, b) - 1, 0), 3) for v in sorted(F.vocab - {END}) if v not in b}
    print("  seed weights (voice words not in b):", dict(sorted(sw.items(), key=lambda t: -t[1])))
    chk = sum(R.Pr(v) * R.L(v, b) for v in R.col) + R.Pr("<unk>") * R.L("<unk>", b)
    print("  sum_v Pr(v) L(v|b) over reply types + bucket:", round(chk, 4))
    print("  sum Pr over reply types + bucket:", round(sum(R.Pr(v) for v in R.col) + R.Pr("<unk>"), 6))


R0 = build(EX)
show(R0, "before")
print("  per-cue-word ratio for dog:", {u: round((R0.T[u].get("dog", 0) + LAM) / (R0.row[u] * R0.Pr("dog") + LAM), 4) if u in R0.row else 1.0 for u in b})
R1 = build(EX + [("do you like birds", "my cat likes birds")])
show(R1, "after learning (do you like birds -> my cat likes birds)")
print("only-partner-words candidate S:", round(R0.S("do you like".split(), b), 4), "= ln(0.7) =", round(math.log(0.7), 4))
E = Rel()
E.fin()
print("empty T: Pr(x)", E.Pr("x"), "L", E.L("x", ["hello"]))

# ------------------------------------------------ minimum source switches (v3, after the external review)
import random


def occ_index(lines):
    """lines: {line id: [words]} -> symbol -> set of (line id, position); START is position 0, END is m+1."""
    occ = defaultdict(set)
    for lid, ws in lines.items():
        seq = [START] + ws + [END]
        for p, s in enumerate(seq):
            occ[s].add((lid, p))
    return occ


def min_switches(words, occ):
    """Fewest source switches over every way of cutting START words END into runs of single source lines.
    Greedy: carry the compatible positions forward; when none is left, count one switch and start again."""
    seq = [START] + words + [END]
    active = set(occ[START])
    sw = 0
    cuts = []
    for k in range(1, len(seq)):
        nxt = {(l, p) for (l, p) in occ[seq[k]] if (l, p - 1) in active}
        if not nxt:
            sw += 1
            cuts.append(seq[k])
            nxt = set(occ[seq[k]])
        active = nxt
    return sw, cuts


def min_switches_dp(words, occ):
    """Same quantity by dynamic programming over every (symbol, source position) pair."""
    seq = [START] + words + [END]
    cost = {e: 0 for e in occ[START]}
    for k in range(1, len(seq)):
        best_prev = min(cost.values())
        new = {}
        for (l, p) in occ[seq[k]]:
            new[(l, p)] = min(cost.get((l, p - 1), 10 ** 9), best_prev + 1)
        if not new:
            return None
        cost = new
    return min(cost.values())


voice_lines = {i: r.split() for i, (_, r) in enumerate(EX, 1)}
OCC = occ_index(voice_lines)
for y in ("i love my name is hal", "i love my dog", "my name is hal", "i love my"):
    print("min switches", repr(y), min_switches(y.split(), OCC), "dp", min_switches_dp(y.split(), OCC))

# reviewer's example 1: two overlapping lines, tau = 0
L2 = {1: "a b c d e".split(), 2: "x b c d y".split()}
F2 = Tab()
for lid, ws in L2.items():
    F2.learn(ws, lid)
seq = [START] + "a b c d y".split() + [END]
p = 1.0
for i in range(1, len(seq)):
    p *= F2.G(seq[max(0, i - 2):i], 0).get(seq[i], 0.0)
print("overlap example: P(a b c d y) at tau 0 =", p, " min switches", min_switches("a b c d y".split(), occ_index(L2)),
      "dp", min_switches_dp("a b c d y".split(), occ_index(L2)))

# reviewer's example 2: voice 'a b z', heard 'd b c', seed b, beta = 1
Vf, Vb, Hf, Hb = Tab(), Tab(True), Tab(), Tab(True)
Vf.learn("a b z".split(), "v1")
Vb.learn("a b z".split(), "v1")
Hf.learn("d b c".split(), "h1")
Hb.learn("d b c".split(), "h1")


def unsure(TV, ctx):
    x2, x1 = tuple(ctx[-2:]), tuple(ctx[-1:])
    if len(ctx) >= 2 and x2 in TV.c[2]:
        return TV.q(2, x2) / (TV.n(2, x2) + TV.q(2, x2))
    return TV.q(1, x1) / (TV.n(1, x1) + TV.q(1, x1))


def mix_parts(TV, TH, ctx, tau, beta):
    x1 = tuple(ctx[-1:])
    inV, inH = TV.n(1, x1) > 0, TH.n(1, x1) > 0
    m = beta * unsure(TV, ctx) if (inV and inH) else (0.0 if not inH else 1.0)
    return m, (TV.G(ctx, tau) if inV else {}), (TH.G(ctx, tau) if inH else {})


m1, gv1, gh1 = mix_parts(Vf, Hf, ["b"], 0, 1.0)
m2, gv2, gh2 = mix_parts(Vf, Hf, ["b", "c"], 0, 1.0)
m3, gv3, gh3 = mix_parts(Vb, Hb, ["c", "b"], 0, 1.0)
m4, gv4, gh4 = mix_parts(Vb, Hb, ["b", "a"], 0, 1.0)
p_abc = (m1 * gh1.get("c", 0)) * ((1 - m2) * gv2.get(END, 0) + m2 * gh2.get(END, 0)) \
    * ((1 - m3) * gv3.get("a", 0)) * ((1 - m4) * gv4.get(START, 0) + m4 * gh4.get(START, 0))
print("mixed example: P(a b c | seed b, tau 0, beta 1) =", p_abc, " steps: borrow c", m1 * gh1.get("c", 0), "prepend a", (1 - m3) * gv3.get("a", 0))
OCCM = occ_index({"v1": "a b z".split(), "h1": "d b c".split()})
print("mixed example: min switches over voice+heard lines", min_switches("a b c".split(), OCCM), "dp", min_switches_dp("a b c".split(), OCCM))
print("mixed example: seed b voice positions", sorted(Vf.src[0][()]["b"]), "; 'a b c' in a single line:", any(" a b c " in " " + " ".join(w) + " " for w in OCCM and [["a", "b", "z"], ["d", "b", "c"]]))

# property checks on random small corpora: greedy == dp; zero switches <=> the reply is a whole stored line
rng = random.Random(5)
n_checked = n_zero = n_mismatch = n_identity_fail = 0
for trial in range(300):
    alphabet = "abcdefg"[: rng.randint(3, 7)]
    lines = {i: [rng.choice(alphabet) for _ in range(rng.randint(1, 7))] for i in range(1, rng.randint(2, 9))}
    Ft = Tab()
    for lid, ws in lines.items():
        Ft.learn(ws, lid)
    occ = occ_index(lines)
    stored = {tuple(ws) for ws in lines.values()}
    for _ in range(40):
        tau = rng.choice([0, 0.5, 1])
        ctx = [START]
        out = []
        while len(out) < 30:
            g = Ft.G(ctx[-2:], tau)
            w = rng.choices(list(g), weights=list(g.values()))[0]
            if w == END:
                break
            out.append(w)
            ctx.append(w)
        else:
            continue
        a, _ = min_switches(out, occ)
        b_ = min_switches_dp(out, occ)
        n_checked += 1
        n_mismatch += (a != b_)
        n_zero += (a == 0)
        n_identity_fail += ((a == 0) != (tuple(out) in stored))
print(f"random check: {n_checked} walked replies, greedy != dp on {n_mismatch}, zero-switch replies {n_zero}, "
      f"'zero switches <=> whole stored line' failed on {n_identity_fail}")
