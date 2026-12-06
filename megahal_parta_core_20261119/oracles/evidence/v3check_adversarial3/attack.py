import io, contextlib, itertools, random, sys
from collections import defaultdict
REF = r"c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/proposal_ref/ref2.py"
ns = {}
with contextlib.redirect_stdout(io.StringIO()):
    exec(compile(open(REF, encoding="utf-8").read(), REF, "exec"), ns)
Tab, occ_index, min_switches, min_switches_dp = ns["Tab"], ns["occ_index"], ns["min_switches"], ns["min_switches_dp"]
START, END = ns["START"], ns["END"]
unsure = ns["unsure"]


def tabs(lines):
    f, b = Tab(), Tab(True)
    for lid, ws in lines.items():
        f.learn(ws, lid)
        b.learn(ws, lid)
    return f, b


def mixdist(TV, TH, ctx, tau, beta):
    """list of (word, table, prob) per text section 3.8 (independent of ref2's hand-wired path)"""
    x1 = tuple(ctx[-1:])
    inV, inH = TV.n(1, x1) > 0, (TH is not None and TH.n(1, x1) > 0)
    if inV and inH:
        m = beta * unsure(TV, ctx)
    elif not inH:
        m = 0.0
    else:
        m = 1.0
    out = []
    if inV and m < 1:
        for w, p in TV.G(ctx, tau).items():
            out.append((w, "voice", (1 - m) * p))
    if inH and m > 0:
        for w, p in TH.G(ctx, tau).items():
            out.append((w, "heard", m * p))
    return out


def enum_walks(V, H, seed, tau, beta, maxlen=6):
    """Exhaustive enumeration of seeded (or START) walks."""
    Vf, Vb = tabs(V)
    Hf, Hb = tabs(H) if H else (None, None)
    res = defaultdict(list)

    def fwd(ctx, words, tabs_, p, n):
        if n >= maxlen:
            yield words, tabs_, p, True
            return
        for w, t, q in mixdist(Vf, Hf, ctx[-2:], tau, beta):
            if q <= 0:
                continue
            if w == END:
                yield words, tabs_ + [("END", t)], p * q, False
            else:
                yield from fwd(ctx + [w], words + [w], tabs_ + [(w, t)], p * q, n + 1)

    def bwd(ctx, words, tabs_, p, n):
        if n >= maxlen:
            yield words, tabs_, p, True
            return
        for w, t, q in mixdist(Vb, Hb, ctx[-2:], tau, beta):
            if q <= 0:
                continue
            if w == START:
                yield words, [("START", t)] + tabs_, p * q, False
            else:
                yield from bwd(ctx + [w], [w] + words, [(w, t)] + tabs_, p * q, n + 1)

    if seed is None:
        for words, tb, p, cut in fwd([START], [], [], 1.0, 0):
            res[" ".join(words)].append((p, tb, cut, False))
    else:
        for fw, ftb, p, fcut in fwd([seed], [], [], 1.0, 0):
            f1 = fw[0] if fw else END
            for bw, btb, p2, bcut in bwd([f1, seed], [], [], p, 0):
                res[" ".join(bw + [seed] + fw)].append((p2, btb + [(seed, "seed")] + ftb, fcut, bcut))
    return res


def X(reply, lines):
    occ = occ_index(lines)
    return min_switches(reply.split(), occ), min_switches_dp(reply.split(), occ)


def all_min_covers(reply, lines):
    occ = occ_index(lines)
    seq = [START] + reply.split() + [END]
    best = min_switches_dp(reply.split(), occ)
    covers = []
    n = len(seq)
    for cuts in itertools.combinations(range(1, n), best):
        bounds = [0] + list(cuts) + [n]
        runs = []
        ok = True
        for a, b in zip(bounds, bounds[1:]):
            seg = seq[a:b]
            ls = set()
            for lid, ws in lines.items():
                s = [START] + ws + [END]
                for i in range(len(s) - len(seg) + 1):
                    if s[i:i + len(seg)] == seg:
                        ls.add(lid)
            if not ls:
                ok = False
                break
            runs.append((" ".join(seg), sorted(ls, key=str)))
        if ok:
            covers.append(runs)
    return best, covers


