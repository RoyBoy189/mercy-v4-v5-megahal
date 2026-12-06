# structure design: word-level entropy-rise boundaries, slots, sh() on small corpora
import re, sys, json, math, random
from collections import Counter, defaultdict
TOK = re.compile(r"[a-z0-9]+(?:'[a-z]+)?|[^\sa-z0-9]")
def toks(s): return TOK.findall(s.lower())
def H(c):
    n = sum(c.values()); return -sum(v/n*math.log2(v/n) for v in c.values()) if n else 0.0
def run(name, lines):
    L = [["<s>","<s>"]+toks(x)+["</s>","</s>"] for x in lines if toks(x)]
    f = defaultdict(Counter); b = defaultdict(Counter); tri = defaultdict(Counter)
    for t in L:
        for i in range(1, len(t)-1):
            f[(t[i-1], t[i])][t[i+1]] += 1
            b[(t[i+1], t[i])][t[i-1]] += 1
            tri[(t[i-1], t[i+1])][t[i]] += 1
    npos = zero = 0; units = Counter(); ulen = []; per_line = []; whole = 0
    for t in L:
        n = len(t)
        Hf = [0.0]*n; Hb = [0.0]*n
        for i in range(1, n-1):
            Hf[i] = H(f[(t[i-1], t[i])]); Hb[i] = H(b[(t[i+1], t[i])])
        cur = [t[2]]; k = 0
        for i in range(2, n-3):   # gap between t[i] and t[i+1], real tokens 2..n-3
            npos += 1; zero += (Hf[i] == 0)
            cut = Hf[i] > Hf[i-1] or (Hb[i+1] > (Hb[i+2] if i+2 < n-1 else 0.0))
            if cut:
                units[tuple(cur)] += 1; ulen.append(len(cur)); cur = []; k += 1
            cur.append(t[i+1])
        units[tuple(cur)] += 1; ulen.append(len(cur)); per_line.append(k+1); whole += (k == 0)
    ntok = sum(len(t)-4 for t in L)
    multi = [u for u in units if len(u) >= 2]
    rep_multi = [u for u in multi if units[u] >= 2]
    tok_in_rep_multi = sum(len(u)*units[u] for u in rep_multi)
    tok_single = sum(units[u] for u in units if len(u) == 1)
    # slots
    slot_ctx = {k: v for k, v in tri.items() if len(v) >= 2}
    ctx_of = defaultdict(set)
    for k, v in tri.items():
        for x in v: ctx_of[x].add(k)
    # sh(x,t)>=2 among fillers of same slot context
    pairs = ok = 0
    rng = random.Random(1)
    keys = list(slot_ctx); rng.shuffle(keys)
    for k in keys[:3000]:
        F = list(slot_ctx[k])[:12]
        for i in range(len(F)):
            for j in range(i+1, len(F)):
                pairs += 1; ok += (len(ctx_of[F[i]] & ctx_of[F[j]]) >= 2)
    # content slots: contexts where neither a nor b is in top-30 tokens or a boundary
    top = {w for w, _ in Counter(x for t in L for x in t).most_common(32)}
    content = [k for k in slot_ctx if k[0] not in top and k[1] not in top]
    print(json.dumps(dict(corpus=name, lines=len(L), tokens=ntok,
        share_gaps_Hf_zero=round(zero/max(npos,1),3),
        units_per_line=round(sum(per_line)/len(per_line),2), lines_uncut=round(whole/len(L),3),
        mean_unit_len=round(sum(ulen)/len(ulen),2),
        distinct_units=len(units), distinct_multi=len(multi), multi_seen_2plus=len(rep_multi),
        token_share_in_repeated_multiword_units=round(tok_in_rep_multi/ntok,3),
        token_share_single_token_units=round(tok_single/ntok,3),
        slot_contexts=len(slot_ctx), slot_contexts_both_sides_content=len(content),
        filler_pairs_checked=pairs, filler_pairs_sharing_2plus_contexts=round(ok/max(pairs,1),3)), indent=None))
    ex = sorted(rep_multi, key=lambda u: -units[u])[:12]
    print("   top repeated multiword units:", [" ".join(u)+f" x{units[u]}" for u in ex])
pers = open(sys.argv[1], encoding="utf-8").read().splitlines()
run("personality", pers)
rows = []
with open(sys.argv[2], encoding="utf-8") as fh:
    for i, l in enumerate(fh):
        if i % 19 == 0: rows.append(json.loads(l)["response"])
        if len(rows) >= 10000: break
run("pool_349", rows[:349]); run("pool_1000", rows[:1000]); run("pool_10000", rows)
