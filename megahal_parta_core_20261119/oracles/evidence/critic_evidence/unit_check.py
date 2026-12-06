import json, re, random, sys, math
from collections import Counter, defaultdict
POOL = sys.argv[1]
TOK = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?|[^\sA-Za-z0-9]")
def tok(s): return ["<s>", "<s>"] + [t.lower() for t in TOK.findall(s)] + ["</s>", "</s>"]
rows = []
with open(POOL, encoding="utf-8") as f:
    for line in f: rows.append(json.loads(line)["response"])
random.Random(20261115).shuffle(rows)
def H(c):
    n = sum(c.values()); return -sum(v / n * math.log2(v / n) for v in c.values())
def run(N):
    L = [tok(s) for s in rows[:N]]
    fw = defaultdict(Counter); bw = defaultdict(Counter)
    for t in L:
        for i in range(1, len(t) - 1):
            fw[(t[i-1], t[i])][t[i+1]] += 1
            bw[(t[i], t[i+1])][t[i-1]] += 1
    Hf = {k: H(v) for k, v in fw.items()}; Hb = {k: H(v) for k, v in bw.items()}
    units = Counter(); cuts = gaps = 0; lens = []; zero = tot = 0
    for t in L:
        body = range(2, len(t) - 2)          # real tokens
        cur = []
        for i in body:
            cur.append(t[i])
            if i == len(t) - 3: break
            gaps += 1
            hf_i = Hf.get((t[i-1], t[i]), 0.0); hf_p = Hf.get((t[i-2], t[i-1]), 0.0)
            hb_n = Hb.get((t[i+1], t[i+2]), 0.0); hb_nn = Hb.get((t[i+2], t[i+3]), 0.0) if i + 3 < len(t) else 0.0
            tot += 1; zero += hf_i == 0.0
            if hf_i > hf_p or hb_n > hb_nn:
                cuts += 1; units[tuple(cur)] += 1; lens.append(len(cur)); cur = []
        if cur: units[tuple(cur)] += 1; lens.append(len(cur))
    nu = sum(units.values()); single = sum(1 for v in units.values() if v == 1)
    multi = [u for u in units if len(u) >= 2]; multi_tok = sum(units[u] * len(u) for u in multi if units[u] >= 2)
    print(f"lines {N}: gaps cut {cuts/gaps:.3f}; mean unit length {sum(lens)/len(lens):.2f} tokens; unit tokens of length 1: {sum(1 for x in lens if x==1)/len(lens):.3f}; "
          f"unit types {len(units)}, seen once {single/len(units):.3f}; share of all tokens inside a multi-token unit seen >=2 times: {multi_tok/sum(lens):.3f}; positions with H_f=0: {zero/tot:.3f}")
    print("   most common multi-token units:", [(" ".join(u), c) for u, c in Counter({u: units[u] for u in multi}).most_common(8)])
for N in map(int, sys.argv[2:]): run(N)
from math import comb
print("P(X>=110 | n=200, p=0.5) =", round(sum(comb(200, k) for k in range(110, 201)) / 2**200, 4), "; P(X>=110 | p=0.55) =", round(sum(comb(200, k) * .55**k * .45**(200-k) for k in range(110, 201)), 3))
