"""Section 3.10: what does D say about a reply generated from the voice counts?  Voice and heard are two random,
equal-character samples of the SAME human source (pool replies), so there is no real voice difference to find."""
import json, random, sys, math
from collections import defaultdict
sys.path.insert(0, "lp")
from letter_prior import LetterPrior
from alphabet import normalize
POOL, NL = sys.argv[1], int(sys.argv[2])
def words(s):
    out, cur = [], []
    for ch in s:
        if ch.isalnum(): cur.append(ch.lower())
        elif cur: out.append("".join(cur)); cur = []
    if cur: out.append("".join(cur))
    return out
rng = random.Random(5)
rep = []
with open(POOL, encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        if r["corpus"] != "personachat": rep.append(r["response"])
rng.shuffle(rep)
A_lines, B_lines, held = rep[:NL], rep[NL:2 * NL], rep[2 * NL:2 * NL + 300]
def equalise(a, b):                       # equal character counts: drop lines from the larger set
    ca = sum(len(normalize(x)) for x in a); cb = sum(len(normalize(x)) for x in b)
    big, small, cs = (a, b, cb) if ca > cb else (b, a, ca)
    big = list(big)
    while sum(len(normalize(x)) for x in big) > cs and len(big) > 1: big.pop()
    return (big, small) if ca > cb else (small, big)
A_lines, B_lines = equalise(A_lines, B_lines)
def lp(lines):
    m = LetterPrior()
    for x in lines: m.update(x)
    return m
START, END = "<s>", "</s>"
def table(lines):
    c1 = defaultdict(lambda: defaultdict(int)); c2 = defaultdict(lambda: defaultdict(int))
    for x in lines:
        s = [START] + words(x) + [END]
        for i in range(1, len(s)):
            c1[s[i - 1]][s[i]] += 1
            if i >= 2: c2[(s[i - 2], s[i - 1])][s[i]] += 1
    return c1, c2
def walk(c1, c2, tau, r):
    out = [START]
    while len(out) < 40:
        d1 = c1[out[-1]]; n1 = sum(d1.values()); g = {w: c / n1 for w, c in d1.items()}
        if len(out) >= 2 and (out[-2], out[-1]) in c2:
            d2 = c2[(out[-2], out[-1])]; n2 = sum(d2.values()); q2 = len(d2)
            g = {w: (d2.get(w, 0) + tau * q2 * g[w]) / (n2 + tau * q2) for w in g}
        ws = list(g); w = r.choices(ws, weights=[g[x] for x in ws])[0]
        if w == END: break
        out.append(w)
    return " ".join(out[1:])
def D(text, mv, mh):
    a, b = mv.bits(text), mh.bits(text)
    return None if not a["chars"] else b["bpc"] - a["bpc"]
mA, mB = lp(A_lines), lp(B_lines)
print(f"voice lines {len(A_lines)} chars {mA.chars}; heard lines {len(B_lines)} chars {mB.chars}; same source, random split")
c1, c2 = table(A_lines); Aset = {" ".join(words(x)) for x in A_lines}
r = random.Random(9)
for tau in (0.0, 1.0):
    gen = [walk(c1, c2, tau, r) for _ in range(400)]; gen = [g for g in gen if g]
    new = [g for g in gen if g not in Aset]
    for name, xs in (("all walks", gen), ("walks that are not a verbatim voice line", new)):
        ds = [D(g, mA, mB) for g in xs]; ds = [d for d in ds if d is not None]
        print(f"tau={tau} {name}: n={len(ds)} mean D {sum(ds)/len(ds):+.3f} bits/char, D>0 in {sum(1 for d in ds if d > 0)/len(ds):.3f}")
ds = [D(h, mA, mB) for h in held]; ds = [d for d in ds if d is not None]
print(f"control, held-out human lines from the same source: n={len(ds)} mean D {sum(ds)/len(ds):+.3f}, D>0 in {sum(1 for d in ds if d > 0)/len(ds):.3f}")
# label-permutation null on the training lines, generated text fixed (tau=1, non-verbatim)
gen = [walk(c1, c2, 1.0, r) for _ in range(300)]; gen = [g for g in gen if g and g not in Aset]
obs = sum(D(g, mA, mB) for g in gen) / len(gen)
allv = A_lines + B_lines; null = []
for k in range(20):
    rr = random.Random(100 + k); p = allv[:]; rr.shuffle(p)
    a, b = equalise(p[:len(A_lines)], p[len(A_lines):])
    ma, mb = lp(a), lp(b)
    null.append(sum(D(g, ma, mb) for g in gen) / len(gen))
print(f"permutation null (20 label shuffles, line level): observed mean D {obs:+.3f}; null range {min(null):+.3f} .. {max(null):+.3f}")
