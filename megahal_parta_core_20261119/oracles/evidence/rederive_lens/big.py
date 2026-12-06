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
voice = [r for _, r in rows[:2000]]
partner_lines = [c for c, _ in rows[2000:4000]]
f, b = build(voice)
vocab = f.vocab()
words_only = [w for w in vocab if w != END]
print("voice lines", len(voice), "tokens n_0", f.n(0, ()), "V", f.V)
rng = random.Random(12345)

# ---------- (a) scoring estimator sums to 1
def rand_contexts(rng, n):
    out = []
    seen2 = [k for k in f.c[2].keys()]
    for i in range(n):
        kind = i % 5
        if kind == 0:
            out.append(rng.choice(seen2))                                   # seen two-word context
        elif kind == 1:
            out.append((rng.choice(words_only), rng.choice(words_only)))    # mostly unseen pair, last word known
        elif kind == 2:
            out.append(("zzunk1", rng.choice(words_only)))                  # unknown older word
        elif kind == 3:
            out.append((rng.choice(words_only), "zzunk2"))                  # unknown last word
        else:
            out.append(("zzunk1", "zzunk2"))                                # both unknown
    return out

worst = 0.0
kinds = [0, 0, 0]
for x in rand_contexts(rng, 200):
    s = sum(f.P(w, x) for w in vocab) + f.P("zz_never_seen", x)
    worst = max(worst, abs(s - 1))
    if f.n(2, x) > 0: kinds[0] += 1
    elif f.n(1, x[1:]) > 0: kinds[1] += 1
    else: kinds[2] += 1
print("(a) 200 contexts [seen at k=2 / only k=1 / only k=0] =", kinds, " max |sum-1| = %.3e" % worst)
# one-word and empty contexts too
worst = max(abs(sum(f.P(w, x) for w in vocab) + f.P("zz", x) - 1) for x in [(), (START,), ("the",), ("zz",), (START, "i")])
print("    short contexts max |sum-1| = %.3e" % worst)
# does it sum to 1 WITHOUT the unknown bucket? (shows the bucket is needed)
x = rng.choice(list(f.c[2].keys()))
print("    without unknown bucket at", x, ":", sum(f.P(w, x) for w in vocab))

# ---------- (b) generation estimator
for tau in (0, 0.5, 1):
    worst = 0.0; bad_support = 0; nctx = 0
    ctxs = [rng.choice(list(f.c[2].keys())) for _ in range(100)] \
         + [(rng.choice(words_only), rng.choice(words_only)) for _ in range(60)] \
         + [(rng.choice(words_only),) for _ in range(30)] + [(START,)] * 10
    for x in ctxs:
        succ = set(w for w, v in f.c[1][(x[-1],)].items() if v > 0)
        tot = 0.0
        for w in vocab:
            g = f.G(w, x, tau)
            tot += g
            if g > 0 and w not in succ:
                bad_support += 1
        worst = max(worst, abs(tot - 1)); nctx += 1
    print("(b) tau=%.1f  %d contexts  max |sum G - 1| = %.3e  mass on unattested successors: %d" % (tau, nctx, worst, bad_support))
try:
    f.G("the", ("zzunk",), 1)
except ZeroDivisionError:
    print("    G_1(w | unknown word) = 0/0 (no rule in the document; unreachable in a voice-only walk)")

# ---------- (c) the full walk
pairs, tris = attested_sets(voice)
N = len(voice)
df = {}
for ws in voice:
    for w in set(ws):
        df[w] = df.get(w, 0) + 1
idf = lambda w: math.log((N + 1) / (df[w] + 1))


def pick_seed(line, rng):
    cand = sorted(set(w for w in line if w in df))
    if not cand:
        return None
    wts = [idf(w) for w in cand]
    if sum(wts) <= 0:
        return "ALLZERO"
    r = rng.random() * sum(wts); acc = 0
    for w, wt in zip(cand, wts):
        acc += wt
        if r < acc:
            return w
    return cand[-1]


