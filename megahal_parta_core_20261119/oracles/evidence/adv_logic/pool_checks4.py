"""Adversarial checks of the proposal's section 4.3-4.5 and 6.2 on the pool.  Exploratory, one split, read-only.
Same split as proposal_ref/fit_check3.py (seed 20261115) so numbers are comparable to the document's table."""
import json, re, random, sys, math, time
from collections import Counter, defaultdict

POOL = sys.argv[1]
N = int(sys.argv[2])
TOKMODE = sys.argv[3]            # "punct" = fit_check3's tokens (punctuation kept); "words" = alnum runs only (doc 3.2)
TOK_P = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?|[^\sA-Za-z0-9]")
def tok_punct(s): return [t.lower() for t in TOK_P.findall(s)]
def tok_words(s):                # megahal/segment.py: a word is a run of isalnum characters; case-folded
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

def auc(sc):
    w = sum(1.0 if a > b else 0.5 if a == b else 0.0 for a, b in sc); return round(w / len(sc), 3)
def spearman(xs, ys):
    def rank(v):
        o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
            for k in range(i, j + 1): r[o[k]] = (i + j) / 2.0
            i = j + 1
        return r
    rx, ry = rank(xs), rank(ys); n = len(xs); mx = sum(rx) / n; my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return round(num / den, 3) if den else float("nan")

MU = 0.3
t0 = time.time()
trig = defaultdict(lambda: defaultdict(float)); cnt = defaultdict(Counter)
df = Counter(); uni = Counter(); col = defaultdict(float); nl = 0; nex = 0
for _, _, c, r in train_all[:N]:
    c = tok(c); r = tok(r)
    if not c or not r: continue
    nex += 1
    for L in (c, r):
        nl += 1; df.update(set(L))
    uni.update(r)
    w = 1.0 / (len(c) * len(r))
    for v in r: col[v] += 1.0 / len(r)
    rs = set(r)
    for u in set(c):
        cu = cnt[u]
        for v in rs: cu[v] += 1          # number of exchanges in which u (cue) and v (reply) co-occur
    for u in c:
        tu = trig[u]
        for v in r: tu[v] += w
Vs = len(uni) + 1; tot = sum(uni.values()); VR = len(col); ttot = sum(col.values())
idf = lambda u: math.log((nl + 1) / (df.get(u, 0) + 1))
p0_script = lambda v: (uni.get(v, 0) + 1.0 / Vs) / (tot + 1.0)            # fit_check3.py
p0_doc = lambda v: (col.get(v, 0.0) + 1.0 / VR) / (ttot + 1.0)            # document section 4.3
rowtot = {u: sum(d.values()) for u, d in trig.items()}
print(f"=== tokens={TOKMODE} train rows {N} exchanges {nex} T total {ttot:.1f} reply types {VR} test pairs {len(held)} [{time.time()-t0:.0f}s]")

def S_orig(c, reply, cset, dd, p0):
    ws = [(u, idf(u)) for u in c if u in trig]; z = sum(a for _, a in ws); s = 0.0; n = 0
    for v in reply:
        if dd and v in cset: continue
        pt = sum((a / z) * trig[u].get(v, 0.0) / rowtot[u] for u, a in ws) if z > 0 else 0.0
        s += math.log(1 - MU + MU * pt / p0(v)); n += 1
    return s / n if n else math.log(1 - MU)
def lift(c, v, kappa, p0):
    z = sum(idf(u) for u in c)
    if z <= 0: return 1.0
    pv = p0(v); L = 0.0
    for u in c:
        ru = rowtot.get(u, 0.0)
        tv = trig[u].get(v, 0.0) if ru else 0.0
        L += idf(u) / z * ((tv + kappa * pv) / (ru + kappa)) / pv
    return L
def S_shr(c, reply, cset, dd, kappa, p0):
    s = 0.0; n = 0
    for v in reply:
        if dd and v in cset: continue
        s += math.log(1 - MU + MU * lift(c, v, kappa, p0)); n += 1
    return s / n if n else 0.0
def overlap(cset, reply):
    return sum(idf(v) for v in set(reply) if v in cset) / (len(set(reply)) or 1)


def lift_d(c, v, lam):
    z = sum(idf(u) for u in c)
    if z <= 0: return 1.0
    pv = p0_doc(v); L = 0.0
    for u in c:
        ru = rowtot.get(u, 0.0); tv = trig[u].get(v, 0.0) if ru else 0.0
        L += idf(u) / z * (tv + lam) / (ru * pv + lam)
    return L
def S_d(c, reply, cset, dd, lam):
    s = 0.0; n = 0
    for v in reply:
        if dd and v in cset: continue
        s += math.log(1 - MU + MU * lift_d(c, v, lam)); n += 1
    return s / n if n else 0.0
def credit(scores):
    m = max(scores); return (1.0 / scores.count(m)) if scores[0] == m else 0.0
pool_neg = held + extra
rr = random.Random(7)
menus = []
for i, (_, _, c, r) in enumerate(held):
    others = [j for j in rr.sample(range(len(pool_neg)), 25) if j != i][:19]
    menus.append([r] + [pool_neg[j][3] for j in others])
def report(name, Sf, liftf):
    a_m = auc([(Sf(c, r, set(c), True), Sf(c, neg[i], set(c), True)) for i, (_, _, c, r) in enumerate(held)])
    a_u = auc([(Sf(c, r, set(c), False), Sf(c, neg[i], set(c), False)) for i, (_, _, c, r) in enumerate(held)])
    r1 = sum(credit([Sf(c, y, set(c), True) for y in menus[i]]) for i, (_, _, c, r) in enumerate(held)) / len(held)
    rs = random.Random(11); ev1 = []; top1 = []
    for _, _, c, r in held[:150]:
        cset = set(c); cand = set()
        for u in cset:
            if u in trig: cand.update(trig[u].keys())
        w = {}
        for v in cand:
            L = liftf(c, v)
            if L > 1.0: w[v] = L - 1.0
        if not w: continue
        vs = list(w); draw = rs.choices(vs, weights=[w[v] for v in vs], k=50)
        evs = [max((cnt[u].get(v, 0) for u in cset if u in cnt), default=0) for v in draw]
        ev1.append(sum(1 for e in evs if e <= 1) / 50.0)
        best = max(draw, key=lambda v: w[v]); top1.append(1.0 if max((cnt[u].get(best, 0) for u in cset if u in cnt), default=0) <= 1 else 0.0)
    print(f"{name}: AUC masked {a_m} unmasked {a_u}; recall@1 of 20 masked (random negatives) {r1:.3f}; drawn seeds resting on <=1 exchange {sum(ev1)/len(ev1):.3f}; top-lift drawn seed on <=1 exchange {sum(top1)/len(top1):.3f}")
report("document 4.4, kappa=2", lambda c, y, cs, dd: S_shr(c, y, cs, dd, 2.0, p0_doc), lambda c, v: lift(c, v, 2.0, p0_doc))
for lam in (0.02, 0.1, 0.5):
    report(f"damped lift (T[u,v]+lam)/(T[u,.]*P0(v)+lam), lam={lam}", lambda c, y, cs, dd, lam=lam: S_d(c, y, cs, dd, lam), lambda c, v, lam=lam: lift_d(c, v, lam))
r1o = sum(credit([overlap(set(c), y) for y in menus[i]]) for i, (_, _, c, r) in enumerate(held)) / len(held)
print("idf word overlap recall@1 on the same menus:", round(r1o, 3))
