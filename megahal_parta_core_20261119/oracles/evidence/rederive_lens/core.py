"""Independent re-derivation of sections 3.3-3.8 and 4.3-4.4, from the document text only."""
import math, re, random
from collections import defaultdict

START, END = "<START>", "<END>"
WORD = re.compile(r"[a-z0-9']+")


def tok(line):
    return WORD.findall(line.lower())


class Tables:
    """section 3.3 count tables c_k and src_k for k = 0,1,2 (one direction)."""

    def __init__(self):
        self.c = [defaultdict(lambda: defaultdict(float)) for _ in range(3)]
        self.src = [defaultdict(lambda: defaultdict(list)) for _ in range(3)]

    def learn(self, words, lid):
        s = [START] + list(words) + [END]
        m = len(words)
        for i in range(1, m + 2):
            for k in (0, 1, 2):
                if k <= i:
                    ctx = tuple(s[i - k:i])
                    self.c[k][ctx][s[i]] += 1
                    self.src[k][ctx][s[i]].append((lid, i))

    def freeze(self):
        """cache n and q (call after all learning is done)"""
        self._n = [{ctx: sum(d.values()) for ctx, d in self.c[k].items()} for k in range(3)]
        self._q = [{ctx: sum(1 for v in d.values() if v > 0) for ctx, d in self.c[k].items()} for k in range(3)]

    def n(self, k, ctx):
        if getattr(self, "_n", None) is not None:
            return self._n[k].get(ctx, 0)
        return sum(self.c[k][ctx].values()) if ctx in self.c[k] else 0

    def q(self, k, ctx):
        if getattr(self, "_q", None) is not None:
            return self._q[k].get(ctx, 0)
        return sum(1 for v in self.c[k][ctx].values() if v > 0) if ctx in self.c[k] else 0

    def cnt(self, k, ctx, w):
        if ctx in self.c[k]:
            return self.c[k][ctx].get(w, 0)
        return 0

    @property
    def V(self):
        return self.q(0, ())

    def vocab(self):
        return [w for w, v in self.c[0][()].items() if v > 0]

    # ---- section 3.4 scoring estimator
    def P(self, w, x, k=None):
        x = tuple(x)
        if k is None:
            k = len(x)
        if k == -1:
            return 1.0 / (self.V + 1)
        ctx = x[len(x) - k:] if k > 0 else ()
        n = self.n(k, ctx)
        if n > 0:
            q = self.q(k, ctx)
            return (self.cnt(k, ctx, w) + q * self.P(w, x, k - 1)) / (n + q)
        return self.P(w, x, k - 1)

    # ---- section 3.6 generation estimator
    def G1(self, w, x1):
        n = self.n(1, (x1,))
        return self.cnt(1, (x1,), w) / n  # ZeroDivisionError if x1 unseen: document gives no rule

    def G(self, w, x, tau):
        x = tuple(x)
        if len(x) == 1:
            return self.G1(w, x[0])
        ctx = x[-2:]
        n2 = self.n(2, ctx)
        if n2 > 0:
            q2 = self.q(2, ctx)
            return (self.cnt(2, ctx, w) + tau * q2 * self.G1(w, ctx[1])) / (n2 + tau * q2)
        return self.G1(w, ctx[1])

    def Gdist(self, x, tau):
        x = tuple(x)
        cands = list(self.c[1][(x[-1],)].keys())
        d = {w: self.G(w, x, tau) for w in cands}
        return {w: p for w, p in d.items() if p > 0}


def build(lines, ids=None):
    f, b = Tables(), Tables()
    for j, ws in enumerate(lines):
        lid = ids[j] if ids else j + 1
        f.learn(ws, lid)
        b.learn(list(reversed(ws)), lid)   # "the same rule applied to the reversed line"
    f.freeze(); b.freeze()
    return f, b


def sample(dist, rng):
    items = sorted(dist.items())
    r = rng.random() * sum(p for _, p in items)
    acc = 0.0
    for w, p in items:
        acc += p
        if r < acc:
            return w
    return items[-1][0]


