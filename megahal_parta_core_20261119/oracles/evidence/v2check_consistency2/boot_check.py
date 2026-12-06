"""Checker's variant of fit_check4.py (same split, same RNG order) that keeps per-item outcomes,
so paired bootstrap intervals (resampled by dialogue) can be put on the differences the document words as facts,
and that re-does the seed statistic WITH the partner's own words allowed as seeds (the formula as printed in 4.5).
usage: boot_check.py POOL N [N ...]"""
import json, random, sys, math, time
from collections import Counter, defaultdict
POOL = sys.argv[1]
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
held = [(c, d, tok(x), tok(y)) for c, d, x, y in held_all[:1000]]
n_before = len(held)
held = [r for r in held if r[2] and r[3]]
extra = [(c, d, tok(x), tok(y)) for c, d, x, y in held_all[1000:]]
extra = [r for r in extra if r[2] and r[3]]
rng.shuffle(train_all)
by_c = defaultdict(list)
for i, r in enumerate(held): by_c[r[0]].append(i)
neg = []; neg_same_dialogue = 0
for i, r in enumerate(held):
    j = i
    while j == i: j = rng.choice(by_c[r[0]])
    neg.append(held[j][3]); neg_same_dialogue += (held[j][1] == r[1])
rr = random.Random(7); pool_neg = held + extra
by_corp = defaultdict(list)
for j, r in enumerate(pool_neg): by_corp[r[0]].append(j)
menus = []; menu_dup_true = 0
for i, (corp, did, c, r) in enumerate(held):
    cands = [j for j in by_corp[corp] if pool_neg[j][1] != did]
    m = [r] + [pool_neg[j][3] for j in rr.sample(cands, 19)]
    menu_dup_true += any(x == r for x in m[1:])
    menus.append(m)
print(f"held rows taken {n_before}, kept after empty filter {len(held)}; dialogues among them {len({(r[0], r[1]) for r in held})}; "
      f"shuffled negative from the SAME dialogue: {neg_same_dialogue}; menus where a negative equals the true reply text: {menu_dup_true}")
print("cues with a repeated word:", sum(1 for r in held if len(set(r[2])) < len(r[2])), "of", len(held))
def credit(scores):
    m = max(scores); return (1.0 / scores.count(m)) if scores[0] == m else 0.0
def strict(scores):
    m = max(scores); return 1.0 if (scores[0] == m and scores.count(m) == 1) else 0.0
