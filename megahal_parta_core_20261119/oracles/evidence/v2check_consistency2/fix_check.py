"""Checker: does narrowing the seed's support to the entries the first forward word continues make the switch-point count seed-independent?"""
import sys, io, contextlib
sys.path.insert(0, r"C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/proposal_ref")
with contextlib.redirect_stdout(io.StringIO()):
    import ref2
from ref2 import F, B, START, END, p_seeded

def ledger_seeded_fixed(words, j):
    m = len(words); seq = words + [END]
    seed_src = set(F.src[0][()][words[j]]); prev = set(seed_src); sw = 0; flagged = []
    first_fwd = None
    for i in range(j + 1, len(seq)):
        d, s = F.depth_src(seq[i], seq[max(j, i - 2):i])
        if first_fwd is None: first_fwd = set(s)
        if not any((l, p - 1) in prev for l, p in s): sw += 1; flagged.append(seq[i])
        prev = set(s)
    narrowed = {(l, p - 1) for l, p in first_fwd} & seed_src
    rseq = [END] + words[::-1] + [START]; js = m - j; prev = narrowed
    for i in range(js + 1, len(rseq)):
        d, s = B.depth_src(rseq[i], rseq[i - 2:i])
        if not any((l, p + 1) in prev for l, p in s): sw += 1; flagged.append(rseq[i])
        prev = set(s)
    return sw, flagged, sorted(narrowed)

for y in ("i love my name is hal", "i love my dog", "my name is hal", "i like green tea"):
    ws = y.split()
    print(y, [(ws[j], ledger_seeded_fixed(ws, j)[0], ledger_seeded_fixed(ws, j)[1]) for j in range(len(ws)) if p_seeded(ws, j, 1) > 0])
