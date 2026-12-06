import sys, os, json, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import *

POOL = "c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v4/experiments/ctp/pool/pool.jsonl"
rows = []
with open(POOL, encoding="utf-8") as fh:
    for line in fh:
        d = json.loads(line)
        r, c = tok(d["response"]), tok(d["context"])
        if r and c:
            rows.append((c, r))
        if len(rows) >= 6000:
            break
replies = [r for _, r in rows]
cues = [c for c, _ in rows]

# ---------------- voice cap: c_V = c_seed + min(c_self, 1 + c_seed)
seed_lines = replies[:1000]
rng = random.Random(5)
self_lines = replies[2000:2600] + [seed_lines[i] for i in range(50) for _ in range(5)] + [replies[2000]] * 7
fs, bs = build(seed_lines)
fo, bo = build(self_lines)


def cap_merge(ts, to):
    t = Tables()
    for k in range(3):
        keys = set(ts.c[k].keys()) | set(to.c[k].keys())
        for ctx in keys:
            ws = set(ts.c[k].get(ctx, {}).keys()) | set(to.c[k].get(ctx, {}).keys())
            for w in ws:
                cs = ts.c[k][ctx].get(w, 0) if ctx in ts.c[k] else 0
                co = to.c[k][ctx].get(w, 0) if ctx in to.c[k] else 0
                v = cs + min(co, 1 + cs)
                assert v <= 2 * cs + 1
                if v > 0:
                    t.c[k][ctx][w] = v
    t.freeze()
    return t


fv, bv = cap_merge(fs, fo), cap_merge(bs, bo)
vocab = fv.vocab()
wo = [w for w in vocab if w != END]
print("voice (capped): n_0", fv.n(0, ()), "V", fv.V, " seed n_0", fs.n(0, ()), " self n_0", fo.n(0, ()))
# monotone across depth (needed for the support claim)
viol = 0
for (x2, x1), d in fv.c[2].items():
    for w, v in d.items():
        if fv.cnt(1, (x1,), w) <= 0:
            viol += 1
print("cells with c_V2 > 0 but c_V1 = 0:", viol)
worstP = worstG = 0.0; bad = 0
for i in range(200):
    kind = i % 4
    if kind == 0: x = rng.choice(list(fv.c[2].keys()))
    elif kind == 1: x = (rng.choice(wo), rng.choice(wo))
    elif kind == 2: x = ("zzunk", rng.choice(wo))
    else: x = (rng.choice(wo), "zzunk")
    worstP = max(worstP, abs(sum(fv.P(w, x) for w in vocab) + fv.P("zz_unseen", x) - 1))
    if kind < 3:
        for tau in (0, 0.5, 1):
            succ = set(fv.c[1][(x[-1],)].keys())
            tot = 0
            for w in vocab:
                g = fv.G(w, x, tau); tot += g
                bad += (g > 0 and w not in succ)
            worstG = max(worstG, abs(tot - 1))
print("capped voice: max|sum P - 1| = %.2e ; max|sum G - 1| = %.2e ; G mass off-support: %d" % (worstP, worstG, bad))
# own-line learning example: lock-in cap
x = tuple(seed_lines[0][:2]); w = seed_lines[0][2] if len(seed_lines[0]) > 2 else END
print("example cell", x, w, "seed", fs.cnt(2, x, w), "self", fo.cnt(2, x, w), "voice", fv.cnt(2, x, w))

# ---------------- borrowing mix
voice_lines = replies[:1000]
heard_lines = cues[3000:4000]
fV, bV = build(voice_lines)
fH, bH = build(heard_lines)
Vv = set(fV.vocab()) - {END}; Hv = set(fH.vocab()) - {END}
print("\nvoice types", len(Vv), "heard types", len(Hv), "voice-only", len(Vv - Hv), "heard-only", len(Hv - Vv))


def eV(x, reading):
    if reading == "full":      # e_V at the context actually used (two words when two are available)
        k = len(x)
        n = fV.n(k, x)
        return fV.q(k, x) / (n + fV.q(k, x)) if n > 0 else 1.0
    else:                      # e_V at the last word only
        n = fV.n(1, x[-1:])
        return fV.q(1, x[-1:]) / (n + fV.q(1, x[-1:])) if n > 0 else 1.0


def mix(x, beta, tau, reading):
    """returns (dist over (word, source)), mass, case)"""
    e = eV(x, reading)
    vdef = fV.n(1, x[-1:]) > 0
    hdef = fH.n(1, x[-1:]) > 0
    d = {}
    if vdef:
        for w, p in fV.Gdist(x, tau).items():
            d[(w, "voice")] = (1 - beta * e) * p
    if hdef:
        for w, p in fH.Gdist(x, tau).items():
            d[(w, "heard")] = beta * e * p
    case = "both" if (vdef and hdef) else ("voice-only ctx" if vdef else ("heard-only ctx" if hdef else "neither"))
    return {k: v for k, v in d.items() if v > 0}, sum(d.values()), case, e


# constructed edge cases
xv = sorted(Vv - Hv)[0]; xh = sorted(Hv - Vv)[0]
for beta in (0.3, 1.0):
    for name, x in (("last word seen in both", ("i",)), ("last word unseen in HEARD", (xv,)),
                    ("last word unseen in VOICE", (xh,)), ("unseen in both", ("zzunk",))):
        d, mass, case, e = mix(x, beta, 1, "full")
        print("  beta=%.1f %-28s ctx=%-14s e_V=%.3f  total mass of G = %.4f" % (beta, name, x, e, mass))

# how often does it happen in real walks
for reading in ("full", "last"):
    for beta in (0.3, 1.0):
        rng = random.Random(99)
        steps = short = 0; cases = {}
        borrowed = total_words = 0; after_first = [0, 0]; dead = 0
        for j in range(1000):
            x = (START,); seen_b = False; n = 0
            while n < 40:
                d, mass, case, e = mix(x, beta, 1, reading)
                steps += 1
                if abs(mass - 1) > 1e-9:
                    short += 1; cases[case] = cases.get(case, 0) + 1
                if not d:
                    dead += 1; break
                (w, srcname) = sample(d, rng)
                if w == END: break
                # "borrowed" = came from the heard component
                total_words += 1; isb = srcname == "heard"; borrowed += isb
                if seen_b:
                    after_first[0] += 1; after_first[1] += isb
                seen_b = seen_b or isb
                x = (x[-1], w); n += 1
        print("  e_V reading=%-4s beta=%.1f: steps %d, steps where G does not sum to 1: %d %s, dead ends %d; borrowed share %.3f; borrowed share after first borrow %.3f"
              % (reading, beta, steps, short, cases, dead, borrowed / total_words, after_first[1] / max(1, after_first[0])))

# ---------------- verbatim rate vs corpus size at tau 0 / 1 (START-forward walks)
print()
for size in (350, 2000):
    vl = replies[:size]
    f, b = build(vl)
    verb = set(tuple(v) for v in vl)
    for tau in (0, 1):
        rng = random.Random(31)
        nv = 0
        for j in range(1000):
            words, rec, ended, started = walk(f, b, None, tau, rng)
            nv += tuple(words) in verb
        print("  %d lines, tau=%d, START-forward walks: verbatim training line %d / 1000" % (size, tau, nv))
