"""Key probabilities as a VECTOR, and what Mercy learns from its own moves.

LEARNING-LOOP v4 (experiments/learning_loop_v4/PREREGISTRATION.md). Model-free: counts only.

KeyProb -- which key a candidate belongs to, as a distribution over every known key plus the
open column M0 ("some key I have not seen"; the January spec's null hypothesis m0).

    P_row(k) = max(c_k - d, 0)/(n + a) + (a + d*T)/(n + a) * P_base(k)        (Pitman-Yor)

  per-speaker row -> backs off to the global row -> backs off to uniform over K + {M0}.
  Global counts are CONTINUATION counts: how many DISTINCT speakers used (feature, key)
  (interpolated Kneser-Ney form of the hierarchical PY, Teh 2006). A key only one person
  uses stays weak for everyone else -- measured: CH2b A1.a, the personal-key leak fix.
  Rows combine as a product of experts over a COMMON key set (the CH2 posterior bug was
  summing only over rows where a key appeared). w- (rejections) scales a cell by the Beta
  mean (c + 1/2)/(c + w- + 1). Synthetic validation: 216/216 (experiments/chow_program).

MoveStats -- LSE's learner, count-based: (move, span-feature) -> outcome counts, per speaker
with global back-off, read as a Beta mean of "this move taught me something".
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

M0 = "?"
D, A = 0.5, 1.0
PRIOR_WEIGHT = 1.0       # the frozen key_prior counts as ONE speaker (a continuation count of 1):
                         # as weak as any single person's usage is for everyone else


class KeyProb:
    def __init__(self):
        self.pos: Dict[Tuple[str, str], Counter] = defaultdict(Counter)   # (speaker, feat) -> key -> w+
        self.neg: Dict[Tuple[str, str], Counter] = defaultdict(Counter)   # (speaker, feat) -> key -> w-
        self.spk: Dict[str, Dict[str, set]] = defaultdict(lambda: defaultdict(set))  # feat -> key -> speakers
        self.prior: Dict[str, Counter] = defaultdict(Counter)             # feat -> key -> weak counts
        self.keys: set = set()

    # -- learning -----------------------------------------------------------------------
    def learn(self, speaker: str, feats: Iterable[str], key: str) -> None:
        self.keys.add(key)
        for f in feats:
            self.pos[(speaker, f)][key] += 1
            self.spk[f][key].add(speaker)

    def learn_neg(self, speaker: str, feats: Iterable[str], key: str) -> None:
        for f in feats:
            self.neg[(speaker, f)][key] += 1

    def add_prior(self, feat: str, key: str) -> None:
        self.keys.add(key)
        self.prior[feat][key] += PRIOR_WEIGHT

    # -- inference ----------------------------------------------------------------------
    @staticmethod
    def _py(counts: Dict[str, float], base: Dict[str, float], support: List[str]) -> Dict[str, float]:
        n = sum(counts.values())
        if n <= 0:
            return dict(base)
        T = sum(1 for v in counts.values() if v > 0)
        back = (A + D * T) / (n + A)
        return {k: max(counts.get(k, 0) - D, 0) / (n + A) + back * base[k] for k in support}

    def row(self, speaker: str, feat: str, support: List[str]) -> Dict[str, float]:
        uniform = {k: 1.0 / len(support) for k in support}
        glob_counts = Counter({k: len(s) for k, s in self.spk[feat].items()})
        for k, w in self.prior.get(feat, {}).items():
            glob_counts[k] += w
        glob = self._py(glob_counts, uniform, support)
        dist = self._py(self.pos.get((speaker, feat), {}), glob, support)
        neg = self.neg.get((speaker, feat))
        if neg:
            pos = self.pos.get((speaker, feat), {})
            for k, w in neg.items():
                if k in dist:
                    c = pos.get(k, 0)
                    dist[k] *= (c + 0.5) / (c + w + 1.0)
            z = sum(dist.values())
            dist = {k: v / z for k, v in dist.items()}
        return dist

    def posterior(self, speaker: str, feats: List[str]) -> Dict[str, float]:
        support = sorted(self.keys) + [M0]
        if not feats:
            return {M0: 1.0}
        score = {k: 0.0 for k in support}
        for f in feats:
            d = self.row(speaker, f, support)
            for k in support:
                score[k] += math.log(max(d[k], 1e-12))
        m = max(score.values())
        z = sum(math.exp(v - m) for v in score.values())
        return {k: math.exp(v - m) / z for k, v in score.items()}

    # -- persistence ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {"pos": [[s, f, dict(c)] for (s, f), c in self.pos.items() if c],
                "neg": [[s, f, dict(c)] for (s, f), c in self.neg.items() if c],
                "spk": {f: {k: sorted(v) for k, v in m.items()} for f, m in self.spk.items() if m},
                "keys": sorted(self.keys)}

    @classmethod
    def from_dict(cls, d: dict) -> "KeyProb":
        kp = cls()
        for s, f, c in d.get("pos", []):
            kp.pos[(s, f)] = Counter(c)
        for s, f, c in d.get("neg", []):
            kp.neg[(s, f)] = Counter(c)
        for f, m in d.get("spk", {}).items():
            for k, v in m.items():
                kp.spk[f][k] = set(v)
        kp.keys = set(d.get("keys", []))
        return kp


def shape(post: Dict[str, float]) -> Tuple[str, List[str]]:
    """The vector's shape decides the KIND of question (prereg A1's frozen numbers):
    ('closed', [k]) | ('choice', [k1, k2]) | ('name', []) | ('open', [])."""
    ranked = sorted(post.items(), key=lambda kv: -kv[1])
    (k1, p1) = ranked[0]
    if k1 == M0:
        return ("name", []) if p1 >= 0.5 else ("open", [])
    if p1 >= 2.0 / 3.0:
        return "closed", [k1]
    if len(ranked) > 1:
        k2, p2 = ranked[1]
        if k2 != M0 and p1 >= 0.3 and p2 >= 0.3 and p1 - p2 <= 0.2:
            return "choice", [k1, k2]
    return "open", []


OUTCOMES = ("bound", "answered", "ignored", "rejected", "left")
USEFUL = ("bound",)


class MoveStats:
    """(move, feature) -> outcome counts; per speaker, backing off to global.
    usefulness = Beta(1,1) posterior mean of 'bound', shrunk toward the global rate."""

    def __init__(self):
        self.spk: Dict[Tuple[str, str, str], Counter] = defaultdict(Counter)   # (speaker, move, feat)
        self.glob: Dict[Tuple[str, str], Counter] = defaultdict(Counter)       # (move, feat)

    def record(self, speaker: str, move: str, feats: Iterable[str], outcome: str) -> None:
        for f in feats:
            self.spk[(speaker, move, f)][outcome] += 1
            self.glob[(move, f)][outcome] += 1

    def usefulness(self, speaker: str, move: str, feats: Iterable[str]) -> float:
        vals = []
        for f in feats:
            g = self.glob.get((move, f), Counter())
            gn, gu = sum(g.values()), sum(g[o] for o in USEFUL)
            g_mean = (gu + 1) / (gn + 2)
            s = self.spk.get((speaker, move, f), Counter())
            sn, su = sum(s.values()), sum(s[o] for o in USEFUL)
            vals.append((su + 2 * g_mean) / (sn + 2))           # speaker shrunk toward global
        return sum(vals) / len(vals) if vals else 0.5

    def to_dict(self) -> dict:
        return {"spk": [[s, m, f, dict(c)] for (s, m, f), c in self.spk.items() if c],
                "glob": [[m, f, dict(c)] for (m, f), c in self.glob.items() if c]}

    @classmethod
    def from_dict(cls, d: dict) -> "MoveStats":
        ms = cls()
        for s, m, f, c in d.get("spk", []):
            ms.spk[(s, m, f)] = Counter(c)
        for m, f, c in d.get("glob", []):
            ms.glob[(m, f)] = Counter(c)
        return ms


__all__ = ["KeyProb", "MoveStats", "M0", "shape", "OUTCOMES"]
