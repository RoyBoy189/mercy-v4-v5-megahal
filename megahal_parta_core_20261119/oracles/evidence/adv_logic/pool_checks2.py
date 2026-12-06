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


# seeds helper (section 4.5)
def seeds(c, kappa=2.0):
    cand = set()
    for u in set(c):
        if u in trig: cand.update(trig[u].keys())
    w = {}
    for v in cand:
        L = lift(c, v, kappa, p0_doc)
        if L > 1.0: w[v] = L - 1.0
    return w
rr = random.Random(11)
for kappa in (2.0, 8.0):
    sh = []; ev1 = []; top_ev1 = []; top_cnt = []
    for _, _, c, r in held[:150]:
        w = seeds(c, kappa); z = sum(w.values())
        if z <= 0: continue
        cset = set(c)
        sh.append(sum(x for v, x in w.items() if uni.get(v, 0) <= 2) / z)
        vs = list(w.keys()); ws = [w[v] for v in vs]
        draw = rr.choices(vs, weights=ws, k=50)
        evs = [max((cnt[u].get(v, 0) for u in cset if u in cnt), default=0) for v in draw]
        ev1.append(sum(1 for e in evs if e <= 1) / 50.0)
        best = max(draw, key=lambda v: w[v])
        top_ev1.append(1.0 if max((cnt[u].get(best, 0) for u in cset if u in cnt), default=0) <= 1 else 0.0)
        top_cnt.append(uni.get(best, 0))
    n = len(sh); top_cnt.sort()
    print(f"kappa={kappa}: seed mass on words seen <=2 times in replies {sum(sh)/n:.3f}; of 50 drawn seeds, share co-occurring with a cue word in <=1 training exchange {sum(ev1)/n:.3f}; highest-lift drawn seed rests on <=1 exchange in {sum(top_ev1)/n:.3f} of cues; median reply count of that seed {top_cnt[n//2]}")

# recall@1 with paired bootstrap
pool_neg = held + extra
inv = defaultdict(set); invc = defaultdict(set)
for j, (_, _, c2, r2) in enumerate(pool_neg):
    for v in set(r2): inv[v].add(j)
    for v in set(c2): invc[v].add(j)
def credit(scores):
    m = max(scores); return (1.0 / scores.count(m)) if scores[0] == m else 0.0
rr = random.Random(7)
names = ("A", "B", "C"); reads = ("overlap", "S_masked", "S_unmasked", "random", "anti_overlap")
rec = {a: {k: [] for k in reads} for a in names}
for i, (_, _, c, r) in enumerate(held):
    cset = set(c); rkey = " ".join(r)
    cand = set()
    for v in cset: cand |= inv.get(v, set())
    scA = sorted(((overlap(cset, pool_neg[j][3]), j) for j in cand if j != i and " ".join(pool_neg[j][3]) != rkey), reverse=True)[:19]
    cand = set()
    for v in cset: cand |= invc.get(v, set())
    scB = sorted(((sum(idf(v) for v in cset & set(pool_neg[j][2])), j) for j in cand if j != i and " ".join(pool_neg[j][3]) != rkey), reverse=True)[:19]
    if len(scA) < 19 or len(scB) < 19: continue
    others = [j for j in rr.sample(range(len(pool_neg)), 25) if j != i][:19]
    for a, negs in (("A", [j for _, j in scA]), ("B", [j for _, j in scB]), ("C", others)):
        ys = [r] + [pool_neg[j][3] for j in negs]
        rec[a]["overlap"].append(credit([overlap(cset, y) for y in ys]))
        rec[a]["S_masked"].append(credit([S_shr(c, y, cset, True, 2.0, p0_doc) for y in ys]))
        rec[a]["S_unmasked"].append(credit([S_shr(c, y, cset, False, 2.0, p0_doc) for y in ys]))
        rec[a]["random"].append(credit([rr.random() for _ in ys]))
        rec[a]["anti_overlap"].append(credit([-overlap(cset, y) for y in ys]))
bs = random.Random(3)
def ci(x, y):
    n = len(x); d = [a - b for a, b in zip(x, y)]; ms = []
    for _ in range(2000):
        ms.append(sum(d[bs.randrange(n)] for _ in range(n)) / n)
    ms.sort(); return round(sum(d) / n, 3), round(ms[50], 3), round(ms[1949], 3)
for a in names:
    n = len(rec[a]["overlap"])
    print(f"negatives {a}, {n} cues: " + "  ".join(f"{k} {sum(v)/n:.3f}" for k, v in rec[a].items()))
    for k in ("S_masked", "random", "anti_overlap"):
        print(f"    {k} minus overlap, paired bootstrap (by pair, 2000 draws) mean, 2.5%, 97.5%: {ci(rec[a][k], rec[a]['overlap'])}")
