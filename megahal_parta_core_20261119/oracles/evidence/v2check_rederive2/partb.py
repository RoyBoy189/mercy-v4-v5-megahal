import math
from collections import defaultdict
from core import words

LAM, MU = 0.02, 0.3


class PartB:
    def __init__(self):
        self.T = defaultdict(lambda: defaultdict(float))
        self.lines = []  # learned lines (word lists)
        self.voice = set()

    def learn_pair(self, cue, reply, reply_is_voice=True):
        cw, rw = words(cue), words(reply)
        for u in cw:
            for v in rw:
                self.T[u][v] += 1.0 / (len(cw) * len(rw))
        self.lines.append(cw)
        self.lines.append(rw)
        if reply_is_voice:
            self.voice |= set(rw)

    @property
    def N(self):
        return len(self.lines)

    def df(self, v):
        return sum(1 for l in self.lines if v in l)

    def idf(self, v):
        return math.log((self.N + 1) / (self.df(v) + 1))

    def Trow(self, u):
        return sum(self.T[u].values()) if u in self.T else 0.0

    def Tcol(self, v):
        return sum(r.get(v, 0.0) for r in self.T.values())

    def Tall(self):
        return sum(sum(r.values()) for r in self.T.values())

    def reply_vocab(self):
        s = set()
        for r in self.T.values():
            s |= set(r)
        return s

    @property
    def Vr(self):
        return len(self.reply_vocab())

    def Pr(self, v):
        return (self.Tcol(v) + 1.0 / (self.Vr + 1)) / (self.Tall() + 1)

    def alpha(self, b):
        bw = words(b)
        tot = sum(self.idf(u) for u in bw)
        if tot > 0:
            return [(u, self.idf(u) / tot) for u in bw]
        return [(u, 1.0 / len(bw)) for u in bw]

    def ratio(self, u, v):
        tuv = self.T[u].get(v, 0.0) if u in self.T else 0.0
        return (tuv + LAM) / (self.Trow(u) * self.Pr(v) + LAM)

    def L(self, v, b):
        bw = words(b)
        if not bw:
            return 1.0
        return sum(a * self.ratio(u, v) for u, a in self.alpha(b))

    def S(self, y, b, masked=True):
        yw = words(y)
        bset = set(words(b))
        if masked:
            yw = [v for v in yw if v not in bset]
        if not yw:
            return math.log(1 - MU)
        return sum(math.log(1 - MU + MU * self.L(v, b)) for v in yw) / len(yw)

    def seedw(self, v, b):
        return max(self.L(v, b) - 1, 0.0)


EX = [("do you like dogs", "i love my dog"),
      ("do you like cats", "i love my cat"),
      ("what is your name", "my name is hal"),
      ("do you like tea", "i like green tea")]

if __name__ == "__main__":
    # empty T case
    e = PartB()
    print("EMPTY T: Vr", e.Vr, "Pr(bucket)", e.Pr("anything"), "Tall", e.Tall())
    e.lines = [words(l) for l in ["hello there", "i am hal"]]  # a statement-only seed: lines but no pairs
    for y in ["i am hal", "hello", "hello there", "there hello hello"]:
        print("  empty-T S(%r | 'hello there') masked=%.4f unmasked=%.4f" % (y, e.S(y, "hello there"), e.S(y, "hello there", False)))
    print("  empty-T L(zebra|'hello there')", e.L("zebra", "hello there"))
    print("  S with b of only unknown words, y='zzz': ", PartB().S("zzz", "qqq www"), " y='qqq':", PartB().S("qqq", "qqq www"))

    m = PartB()
    for c, r in EX:
        m.learn_pair(c, r)
    b = "do you like birds"

    def report(m, tag):
        print("=====", tag)
        print("N", m.N, "T[.,.]", round(m.Tall(), 6), "Vr", m.Vr)
        print("idf", {u: round(m.idf(u), 3) for u in words(b)})
        print("alpha", {u: round(a, 3) for u, a in m.alpha(b)}, "sum", sum(a for _, a in m.alpha(b)))
        print("Pr(dog)", round(m.Pr("dog"), 4), " Pr sum over reply words + bucket:",
              sum(m.Pr(v) for v in m.reply_vocab()) + m.Pr("__unseen__"))
        print("T[do,dog]", m.T["do"].get("dog"), "T[do,.]", m.Trow("do"), "ratio dog|do", round(m.ratio("do", "dog"), 4),
              "ratio dog|you", round(m.ratio("you", "dog"), 4), "ratio dog|like", round(m.ratio("like", "dog"), 4),
              "ratio dog|birds", round(m.ratio("birds", "dog"), 4))
        a = dict(m.alpha(b))
        print("alpha(do+you+like)", round(a["do"] + a["you"] + a["like"], 4), "alpha(birds)", round(a["birds"], 4))
        for v in ["i", "love", "my", "dog", "cat", "name", "is", "hal", "like", "green", "tea", "zebra", "likes", "birds"]:
            print("  L(%s|b) = %.4f   seedw = %.4f  voice=%s inb=%s" % (v, m.L(v, b), m.seedw(v, b), v in m.voice, v in words(b)))
        for y in ["i like green tea", "i love my dog", "i love my cat", "i love my name is hal", "my name is hal", "do you like"]:
            print("  S(%-24r) masked %+.4f   unmasked %+.4f" % (y, m.S(y, b), m.S(y, b, False)))
        pos = {v: round(m.seedw(v, b), 4) for v in sorted(m.voice) if m.seedw(v, b) > 0}
        print("  voice words with positive seed weight:", pos)
        print("  ... of which not in partner line:", {v: w for v, w in pos.items() if v not in words(b)})

    report(m, "BEFORE")
    print("ln 0.7 =", math.log(0.7))
    cells_before = {(u, v): x for u, r in m.T.items() for v, x in r.items()}
    m.learn_pair("do you like birds", "my cat likes birds", reply_is_voice=False)
    cells_after = {(u, v): x for u, r in m.T.items() for v, x in r.items()}
    changed = {k: cells_after[k] - cells_before.get(k, 0.0) for k in cells_after if cells_after[k] != cells_before.get(k, 0.0)}
    print("cells changed:", len(changed), "increments:", set(round(x, 6) for x in changed.values()))
    report(m, "AFTER")