print("=== 0. reviewer fixtures re-derived with an independent enumerator")
r = enum_walks({"v1": "a b z".split()}, {"h1": "d b c".split()}, "b", 0, 1.0)
for k, v in sorted(r.items()):
    print("  mixed seed b:", repr(k), "P =", sum(x[0] for x in v), "tables", [x[1] for x in v])
print("  total", sum(x[0] for v in r.values() for x in v))
r = enum_walks({1: "a b c d e".split(), 2: "x b c d y".split()}, None, None, 0, 0.0, maxlen=10)
print("  overlap from START tau0:", {k: sum(x[0] for x in v) for k, v in r.items()})
print("  X(a b c d y) =", X("a b c d y", {1: "a b c d e".split(), 2: "x b c d y".split()}))

print("\n=== 1. document's own worked examples: minimal coverings are not unique")
EXL = {1: "i love my dog".split(), 2: "i love my cat".split(), 3: "my name is hal".split(), 4: "i like green tea".split()}
print("  tiny   :", all_min_covers("i love my name is hal", EXL))
print("  overlap:", all_min_covers("a b c d y", {1: "a b c d e".split(), 2: "x b c d y".split()}))
print("  mixed  :", all_min_covers("a b c", {"v1": "a b z".split(), "h1": "d b c".split()}))

print("\n=== 2. run class vs table drawn from (borrowing on)")
V, H = {"v1": "a b c".split()}, {"h1": "x b c y".split()}
r = enum_walks(V, H, None, 0, 1.0, maxlen=8)
for k, v in sorted(r.items()):
    for p, tb, fc, bc in v:
        print("  2a reply", repr(k), "P", p, "tables", tb, "X", X(k, {**V, **H}))
print("  2a covers of 'a b c y':", all_min_covers("a b c y", {**V, **H}))
V, H = {"v1": "a b z".split()}, {"h1": "a b c".split()}
r = enum_walks(V, H, None, 0, 1.0, maxlen=8)
for k, v in sorted(r.items()):
    for p, tb, fc, bc in v:
        print("  2b reply", repr(k), "P", p, "tables", tb, "X voice+heard", X(k, {**V, **H}))
V, H = {"v1": "a b c".split(), "v2": "x c e".split()}, {"h1": "a b c e".split()}
r = enum_walks(V, H, None, 1, 1.0, maxlen=8)
for k, v in sorted(r.items()):
    if k == "a b c e":
        for p, tb, fc, bc in v:
            print("  2c reply", repr(k), "P", round(p, 5), "tables", [t for _, t in tb], "X voice+heard", X(k, {**V, **H}), "X voice only", X(k, V))
r0 = enum_walks(V, None, None, 1, 0.0, maxlen=8)
print("  2c at beta=0 same reply P =", sum(x[0] for x in r0["a b c e"]), "X over voice", X("a b c e", V), " (reply is identical to heard line h1)")
V, H = {"v1": "a b c".split()}, {"h1": "a b c".split()}
print("  2d identical line in voice and heard:", all_min_covers("a b c", {**V, **H}))

print("\n=== 3. length guard (no END / no START drawn)")
V = {1: "a b c d e f g".split()}
r = enum_walks(V, None, None, 0, 0.0, maxlen=4)
for k, v in r.items():
    print("  3a fwd from START, guard 4:", repr(k), [(p, "cut" if fc else "END") for p, tb, fc, bc in v], "X as the text defines it (END appended)", X(k, V))
r = enum_walks(V, None, "d", 0, 0.0, maxlen=2)
for k, v in r.items():
    print("  3b seed d, guard 2 per direction:", repr(k), [(p, fc, bc) for p, tb, fc, bc in v], "X", X(k, V))