verb = set(tuple(v) for v in voice)
for end_ctx in ("mapped", "literal"):
    for tau in (0, 0.5, 1):
        rng = random.Random(777)
        n_pair = bad_pair = n_pair_b = bad_pair_b = 0
        n_tri = bad_tri = n_tri_b = bad_tri_b = 0
        seed_span = bad_seed_span = 0
        seed_span_b = bad_seed_span_b = 0
        nstart = n_end_first = guard_hits = nverb = 0
        dead_branch = 0
        for j in range(1000):
            seed = pick_seed(partner_lines[j], rng)
            assert seed != "ALLZERO"
            words, rec, ended, started = walk(f, b, seed, tau, rng, end_ctx=end_ctx)
            if seed is None: nstart += 1
            if not (ended and started): guard_hits += 1
            if tuple(words) in verb: nverb += 1
            for (w, d, ctx) in rec:
                if len(ctx) == 2:
                    t = f if d == "f" else b
                    if t.n(2, ctx) == 0: dead_branch += 1
            if seed is not None and rec[0][0] == END: n_end_first += 1
            # windows without boundary markers
            for i in range(len(words) - 1):
                n_pair += 1; bad_pair += (words[i], words[i + 1]) not in pairs
            for i in range(len(words) - 2):
                n_tri += 1; bad_tri += tuple(words[i:i + 3]) not in tris
            # with boundary markers (only where the walk really produced that boundary)
            s = ([START] if started else []) + words + ([END] if ended else [])
            for i in range(len(s) - 1):
                n_pair_b += 1; bad_pair_b += (s[i], s[i + 1]) not in pairs
            for i in range(len(s) - 2):
                n_tri_b += 1; bad_tri_b += tuple(s[i:i + 3]) not in tris
            if seed is not None:
                k = None
                # position of seed in s: number of backward words (+1 if START present)
                nb = sum(1 for (w, d, ctx) in rec if d == "b" and w != END)
                k = nb + (1 if started else 0)
                assert s[k] == seed
                if 0 < k < len(s) - 1:
                    win = tuple(s[k - 1:k + 2])
                    inner = (win[0] != START and win[2] != END)
                    seed_span_b += 1; bad_seed_span_b += win not in tris
                    if inner:
                        seed_span += 1; bad_seed_span += win not in tris
        print("(c) end_ctx=%-7s tau=%.1f | START-walks %d, forward half empty (seed line-final) %d, guard hits %d, verbatim %d"
              % (end_ctx, tau, nstart, n_end_first, guard_hits, nverb))
        print("      pairs: %d checked, %d unattested | with boundaries: %d checked, %d unattested" % (n_pair, bad_pair, n_pair_b, bad_pair_b))
        print("      3-windows: %d checked, %d unattested | with boundaries: %d checked, %d unattested" % (n_tri, bad_tri, n_tri_b, bad_tri_b))
        print("      windows centred on seed: inner %d / bad %d | incl. boundary %d / bad %d ; steps using the 'otherwise' branch: %d"
              % (seed_span, bad_seed_span, seed_span_b, bad_seed_span_b, dead_branch))

# ---------- (d at scale) switch points: structural zero at tau=0, and reading disagreement at tau=1
def ledger_any(words):
    return ledger_forward(f, words)

for tau in (0, 1):
    rng = random.Random(4242)
    nonverb = 0; sw_total = {"notsuperset": 0, "disjoint": 0}; disagree = 0
    d2_changes = 0; replies_with_d2_change = 0; nonverb_zero_sw = 0
    for j in range(1000):
        words, rec, ended, started = walk(f, b, None, tau, rng)
        led = ledger_forward(f, words) if ended else ledger_forward(f, words)[:-1]
        a = switch_points(led, "notsuperset"); d = switch_points(led, "disjoint")
        sw_total["notsuperset"] += len(a); sw_total["disjoint"] += len(d)
        disagree += (len(a) != len(d))
        ch = 0
        for i in range(1, len(led)):
            if led[i][1] == 2 and not (set(led[i][3]) & set(led[i - 1][3])):
                ch += 1
        d2_changes += ch; replies_with_d2_change += ch > 0
        isverb = tuple(words) in verb
        nonverb += not isverb
        nonverb_zero_sw += (not isverb) and len(a) == 0
    print("(d) START-forward walks tau=%d: non-verbatim %d/1000; switch points total (not-superset reading) %d, (disjoint reading) %d, replies where the two readings differ %d"
          % (tau, nonverb, sw_total["notsuperset"], sw_total["disjoint"], disagree))
    print("      non-verbatim replies with ZERO switch points: %d ; depth-2 words whose lines share nothing with the previous word's lines: %d (in %d replies)"
          % (nonverb_zero_sw, d2_changes, replies_with_d2_change))
