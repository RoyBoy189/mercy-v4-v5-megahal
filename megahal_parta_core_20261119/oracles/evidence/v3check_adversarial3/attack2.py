"""Greedy run class vs the table each word was actually drawn from; per-word support vs greedy run lines (beta = 0)."""
import io, contextlib, random
from collections import defaultdict
SCR = r"C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/v3check_adversarial3/attack.py"
src = open(SCR, encoding="utf-8").read().split('print("=== 0.')[0]
src += open(SCR, encoding="utf-8").read().split('rng = random.Random(11)\nstats = defaultdict(int)\n')[1].split("for trial in range(400):")[0]
g = {}
with contextlib.redirect_stdout(io.StringIO()):
    exec(src, g)
occ_index, START, END, sample_walk, Tab = g["occ_index"], g["START"], g["END"], g["sample_walk"], g["Tab"]


def greedy_runs(seq, lines):
    """runs as (start, end, set of supporting lines) from the left-to-right pass of the text"""
    occ = occ_index(lines)
    active = {(l, 0) for l in lines}
    runs = []
    start = 0
    for k in range(1, len(seq)):
        nxt = {(l, p) for (l, p) in occ[seq[k]] if (l, p - 1) in active}
        if not nxt:
            runs.append((start, k, {l for l, _ in active}))
            start = k
            nxt = set(occ[seq[k]])
        active = nxt
    runs.append((start, len(seq), {l for l, _ in active}))
    return runs


rng = random.Random(23)
st = defaultdict(int)
for trial in range(400):
    alphabet = "abcdefg"[: rng.randint(3, 7)]
    V = {("v", i): [rng.choice(alphabet) for _ in range(rng.randint(1, 7))] for i in range(rng.randint(1, 6))}
    H = {("h", i): [rng.choice(alphabet) for _ in range(rng.randint(1, 7))] for i in range(rng.randint(1, 6))}
    vvocab = sorted({w for ws in V.values() for w in ws})
    for _ in range(30):
        tau = rng.choice([0, 0.5, 1])
        beta = rng.choice([0.3, 1])
        seed = rng.choice(vvocab + [None])
        out, tb, cut = sample_walk(V, H, seed, tau, beta, rng)
        if cut:
            continue
        seq = [START] + out + [END]
        runs = greedy_runs(seq, {**V, **H})
        st["beta>0 walks"] += 1
        bad_h = bad_v = mixed = 0
        for (a, b, ls) in runs:
            classes = {l[0] for l in ls}
            mixed += (len(classes) == 2)
            for k in range(max(a, 1), min(b, len(seq) - 1)):
                t = tb[k - 1]
                if t == "heard" and classes == {"v"}:
                    bad_h += 1
                if t == "voice" and classes == {"h"}:
                    bad_v += 1
        st["walks where a word drawn from HEARD lies in a run supported only by VOICE lines"] += (bad_h > 0)
        st["walks where a word drawn from VOICE lies in a run supported only by HEARD lines"] += (bad_v > 0)
        st["walks with a run supported by lines of BOTH classes"] += (mixed > 0)
for k, v in st.items():
    print(k, v)
