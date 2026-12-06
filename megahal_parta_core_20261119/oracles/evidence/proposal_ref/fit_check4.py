"""Pool check of the revised document's section 4.3-4.5 formulas, exactly as written.
Exploratory, one split (seed 20261115, same held-out pairs as fit_check3.py), read-only.
usage: fit_check4.py POOL TOKMODE N [N ...]      TOKMODE = words | punct"""
import json, re, random, sys, math, time
from collections import Counter, defaultdict
POOL, TOKMODE = sys.argv[1], sys.argv[2]
TOK_P = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?|[^\sA-Za-z0-9]")
def tok_punct(s): return [t.lower() for t in TOK_P.findall(s)]
def tok_words(s):
    out, cur = [], []
    for ch in s:
        if ch.isalnum(): cur.append(ch)
        elif cur: out.append("".join(cur).lower()); cur = []
    if cur: out.append("".join(cur).lower())
    return out
tok = tok_punct if TOKMODE == "punct" else tok_words
rows = []
with open(POOL, encoding="utf-8") as f:
    for line in f:
        r = json.loads(line); rows.append((r["corpus"], r["dialogue_id"], r["context"], r["response"]))
rng = random.Random(20261115)
dids = sorted({(c, d) for c, d, _, _ in rows}); rng.shuffle(dids)
held_d = set(dids[:1500])
held_all = [r for r in rows if (r[0], r[1]) in held_d]
train_all = [r for r in rows if (r[0], r[1]) not in held_d]
rng.shuffle(held_all)
held = [(c, d, tok(x), tok(y)) for c, d, x, y in held_all[:1000]]
held = [r for r in held if r[2] and r[3]]
extra = [(c, d, tok(x), tok(y)) for c, d, x, y in held_all[1000:]]
extra = [r for r in extra if r[2] and r[3]]
rng.shuffle(train_all)
by_c = defaultdict(list)
for i, r in enumerate(held): by_c[r[0]].append(i)
neg = []
for i, r in enumerate(held):
    j = i
    while j == i: j = rng.choice(by_c[r[0]])
    neg.append(held[j][3])
# 1-of-20 menus: true reply + 19 random held-out replies from other dialogues, same corpus
rr = random.Random(7); pool_neg = held + extra
by_corp = defaultdict(list)
for j, r in enumerate(pool_neg): by_corp[r[0]].append(j)
menus = []
for i, (corp, did, c, r) in enumerate(held):
    cands = [j for j in by_corp[corp] if pool_neg[j][1] != did]
    menus.append([r] + [pool_neg[j][3] for j in rr.sample(cands, 19)])
def win(sc): return sum(1.0 if a > b else 0.5 if a == b else 0.0 for a, b in sc) / len(sc)
def auroc(pos, negs):
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in negs]); n = len(allv); ranks = [0.0] * n; i = 0
    while i < n:
        j = i
        while j + 1 < n and allv[j + 1][0] == allv[i][0]: j += 1
        for k in range(i, j + 1): ranks[k] = (i + j) / 2.0 + 1
        i = j + 1
    rp = sum(rk for rk, (_, lab) in zip(ranks, allv) if lab == 1)
    return (rp - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(negs))
def credit(scores):
    m = max(scores); return (1.0 / scores.count(m)) if scores[0] == m else 0.0