def walk(f, b, seed, tau, rng, guard=40, end_ctx="mapped"):
    """section 3.6 walk. seed None -> START, forward only.
    end_ctx: how the backward context is formed when the forward half is just END.
       'mapped'  -> backward context (START, v)   [my assumption; in the reversed-line table the line end is START]
       'literal' -> backward context (END, v)     [the text as written: never seen -> falls to G_1]
    Returns (words, record) where record lists (word, direction, context) per sampled word."""
    rec = []
    if seed is None:
        ctx = (START,)
        out = []
    else:
        ctx = (seed,)
        out = [seed]
    fw = []
    ended = False
    while len(fw) < guard:
        d = f.Gdist(ctx, tau)
        w = sample(d, rng)
        rec.append((w, "f", ctx))
        if w == END:
            ended = True
            break
        fw.append(w)
        ctx = (ctx[-1], w)
    out = out + fw
    if seed is None:
        return out, rec, ended, True
    # backward
    if fw:
        bctx = (fw[0], seed)
    else:
        if ended:
            bctx = (START, seed) if end_ctx == "mapped" else (END, seed)
        else:
            bctx = (seed,)
    bw = []
    started = False
    while len(bw) < guard:
        d = b.Gdist(bctx, tau)
        w = sample(d, rng)
        rec.append((w, "b", bctx))
        if w == END:      # END of the reversed-line table == START of the line (my assumption)
            started = True
            break
        bw.append(w)
        bctx = (bctx[-1], w)
    return list(reversed(bw)) + out, rec, ended, started


def attested_sets(lines):
    pairs, tris = set(), set()
    for ws in lines:
        s = [START] + list(ws) + [END]
        for i in range(len(s) - 1):
            pairs.add((s[i], s[i + 1]))
        for i in range(len(s) - 2):
            tris.add((s[i], s[i + 1], s[i + 2]))
    return pairs, tris


# ---- ledger for a forward-from-START walk (the form used in the document's 3.6 example)
def ledger_forward(f, words):
    s = [START] + list(words) + [END]
    out = []
    for i in range(1, len(s)):
        w = s[i]
        if i >= 2 and f.cnt(2, (s[i - 2], s[i - 1]), w) > 0:
            depth, ctx = 2, (s[i - 2], s[i - 1])
        else:
            depth, ctx = 1, (s[i - 1],)
        lines = sorted({lid for lid, _ in f.src[depth][ctx][w]}) if f.cnt(depth, ctx, w) > 0 else []
        out.append((w, depth, ctx, lines))
    return out


def switch_points(led, reading):
    """reading 'notsuperset': depth-1 word whose lines are not a superset of previous word's lines.
       reading 'disjoint'   : depth-1 word whose lines share none of the previous word's lines.
       first word: previous word is START with no supporting lines (handled per 'first' flag by caller)."""
    sw = []
    for j in range(1, len(led)):
        w, depth, ctx, lines = led[j]
        if depth != 1:
            continue
        prev = set(led[j - 1][3])
        cur = set(lines)
        if reading == "notsuperset":
            if not prev <= cur:
                sw.append(w)
        else:
            if not (prev & cur):
                sw.append(w)
    return sw


# ---- section 4.3 / 4.4
class Rel:
    def __init__(self, kappa=1.0, mu=0.3):
        self.T = defaultdict(lambda: defaultdict(float))
        self.col = defaultdict(float)
        self.row = defaultdict(float)
        self.tot = 0.0
        self.N = 0
        self.df = defaultdict(int)
        self.kappa, self.mu = kappa, mu

    def see_line(self, words):
        self.N += 1
        for w in set(words):
            self.df[w] += 1

    def add_pair(self, c, r):
        if not c or not r:
            return
        inc = 1.0 / (len(c) * len(r))
        for u in c:
            for v in r:
                self.T[u][v] += inc
                self.col[v] += inc
                self.row[u] += inc
                self.tot += inc

    def idf(self, w):
        return math.log((self.N + 1) / (self.df.get(w, 0) + 1))

    @property
    def Vr(self):
        return len(self.col)

    def P0(self, v):
        return (self.col.get(v, 0.0) + 1.0 / self.Vr) / (self.tot + 1.0)

    def Tt(self, v, u):
        tuv = self.T[u].get(v, 0.0) if u in self.T else 0.0
        return (tuv + self.kappa * self.P0(v)) / (self.row.get(u, 0.0) + self.kappa)

    def L(self, v, b):
        z = sum(self.idf(u) for u in b)
        return sum(self.idf(u) / z * self.Tt(v, u) / self.P0(v) for u in b)

    def S(self, y, b, masked=True):
        yp = [v for v in y if v not in set(b)] if masked else list(y)
        if not yp:
            return 0.0
        return sum(math.log(1 - self.mu + self.mu * self.L(v, b)) for v in yp) / len(yp)
