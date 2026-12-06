import json, random, sys
from collections import Counter
from core import Tables, START, END, words

POOL = "c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v4/experiments/ctp/pool/pool.jsonl"
MAXLEN = 40

rows = []
skipped = 0
with open(POOL, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        o = json.loads(line)
        c, r = o.get("context"), o.get("response")
        if not isinstance(c, str) or not isinstance(r, str):
            skipped += 1
            continue
        cw, rw = words(c), words(r)
        if not cw or not rw:   # GUESS: "usable" = both sides have at least one word
            skipped += 1
            continue
        rows.append((cw, rw))
        if len(rows) == 1000:
            break
print("rows", len(rows), "skipped before reaching 1000:", skipped)

V, Hd = Tables(False), Tables(False)
for i, (cw, rw) in enumerate(rows):
    V.learn(i, rw)
    Hd.learn(i, cw)
print("voice types", V.V, "tokens", V.n(0, ()), " heard types", Hd.V, "tokens", Hd.n(0, ()))
vctx = set(k[0] for k in V.c[1]); hctx = set(k[0] for k in Hd.c[1])
print("1-word contexts: voice", len(vctx), "heard", len(hctx), "both", len(vctx & hctx),
      "voice-only", len(vctx - hctx), "heard-only", len(hctx - vctx))


def unsure_V(ctx):
    if len(ctx) == 2 and V.seen(2, ctx):
        return V.q(2, ctx) / (V.n(2, ctx) + V.q(2, ctx))
    c1 = ctx[-1:]
    return V.q(1, c1) / (V.n(1, c1) + V.q(1, c1))


def step(ctx, tau, beta):
    """returns (case, mix, GV, GH) or raises"""
    x1 = ctx[-1]
    inV, inH = V.seen(1, (x1,)), Hd.seen(1, (x1,))
    if inV and inH:
        return "both", beta * unsure_V(ctx), V.G(ctx, tau), Hd.G(ctx, tau)
    if inV and not inH:
        return "no_heard", 0.0, V.G(ctx, tau), None
    if inH and not inV:
        return "no_voice", 1.0, None, Hd.G(ctx, tau)
    return "neither", None, None, None


def run(tau, beta, nwalks=1000, seed=20261115):
    rng = random.Random(seed)
    stats = Counter()
    worst = 0.0
    bad_sum = 0
    undefined = 0
    borrowed = 0
    total_words = 0
    unatt_pairs = 0
    unatt_pairs_voice = 0
    pairs = 0
    replies = set()
    guard = 0
    stored = set(tuple(r) for _, r in rows)
    whole = 0
    for _ in range(nwalks):
        ctx = (START,)
        out = []
        prev = START
        while True:
            case, mix, gv, gh = step(ctx, tau, beta)
            stats[case] += 1
            if case == "neither" or (gv is None and mix != 1.0) or (gh is None and mix != 0.0):
                undefined += 1
                break
            tot = 0.0
            if gv is not None:
                tot += (1 - mix) * sum(gv.values())
            if gh is not None:
                tot += mix * sum(gh.values())
            # also check each component is itself a distribution
            for g in (gv, gh):
                if g is not None and abs(sum(g.values()) - 1) > 1e-9:
                    stats["component_not_1"] += 1
            worst = max(worst, abs(tot - 1))
            if abs(tot - 1) > 1e-9:
                bad_sum += 1
            stats["steps"] += 1
            use_h = rng.random() < mix
            g = gh if use_h else gv
            ws_, ps_ = zip(*sorted(g.items()))
            w = rng.choices(ws_, weights=ps_)[0]
            pairs += 1
            inV = V.c[1].get((prev,), {}).get(w, 0) > 0
            inH = Hd.c[1].get((prev,), {}).get(w, 0) > 0
            if not (inV or inH):
                unatt_pairs += 1
            if not inV:
                unatt_pairs_voice += 1
            if w == END:
                break
            out.append(w)
            total_words += 1
            if use_h:
                borrowed += 1
            prev = w
            ctx = (ctx + (w,))[-2:]
            if len(out) >= MAXLEN:
                guard += 1
                break
        replies.add(tuple(out))
        if tuple(out) in stored:
            whole += 1
    print("tau=%s beta=%s: steps=%d  cases=%s" % (tau, beta, stats["steps"], {k: v for k, v in stats.items() if k != "steps"}))
    print("   worst |sum G - 1| = %.3e   steps with |sum-1|>1e-9: %d   undefined steps: %d" % (worst, bad_sum, undefined))
    print("   words=%d borrowed=%d (%.1f%%)  pairs=%d unattested in voice-or-heard=%d  not attested in voice=%d (%.1f%%)" %
          (total_words, borrowed, 100.0 * borrowed / max(1, total_words), pairs, unatt_pairs, unatt_pairs_voice, 100.0 * unatt_pairs_voice / pairs))
    print("   distinct replies=%d  guard hits=%d  whole stored voice line=%d" % (len(replies), guard, whole))


for tau in (1.0,):
    for beta in (0.0, 0.3, 1.0):
        run(tau, beta)
for tau in (0.0, 0.5):
    for beta in (0.3, 1.0):
        run(tau, beta)

# exhaustive: every (x2,x1) context reachable in principle: all voice/heard 2-contexts and 1-contexts
worst = 0.0; nctx = 0; undefined = 0
allctx = set(V.c[1]) | set(Hd.c[1]) | set(V.c[2]) | set(Hd.c[2])
for ctx in allctx:
    for beta in (0.3, 1.0):
        case, mix, gv, gh = step(ctx, 1.0, beta)
        if case == "neither":
            undefined += 1; continue
        tot = ((1 - mix) * sum(gv.values()) if gv else 0.0) + (mix * sum(gh.values()) if gh else 0.0)
        worst = max(worst, abs(tot - 1)); nctx += 1
print("exhaustive over %d context/beta cells: worst |sum-1| = %.3e, undefined = %d" % (nctx, worst, undefined))

# version-1-style two-way mix without the cases, to see what the three cases repair (for information)
def naive_sum(ctx, tau, beta):
    gv, gh = V.G(ctx, tau), Hd.G(ctx, tau)
    x1 = ctx[-1]
    if not V.seen(1, (x1,)):
        return None
    m = beta * unsure_V(ctx)
    return (1 - m) * sum(gv.values()) + m * (sum(gh.values()) if gh else 0.0)
bad = sum(1 for ctx in allctx if (naive_sum(ctx, 1.0, 0.3) is None or abs(naive_sum(ctx, 1.0, 0.3) - 1) > 1e-9))
print("for information: contexts where a case-free mix would not sum to 1 or is undefined:", bad, "of", len(allctx))

# cap formula
rng = random.Random(1)
viol = 0; n = 0; eq = 0
for _ in range(200000):
    cs = rng.choice([0, 0, 1, 2, 3, 5, 10, rng.randint(0, 1000)])
    cself = rng.choice([0, 1, 2, 3, 7, rng.randint(0, 100000)])
    cv = cs + min(cself, 1 + cs)
    n += 1
    if cv > 2 * cs + 1:
        viol += 1
    if cv == 2 * cs + 1:
        eq += 1
print("cap: %d synthetic cells, violations of c_V <= 2*c_seed+1: %d, cells at the bound: %d" % (n, viol, eq))
for cs in range(0, 4):
    for cself in range(0, 6):
        assert cs + min(cself, 1 + cs) <= 2 * cs + 1
print("cap grid 0..3 x 0..5 ok; note c_seed=0,c_self>=1 gives c_V=1 (a cell the seed never had)")
