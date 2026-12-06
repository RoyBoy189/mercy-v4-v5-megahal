# Re-implementation from the document text alone (sections 2-3.9, 6.1). Pure Python.
import re, json, random, itertools, math
from collections import defaultdict

START, END = '<START>', '<END>'
WORD = re.compile(r'[^\W_]+')


def words_of(text):
    return WORD.findall(text.lower())


class Tab:
    """count tables c_k, src_k for k = 0,1,2 over one reading direction"""

    def __init__(self):
        self.c = [dict(), dict(), dict()]
        self.src = [dict(), dict(), dict()]
        self._n = [dict(), dict(), dict()]

    def add(self, seq, lid, posmap):
        for i in range(1, len(seq)):
            for k in (0, 1, 2):
                if k <= i:
                    ctx = tuple(seq[i - k:i])
                    w = seq[i]
                    d = self.c[k].setdefault(ctx, {})
                    d[w] = d.get(w, 0) + 1
                    self.src[k].setdefault(ctx, {}).setdefault(w, []).append((lid, posmap(i)))
                    self._n[k][ctx] = self._n[k].get(ctx, 0) + 1

    def n(self, k, ctx):
        return self._n[k].get(tuple(ctx), 0)

    def q(self, k, ctx):
        d = self.c[k].get(tuple(ctx))
        return len(d) if d else 0

    def cnt(self, k, ctx, w):
        d = self.c[k].get(tuple(ctx))
        return d.get(w, 0) if d else 0


class ClassTables:
    def __init__(self, lines, cls):
        # lines: list of (line id, [words])
        self.cls = cls
        self.lines = list(lines)
        self.fwd = Tab()
        self.bwd = Tab()
        self.vocab = set()
        self.holds = defaultdict(list)  # word -> [(lid, pos)]
        for lid, ws in self.lines:
            s = [START] + list(ws) + [END]
            L = len(s) - 1
            self.fwd.add(s, lid, lambda i: i)
            self.bwd.add(s[::-1], lid, lambda i, L=L: L - i)  # position in ORIGINAL s
            for j, w in enumerate(ws, 1):
                self.vocab.add(w)
                self.holds[w].append((lid, j))


def G(tab, ctx, tau):
    """G of section 3.6 on one table. Returns dict, or None if x_1 never seen as a context."""
    x1 = ctx[-1]
    d1 = tab.c[1].get((x1,))
    if not d1:
        return None
    n1 = tab.n(1, (x1,))
    if len(ctx) == 2:
        d2 = tab.c[2].get(tuple(ctx))
        if d2:
            n2 = tab.n(2, ctx)
            q2 = len(d2)
            den = n2 + tau * q2
            ws = set(d2) | (set(d1) if tau > 0 else set())
            return {w: (d2.get(w, 0) + tau * q2 * d1.get(w, 0) / n1) / den for w in ws}
    return {w: c / n1 for w, c in d1.items()}


def mix_of(tv, th, ctx, beta):
    """three-case mix of section 3.8. returns (mix, case); case 'undef' if neither table has x_1"""
    x1 = (ctx[-1],)
    sv = tv.n(1, x1) > 0
    sh = th.n(1, x1) > 0
    if sv and sh:
        if len(ctx) == 2 and tv.n(2, ctx) > 0:
            u = tv.q(2, ctx) / (tv.n(2, ctx) + tv.q(2, ctx))
        else:
            u = tv.q(1, x1) / (tv.n(1, x1) + tv.q(1, x1))
        return beta * u, 'both'
    if not sh and sv:
        return 0.0, 'voice_only'
    if not sv and sh:
        return 1.0, 'heard_only'
    return None, 'undef'


def step_dist(tv, th, ctx, tau, beta):
    mix, case = mix_of(tv, th, ctx, beta)
    if mix is None:
        return None, None, None, None, case
    gv = G(tv, ctx, tau) if mix < 1 else None
    gh = G(th, ctx, tau) if mix > 0 else None
    tot = defaultdict(float)
    if gv:
        for w, p in gv.items():
            tot[w] += (1 - mix) * p
    if gh:
        for w, p in gh.items():
            tot[w] += mix * p
    return tot, mix, gv, gh, case


