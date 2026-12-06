"""H4 / 4.5: T is learned from (line -> the answer to it).  Read under the system's own previous line a, which line does it predict:
the partner line b that answered a (already received), or the reply y still to be chosen?"""
import json, random, sys, math
from collections import Counter, defaultdict
POOL, N = sys.argv[1], int(sys.argv[2])
def tok(s):
    out, cur = [], []
    for ch in s:
        if ch.isalnum(): cur.append(ch.lower())
        elif cur: out.append("".join(cur)); cur = []
    if cur: out.append("".join(cur))
    return out
rows = []
with open(POOL, encoding="utf-8") as f:
    for line in f:
        r = json.loads(line); rows.append((r["corpus"], r["dialogue_id"], r["turn_idx"], r["context"], r["response"]))
rng = random.Random(20261115)
dids = sorted({(c, d) for c, d, _, _, _ in rows}); rng.shuffle(dids); held_d = set(dids[:1500])
train = [r for r in rows if (r[0], r[1]) not in held_d]; rng2 = random.Random(1); rng2.shuffle(train)
byd = defaultdict(list)
for r in rows:
    if (r[0], r[1]) in held_d: byd[(r[0], r[1])].append(r)
tri = []
for k, rs in byd.items():
    rs.sort(key=lambda r: r[2])
    for p, q in zip(rs, rs[1:]):
        a = p[3] if p[4] == q[3] else p[4]              # the replier's own line before the cue
        a, b, y = tok(a), tok(q[3]), tok(q[4])
        if a and b and y: tri.append((k[0], a, b, y))
rng.shuffle(tri); tri = tri[:1500]
trig = defaultdict(lambda: defaultdict(float)); df = Counter(); col = defaultdict(float); nl = 0
for _, _, _, c, r in train[:N]:
    c, r = tok(c), tok(r)
    if not c or not r: continue
    for L in (c, r): nl += 1; df.update(set(L))
    w = 1.0 / (len(c) * len(r))
    for v in r: col[v] += 1.0 / len(r)
    for u in c:
        tu = trig[u]
        for v in r: tu[v] += w
VR = len(col); ttot = sum(col.values()); rowtot = {u: sum(d.values()) for u, d in trig.items()}
idf = lambda u: math.log((nl + 1) / (df.get(u, 0) + 1)); p0 = lambda v: (col.get(v, 0.0) + 1.0 / VR) / (ttot + 1.0)
def S(c, reply, kappa=2.0, mu=0.3):
    cset = set(c); z = sum(idf(u) for u in c); s = 0.0; n = 0
    if z <= 0: return 0.0
    for v in reply:
        if v in cset: continue
        pv = p0(v); L = 0.0
        for u in c:
            ru = rowtot.get(u, 0.0); tv = trig[u].get(v, 0.0) if ru else 0.0
            L += idf(u) / z * ((tv + kappa * pv) / (ru + kappa)) / pv
        s += math.log(1 - mu + mu * L); n += 1
    return s / n if n else 0.0
def auc(sc): return round(sum(1.0 if a > b else 0.5 if a == b else 0.0 for a, b in sc) / len(sc), 3)
byc = defaultdict(list)
for i, t in enumerate(tri): byc[t[0]].append(i)
res = defaultdict(list)
for i, (c, a, b, y) in enumerate(tri):
    j = i
    while j == i: j = rng.choice(byc[c])
    res["masked S(b | a): own previous line -> the partner line just received"].append((S(a, b), S(a, tri[j][2])))
    res["masked S(y | a): own previous line -> the reply to be chosen (what H4 uses it for)"].append((S(a, y), S(a, tri[j][3])))
    res["masked S(y | b): partner line -> reply (the trained direction)"].append((S(b, y), S(b, tri[j][3])))
print(f"train rows {N}, held-out triples {len(tri)}; AUC real vs shuffled")
for k, v in res.items(): print("  ", k, auc(v))
