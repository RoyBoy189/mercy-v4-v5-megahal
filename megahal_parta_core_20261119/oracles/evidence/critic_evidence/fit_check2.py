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
def run(N, last):
    t0 = time.time()
    trig = defaultdict(lambda: defaultdict(float)); raw = defaultdict(lambda: defaultdict(float))
    df = Counter(); uni = Counter(); nl = 0
    for _, _, c, r in train_all[:N]:
        c = tok(c); r = tok(r)
        if not c or not r: continue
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
    def pt_of(ws, z, v):
        return sum((a / z) * trig[u].get(v, 0.0) / rowtot[u] for u, a in ws) if z > 0 else 0.0
    def S(ws, z, reply, cset, dd):
        s = 0.0; n = 0
        for v in reply:
            if dd and v in cset: continue
            s += math.log(1 - MU + MU * pt_of(ws, z, v) / p0(v)); n += 1
        return s / n if n else math.log(1 - MU)
    def fit(ctx, reply, cset, dd):   # cos(p(b), b(y)) up to the |p(b)| factor, which is the same for both replies
        b = Counter(v for v in reply if not (dd and v in cset))
        num = 0.0
        for v, k in b.items():
            gv = idf(v)
            num += k * gv * gv * sum(idf(w) * raw[w].get(v, 0.0) for w in ctx if w in raw)
        nb = math.sqrt(sum((idf(v) * k) ** 2 for v, k in b.items()))
        return num / nb if nb > 0 else 0.0
    def overlap(cset, reply):
        return sum(idf(v) for v in set(reply) if v in cset) / (len(set(reply)) or 1)
    res = defaultdict(list)
    for i, (_, _, c, r) in enumerate(held):
        cset = set(c)
        ws = [(u, idf(u)) for u in c if u in trig]; z = sum(a for _, a in ws)
        for dd in (False, True):
            res[f"conservative S (P_2 replaced by unigram P_0), shared words dropped={dd}"].append((S(ws, z, r, cset, dd), S(ws, z, neg[i], cset, dd)))
            res[f"memory fit (exact vectors, no random projection), shared words dropped={dd}"].append((fit(c, r, cset, dd), fit(c, neg[i], cset, dd)))
        res["idf word-overlap baseline"].append((overlap(cset, r), overlap(cset, neg[i])))
        res["shorter-reply baseline"].append((-len(r), -len(neg[i])))
    print(f"--- train rows {N} (test pairs {len(held)}: emp {len(by_c['empatheticdialogues'])}, persona {len(by_c['personachat'])}) [{time.time()-t0:.0f}s]")
    for k, v in res.items(): print(f"  AUC {k}: {auc(v)}")
    if last:
        top30 = {w for w, _ in uni.most_common(30)}; ms = []
        for n_, (_, _, c, r) in enumerate(held[:60]):
            ws = [(u, idf(u)) for u in c if u in trig]; z = sum(a for _, a in ws)
            if z <= 0: continue
            d = defaultdict(float)
            for u, a in ws:
                t = rowtot[u]
                for v, cnt in trig[u].items(): d[v] += (a / z) * cnt / t
            ms.append(sum(p for w, p in d.items() if w in top30))
            if n_ < 4:
                print("  CTX:", " ".join(c)[:80]); print("    top P_T:", " ".join(f"{w}:{p:.3f}" for w, p in sorted(d.items(), key=lambda kv: -kv[1])[:10]))
        print("  mean P_T mass on the 30 most frequent reply tokens:", round(sum(ms) / len(ms), 3), "| their unigram share:", round(sum(uni[w] for w in top30) / tot, 3))
        # S(r) arithmetic: same P_T, different P_2
        for p2 in (0.5, 0.05, 0.001):
            print(f"  S term with P_T=0.01, P_2={p2}: {math.log(1 - MU + MU * 0.01 / p2):+.3f}")
SIZES = [int(x) for x in sys.argv[2:]]
for N in SIZES: run(N, N == SIZES[-1])