def sample(d, rng):
    r = rng.random()
    acc = 0.0
    last = None
    for w in sorted(d):
        if d[w] <= 0:
            continue
        acc += d[w]
        last = w
        if r < acc:
            return w
    return last


class WalkResult:
    pass


def walk(voice, heard, seed, tau, beta, rng, maxlen=40):
    """seed=None -> from START, forward only."""
    R = WalkResult()
    R.sum_err = 0.0
    R.undef = 0
    R.steps = {'fwd': 0, 'bwd': 0}
    R.cut = False
    R.rows = []
    R.borrowed = 0
    R.seed = seed

    def do_step(direction, ctx):
        tv = voice.fwd if direction == 'fwd' else voice.bwd
        th = heard.fwd if direction == 'fwd' else heard.bwd
        tot, mix, gv, gh, case = step_dist(tv, th, ctx, tau, beta)
        if tot is None:
            R.undef += 1
            return None
        R.steps[direction] += 1
        R.sum_err = max(R.sum_err, abs(sum(tot.values()) - 1.0))
        # draw the table first, then the word
        if mix > 0 and rng.random() < mix:
            tname, tab, g = 'heard', th, gh
        else:
            tname, tab, g = 'voice', tv, gv
        w = sample(g, rng)
        depth = 2 if (len(ctx) == 2 and tab.cnt(2, ctx, w) > 0) else 1
        if depth == 2:
            sup = tab.src[2][tuple(ctx)][w]
        else:
            sup = tab.src[1].get((ctx[-1],), {}).get(w, [])
        R.rows.append(dict(word=w, table=tname, direction=direction, depth=depth, ctx=tuple(ctx),
                           support=list(sup), case=case, mix=mix))
        if tname == 'heard':
            R.borrowed += 1
        return w

    fwd = []
    ctx = (seed,) if seed is not None else (START,)
    while True:
        if len(fwd) >= maxlen:
            R.cut = True
            break
        w = do_step('fwd', ctx)
        if w is None:
            R.cut = True
            break
        if w == END:
            break
        fwd.append(w)
        ctx = (ctx[-1], w)
    bwd = []
    if seed is not None:
        R.rows.append(dict(word=seed, table='voice', direction='seed', depth=0, ctx=(),
                           support=list(voice.holds.get(seed, [])), case='seed', mix=0))
        f1 = fwd[0] if fwd else END
        ctx = (f1, seed)
        while True:
            if len(bwd) >= maxlen:
                R.cut = True
                break
            w = do_step('bwd', ctx)
            if w is None:
                R.cut = True
                break
            if w == START:
                break
            bwd.append(w)
            ctx = (ctx[-1], w)
    R.reply = bwd[::-1] + ([seed] if seed is not None else []) + fwd
    R.nb = len(bwd)
    return R


# ---------- minimum source switches ----------
def make_sources(*classes):
    """returns list of (lid, cls, seq) with seq = START..END"""
    out = []
    for ct in classes:
        for lid, ws in ct.lines:
            out.append(((ct.cls, lid), ct.cls, [START] + list(ws) + [END]))
    return out


class SrcIndex:
    def __init__(self, sources):
        self.sources = sources
        self.hold = defaultdict(set)
        for lid, cls, seq in sources:
            for p, s in enumerate(seq):
                self.hold[s].add((lid, p))
        self.starts = {(lid, 0) for lid, cls, seq in sources}
        self.wholes = {tuple(seq[1:-1]) for lid, cls, seq in sources}


