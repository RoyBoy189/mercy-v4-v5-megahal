import json, re, random, sys, math
from collections import Counter, defaultdict
POOL = sys.argv[1]
TOK = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?|[^\sA-Za-z0-9]")
def tok(s): return [t.lower() for t in TOK.findall(s)]
rows = []
with open(POOL, encoding="utf-8") as f:
    for line in f:
        r = json.loads(line); rows.append((r["corpus"], r["dialogue_id"], tok(r["context"]), tok(r["response"])))
rng = random.Random(20261115)
dids = sorted({(c, d) for c, d, _, _ in rows}); rng.shuffle(dids)
held_d = set(dids[:1500])
held = [r for r in rows if (r[0], r[1]) in held_d and r[2] and r[3]]
train_all = [r for r in rows if (r[0], r[1]) not in held_d and r[2] and r[3]]
rng.shuffle(held); held = held[:2000]; rng.shuffle(train_all)
# negatives: reply of another held row, same corpus
by_c = defaultdict(list)
for i, r in enumerate(held): by_c[r[0]].append(i)
neg = []
for i, r in enumerate(held):
    j = i
    while j == i: j = rng.choice(by_c[r[0]])
    neg.append(held[j][3])
def auc(sc):
    out = {}
    for c in list(by_c) + ["all"]:
        idx = by_c[c] if c != "all" else range(len(held))
        w = 0.0; n = 0
        for i in idx:
            a, b = sc[i]
            w += 1.0 if a > b else 0.5 if a == b else 0.0; n += 1
        out[c[:5]] = round(w / n, 3)
    return out
MU = 0.3
def run(N):
    train = train_all[:N]
    trig = defaultdict(lambda: defaultdict(float)); raw = defaultdict(lambda: defaultdict(float))
    df = Counter(); uni = Counter(); nl = 0
    for _, _, c, r in train:
        for L in (c, r):
            nl += 1; df.update(set(L))
        uni.update(r)
        w = 1.0 / (len(c) * len(r))
        for u in c:
            tu = trig[u]; ru = raw[u]
            for v in r:
                tu[v] += w; ru[v] += 1.0
    V = len(uni) + 1; tot = sum(uni.values())
    idf = lambda u: math.log((nl + 1) / (df.get(u, 0) + 1))
    p0 = lambda v: (uni.get(v, 0) + 1.0 / V) / (tot + 1.0)
    rowtot = {u: sum(d.values()) for u, d in trig.items()}
    def PT(ctx, drop_diag):
        ws = [(u, idf(u)) for u in ctx if u in trig]
        z = sum(a for _, a in ws)
        d = defaultdict(float)
        if z <= 0: return d
        for u, a in ws:
            t = rowtot[u]
            for v, cnt in trig[u].items():
                if drop_diag and v in cset: continue
                d[v] += (a / z) * cnt / t
        return d
    def S(pt, reply, drop_diag):
        s = 0.0; n = 0
        for v in reply:
            if drop_diag and v in cset: continue
            s += math.log(1 - MU + MU * pt.get(v, 0.0) / p0(v)); n += 1
        return s / n if n else math.log(1 - MU)
    def fitvec(ctx, drop_diag):
        d = defaultdict(float)
        for w in ctx:
            if w not in raw: continue
            g = idf(w)
            for u, cnt in raw[w].items():
                if drop_diag and u in cset: continue
                d[u] += g * cnt * idf(u)
        return d
    def cosfit(pv, reply, drop_diag):
        b = Counter(v for v in reply if not (drop_diag and v in cset))
        num = sum(pv.get(v, 0.0) * idf(v) * k for v, k in b.items())
        nb = math.sqrt(sum((idf(v) * k) ** 2 for v, k in b.items()))
        np_ = math.sqrt(sum(x * x for x in pv.values()))
        return num / (nb * np_) if nb > 0 and np_ > 0 else 0.0
    def overlap(ctx, reply):
        cs = set(ctx)
        return sum(idf(v) for v in set(reply) if v in cs) / (len(set(reply)) or 1)
    res = defaultdict(list); tops = []
    global cset
    for i, (_, _, c, r) in enumerate(held):
        cset = set(c)
        for dd in (False, True):
            pt = PT(c, dd)
            res[f"S_condprob diag_dropped={dd}"].append((S(pt, r, dd), S(pt, neg[i], dd)))
            pv = fitvec(c, dd)
            res[f"fit_cos(exact, no projection) diag_dropped={dd}"].append((cosfit(pv, r, dd), cosfit(pv, neg[i], dd)))
            if not dd and i < 6:
                tops.append((" ".join(c)[:70], sorted(pt.items(), key=lambda kv: -kv[1])[:10]))
        res["idf word-overlap baseline"].append((overlap(c, r), overlap(c, neg[i])))
        res["reply shorter baseline"].append((-len(r), -len(neg[i])))
    print(f"--- train rows {N}  (test {len(held)}; emp {len(by_c['empatheticdialogues'])}, persona {len(by_c['personachat'])})")
    for k, v in res.items(): print(f"  AUC {k}: {auc(v)}")
    if N == SIZES[-1]:
        for c, t in tops:
            print("  CTX:", c); print("    top P_T:", " ".join(f"{w}:{p:.3f}" for w, p in t))
        # share of P_T mass on 30 most frequent reply words
        top30 = {w for w, _ in uni.most_common(30)}
        ms = []
        for _, _, c, r in held[:300]:
            cset = set(c); pt = PT(c, False); z = sum(pt.values())
            if z > 0: ms.append(sum(p for w, p in pt.items() if w in top30) / z)
        print("  mean share of P_T mass on the 30 most frequent reply tokens:", round(sum(ms) / len(ms), 3), "; unigram share of those 30:", round(sum(uni[w] for w in top30) / tot, 3))
SIZES = [int(x) for x in sys.argv[2:]]
for N in SIZES: run(N)
