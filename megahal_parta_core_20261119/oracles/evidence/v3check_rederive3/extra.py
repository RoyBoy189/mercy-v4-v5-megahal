# extra measurements on the pool: guard-cut replies and X; which table's c_2 sets the depth
from core import *
from walks import POOL, draw_seed
from collections import Counter

rows = []
with open(POOL, encoding='utf-8') as f:
    for i, line in enumerate(f):
        if i >= 4000: break
        rows.append(json.loads(line))
voice = ClassTables([(i + 1, words_of(r['response'])) for i, r in enumerate(rows[:1000])], 'voice')
heard = ClassTables([(i + 1, words_of(r['context'])) for i, r in enumerate(rows[:1000])], 'heard')
partner = [words_of(r['context']) for r in rows[1000:4000]]
N = 2000
df = Counter()
for ct in (voice, heard):
    for _, ws in ct.lines:
        for w in set(ws): df[w] += 1
idxV = SrcIndex(make_sources(voice)); idxVH = SrcIndex(make_sources(voice, heard))


def X_free(syms, idx):
    """fewest runs minus 1 over exactly the symbols given (no boundary added)"""
    active = set(idx.hold.get(syms[0], ())); X = 0
    for s in syms[1:]:
        nxt = {(l, p) for (l, p) in idx.hold.get(s, ()) if (l, p - 1) in active}
        if not nxt:
            X += 1; nxt = set(idx.hold.get(s, ()))
        active = nxt
    return X


rng = random.Random(11)
for beta in (0, 0.3, 1):
    for tau in (0, 1):
        S = Counter()
        for i in range(3000):
            seed = draw_seed(partner[rng.randrange(len(partner))], voice, N, df, rng)
            R = walk(voice, heard, seed, tau, beta, rng)
            idx = idxV if beta == 0 else idxVH
            S['walks'] += 1
            if R.cut:
                S['cut'] += 1
                bw_done = (seed is None) or any(r['word'] == START for r in R.rows)
                fw_done = any(r['word'] == END for r in R.rows)
                if not fw_done: S['cut_forward'] += 1
                if not bw_done: S['cut_backward'] += 1
                syms = ([START] if bw_done else []) + R.reply + ([END] if fw_done else [])
                xf = X_greedy(R.reply, idx); xd = X_free(syms, idx)
                S['cut_X_with_undrawn_boundary_minus_X_drawn=%d' % (xf - xd)] += 1
                S['cut_reply_len_sum'] += len(R.reply)
            for r in R.rows:
                if r['direction'] == 'seed' or len(r['ctx']) < 2: continue
                tv = voice.fwd if r['direction'] == 'fwd' else voice.bwd
                th = heard.fwd if r['direction'] == 'fwd' else heard.bwd
                cv = tv.cnt(2, r['ctx'], r['word']) > 0
                ch = th.cnt(2, r['ctx'], r['word']) > 0
                S['two_ctx_draws'] += 1
                if r['table'] == 'heard' and cv and not ch: S['drawn_heard_c2_only_in_voice'] += 1
                if r['table'] == 'voice' and ch and not cv: S['drawn_voice_c2_only_in_heard'] += 1
        print('beta', beta, 'tau', tau, dict(sorted(S.items())))