def X_greedy(reply, idx, with_runs=False):
    """the left-to-right pass as printed; loop runs over y_1..y_n, END (START is already 'active')"""
    if not isinstance(idx, SrcIndex):
        idx = SrcIndex(idx)
    hold = idx.hold
    active = set(idx.starts)
    X = 0
    runs = []
    cur = [START]
    for s in list(reply) + [END]:
        cand = hold.get(s, ())
        nxt = {(l, p) for (l, p) in cand if (l, p - 1) in active}
        if not nxt:
            X += 1
            runs.append((cur, active))
            cur = []
            nxt = set(cand)
        active = nxt
        cur.append(s)
    runs.append((cur, active))
    return (X, runs) if with_runs else X


def X_greedy_rtl(reply, idx, with_runs=False):
    """mirror pass, right to left (also a minimum by the same argument); used to show cuts are not unique"""
    hold = idx.hold
    syms = [START] + list(reply) + [END]
    active = set(hold[END])
    X = 0
    runs = []
    cur = [END]
    for s in syms[-2::-1]:
        cand = hold.get(s, ())
        nxt = {(l, p) for (l, p) in cand if (l, p + 1) in active}
        if not nxt:
            X += 1
            runs.append((cur[::-1], active))
            cur = []
            nxt = set(cand)
        active = nxt
        cur.append(s)
    runs.append((cur[::-1], active))
    return (X, runs[::-1]) if with_runs else X


def X_brute_assign(reply, idx, cap=40000):
    """exhaustive: every assignment of a (line, position) to every symbol; switches = non-consecutive neighbours"""
    syms = [START] + list(reply) + [END]
    opts = [sorted(idx.hold.get(s, [])) for s in syms]
    size = 1
    for o in opts:
        size *= len(o)
    if size == 0:
        return None
    if size > cap:
        return 'skip'
    best = 10 ** 9
    for a in itertools.product(*opts):
        sw = 0
        for i in range(len(a) - 1):
            if a[i + 1][0] != a[i][0] or a[i + 1][1] != a[i][1] + 1:
                sw += 1
        if sw < best:
            best = sw
    return best


def X_brute_cuts(reply, idx):
    """exhaustive, second formulation: every subset of cut points; each piece must be a contiguous stretch of one line"""
    syms = tuple([START] + list(reply) + [END])
    if not hasattr(idx, 'subs'):
        subs = set()
        for lid, cls, seq in idx.sources:
            for i in range(len(seq)):
                for j in range(i + 1, len(seq) + 1):
                    subs.add(tuple(seq[i:j]))
        idx.subs = subs
    subs = idx.subs
    n = len(syms)
    best = None
    for mask in range(1 << (n - 1)):
        k = bin(mask).count('1')
        if best is not None and k >= best:
            continue
        ok = True
        st = 0
        for g in range(n - 1):
            if mask >> g & 1:
                if syms[st:g + 1] not in subs:
                    ok = False
                    break
                st = g + 1
        if ok and syms[st:] in subs:
            best = k
    return best


def exact_prob(reply, voice, heard, tau, beta, seed=None):
    """exact probability that a walk from seed (or START) yields reply (summed over positions of the seed)."""

    def fwd_prob(ctx, rest):
        p = 1.0
        for w in list(rest) + [END]:
            tot = step_dist(voice.fwd, heard.fwd, ctx, tau, beta)[0]
            if tot is None:
                return 0.0
            p *= tot.get(w, 0.0)
            ctx = (ctx[-1], w)
            if p == 0:
                return 0.0
        return p

    if seed is None:
        return fwd_prob((START,), reply)
    total = 0.0
    for j, w in enumerate(reply):
        if w != seed:
            continue
        pf = fwd_prob((seed,), reply[j + 1:])
        f1 = reply[j + 1] if j + 1 < len(reply) else END
        ctx = (f1, seed)
        pb = 1.0
        for b in list(reply[:j][::-1]) + [START]:
            tot = step_dist(voice.bwd, heard.bwd, ctx, tau, beta)[0]
            if tot is None:
                pb = 0.0
                break
            pb *= tot.get(b, 0.0)
            ctx = (ctx[-1], b)
        total += pf * pb
    return total
