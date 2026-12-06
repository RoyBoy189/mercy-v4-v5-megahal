# check (4) and (5): seeded bidirectional walks on random small corpora and on the pool
from core import *
from collections import Counter
import sys, time

POOL = 'c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v4/experiments/ctp/pool/pool.jsonl'
PIECES = re.compile(r'[^\W_]+|(?:\W|_)+')


def seed_weights(partner_words, voice, N, df):
    ws = [w for w in dict.fromkeys(partner_words) if w in voice.vocab]  # distinct known words (guess)
    if not ws:
        return None
    wt = [math.log((N + 1) / (df.get(w, 0) + 1)) for w in ws]
    return ws, wt


def draw_seed(partner_words, voice, N, df, rng):
    sw = seed_weights(partner_words, voice, N, df)
    if sw is None:
        return None
    ws, wt = sw
    if sum(wt) <= 0:
        return rng.choice(ws)
    return rng.choices(ws, weights=wt)[0]


def line_seq(ct, lid):
    return ct._seq[lid]


def prep(ct):
    ct._seq = {lid: [START] + list(ws) + [END] for lid, ws in ct.lines}
    ct.whole = {tuple(ws) for _, ws in ct.lines}


def run(voice, heard, partner_lines, taus, betas, nwalks, rng, label, surface=None, maxlen=40):
    prep(voice); prep(heard)
    N = len(voice.lines) + len(heard.lines)
    df = Counter()
    for ct in (voice, heard):
        for _, ws in ct.lines:
            for w in set(ws):
                df[w] += 1
    idxV = SrcIndex(make_sources(voice))
    idxVH = SrcIndex(make_sources(voice, heard))
    out = {}
    for beta in betas:
        for tau in taus:
            S = Counter()
            maxerr = 0.0
            examples = {}
            for i in range(nwalks):
                pl = partner_lines[rng.randrange(len(partner_lines))]
                seed = draw_seed(pl, voice, N, df, rng)
                R = walk(voice, heard, seed, tau, beta, rng, maxlen=maxlen)
                S['walks'] += 1
                S['seeded' if seed is not None else 'from_START'] += 1
                S['steps_fwd'] += R.steps['fwd']; S['steps_bwd'] += R.steps['bwd']
                S['undefined_steps'] += R.undef
                maxerr = max(maxerr, R.sum_err)
                if R.sum_err > 1e-9: S['walks_sum_not_1'] += 1
                if R.cut: S['cut_by_guard'] += 1
                if not R.reply: S['empty_reply'] += 1
                if R.nb > 0: S['walks_with_nonempty_backward_half'] += 1
                # symbols of the finished walk
                bw_done = (seed is None) or any(r['word'] == START for r in R.rows)
                fw_done = any(r['word'] == END for r in R.rows)
                syms = ([START] if bw_done else []) + R.reply + ([END] if fw_done else [])
                # pairs
                for a, b in zip(syms, syms[1:]):
                    S['pairs'] += 1
                    inV = voice.fwd.cnt(1, (a,), b) > 0
                    inH = heard.fwd.cnt(1, (a,), b) > 0
                    if not inV: S['pairs_not_in_voice'] += 1
                    if not inV and not inH:
                        S['pairs_in_neither'] += 1
                        examples.setdefault('pair_in_neither', (R.reply, a, b))
                # three-symbol windows
                badV = badVH = 0
                for a, b, c in zip(syms, syms[1:], syms[2:]):
                    S['windows3'] += 1
                    inV = voice.fwd.cnt(2, (a, b), c) > 0
                    inH = heard.fwd.cnt(2, (a, b), c) > 0
                    if not inV: badV += 1
                    if not inV and not inH: badVH += 1
                S['windows3_not_in_voice'] += badV
                S['windows3_in_neither'] += badVH
                if badV: S['walks_with_window_not_in_voice'] += 1
                if badVH:
                    S['walks_with_window_in_neither'] += 1
                # single symbols in voice
                for w in R.reply:
                    if w not in voice.vocab: S['words_not_in_voice_vocab'] += 1
                    if w not in voice.vocab and w not in heard.vocab: S['words_in_neither_vocab'] += 1
                # ledger
                d1 = 0
                for r in R.rows:
                    S['ledger_rows'] += 1
                    if not r['support']:
                        S['ledger_rows_empty_support'] += 1
                        examples.setdefault('empty_support', (R.reply, r))
                    if r['direction'] == 'seed':
                        S['seed_rows'] += 1
                        for (lid, p) in r['support']:
                            if voice._seq[lid][p] != r['word']: S['seed_support_wrong'] += 1
                        continue
                    if r['depth'] == 1: d1 += 1
                    ct = voice if r['table'] == 'voice' else heard
                    if r['table'] == 'heard':
                        S['borrowed_words'] += 1
                        tv = voice.fwd if r['direction'] == 'fwd' else voice.bwd
                        if tv.cnt(1, (r['ctx'][-1],), r['word']) > 0: S['borrowed_words_pair_also_in_voice'] += 1
                        if r['word'] in voice.vocab or r['word'] in (START, END): S['borrowed_words_also_voice_words'] += 1
                    step = 1 if r['direction'] == 'fwd' else -1
                    for (lid, p) in r['support']:
                        seq = ct._seq[lid]
                        ok = seq[p] == r['word'] and seq[p - step] == r['ctx'][-1]
                        if r['depth'] == 2: ok = ok and seq[p - 2 * step] == r['ctx'][0]
                        if not ok: S['support_entry_does_not_hold_the_window'] += 1
                S['depth1_words'] += d1
                S['depth1_hist_%d' % min(d1, 4)] += 1
                # X
                idx = idxV if beta == 0 else idxVH
                X, runs = X_greedy(R.reply, idx, True)
                S['X=%d' % min(X, 4)] += 1
                whole = tuple(R.reply) in idx.wholes
                if (X == 0) != whole: S['X0_iff_whole_FAIL'] += 1
                if beta == 0 and tuple(R.reply) in heard.whole and tuple(R.reply) not in voice.whole:
                    S['beta0_reply_equals_heard_line_only'] += 1
                    examples.setdefault('heard_line_at_beta0', (R.reply, X))
                if beta > 0:
                    # runs whose candidate lines are of both classes; cuts not unique; run class vs drawn table
                    Xr, runs_r = X_greedy_rtl(R.reply, idx, True)
                    assert Xr == X
                    cutsL = []; pos = 0
                    for cur, act in runs: pos += len(cur); cutsL.append(pos)
                    cutsR = []; pos = 0
                    for cur, act in runs_r: pos += len(cur); cutsR.append(pos)
                    if X > 0:
                        S['replies_X>0'] += 1
                        if cutsL != cutsR: S['replies_X>0_cut_points_not_unique'] += 1
                    mixed = False
                    for cur, act in runs:
                        cl = {l[0] for (l, p) in act}
                        S['runs'] += 1
                        if len(cl) == 2: S['runs_held_by_both_classes'] += 1; mixed = True
                    if mixed: S['replies_with_a_run_held_by_both_classes'] += 1
                    # word -> classes of its run (left-to-right)
                    cls_at = []
                    for cur, act in runs:
                        cl = {l[0] for (l, p) in act}
                        cls_at += [cl] * len(cur)
                    # positions: syms index. rows -> position
                    full = [START] + R.reply + [END]
                    # backward rows in order of drawing: positions nb, nb-1, ..., 0 ; forward: nb+2 ...
                    nb = R.nb
                    posf = nb + (2 if seed is not None else 1)
                    posb = nb
                    for r in R.rows:
                        if r['direction'] == 'fwd':
                            p = posf; posf += 1
                        elif r['direction'] == 'bwd':
                            p = posb; posb -= 1
                        else:
                            continue
                        if p >= len(full) or full[p] != r['word']:
                            continue  # cut walk bookkeeping
                        S['sampled_words_checked_against_run'] += 1
                        if r['table'] not in cls_at[p]:
                            S['sampled_words_run_class_differs_from_drawn_table'] += 1
                            examples.setdefault('run_class_vs_table', (R.reply, r['word'], r['table'], [(c, sorted({l[0] for l, p2 in a})) for c, a in runs]))
                # surface
                if surface is not None:
                    CASEV, SEPV, CASEH, SEPH = surface
                    for w in R.reply:
                        S['surf_words'] += 1
                        if w in CASEV: S['surf_word_voice'] += 1
                        elif w in CASEH: S['surf_word_heard'] += 1
                        else: S['surf_word_NEITHER'] += 1
                    for a, b in zip(R.reply, R.reply[1:]):
                        S['surf_pairs'] += 1
                        if (a, b) in SEPV: S['surf_pair_voice'] += 1
                        elif (a, b) in SEPH: S['surf_pair_heard'] += 1
                        else: S['surf_pair_NEITHER'] += 1
            S['max_abs_sum_error'] = maxerr
            out[(beta, tau)] = S
            print('---', label, 'beta', beta, 'tau', tau)
            for k in sorted(S, key=str):
                print('    %-55s %s' % (k, S[k]))
            for k, v in examples.items():
                print('    EXAMPLE', k, v)
            sys.stdout.flush()
    return out


