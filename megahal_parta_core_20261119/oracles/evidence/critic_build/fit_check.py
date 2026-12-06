# conservative TRIG/P_T/S(r) and memory random-index fit, real vs shuffled, by training size
import re, sys, json, math, random, hashlib
from collections import Counter, defaultdict
import numpy as np
TOK = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
def toks(s): return TOK.findall(s.lower())
rows = defaultdict(list)
with open(sys.argv[1], encoding="utf-8") as fh:
    for l in fh:
        r = json.loads(l); c, y = toks(r["context"]), toks(r["response"])
        if c and y: rows[r["dialogue_id"]].append((c[-40:], y[:40]))
ids = sorted(rows); random.Random(20261115).shuffle(ids)
test = [p for d in ids[:700] for p in rows[d]][:2000]
trainpool = [p for d in ids[700:] for p in rows[d]]
print("dialogues", len(ids), "train rows avail", len(trainpool), "test", len(test))
def auc(pos, neg):
    allv = np.concatenate([pos, neg]); order = allv.argsort(kind="mergesort"); ranks = np.empty(len(allv)); 
    sv = allv[order]; i = 0
    while i < len(sv):
        j = i
        while j+1 < len(sv) and sv[j+1] == sv[i]: j += 1
        ranks[order[i:j+1]] = (i+j)/2+1; i = j+1
    return (ranks[:len(pos)].sum() - len(pos)*(len(pos)+1)/2)/(len(pos)*len(neg))
def spearman(a, b):
    ra = np.argsort(np.argsort(a)); rb = np.argsort(np.argsort(b)); return float(np.corrcoef(ra, rb)[0,1])
def rvec(w, Dm=1024):
    h = hashlib.sha256(w.encode()).digest(); rng = np.random.default_rng(int.from_bytes(h[:8], "little"))
    v = np.zeros(Dm, np.float32); idx = rng.choice(Dm, 8, replace=False); v[idx] = rng.choice([-1.0, 1.0], 8); return v
def cos(a, b):
    na, nb = np.linalg.norm(a), np.linalg.norm(b); return float(a@b/(na*nb)) if na > 0 and nb > 0 else 0.0
