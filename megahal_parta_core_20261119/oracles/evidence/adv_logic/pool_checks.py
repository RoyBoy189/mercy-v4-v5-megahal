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

# ---------------------------------------------------------------- 1. AUC table, both P0 forms
res = defaultdict(list)
for i, (_, _, c, r) in enumerate(held):
    cset = set(c)
    for dd in (False, True):
        res[f"S_orig (kappa=0, known cue words only) script-P0 masked={dd}"].append((S_orig(c, r, cset, dd, p0_script), S_orig(c, neg[i], cset, dd, p0_script)))
        res[f"S 4.4 kappa=2 script-P0 masked={dd}"].append((S_shr(c, r, cset, dd, 2.0, p0_script), S_shr(c, neg[i], cset, dd, 2.0, p0_script)))
        res[f"S 4.4 kappa=2 DOC-P0  masked={dd}"].append((S_shr(c, r, cset, dd, 2.0, p0_doc), S_shr(c, neg[i], cset, dd, 2.0, p0_doc)))
    res["idf word overlap"].append((overlap(cset, r), overlap(cset, neg[i])))
print("-- 1. AUC real vs shuffled")
for k, v in res.items(): print(f"   {k}: {auc(v)}")

# ---------------------------------------------------------------- 2. does S reward rare / short replies?
Sm, Su, rar, ln_ = [], [], [], []
for i, (_, _, c, r) in enumerate(held):
    cset = set(c)
    for y in (r, neg[i]):
        Sm.append(S_shr(c, y, cset, True, 2.0, p0_doc)); Su.append(S_shr(c, y, cset, False, 2.0, p0_doc))
        rar.append(sum(-math.log(p0_doc(v)) for v in y) / len(y)); ln_.append(len(y))
print("-- 2. Spearman over the 2x test replies (4.4 form, kappa=2, doc P0)")
print(f"   S masked   vs mean -ln P0 of reply words: {spearman(Sm, rar)}   vs reply length: {spearman(Sm, ln_)}")
print(f"   S unmasked vs mean -ln P0 of reply words: {spearman(Su, rar)}   vs reply length: {spearman(Su, ln_)}")

# ---------------------------------------------------------------- 3. single-exposure lift
big = []; allterms = 0
for i, (_, _, c, r) in enumerate(held):
    cset = set(c)
    for y in (r, neg[i]):
        for v in set(y):
            if v in cset: continue
            allterms += 1
            L = lift(c, v, 2.0, p0_doc)
            if L >= 5.0:
                ev = max((cnt[u].get(v, 0) for u in cset if u in cnt), default=0)
                big.append((L, ev, v, uni.get(v, 0)))
one = sum(1 for L, ev, _, _ in big if ev <= 1); two = sum(1 for L, ev, _, _ in big if ev <= 2)
print(f"-- 3. masked terms with L >= 5 (kappa=2): {len(big)} of {allterms}; resting on <=1 co-occurring exchange: {one} ({one/max(1,len(big)):.2f}); <=2: {two} ({two/max(1,len(big)):.2f})")
big.sort(reverse=True)
print("   largest:", [(round(L, 1), ev, v, n) for L, ev, v, n in big[:8]], " (L, exchanges of evidence, word, reply count)")
# how often is the reply's whole S sign decided by such a term
dec = 0; tot_r = 0
for i, (_, _, c, r) in enumerate(held):
    cset = set(c)
    for y in (r, neg[i]):
        ys = [v for v in y if v not in cset]
        if not ys: continue
        tot_r += 1
        terms = [(math.log(1 - MU + MU * lift(c, v, 2.0, p0_doc)), v) for v in ys]
        top = max(terms)
        ev = max((cnt[u].get(top[1], 0) for u in cset if u in cnt), default=0)
        if ev <= 1 and top[0] > 0 and top[0] >= 0.5 * sum(abs(t) for t, _ in terms): dec += 1
print(f"   replies whose largest positive term rests on <=1 exchange AND is at least half of the summed |terms|: {dec} of {tot_r} ({dec/tot_r:.2f})")

# ---------------------------------------------------------------- 4. section 4.5 seed weights
def seeds(c, kappa=2.0):
    cand = set()
    for u in set(c):
        if u in trig: cand.update(trig[u].keys())
    w = {}
    for v in cand:
        L = lift(c, v, kappa, p0_doc)
        if L > 1.0: w[v] = L - 1.0
    return w
q = tok("what movie are you watching ?")
w = seeds(q); z = sum(w.values())
top = sorted(w.items(), key=lambda kv: -kv[1])[:12]
print("-- 4. section 4.5 seed weights for 'what movie are you watching ?'")
print("   top 12 (word, share of seed mass, reply-token count in training):", [(v, round(x / z, 4), uni.get(v, 0)) for v, x in top])
shares = []
for _, _, c, r in held[:150]:
    w = seeds(c); z = sum(w.values())
    if z <= 0: continue
    shares.append((sum(x for v, x in w.items() if uni.get(v, 0) <= 2) / z, sum(x for v, x in w.items() if uni.get(v, 0) <= 10) / z))
