import json, random
from core import Tables, START, END, words
import tiny  # reuses tiny tables (prints its report again)
from tiny import fw, bw, EX, target

print("\n===== EXTRA =====")
# (a) narrowed-seed-support fix: seed support narrowed to entries continued by f1's support
def switch_count_fixed(ws, j):
    s = [START] + ws + [END]
    si = j + 1
    seedsup = [(lid, p) for lid, (c, r) in enumerate(EX, 1) for p, w in enumerate(words(r), 1) if w == s[si]]
    rows = {}
    ctx = (s[si],)
    for i in range(si + 1, len(s)):
        w = s[i]
        d, c = (2, ctx) if (len(ctx) == 2 and fw.c[2].get(ctx, {}).get(w, 0) > 0) else (1, ctx[-1:])
        rows[i] = (list(fw.src[d][c][w]), "fwd")
        ctx = (ctx + (w,))[-2:]
    f1sup = set(rows[si + 1][0])
    narrowed = [(l, p) for (l, p) in seedsup if (l, p + 1) in f1sup]
    rows[si] = (narrowed, "seed")
    ctx = (s[si + 1], s[si])
    for i in range(si - 1, -1, -1):
        w = s[i]
        d, c = (2, ctx) if (len(ctx) == 2 and bw.c[2].get(ctx, {}).get(w, 0) > 0) else (1, ctx[-1:])
        rows[i] = (list(bw.src[d][c][w]), "bwd")
        ctx = (ctx + (w,))[-2:]
    n = 0
    for i in sorted(rows):
        sup, kind = rows[i]
        if kind == "fwd":
            n += not any((l, p - 1) in set(rows[i - 1][0]) for l, p in sup)
        elif kind == "bwd":
            n += not any((l, p + 1) in set(rows[i + 1][0]) for l, p in sup)
    return n

for name, ws in [("i love my name is hal", target), ("i love my dog", words("i love my dog")), ("my name is hal", words("my name is hal"))]:
    print(name, "with narrowed seed support:", {ws[j]: switch_count_fixed(ws, j) for j in range(len(ws))})

# (b) pool: repeated words inside a line (tokens vs distinct matters for T, alpha, y')
POOL = "c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v4/experiments/ctp/pool/pool.jsonl"
rows = []
with open(POOL, encoding="utf-8") as f:
    for line in f:
        o = json.loads(line)
        cw, rw = words(o["context"]), words(o["response"])
        if cw and rw:
            rows.append((cw, rw))
        if len(rows) == 1000:
            break
rc = sum(1 for c, r in rows if len(set(c)) < len(c))
rr = sum(1 for c, r in rows if len(set(r)) < len(r))
re_ = sum(1 for c, r in rows if len(set(c)) < len(c) or len(set(r)) < len(r))
print("first 1000 rows: cue has a repeated word: %d, reply has one: %d, either: %d" % (rc, rr, re_))
# unit mass per exchange under "distinct words, token lengths" reading
tot_tok = 0.0; tot_dist = 0.0
for c, r in rows:
    tot_tok += len(c) * len(r) / (len(c) * len(r))
    tot_dist += len(set(c)) * len(set(r)) / (len(c) * len(r))
print("T[.,.] after 1000 rows: token reading %.3f ; distinct-cells-with-token-lengths reading %.3f" % (tot_tok, tot_dist))

# (c) pool: how often a seeded walk at tau=1 joins two lines AT the seed word (trigram p,v,f1 unattested)
V, B = Tables(False), Tables(True)
for i, (c, r) in enumerate(rows):
    V.learn(i, r); B.learn(i, r)
rng = random.Random(7)
vocab = sorted(w for w in V.c[0][()] if w != END)
def draw(g):
    ws_, ps_ = zip(*sorted(g.items()))
    return rng.choices(ws_, weights=ps_)[0]
n = 0; join_at_seed = 0; zero_switch_join = 0
tri = set()
for c, r in rows:
    s = [START] + r + [END]
    for i in range(2, len(s)):
        tri.add((s[i - 2], s[i - 1], s[i]))
for _ in range(2000):
    v = rng.choice(vocab)
    f1 = draw(V.G((v,), 1.0))
    p = draw(B.G((f1, v), 1.0))
    n += 1
    if (p, v, f1) not in tri:
        join_at_seed += 1
print("pool, tau=1, 2000 seeded first steps (seed uniform over voice types): window (p, seed, f1) unattested in %d (%.1f%%) - a join at the seed that the printed definition can never count" % (join_at_seed, 100.0 * join_at_seed / n))
rng = random.Random(7)
j0 = 0
for _ in range(2000):
    v = rng.choice(vocab)
    f1 = draw(V.G((v,), 0.0))
    p = draw(B.G((f1, v), 0.0))
    if (p, v, f1) not in tri:
        j0 += 1
print("same at tau=0:", j0)
