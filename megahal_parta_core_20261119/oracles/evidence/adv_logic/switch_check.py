"""Section 3.6: does 'switch points per reply' see recombination at tau = 0?  Voice = 349 human pool replies."""
import json, random, sys
from collections import defaultdict
POOL = sys.argv[1]
def words(s):
    out, cur = [], []
    for ch in s:
        if ch.isalnum(): cur.append(ch.lower())
        elif cur: out.append("".join(cur)); cur = []
    if cur: out.append("".join(cur))
    return out
rng = random.Random(5); rep = []
with open(POOL, encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        if r["corpus"] != "personachat": rep.append(r["response"])
rng.shuffle(rep); lines = [words(x) for x in rep[:349]]; lines = [x for x in lines if x]
START, END = "<s>", "</s>"
c1 = defaultdict(lambda: defaultdict(list)); c2 = defaultdict(lambda: defaultdict(list))
for li, x in enumerate(lines):
    s = [START] + x + [END]
    for i in range(1, len(s)):
        c1[s[i - 1]][s[i]].append((li, i))
        if i >= 2: c2[(s[i - 2], s[i - 1])][s[i]].append((li, i))
full = {" ".join(x) for x in lines}
r = random.Random(1)
def walk(tau):
    out = [START]; led = []
    while len(out) < 40:
        d1 = c1[out[-1]]; n1 = sum(len(v) for v in d1.values())
        depth2 = len(out) >= 2 and (out[-2], out[-1]) in c2
        if depth2:
            d2 = c2[(out[-2], out[-1])]; n2 = sum(len(v) for v in d2.values()); q2 = len(d2)
            # two-stage draw, equal in distribution to the document's G_2: depth 2 with prob n2/(n2+tau*q2), else depth 1
            if r.random() < n2 / (n2 + tau * q2):
                ws = list(d2); w = r.choices(ws, weights=[len(d2[x]) for x in ws])[0]; led.append((w, 2, d2[w]))
            else:
                ws = list(d1); w = r.choices(ws, weights=[len(d1[x]) for x in ws])[0]; led.append((w, 1, d1[w]))
        else:
            ws = list(d1); w = r.choices(ws, weights=[len(d1[x]) for x in ws])[0]; led.append((w, 1, d1[w]))
        if w == END: break
        out.append(w)
    return out[1:], led
for tau in (0.0, 1.0):
    n = 0; nonverb = 0; doc_sw = 0; doc_sw_nonverb = 0; pos_sw = 0; zero_doc_but_recomb = 0
    for _ in range(2000):
        ws, led = walk(tau)
        if not ws: continue
        n += 1; nv = " ".join(ws) not in full; nonverb += nv
        # document definition: a word chosen at depth 1 whose supporting lines do not include the lines supporting the word before it
        ds = 0
        for k in range(1, len(led)):
            w, d, sup = led[k]; prev = {l for l, _ in led[k - 1][2]}; cur = {l for l, _ in sup}
            if d == 1 and not prev <= cur: ds += 1
        # position-continuity definition: no supporting (line, i) continues a supporting (line, i-1) of the previous word
        ps = 0
        for k in range(1, len(led)):
            prev = set(led[k - 1][2])
            if not any((l, i - 1) in prev for l, i in led[k][2]): ps += 1
        doc_sw += ds; pos_sw += ps; doc_sw_nonverb += (ds if nv else 0); zero_doc_but_recomb += (nv and ds == 0)
    print(f"tau={tau}: replies {n}; not a verbatim voice line {nonverb} ({nonverb/n:.3f}); mean switch points by the document's definition {doc_sw/n:.3f}; "
          f"non-verbatim replies with ZERO switch points by that definition {zero_doc_but_recomb} ({zero_doc_but_recomb/max(1,nonverb):.3f}); mean source breaks by position continuity {pos_sw/n:.3f}")