if __name__ == '__main__':
    which = sys.argv[1]
    rng = random.Random(7)
    if which == 'small':
        # aggregate over many random small corpora
        agg = {}
        t0 = time.time()
        import io, contextlib
        for ci in range(300):
            V = 'abcdefgh'[:rng.randint(2, 8)]
            voice = ClassTables([(i + 1, [rng.choice(V) for _ in range(rng.randint(1, 6))]) for i in range(rng.randint(1, 8))], 'voice')
            H = V + ('' if rng.random() < 0.4 else 'xyz')
            heard = ClassTables([(i + 1, [rng.choice(H) for _ in range(rng.randint(1, 6))]) for i in range(rng.randint(1, 8))], 'heard')
            partner = [[rng.choice(H + 'q') for _ in range(rng.randint(1, 5))] for _ in range(10)]
            with contextlib.redirect_stdout(io.StringIO()):
                o = run(voice, heard, partner, [0, 0.5, 1], [0, 0.3, 1], 20, rng, 'small')
            for k, S in o.items():
                A = agg.setdefault(k, Counter())
                for kk, vv in S.items():
                    if kk == 'max_abs_sum_error': A[kk] = max(A[kk], vv)
                    else: A[kk] += vv
        for k in sorted(agg):
            print('--- small corpora (300), beta', k[0], 'tau', k[1])
            for kk in sorted(agg[k], key=str):
                print('    %-55s %s' % (kk, agg[k][kk]))
    else:
        rows = []
        with open(POOL, encoding='utf-8') as f:
            for i, line in enumerate(f):
                if i >= 4000: break
                rows.append(json.loads(line))
        vraw = [r['response'] for r in rows[:1000]]
        hraw = [r['context'] for r in rows[:1000]]
        voice = ClassTables([(i + 1, words_of(t)) for i, t in enumerate(vraw)], 'voice')
        heard = ClassTables([(i + 1, words_of(t)) for i, t in enumerate(hraw)], 'heard')
        print('voice lines', len(voice.lines), 'empty', sum(1 for _, w in voice.lines if not w), 'vocab', len(voice.vocab))
        print('heard lines', len(heard.lines), 'empty', sum(1 for _, w in heard.lines if not w), 'vocab', len(heard.vocab))
        print('heard-only vocab', len(heard.vocab - voice.vocab))
        # surface tables of section 3.2
        def surf(raws):
            CASE = {}; SEP = {}; lead = trail = 0
            for t in raws:
                pieces = PIECES.findall(t)
                isw = [bool(WORD.fullmatch(p)) for p in pieces]
                if pieces and not isw[0]: lead += 1
                if pieces and not isw[-1]: trail += 1
                prev = None; sep = ''
                for p, w in zip(pieces, isw):
                    if w:
                        CASE.setdefault(p.lower(), Counter())[p] += 1
                        if prev is not None: SEP.setdefault((prev, p.lower()), Counter())[sep] += 1
                        prev = p.lower(); sep = ''
                    else:
                        sep = p
            return CASE, SEP, lead, trail
        CV, SV, leadV, trailV = surf(vraw)
        CH, SH, leadH, trailH = surf(hraw)
        print('voice lines with a non-word piece before the first word:', leadV, ' after the last word:', trailV, 'of', len(vraw))
        print('heard lines with a non-word piece before the first word:', leadH, ' after the last word:', trailH, 'of', len(hraw))
        partner = [words_of(r['context']) for r in rows[1000:4000]]
        nw = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
        run(voice, heard, partner, [0, 0.5, 1], [0, 0.3, 1], nw, rng, 'pool', surface=(CV, SV, CH, SH))
