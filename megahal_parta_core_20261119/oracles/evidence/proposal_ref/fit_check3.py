"""Reproduce critic_evidence/fit_check2.py's split and S reading; add the shrunk-row variant.  Exploratory, one split."""
import json, re, random, sys, math, time
from collections import Counter, defaultdict
POOL = sys.argv[1]
TOK = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?|[^\sA-Za-z0-9]")
def tok(s): return [t.lower() for t in TOK.findall(s)]
rows = []
with open(POOL, encoding="utf-8") as f:
    for line in f:
        r = json.loads(line); rows.append((r["corpus"], r["dialogue_id"], r["context"], r["response"]))
rng = random.Random(20261115)
dids = sorted({(c, d) for c, d, _, _ in rows}); rng.shuffle(dids)
held_d = set(dids[:1500])
held = [r for r in rows if (r[0], r[1]) in held_d]
train_all = [r for r in rows if (r[0], r[1]) not in held_d]
rng.shuffle(held); held = [(c, d, tok(x), tok(y)) for c, d, x, y in held[:1000]]
held = [r for r in held if r[2] and r[3]]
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
MU = 0.3
def run(N):
    t0 = time.time()
    trig = defaultdict(lambda: defaultdict(float)); df = Counter(); uni = Counter(); nl = 0
    for _, _, c, r in train_all[:N]:
        c = tok(c); r = tok(r)
        if not c or not r: continue
        for L in (c, r):
            nl += 1; df.update(set(L))
        uni.update(r)
        w = 1.0 / (len(c) * len(r))
        for u in c:
            tu = trig[u]
            for v in r: tu[v] += w
    V = len(uni) + 1; tot = sum(uni.values())
    idf = lambda u: math.log((nl + 1) / (df.get(u, 0) + 1))
    p0 = lambda v: (uni.get(v, 0) + 1.0 / V) / (tot + 1.0)
    rowtot = {u: sum(d.values()) for u, d in trig.items()}
    def S_orig(c, reply, cset, dd):          # fit_check2: known cue words only, no shrinkage
        ws = [(u, idf(u)) for u in c if u in trig]; z = sum(a for _, a in ws); s = 0.0; n = 0
        for v in reply:
            if dd and v in cset: continue
            pt = sum((a / z) * trig[u].get(v, 0.0) / rowtot[u] for u, a in ws) if z > 0 else 0.0
            s += math.log(1 - MU + MU * pt / p0(v)); n += 1
        return s / n if n else math.log(1 - MU)
    def S_shr(c, reply, cset, dd, kappa):    # proposal: all cue words, row shrunk toward P0, empty -> 0
        z = sum(idf(u) for u in c); s = 0.0; n = 0
        if z <= 0: return 0.0
        for v in reply:
            if dd and v in cset: continue
            pv = p0(v); L = 0.0
            for u in c:
                ru = rowtot.get(u, 0.0)
                tv = trig[u].get(v, 0.0) if ru else 0.0
                L += idf(u) / z * ((tv + kappa * pv) / (ru + kappa)) / pv
            s += math.log(1 - MU + MU * L); n += 1
        return s / n if n else 0.0
    def overlap(cset, reply):
        return sum(idf(v) for v in set(reply) if v in cset) / (len(set(reply)) or 1)
    res = defaultdict(list)
    for i, (_, _, c, r) in enumerate(held):
        cset = set(c)
        for dd in (False, True):
            res[f"S original, masked={dd}"].append((S_orig(c, r, cset, dd), S_orig(c, neg[i], cset, dd)))
            for k in (0.5, 2.0, 8.0):
                res[f"S shrunk kappa={k}, masked={dd}"].append((S_shr(c, r, cset, dd, k), S_shr(c, neg[i], cset, dd, k)))
        res["idf word overlap"].append((overlap(cset, r), overlap(cset, neg[i])))
    print(f"--- train rows {N}, test pairs {len(held)} [{time.time()-t0:.0f}s]")
    for k, v in res.items(): print(f"  AUC {k}: {auc(v)}")
for N in [int(x) for x in sys.argv[2:]]: run(N)