V = {1: "a b a".split()}
r = enum_walks(V, None, None, 1, 0.0, maxlen=4)
for k, v in r.items():
    print("  3c loop corpus tau1 guard 4:", repr(k), [(round(p, 4), "cut" if fc else "END") for p, tb, fc, bc in v], "X", X(k, V))

print("\n=== 4. X counts boundary switches and same-line jumps")
V = {1: "b x".split(), 2: "y c".split(), 3: "a b c d".split()}
r = enum_walks(V, None, None, 1, 0.0, maxlen=8)
print("  4a reply 'b c' P", sum(x[0] for x in r.get("b c", [])), "X", X("b c", V), "covers", all_min_covers("b c", V))
V = {1: "a b a c".split()}
r = enum_walks(V, None, None, 1, 0.0, maxlen=8)
print("  4b one-line corpus reply 'a c' P", sum(x[0] for x in r.get("a c", [])), "X", X("a c", V), all_min_covers("a c", V))

print("\n=== 5. own-line learning on: a re-said splice reads X = 0")
L = dict(EXL)
print("  before", X("i love my name is hal", L))
L["self1"] = "i love my name is hal".split()
print("  after the splice is a self line", X("i love my name is hal", L))

print("\n=== 6. unknown symbol / empty reply: greedy vs dp")
print("  'i love zebra'", X("i love zebra", EXL))
print("  empty reply", X("", EXL))

print("\n=== 7. depth-1 count at tau = 0 (dial off)")
for y in ("i love my dog", "my name is hal"):
    print("  fwd", y, ns["ledger_fwd"](y.split())[1:])
for j in range(4):
    rows = ns["ledger_seeded"]("i love my dog".split(), j)
    print("  seeded 'i love my dog' seed", "i love my dog".split()[j], "depth-1 words:", sum(1 for r_ in rows if r_[1] == 1),
          "P at tau 0:", ns["p_seeded"]("i love my dog".split(), j, 0))

print("\n=== 8. broader random check: seeded + borrowed walks over two classes, and arbitrary strings")
rng = random.Random(11)
stats = defaultdict(int)


def sample_walk(V, H, seed, tau, beta, rng, maxlen=30):
    Vf, Vb = tabs(V)
    Hf, Hb = tabs(H)

    def step(TV, TH, ctx):
        d = mixdist(TV, TH, ctx[-2:], tau, beta)
        tot = sum(p for _, _, p in d)
        assert abs(tot - 1) < 1e-9, (tot, ctx)
        return rng.choices([(w, t) for w, t, _ in d], weights=[p for _, _, p in d])[0]
    fw, tb = [], []
    ctx = [seed] if seed else [START]
    cut = False
    while True:
        if len(fw) >= maxlen:
            cut = True
            break
        w, t = step(Vf, Hf, ctx)
        if w == END:
            break
        fw.append(w)
        tb.append(t)
        ctx.append(w)
    if not seed:
        return fw, tb, cut
    bw, btb = [], []
    ctx = [fw[0] if fw else END, seed]
    while True:
        if len(bw) >= maxlen:
            cut = True
            break
        w, t = step(Vb, Hb, ctx)
        if w == START:
            break
        bw.insert(0, w)
        btb.insert(0, t)
        ctx.append(w)
    return bw + [seed] + fw, btb + ["seed"] + tb, cut


