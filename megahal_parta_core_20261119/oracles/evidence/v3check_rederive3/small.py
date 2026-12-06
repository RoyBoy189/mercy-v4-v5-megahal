# checks (2) and (3): greedy pass vs exhaustive search on random small corpora
from core import *
from collections import Counter
import sys

rng = random.Random(20261115)
stats = Counter()
mismatch = []
x0_fail = []
heard_whole_at_beta0 = []
t0 = __import__('time').time()


def rand_corpus():
    V = 'abcdefg'[:rng.randint(2, 5)]
    nv = rng.randint(1, 5)
    nh = rng.randint(0, 4)
    voice = [(i + 1, [rng.choice(V) for _ in range(rng.randint(1, 5))]) for i in range(nv)]
    H = V + ('' if rng.random() < 0.5 else 'xy')
    heard = [(i + 1, [rng.choice(H) for _ in range(rng.randint(1, 5))]) for i in range(nh)]
    return ClassTables(voice, 'voice'), ClassTables(heard, 'heard')


def check(reply, idx, kind, ctxinfo):
    g = X_greedy(reply, idx)
    b = X_brute_assign(reply, idx, cap=60000)
    if b == 'skip':
        stats[kind + '_skipped_too_big'] += 1
        return
    if b is None:
        stats[kind + '_symbol_in_no_source'] += 1
        return
    c = X_brute_cuts(reply, idx) if len(reply) <= 12 else b
    stats[kind + '_compared'] += 1
    stats[kind + '_X=%d' % min(g, 4)] += 1
    if not (g == b == c):
        mismatch.append((kind, reply, g, b, c, ctxinfo))
    whole = tuple(reply) in idx.wholes
    if (g == 0) != whole:
        x0_fail.append((kind, reply, g, whole, ctxinfo))
    if g == 0:
        stats[kind + '_X0_and_whole_line'] += 1
    if whole:
        stats[kind + '_whole_line'] += 1


ncorp = 0
while stats['walk_compared'] < 6000 or stats['arb_compared'] < 6000:
    voice, heard = rand_corpus()
    ncorp += 1
    for _ in range(12):
        tau = rng.choice([0, 0.5, 1])
        beta = rng.choice([0, 0, 0.3, 1])
        seed = None if rng.random() < 0.25 else rng.choice(sorted(voice.vocab))
        R = walk(voice, heard, seed, tau, beta, rng, maxlen=5)
        srcs = make_sources(voice) if beta == 0 else make_sources(voice, heard)
        idx = SrcIndex(srcs)
        kind = 'walk'
        stats['walk_seeded' if seed else 'walk_from_START'] += 1
        if R.cut:
            stats['walk_cut_by_guard'] += 1
        if R.borrowed:
            stats['walk_with_borrowed_word'] += 1
        check(R.reply, idx, kind, (voice.lines, heard.lines, seed, tau, beta, R.cut))
        if beta == 0 and tuple(R.reply) in {tuple(w) for _, w in heard.lines} and tuple(R.reply) not in idx.wholes:
            stats['beta0_reply_is_whole_heard_line_not_voice_line'] += 1
            if len(heard_whole_at_beta0) < 3:
                heard_whole_at_beta0.append((voice.lines, heard.lines, R.reply, X_greedy(R.reply, idx)))
    for _ in range(12):
        both = rng.random() < 0.5
        srcs = make_sources(voice, heard) if both else make_sources(voice)
        idx = SrcIndex(srcs)
        vocab = sorted(set(w for _, _, s in srcs for w in s[1:-1]))
        reply = [rng.choice(vocab) for _ in range(rng.randint(0, 7))]
        check(reply, idx, 'arb', (voice.lines, heard.lines, both))
    # whole stored lines themselves must read X = 0
    idx = SrcIndex(make_sources(voice, heard))
    for lid, cls, seq in idx.sources:
        stats['stored_line_checked'] += 1
        if X_greedy(seq[1:-1], idx) != 0:
            x0_fail.append(('stored', seq, X_greedy(seq[1:-1], idx)))

print('corpora:', ncorp, 'seconds:', round(__import__('time').time() - t0, 1))
for k in sorted(stats):
    print('  ', k, stats[k])
print('greedy vs exhaustive mismatches:', len(mismatch))
for m in mismatch[:5]:
    print('   ', m)
print('X=0 <=> whole source line failures:', len(x0_fail))
for m in x0_fail[:5]:
    print('   ', m)
print('examples: beta=0 reply equal to a heard line but not a voice line (X over voice lines):')
for m in heard_whole_at_beta0:
    print('   ', m)

# out-of-source symbol: what the printed pass does
v = ClassTables([(1, ['a', 'b'])], 'voice')
idx = SrcIndex(make_sources(v))
print('printed pass on "a q b" (q in no source line):', X_greedy(['a', 'q', 'b'], idx), ' exhaustive:', X_brute_assign(['a', 'q', 'b'], idx))
# START inside the loop (the other reading of "for each next symbol s of the reply")
def X_loop_from_START(reply, idx):
    active = set(idx.starts); X = 0
    for s in [START] + list(reply) + [END]:
        nxt = {(l, p) for (l, p) in idx.hold.get(s, ()) if (l, p - 1) in active}
        if not nxt:
            X += 1; nxt = set(idx.hold.get(s, ()))
        active = nxt
    return X
print('if the loop also consumes START: X("a b") =', X_loop_from_START(['a', 'b'], idx), '(a whole stored line)')