print(f"   over {len(shares)} held-out cues: mean share of seed mass on words seen <=2 times in replies: {sum(a for a, _ in shares)/len(shares):.3f}; <=10 times: {sum(b for _, b in shares)/len(shares):.3f}")
rare_types = sum(1 for v in uni if uni[v] <= 2); rare_tok = sum(n for n in uni.values() if n <= 2)
print(f"   for scale: words seen <=2 times are {rare_types/len(uni):.3f} of reply types and {rare_tok/tot:.4f} of reply tokens")

# ---------------------------------------------------------------- 5. section 6.2 decision rule on overlap-chosen hard negatives
pool_neg = held + extra                       # held-out rows only, so no negative is a training pair
inv = defaultdict(set)
for j, (_, _, c2, r2) in enumerate(pool_neg):
    for v in set(r2): inv[v].add(j)
invc = defaultdict(set)
for j, (_, _, c2, r2) in enumerate(pool_neg):
    for v in set(c2): invc[v].add(j)
def credit(scores):                           # true reply is index 0; expected recall@1 under random tie-break
    m = max(scores); return (1.0 / scores.count(m)) if scores[0] == m else 0.0
rr = random.Random(7)
out = {k: defaultdict(float) for k in ("A: replies with highest overlap with the cue", "B: replies to the most similar cues", "C: shuffled (random) replies")}
ncase = 0
for i, (_, _, c, r) in enumerate(held[:600]):
    cset = set(c); rkey = " ".join(r)
    # A: replies ranked by the baseline's own overlap(cue, reply)
    cand = set()
    for v in cset: cand |= inv.get(v, set())
    scA = sorted(((overlap(cset, pool_neg[j][3]), j) for j in cand if j != i and " ".join(pool_neg[j][3]) != rkey), reverse=True)[:19]
    cand = set()
    for v in cset: cand |= invc.get(v, set())
    scB = sorted(((sum(idf(v) for v in cset & set(pool_neg[j][2])), j) for j in cand if j != i and " ".join(pool_neg[j][3]) != rkey), reverse=True)[:19]
    if len(scA) < 19 or len(scB) < 19: continue
    ncase += 1
    others = [j for j in rr.sample(range(len(pool_neg)), 25) if j != i][:19]
    for name, negs in (("A: replies with highest overlap with the cue", [j for _, j in scA]), ("B: replies to the most similar cues", [j for _, j in scB]), ("C: shuffled (random) replies", others)):
        ys = [r] + [pool_neg[j][3] for j in negs]
        out[name]["idf word overlap"] += credit([overlap(cset, y) for y in ys])
        out[name]["S masked k=2"] += credit([S_shr(c, y, cset, True, 2.0, p0_doc) for y in ys])
        out[name]["S unmasked k=2"] += credit([S_shr(c, y, cset, False, 2.0, p0_doc) for y in ys])
        out[name]["random score"] += credit([rr.random() for _ in ys])
        out[name]["shortest reply"] += credit([-len(y) for y in ys])
        out[name]["fewest words shared with cue"] += credit([-sum(1 for v in set(y) if v in cset) for y in ys])
print(f"-- 5. recall@1 of 20 (chance 0.05), {ncase} cues, negatives from {len(pool_neg)} held-out rows")
for name, d in out.items():
    print("   " + name + ": " + "  ".join(f"{k} {v/ncase:.3f}" for k, v in d.items()))

# ---------------------------------------------------------------- 6. what the argmax of S picks from a 20-line menu
st = defaultdict(list)
for i, (_, _, c, r) in enumerate(held[:600]):
    cset = set(c)
    others = [j for j in rr.sample(range(len(pool_neg)), 25) if j != i][:19]
    ys = [r] + [pool_neg[j][3] for j in others]
    sm = [S_shr(c, y, cset, True, 2.0, p0_doc) for y in ys]
    b = max(range(20), key=lambda k: sm[k])
    st["len_top"].append(len(ys[b])); st["len_menu"].append(sum(len(y) for y in ys) / 20.0)
    st["rank_len"].append(sum(1 for y in ys if len(y) < len(ys[b])) / 19.0)
print(f"-- 6. masked-S argmax on a 20-line menu: mean length of the chosen line {sum(st['len_top'])/len(st['len_top']):.2f} tokens; menu mean {sum(st['len_menu'])/len(st['len_menu']):.2f}; mean share of menu lines shorter than the chosen one {sum(st['rank_len'])/len(st['rank_len']):.3f} (0.5 = no length preference)")
