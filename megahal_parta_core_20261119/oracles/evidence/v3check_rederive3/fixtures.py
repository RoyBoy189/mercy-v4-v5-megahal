from core import *
from collections import Counter

voice = ClassTables([(1, 'i love my dog'.split()), (2, 'i love my cat'.split()), (3, 'my name is hal'.split()),
                     (4, 'i like green tea'.split())], 'voice')
heard = ClassTables([(1, 'do you like dogs'.split()), (2, 'do you like cats'.split()),
                     (3, 'what is your name'.split()), (4, 'do you like tea'.split())], 'heard')
empty = ClassTables([], 'heard')
src = SrcIndex(make_sources(voice))
r1 = 'i love my name is hal'.split()
r2 = 'i love my dog'.split()
print('X(i love my name is hal)=', X_greedy(r1, src), X_brute_assign(r1, src), X_brute_cuts(r1, src))
print('  runs:', [(c, sorted(a)) for c, a in X_greedy(r1, src, True)[1]])
print('X(i love my dog)=', X_greedy(r2, src), X_brute_assign(r2, src), X_brute_cuts(r2, src))
print('P from START tau=1:', exact_prob(r1, voice, empty, 1, 0), ' tau=0:', exact_prob(r1, voice, empty, 0, 0))
for s in r1:
    print('seed', s, 'P tau=1 =', round(exact_prob(r1, voice, empty, 1, 0, seed=s), 4), ' tau=0 =',
          exact_prob(r1, voice, empty, 0, 0, seed=s), ' with heard tables present, beta=0:',
          round(exact_prob(r1, voice, heard, 1, 0, seed=s), 4))
for tau in (0, 0.5, 1):
    g = G(voice.fwd, ('love', 'my'), tau)
    print('tau', tau, {k: round(v, 4) for k, v in sorted(g.items())})


def find(seed, tau, target, beta=0, V=voice, H=empty):
    rng = random.Random(1)
    for _ in range(200000):
        R = walk(V, H, seed, tau, beta, rng)
        if R.reply == target:
            return R


R = find(None, 1, r1)
print('forward ledger from START:')
for row in R.rows:
    print('  ', row['word'], 'depth', row['depth'], row['ctx'], sorted({l for l, p in row['support']}), row['support'])
print('  depth-1 count:', sum(1 for r in R.rows if r['depth'] == 1))
R = find('name', 1, r1)
print('seeded ledger, seed name (order: forward, seed, backward):')
for row in R.rows:
    print('  ', row['word'], row['direction'], 'depth', row['depth'], row['ctx'],
          sorted({l for l, p in row['support']}), row['support'])
print('  depth-1 count:', sum(1 for r in R.rows if r['depth'] == 1))
# X from each seed: confirm each seed can produce the reply and X is the reply's
for s in r1:
    R = find(s, 1, r1)
    print('  seed', s, 'walk found:', R is not None, 'X =', X_greedy(R.reply, src))

# overlapping pair
v2 = ClassTables([(1, 'a b c d e'.split()), (2, 'x b c d y'.split())], 'voice')
s2 = SrcIndex(make_sources(v2))
t = 'a b c d y'.split()
print('overlap: P tau0 from START=', exact_prob(t, v2, empty, 0, 0), ' X=', X_greedy(t, s2), X_brute_assign(t, s2),
      X_brute_cuts(t, s2), 'runs', [(c, sorted(a)) for c, a in X_greedy(t, s2, True)[1]])
# mixed
v3 = ClassTables([(1, 'a b z'.split())], 'voice')
h3 = ClassTables([(1, 'd b c'.split())], 'heard')
s3 = SrcIndex(make_sources(v3, h3))
t = 'a b c'.split()
print('mixed: P(a b c | seed b, tau0, beta1)=', exact_prob(t, v3, h3, 0, 1, seed='b'), ' X=', X_greedy(t, s3),
      X_brute_assign(t, s3), X_brute_cuts(t, s3))
print('  runs left-to-right:', [(c, sorted(a)) for c, a in X_greedy(t, s3, True)[1]])
print('  runs right-to-left:', [(c, sorted(a)) for c, a in X_greedy_rtl(t, s3, True)[1]])
R = find('b', 0, t, beta=1, V=v3, H=h3)
for row in R.rows:
    print('  ', row['word'], row['table'], row['direction'], 'depth', row['depth'], row['ctx'], row['support'],
          row['case'], 'mix', row['mix'])
rng = random.Random(5)
C = Counter()
for _ in range(40000):
    C[' '.join(walk(v3, h3, 'b', 0, 1, rng).reply)] += 1
print('  empirical:', {k: round(v / 40000, 3) for k, v in C.items()})
for tau in (0, 0.5, 1):
    print('  tau', tau, 'P(a b c)=', exact_prob(t, v3, h3, tau, 1, seed='b'))
