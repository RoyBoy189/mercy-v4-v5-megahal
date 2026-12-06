"""Checker: section 6.2 negative set 2 ("the replies to the 19 held-out cues most similar to this cue by BM25, cue to cue")
tried on the same exploratory split as fit_check4.py, train 40000. Exploratory, one split; only to see how the rule behaves."""
import json, random, sys, math
from collections import Counter, defaultdict
POOL = sys.argv[1]; N = int(sys.argv[2])
def tok(s):
    out, cur = [], []
    for ch in s:
        if ch.isalnum(): cur.append(ch)
        elif cur: out.append("".join(cur).lower()); cur = []
    if cur: out.append("".join(cur).lower())
    return out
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
held = [(c, d, tok(x), tok(y)) for c, d, x, y in held_all[:1000]]; held = [r for r in held if r[2] and r[3]]
extra = [(c, d, tok(x), tok(y)) for c, d, x, y in held_all[1000:]]; extra = [r for r in extra if r[2] and r[3]]
rng.shuffle(train_all)
pool_neg = held + extra
print("held-out rows available as negatives:", len(pool_neg))
# set 1 (random) exactly as fit_check4
rr = random.Random(7); by_corp = defaultdict(list)
for j, r in enumerate(pool_neg): by_corp[r[0]].append(j)
menus1 = []
for i, (corp, did, c, r) in enumerate(held):
    cands = [j for j in by_corp[corp] if pool_neg[j][1] != did]
    menus1.append([pool_neg[j] for j in rr.sample(cands, 19)])
# set 2: BM25 cue-to-cue, per corpus, other dialogues
menus2 = []; ident_cue = 0; any_ident = 0; same_reply = 0
for corp, idxs in by_corp.items():
    docs = {j: pool_neg[j][2] for j in idxs}; Nx = len(docs); avg = sum(len(d) for d in docs.values()) / Nx
    dfx = Counter(); inv = defaultdict(list)
    for j, d in docs.items():
        for t, f in Counter(d).items(): dfx[t] += 1; inv[t].append((j, f))
    globals().setdefault("STORE", {})[corp] = (docs, Nx, avg, dfx, inv)
for i, (corp, did, c, r) in enumerate(held):
    docs, Nx, avg, dfx, inv = STORE[corp]; sc = defaultdict(float)
    for t in set(c):
        if t not in dfx: continue
        idf = math.log(1 + (Nx - dfx[t] + 0.5) / (dfx[t] + 0.5))
        for j, f in inv[t]:
            if pool_neg[j][1] == did: continue
            sc[j] += idf * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * len(docs[j]) / avg))
    top = sorted(sc, key=lambda j: (-sc[j], j))[:19]
    if len(top) < 19:
        rest = [j for j in by_corp[corp] if pool_neg[j][1] != did and j not in sc]; top += rest[:19 - len(top)]
    menus2.append([pool_neg[j] for j in top])
    k = sum(1 for j in top if pool_neg[j][2] == c); ident_cue += k; any_ident += (k > 0)
    same_reply += any(pool_neg[j][3] == r for j in top)
print(f"set 2: negatives whose cue is word-for-word the test cue: {ident_cue} of {19*len(held)}; test cues with at least one such negative: {any_ident} of {len(held)}; "
      f"menus where a negative reply is word-for-word the true reply: {same_reply}")
# train
T = defaultdict(lambda: defaultdict(float)); df = Counter(); col = defaultdict(float); nl = 0
for _, _, c, r in train_all[:N]:
    c = tok(c); r = tok(r)
    if not c or not r: continue
    for L in (c, r): nl += 1; df.update(set(L))
    w = 1.0 / (len(c) * len(r))
    for v in r: col[v] += 1.0 / len(r)
    for u in c:
        tu = T[u]
        for v in r: tu[v] += w
VR = len(col); ttot = sum(col.values()); row = {u: sum(d.values()) for u, d in T.items()}
idf = lambda u: math.log((nl + 1) / (df.get(u, 0) + 1))
Pr = lambda v: (col.get(v, 0.0) + 1.0 / (VR + 1)) / (ttot + 1.0)
MU, LAM = 0.3, 0.02
def alpha(b):
    z = sum(idf(u) for u in b); return [(u, idf(u) / z) for u in b] if z > 0 else [(u, 1.0 / len(b)) for u in b]
def Lf(al, v):
    pv = Pr(v); return sum(a * (T[u].get(v, 0.0) + LAM) / (row[u] * pv + LAM) if u in row else a for u, a in al)
def S(al, bs, y, mask):
    ys = [v for v in y if not (mask and v in bs)]
    if not ys: return math.log(1 - MU)
    return sum(math.log(1 - MU + MU * Lf(al, v)) for v in ys) / len(ys)
def overlap(al, bs, y):
    ys = set(y); return sum(idf(v) for v in ys if v in bs) / (len(ys) or 1)
rnd = random.Random(99)
arms = {"overlap": overlap, "S masked": lambda al, bs, y: S(al, bs, y, True), "S unmasked": lambda al, bs, y: S(al, bs, y, False),
        "random score": lambda al, bs, y: rnd.random()}
def credit(sc):
    m = max(sc); return (1.0 / sc.count(m)) if sc[0] == m else 0.0
groups = defaultdict(list)
for i, r in enumerate(held): groups[(r[0], r[1])].append(i)
gk = sorted(groups)
def boot(x, y, reps=4000):
    rb = random.Random(5); d = []
    for _ in range(reps):
        s = 0.0; n = 0
        for _ in range(len(gk)):
            for i in groups[gk[rb.randrange(len(gk))]]: s += x[i] - y[i]; n += 1
        d.append(s / n)
    d.sort(); return sum(a - b for a, b in zip(x, y)) / len(x), d[int(0.025 * reps)], d[int(0.975 * reps)]
for label, menus in (("set 1 random", menus1), ("set 2 BM25 cue-to-cue", menus2)):
    per = {}
    for name, f in arms.items():
        cr = []; negmean = 0.0
        for i, (_, _, c, r) in enumerate(held):
            al = alpha(c); bs = set(c); sc = [f(al, bs, r)] + [f(al, bs, x[3]) for x in menus[i]]
            cr.append(credit(sc)); negmean += sum(sc[1:]) / 19
        per[name] = cr
        print(f"{label:24s} {name:13s} recall@1 {sum(cr)/len(cr):.3f}   mean score of the negatives {negmean/len(held):+.4f}")
    for a in ("S masked", "S unmasked", "random score"):
        m, lo, hi = boot(per[a], per["overlap"]); print(f"    {a} - overlap: {m:+.3f} [{lo:+.3f}, {hi:+.3f}]")
    m, lo, hi = boot(per["S masked"], per["random score"]); print(f"    S masked - random score: {m:+.3f} [{lo:+.3f}, {hi:+.3f}]")
