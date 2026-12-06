# second exhaustive comparison (cut-set enumeration, no size cap), heavy-overlap corpora
from core import *
from collections import Counter

rng = random.Random(99)
S = Counter(); bad = []
while S['walk'] < 3000 or S['arb'] < 3000:
    V = 'abc'[:rng.randint(2, 3)]
    voice = ClassTables([(i + 1, [rng.choice(V) for _ in range(rng.randint(1, 7))]) for i in range(rng.randint(1, 6))], 'voice')
    heard = ClassTables([(i + 1, [rng.choice(V + 'x') for _ in range(rng.randint(1, 7))]) for i in range(rng.randint(0, 5))], 'heard')
    for _ in range(10):
        tau = rng.choice([0, 0.5, 1]); beta = rng.choice([0, 0.3, 1])
        seed = None if rng.random() < 0.2 else rng.choice(sorted(voice.vocab))
        R = walk(voice, heard, seed, tau, beta, rng, maxlen=6)
        idx = SrcIndex(make_sources(voice) if beta == 0 else make_sources(voice, heard))
        g = X_greedy(R.reply, idx); c = X_brute_cuts(R.reply, idx)
        S['walk'] += 1
        if seed is not None and R.nb > 0: S['walk_bidirectional'] += 1
        if g != c: bad.append(('walk', voice.lines, heard.lines, R.reply, g, c))
        if (g == 0) != (tuple(R.reply) in idx.wholes): bad.append(('x0', voice.lines, heard.lines, R.reply, g))
    for _ in range(10):
        idx = SrcIndex(make_sources(voice, heard) if rng.random() < 0.5 else make_sources(voice))
        vocab = sorted(set(w for _, _, s in idx.sources for w in s[1:-1]))
        reply = [rng.choice(vocab) for _ in range(rng.randint(0, 11))]
        g = X_greedy(reply, idx); c = X_brute_cuts(reply, idx)
        S['arb'] += 1
        if g != c: bad.append(('arb', idx.sources, reply, g, c))
        if (g == 0) != (tuple(reply) in idx.wholes): bad.append(('x0arb', idx.sources, reply, g))
print(dict(S), 'failures:', len(bad))
for b in bad[:5]: print(b)