for N in [int(x) for x in sys.argv[2:]]:
    tr = trainpool[:N]
    # ---- conservative: TRIG, DF, voice PPM-C word model (0-2 words) trained on all train lines
    trig = defaultdict(lambda: defaultdict(float)); df = Counter(); nlines = 0
    c0 = Counter(); c1 = defaultdict(Counter); c2 = defaultdict(Counter)
    seen = set()
    for c, y in tr:
        w = 1.0/(len(c)*len(y))
        for u in c:
            tu = trig[u]
            for v in y: tu[v] += w
        for line in (c, y):
            key = tuple(line)
            if key in seen: continue
            seen.add(key); nlines += 1
            for t in set(line): df[t] += 1
            s = ["<s>", "<s>"] + line + ["</s>"]
            for i in range(2, len(s)):
                c0[s[i]] += 1; c1[s[i-1]][s[i]] += 1; c2[(s[i-2], s[i-1])][s[i]] += 1
    rowsum = {u: sum(d.values()) for u, d in trig.items()}
    V = len(c0); n0 = sum(c0.values()); q0 = V
    def P0(s): return (c0.get(s, 0) + q0/(V+1))/(n0+q0)
    def P1(s, a):
        d = c1.get(a); 
        if not d: return P0(s)
        n = sum(d.values()); q = len(d); return (d.get(s, 0) + q*P0(s))/(n+q)
    def P2(s, a, b):
        d = c2.get((a, b))
        if not d: return P1(s, b)
        n = sum(d.values()); q = len(d); return (d.get(s, 0) + q*P1(s, b))/(n+q)
    def aw(h):
        a = {}
        for u in h:
            if u in rowsum: a[u] = a.get(u, 0.0) + math.log((nlines+1)/(df.get(u, 0)+1))
        z = sum(a.values()); return {u: x/z for u, x in a.items()} if z > 0 else {}
    def PT(v, a): return sum(x*trig[u].get(v, 0.0)/rowsum[u] for u, x in a.items())
    def PTnd(v, a): return sum(x*trig[u].get(v, 0.0)/rowsum[u] for u, x in a.items() if u != v)
    mu = 0.3
    def S(h_a, y, diag=True):
        s = ["<s>", "<s>"] + y; tot = 0.0; sur = 0.0
        for i in range(2, len(s)):
            p2 = P2(s[i], s[i-2], s[i-1]); pt = (PT if diag else PTnd)(s[i], h_a)
            tot += math.log((1-mu)*p2 + mu*pt) - math.log(p2); sur += -math.log2(p2)
        return tot/len(y), sur/len(y)
    rng = random.Random(7); perm = list(range(len(test)))
    while any(i == p for i, p in enumerate(perm)): rng.shuffle(perm)
    St, Ss, Sts, Sss, Std, Ssd = [], [], [], [], [], []
    noh = 0; topmass = []; selfmass = []
    top25 = [w for w, _ in c0.most_common(26) if w != "</s>"][:25]
    ex = []
    for i, (c, y) in enumerate(test):
        a = aw(c); noh += (not a)
        s1, u1 = S(a, y); s2, u2 = S(a, test[perm[i]][1])
        St.append(s1); Ss.append(s2); Sts.append(u1); Sss.append(u2)
        Std.append(S(a, y, False)[0]); Ssd.append(S(a, test[perm[i]][1], False)[0])
        if a and i < 400:
            dist = Counter()
            for u, x in a.items():
                for v, t in trig[u].items(): dist[v] += x*t/rowsum[u]
            topmass.append(sum(dist[w] for w in top25)); selfmass.append(sum(dist[w] for w in set(c)))
            if len(ex) < 3: ex.append((" ".join(c[-12:]), [w for w, _ in dist.most_common(8)]))
    St, Ss, Sts, Sss, Std, Ssd = map(np.array, (St, Ss, Sts, Sss, Std, Ssd))
    out = dict(N=N, vocab=V, test_contexts_with_no_known_trigger_word=noh,
        cons_S_auc=round(auc(St, Ss), 3), cons_S_paired_win=round(float((St > Ss).mean() + 0.5*(St == Ss).mean()), 3),
        cons_S_auc_no_diagonal=round(auc(Std, Ssd), 3),
        spearman_S_vs_surprisal_shuffled=round(spearman(Ss, Sss), 3),
        auc_of_surprisal_alone=round(auc(Sts, Sss), 3),
        PT_mass_on_25_commonest_words=round(float(np.mean(topmass)), 3) if topmass else None,
        PT_mass_on_partner_own_words=round(float(np.mean(selfmass)), 3) if selfmass else None)
    # ---- memory: random indexing
    vocab = {w: i for i, w in enumerate([w for w in c0 if w != "</s>"])}
    R = np.stack([rvec(w) for w in vocab]); C = np.zeros_like(R); Nn = np.zeros_like(R)
    g = np.array([math.log(max(nlines, 2)/max(df.get(w, 1), 1)) for w in vocab], np.float32)
    seenl = set()
    for c, y in tr:
        ci = [vocab[w] for w in c]; yi = [vocab[w] for w in y]
        np.add.at(Nn, list(set(ci)), (R[yi]*g[yi, None]).sum(0))
        for line, li in ((c, ci), (y, yi)):
            k = tuple(line)
            if k in seenl: continue
            seenl.add(k); s = R[li].sum(0)
            np.add.at(C, li, s); np.subtract.at(C, li, R[li])
    def vec(M, line):
        li = [vocab[w] for w in line if w in vocab]
        return (M[li]*g[li, None]).sum(0) if li else np.zeros(R.shape[1], np.float32)
    ft, fs = [], []; hit = {"fit": 0, "word": 0, "v": 0}
    rng2 = random.Random(11)
    for i, (c, y) in enumerate(test):
        p = vec(Nn, c); ft.append(cos(p, vec(R, y))); fs.append(cos(p, vec(R, test[perm[i]][1])))
        if i < 1000:
            cands = [y] + [test[j][1] for j in rng2.sample([j for j in range(len(test)) if j != i], 19)]
            bc, vc = vec(R, c), vec(C, c)
            sc = {"fit": [cos(p, vec(R, z)) for z in cands], "word": [cos(bc, vec(R, z)) for z in cands], "v": [cos(vc, vec(C, z)) for z in cands]}
            for k, s in sc.items():
                m = max(s); tied = [j for j, x in enumerate(s) if x == m]; hit[k] += (0 in tied)/len(tied)
    out.update(mem_fit_auc=round(auc(np.array(ft), np.array(fs)), 3),
        recall1_of20_fit=round(hit["fit"]/1000, 3), recall1_of20_wordoverlap=round(hit["word"]/1000, 3), recall1_of20_v=round(hit["v"]/1000, 3))
    print(json.dumps(out)); 
    for e in ex: print("   ctx:", e[0], "| top P_T:", e[1])
    sys.stdout.flush()