MU = 0.3
def run(N):
    t0 = time.time()
    T = defaultdict(lambda: defaultdict(float)); cnt = defaultdict(Counter); df = Counter(); col = defaultdict(float); nl = 0
    for _, _, c, r in train_all[:N]:
        c = tok(c); r = tok(r)
        if not c or not r: continue
        for L in (c, r): nl += 1; df.update(set(L))
        w = 1.0 / (len(c) * len(r))
        for v in r: col[v] += 1.0 / len(r)
        rs = set(r)
        for u in set(c):
            cu = cnt[u]
            for v in rs: cu[v] += 1
        for u in c:
            tu = T[u]
            for v in r: tu[v] += w
    VR = len(col); ttot = sum(col.values())
    row = {u: sum(d.values()) for u, d in T.items()}
    idf = lambda u: math.log((nl + 1) / (df.get(u, 0) + 1))
    Pr = lambda v: (col.get(v, 0.0) + 1.0 / (VR + 1)) / (ttot + 1.0)
    def alpha(b):
        if not b: return None
        z = sum(idf(u) for u in b)
        return [(u, idf(u) / z) for u in b] if z > 0 else [(u, 1.0 / len(b)) for u in b]
    def L_kappa(al, v, kappa):
        if al is None: return 1.0
        pv = Pr(v); return sum(a * (T[u].get(v, 0.0) + kappa * pv) / ((row[u] + kappa) * pv) if u in row else a for u, a in al)
    def L_lam(al, v, lam):
        if al is None: return 1.0
        pv = Pr(v); return sum(a * (T[u].get(v, 0.0) + lam) / (row[u] * pv + lam) if u in row else a for u, a in al)
    def S(Lf, al, bset, y, mask):
        ys = [v for v in y if not (mask and v in bset)]
        if not ys: return math.log(1 - MU)
        return sum(math.log(1 - MU + MU * Lf(al, v)) for v in ys) / len(ys)
    def overlap(al, bset, y, mask=None):
        ys = set(y); return sum(idf(v) for v in ys if v in bset) / (len(ys) or 1)
    arms = {"word overlap": None}
    for k in (0.5, 2.0, 8.0): arms[f"kappa form k={k}"] = (lambda al, v, k=k: L_kappa(al, v, k))
    for lam in (0.005, 0.02, 0.08): arms[f"lambda form lam={lam}"] = (lambda al, v, lam=lam: L_lam(al, v, lam))
    print(f"=== tokens={TOKMODE} train rows {N}: lines {nl}, T total {ttot:.1f}, reply types {VR}, test pairs {len(held)} [{time.time()-t0:.0f}s]")
    print(f"{'arm':28s} {'win un':>7s} {'win mk':>7s} {'auroc un':>9s} {'auroc mk':>9s} {'r@1 un':>7s} {'r@1 mk':>7s}")
    for name, Lf in arms.items():
        out = []
        for mask in (False, True):
            if Lf is None and mask: out.append((float('nan'),) * 3); continue
            f = (lambda al, bs, y: overlap(al, bs, y)) if Lf is None else (lambda al, bs, y, mask=mask: S(Lf, al, bs, y, mask))
            pairs = []; r1 = 0.0
            for i, (_, _, c, r) in enumerate(held):
                al = alpha(c); bs = set(c)
                pairs.append((f(al, bs, r), f(al, bs, neg[i])))
                r1 += credit([f(al, bs, y) for y in menus[i]])
            out.append((win(pairs), auroc([a for a, _ in pairs], [b for _, b in pairs]), r1 / len(held)))
        (wu, au, ru), (wm, am, rm) = out
        print(f"{name:28s} {wu:7.3f} {wm:7.3f} {au:9.3f} {am:9.3f} {ru:7.3f} {rm:7.3f}")
    # seeds: drawn in proportion to max(L-1, 0) over reply words that have co-occurred with a cue word; b's own words excluded
    print("seed draw (150 cues x 50 draws): share of drawn seeds whose best cue-word co-occurrence is one exchange; same for the top-lift seed")
    for name, Lf in arms.items():
        if Lf is None: continue
        rs = random.Random(11); ev1 = []; top1 = []
        for _, _, c, r in held[:150]:
            al = alpha(c); bs = set(c); cand = set()
            for u in bs:
                if u in T: cand.update(T[u].keys())
            w = {}
            for v in cand:
                if v in bs: continue
                L = Lf(al, v)
                if L > 1.0: w[v] = L - 1.0
            if not w: continue
            vs = sorted(w); draw = rs.choices(vs, weights=[w[v] for v in vs], k=50)
            ev = lambda v: max((cnt[u].get(v, 0) for u in bs if u in cnt), default=0)
            ev1.append(sum(1 for v in draw if ev(v) <= 1) / 50.0)
            top = max(vs, key=lambda v: w[v]); top1.append(1.0 if ev(top) <= 1 else 0.0)
        print(f"  {name:28s} drawn {sum(ev1)/len(ev1):.2f}   top {sum(top1)/len(top1):.2f}   (cues with any seed: {len(ev1)})")
    print(f"  [{time.time()-t0:.0f}s]")
for N in [int(x) for x in sys.argv[3:]]: run(N)