for trial in range(400):
    alphabet = "abcdefg"[: rng.randint(3, 7)]
    V = {("v", i): [rng.choice(alphabet) for _ in range(rng.randint(1, 7))] for i in range(rng.randint(1, 6))}
    H = {("h", i): [rng.choice(alphabet) for _ in range(rng.randint(1, 7))] for i in range(rng.randint(1, 6))}
    allL = {**V, **H}
    occ = occ_index(allL)
    occV = occ_index(V)
    stored = {tuple(ws) for ws in allL.values()}
    tri = set()
    for ws in allL.values():
        s = [START] + ws + [END]
        for i in range(len(s) - 2):
            tri.add(tuple(s[i:i + 3]))
    vvocab = sorted({w for ws in V.values() for w in ws})

    def cuts_lr(seq):
        active = {(l, 0) for l in allL}
        res = []
        for k in range(1, len(seq)):
            nxt = {(l, p) for (l, p) in occ[seq[k]] if (l, p - 1) in active}
            if not nxt:
                res.append(k)
                nxt = set(occ[seq[k]])
            active = nxt
        return res

    def cuts_rl(seq):
        active = set(occ[seq[-1]])
        res = []
        for k in range(len(seq) - 2, -1, -1):
            nxt = {(l, p) for (l, p) in occ[seq[k]] if (l, p + 1) in active}
            if not nxt:
                res.append(k + 1)
                nxt = set(occ[seq[k]])
            active = nxt
        return sorted(res)

    for _ in range(30):
        tau = rng.choice([0, 0.5, 1])
        beta = rng.choice([0, 0.3, 1])
        seed = rng.choice(vvocab + [None])
        out, tb, cut = sample_walk(V, H if beta > 0 else {}, seed, tau, beta, rng)
        if cut:
            stats["cut by guard (skipped)"] += 1
            continue
        lines_for_X = allL if beta > 0 else V
        occx = occ if beta > 0 else occV
        a, _ = min_switches(out, occx)
        d = min_switches_dp(out, occx)
        stats["walks"] += 1
        stats["seeded walks"] += (seed is not None)
        stats["greedy != dp"] += (a != d)
        st = stored if beta > 0 else {tuple(ws) for ws in V.values()}
        stats["zero <=> whole stored line FAILED"] += ((a == 0) != (tuple(out) in st))
        s = [START] + out + [END]
        if beta > 0:
            un = sum(1 for i in range(len(s) - 2) if tuple(s[i:i + 3]) not in tri)
            stats["unattested 3-windows > 2X (beta>0)"] += (un > 2 * a)
            stats["beta>0 walks"] += 1
            nb = sum(1 for t in tb if t == "heard")
            stats["beta>0 walks with X>0"] += (a > 0)
            if a > 0:
                c1, c2 = cuts_lr(s), cuts_rl(s)
                assert len(c1) == len(c2) == a, (c1, c2, a)
                stats["beta>0, X>0: cut positions not unique"] += (c1 != c2)
            if all(w in occV for w in out):
                aV, _ = min_switches(out, occV)
                if nb == 0 and a < aV:
                    stats["no borrowed word, yet heard lines lower X below the voice-only X"] += 1
                if nb > 0 and a == aV:
                    stats["borrowed words present, yet a voice-only cover has the same X"] += 1
        else:
            triV = set()
            for ws in V.values():
                sv = [START] + ws + [END]
                for i in range(len(sv) - 2):
                    triV.add(tuple(sv[i:i + 3]))
            un = sum(1 for i in range(len(s) - 2) if tuple(s[i:i + 3]) not in triV)
            stats["unattested 3-windows > 2X (beta=0)"] += (un > 2 * a)
            if tau == 0:
                stats["tau0 beta0 walks"] += 1
                stats["tau0 beta0 unattested 3-window"] += (un > 0)
                stats["tau0 beta0 walks with X>0"] += (a > 0)
            stats["beta=0 walks with X>0"] += (a > 0)
            if a > 0:
                occ_save = occ
                occ = occV
                allL_save = allL
                allL = V
                c1, c2 = cuts_lr(s), cuts_rl(s)
                occ, allL = occ_save, allL_save
                stats["beta=0, X>0: cut positions not unique"] += (c1 != c2)
    for _ in range(30):
        out = [rng.choice(alphabet) for _ in range(rng.randint(0, 9))]
        if any(w not in occ for w in out):
            stats["arbitrary strings with an unknown symbol (skipped)"] += 1
            continue
        a, _ = min_switches(out, occ)
        d = min_switches_dp(out, occ)
        stats["arbitrary strings"] += 1
        stats["arbitrary: greedy != dp"] += (a != d)
        stats["arbitrary: zero <=> stored FAILED"] += ((a == 0) != (tuple(out) in stored))
for k, v in stats.items():
    print("  ", k, v)