MU = 0.3
PER = {}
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
    def alpha_dict(b):  # ref2.py's form: dict over distinct words, z over tokens
        if not b: return None
        z = sum(idf(u) for u in b)
        return list({u: (idf(u) / z if z > 0 else 1 / len(b)) for u in b}.items())
    def L_kappa(al, v, kappa=2.0):
        pv = Pr(v); return sum(a * (T[u].get(v, 0.0) + kappa * pv) / ((row[u] + kappa) * pv) if u in row else a for u, a in al)
    def L_lam(al, v, lam=0.02):
        pv = Pr(v); return sum(a * (T[u].get(v, 0.0) + lam) / (row[u] * pv + lam) if u in row else a for u, a in al)
    def S(Lf, al, bset, y, mask):
        ys = [v for v in y if not (mask and v in bset)]
        if not ys: return math.log(1 - MU)
        return sum(math.log(1 - MU + MU * Lf(al, v)) for v in ys) / len(ys)
    def overlap(al, bset, y):
        ys = set(y); return sum(idf(v) for v in ys if v in bset) / (len(ys) or 1)
    arms = {"overlap": lambda al, bs, y: overlap(al, bs, y),
            "lam_un": lambda al, bs, y: S(L_lam, al, bs, y, False), "lam_mk": lambda al, bs, y: S(L_lam, al, bs, y, True),
            "kap_un": lambda al, bs, y: S(L_kappa, al, bs, y, False), "kap_mk": lambda al, bs, y: S(L_kappa, al, bs, y, True)}
    print(f"=== train rows {N}: lines {nl}, T total {ttot:.1f}, reply types {VR}, test pairs {len(held)}")
    for name, f in arms.items():
        wins = []; cr = []; st = []; top_ties = 0; empties = 0
        for i, (_, _, c, r) in enumerate(held):
            al = alpha(c); bs = set(c)
            a, b = f(al, bs, r), f(al, bs, neg[i])
            wins.append(1.0 if a > b else 0.5 if a == b else 0.0)
            sc = [f(al, bs, y) for y in menus[i]]
            cr.append(credit(sc)); st.append(strict(sc)); top_ties += (sc.count(max(sc)) > 1)
            if name == "lam_mk": empties += (not [v for v in r if v not in bs])
        PER[(N, name)] = (wins, cr)
        print(f"{name:10s} win {sum(wins)/len(wins):.3f}  r@1 (tie = 1/k) {sum(cr)/len(cr):.3f}  r@1 (strictly first) {sum(st)/len(st):.3f}  "
              f"menus with a tie at the top {top_ties}" + (f"  true replies with empty masked form {empties}" if name == "lam_mk" else ""))
    # token-list alpha (fit_check4) versus dict alpha (ref2.py) on cues with repeated words
    dif = 0; mx = 0.0
    for i, (_, _, c, r) in enumerate(held):
        if len(set(c)) == len(c): continue
        a1 = S(L_lam, alpha(c), set(c), r, True); a2 = S(L_lam, alpha_dict(c), set(c), r, True)
        if abs(a1 - a2) > 1e-12: dif += 1; mx = max(mx, abs(a1 - a2))
    print(f"alpha as token list vs ref2-style dict: masked S of the true reply differs on {dif} cues, max abs diff {mx:.4f}")
    # seeds, as fit_check4 (b's words excluded) and as printed in 4.5 (b's words allowed)
    for excl in (True, False):
        for nm, Lf in (("kappa=2", L_kappa), ("lam=0.02", L_lam)):
            rs = random.Random(11); ev1 = []; top1 = []; echo = []
            for _, _, c, r in held[:150]:
                al = alpha(c); bs = set(c); cand = set()
                for u in bs:
                    if u in T: cand.update(T[u].keys())
                w = {}
                for v in cand:
                    if excl and v in bs: continue
                    L = Lf(al, v)
                    if L > 1.0: w[v] = L - 1.0
                if not w: continue
                vs = sorted(w); draw = rs.choices(vs, weights=[w[v] for v in vs], k=50)
                ev = lambda v: max((cnt[u].get(v, 0) for u in bs if u in cnt), default=0)
                ev1.append(sum(1 for v in draw if ev(v) <= 1) / 50.0)
                echo.append(sum(1 for v in draw if v in bs) / 50.0)
                top = max(vs, key=lambda v: w[v]); top1.append(1.0 if ev(top) <= 1 else 0.0)
            print(f"  seeds [{'b words excluded' if excl else 'b words allowed (as printed)'}] {nm:9s} drawn-single {sum(ev1)/len(ev1):.2f}  "
                  f"top-single {sum(top1)/len(top1):.2f}  share of drawn seeds that are the partner's own words {sum(echo)/len(echo):.2f}  cues with any seed {len(ev1)}")
    print(f"  [{time.time()-t0:.0f}s]")
Ns = [int(x) for x in sys.argv[2:]]
for N in Ns: run(N)
# paired bootstrap by dialogue
groups = defaultdict(list)
for i, r in enumerate(held): groups[(r[0], r[1])].append(i)
gk = sorted(groups)
def boot(x, y, reps=4000, seed=5):
    rb = random.Random(seed); d = []
    for _ in range(reps):
        s = 0.0; n = 0
        for _ in range(len(gk)):
            g = groups[gk[rb.randrange(len(gk))]]
            for i in g: s += x[i] - y[i]; n += 1
        d.append(s / n)
    d.sort(); return sum(a - b for a, b in zip(x, y)) / len(x), d[int(0.025 * reps)], d[int(0.975 * reps)]
def rep(label, x, y):
    m, lo, hi = boot(x, y); print(f"{label:70s} diff {m:+.3f}  95% [{lo:+.3f}, {hi:+.3f}]")
print("--- paired bootstrap, resampled by dialogue")
for N in Ns:
    rep(f"{N}: r@1 masked lam - overlap", PER[(N, 'lam_mk')][1], PER[(N, 'overlap')][1])
    rep(f"{N}: r@1 unmasked lam - overlap", PER[(N, 'lam_un')][1], PER[(N, 'overlap')][1])
    rep(f"{N}: win masked lam - overlap", PER[(N, 'lam_mk')][0], PER[(N, 'overlap')][0])
    rep(f"{N}: win unmasked kappa2 - unmasked lam", PER[(N, 'kap_un')][0], PER[(N, 'lam_un')][0])
    rep(f"{N}: r@1 unmasked kappa2 - unmasked lam", PER[(N, 'kap_un')][1], PER[(N, 'lam_un')][1])
    rep(f"{N}: win masked kappa2 - masked lam", PER[(N, 'kap_mk')][0], PER[(N, 'lam_mk')][0])
    rep(f"{N}: r@1 masked kappa2 - masked lam", PER[(N, 'kap_mk')][1], PER[(N, 'lam_mk')][1])
if len(Ns) >= 2:
    a, b = Ns[0], Ns[-1]
    rep(f"win masked lam: {b} - {a}", PER[(b, 'lam_mk')][0], PER[(a, 'lam_mk')][0])
    rep(f"r@1 masked lam: {b} - {a}", PER[(b, 'lam_mk')][1], PER[(a, 'lam_mk')][1])
