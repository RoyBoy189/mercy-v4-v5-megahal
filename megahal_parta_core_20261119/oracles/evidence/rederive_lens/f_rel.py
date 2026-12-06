import sys, os, json, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import *

EX = [("do you like dogs", "i love my dog"),
      ("do you like cats", "i love my cat"),
      ("what is your name", "my name is hal"),
      ("do you like tea", "i like green tea")]
voice = [tok(r) for _, r in EX]
f, b = build(voice)

# ---- ledger of the SAME reply under the documented seeded walk
def seeded_ledger(words, si):
    v = words[si]
    led = {si: (v, "seed", None, None)}
    ctx = (v,)
    seq = words[si + 1:] + [END]
    for j, w in enumerate(seq):
        depth = 2 if (len(ctx) == 2 and f.cnt(2, ctx, w) > 0) else 1
        c = ctx if depth == 2 else ctx[-1:]
        led[si + 1 + j] = (w, depth, c, sorted({l for l, _ in f.src[depth][c][w]}))
        ctx = (ctx[-1], w)
    bctx = (seq[0], v) if seq[0] != END else (START, v)
    bseq = list(reversed(words[:si])) + [END]
    for j, w in enumerate(bseq):
        depth = 2 if (len(bctx) == 2 and b.cnt(2, bctx, w) > 0) else 1
        c = bctx if depth == 2 else bctx[-1:]
        led[si - 1 - j] = ("START" if w == END else w, depth, c, sorted({l for l, _ in b.src[depth][c][w]}))
        bctx = (bctx[-1], w)
    return [led[k] for k in sorted(led)]

for line, seed in (("i love my name is hal", "name"), ("i love my name is hal", "love"), ("i love my dog", "my")):
    ws = tok(line)
    print("reply '%s', seed '%s' (walk of 3.6 steps 1-3):" % (line, seed))
    for e in seeded_ledger(ws, ws.index(seed)):
        print("     ", e)

# ---- V_r alternatives
def run(vr_override=None):
    R = Rel(kappa=1.0)
    for c, r in EX:
        R.see_line(tok(c)); R.see_line(tok(r)); R.add_pair(tok(c), tok(r))
    if vr_override:
        R.__class__ = type("R2", (Rel,), {"Vr": property(lambda self: vr_override)})
    bq = tok("do you like birds")
    return [round(R.L(v, bq), 3) for v in ("love", "dog", "name", "hal")] + \
           [round(R.S(tok(y), bq), 3) for y in ("i love my dog", "i like green tea", "i love my name is hal", "my name is hal")]
print("V_r = 11 (distinct reply words in T):", run())
print("V_r = 12 (voice V, END included):   ", run(12))
print("V_r = 21 (all word types, cues+replies):", run(21))

# ---- at scale
POOL = "c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v4/experiments/ctp/pool/pool.jsonl"
rows = []
with open(POOL, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        r, c = tok(d["response"]), tok(d["context"])
        if r and c:
            rows.append((c, r))
        if len(rows) >= 3000:
            break
for kappa in (0.5, 2.0, 8.0):
    R = Rel(kappa=kappa)
    for c, r in rows[:2000]:
        R.see_line(c); R.see_line(r); R.add_pair(c, r)
    if kappa == 0.5:
        print("\npool: 2000 pairs, T total = %.9f, V_r = %d, sum P0 over reply vocab = %.12f" % (R.tot, R.Vr, sum(R.P0(v) for v in R.col)))
    mn, mx, bad, worstnorm = 9e9, 0, 0, 0
    Ss = []
    rng = random.Random(3)
    for c, r in rows[2000:2500]:
        for v in set(r) | {"zz_unknown_reply_word"}:
            L = R.L(v, c)
            if not (L > 0 and math.isfinite(L)): bad += 1
            mn, mx = min(mn, L), max(mx, L)
        Ss.append(R.S(r, c)); Ss.append(R.S(r, c, masked=False))
    for c, r in rows[2000:2040]:
        worstnorm = max(worstnorm, abs(sum(R.P0(v) * R.L(v, c) for v in R.col) - 1))
    print("kappa=%.1f: 500 held-out lines: L min %.4f max %.2f, non-finite/non-positive %d; S finite: %s (min %.3f max %.3f); max |sum_v P0(v)L(v|b) - 1| = %.2e"
          % (kappa, mn, mx, bad, all(math.isfinite(s) for s in Ss), min(Ss), max(Ss), worstnorm))
# kappa = 0 failure
R = Rel(kappa=0.0)
for c, r in rows[:2000]:
    R.see_line(c); R.see_line(r); R.add_pair(c, r)
try:
    print(R.L("the", ["zz_unknown_cue_word"]))
except ZeroDivisionError as e:
    print("kappa=0, unknown cue word: ZeroDivisionError (0/0) as the document says")
# unknown-reply-word bias at scale
R = Rel(kappa=2.0)
for c, r in rows[:2000]:
    R.see_line(c); R.see_line(r); R.add_pair(c, r)
Ls = [R.L("zz_unknown_reply_word", c) for c, r in rows[2000:2500]]
print("kappa=2: L(never-seen reply word | b) over 500 held-out lines: mean %.3f, min %.3f, max %.3f; share with L<1: %.3f"
      % (sum(Ls) / len(Ls), min(Ls), max(Ls), sum(1 for x in Ls if x < 1 - 1e-12) / len(Ls)))
