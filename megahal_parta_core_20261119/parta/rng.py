"""The random stream, the sampler and the chooser (BUILD_SPEC S11; S20.1 and S20.2 row `rng`).

    Stream.for_walk(run_seed, turn, walk=0)    the stream of one walk (S11.1)
    Stream.labelled(run_seed, label)           any other stream (S11.1; PREREG P4.3.6)
    Stream.key_hex; Stream.draws; Stream.below(total) -> int        S11.1 to S11.4
    StreamChooser(stream).choose(weights, total) -> int            S11.5, S11.6
    sample(candidates, total, chooser) -> (index, symbol)          S11.5 over sorted candidates
    shuffle(items, stream) -> list                                 S11.10

S11.1  key = sha256(("parta-core-v1|" + run_seed + "|" + label).encode("utf-8")).digest();
       a walk's label is str(turn) + "|" + str(walk_index).
S11.2  block i = sha256(key + i.to_bytes(8, "big")).digest(); its value u is the first 16
       bytes read as a big-endian integer.
S11.3  below(T), 1 <= T < 2**128: limit = (2**128 // T) * T; read the next block until
       u < limit; return u % T. Every block read is consumed, also a rejected one.
S11.4  One draw is one call of below. The stream counts its draws.
S11.5  The sampler: u = below(T); the smallest index i with u < W_0 + ... + W_i. An entry
       of weight 0 is never returned.
S11.6  The walk takes a chooser, never a stream. Tests pass a chooser that replays choices.

Only the standard library's hashlib is used. No `random` module and no clock (S11.9).
"""

import hashlib

from parta import symbols

_SPAN = 2 ** 128          # S11.2: u is a 128-bit integer


def _whole(value):
    """True for an int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


class Stream:
    """A sha256 counter-mode stream (S11.1 to S11.4). Make one with for_walk or labelled."""

    __slots__ = ("_key", "_next_block", "draws")

    def __init__(self, key):
        if not isinstance(key, bytes) or len(key) != 32:
            raise ValueError("a stream key is the 32-byte sha256 digest of S11.1")
        self._key = key
        self._next_block = 0   # the index of the next block to read (S11.2)
        self.draws = 0         # calls of below (S11.4)

    @classmethod
    def labelled(cls, run_seed, label):
        """The stream of `run_seed` and `label` (S11.1)."""
        if not isinstance(run_seed, str) or not isinstance(label, str):
            raise ValueError("run_seed and label are strings (S11.1)")
        text = symbols.STREAM_PREFIX + "|" + run_seed + "|" + label
        return cls(hashlib.sha256(text.encode("utf-8")).digest())

    @classmethod
    def for_walk(cls, run_seed, turn, walk=0):
        """The stream of one walk: the label str(turn) + "|" + str(walk) (S11.1)."""
        if not (_whole(turn) and turn >= 0 and _whole(walk) and walk >= 0):
            raise ValueError("turn and walk index are non-negative integers (S11.1)")
        return cls.labelled(run_seed, str(turn) + "|" + str(walk))

    @property
    def key_hex(self):
        return self._key.hex()

    def block(self, i):
        """Block i as bytes (S11.2). A pure function of the key: it reads nothing from the
        stream and changes no state."""
        if not (_whole(i) and 0 <= i < 2 ** 64):
            raise ValueError("a block index is an integer in 0 .. 2**64 - 1 (S11.2)")
        return hashlib.sha256(self._key + i.to_bytes(8, "big")).digest()

    def below(self, total):
        """An integer in 0 .. total - 1 by rejection (S11.3); one draw (S11.4)."""
        if not (_whole(total) and 1 <= total < _SPAN):
            raise ValueError("below needs an integer total with 1 <= total < 2**128 (S11.3)")
        limit = (_SPAN // total) * total
        self.draws += 1
        while True:
            u = int.from_bytes(self.block(self._next_block)[:16], "big")
            self._next_block += 1          # a rejected block is consumed too
            if u < limit:
                return u % total


class StreamChooser:
    """The package's chooser (S11.6): S11.5 applied to a stream."""

    __slots__ = ("stream",)

    def __init__(self, stream):
        self.stream = stream

    def choose(self, weights, total):
        """The index the sampler of S11.5 returns for `weights` and their sum `total`."""
        weights = list(weights)
        if not all(_whole(w) and w >= 0 for w in weights):
            raise ValueError("weights are non-negative integers (S11.5)")
        if not (_whole(total) and total > 0 and total == sum(weights)):
            raise ValueError("total is the sum of the weights and above 0 (S11.5)")
        u = self.stream.below(total)
        running = 0
        for index, weight in enumerate(weights):
            running += weight
            if u < running:
                return index
        raise AssertionError("unreachable: u < total == the sum of the weights")


def sample(candidates, total, chooser):
    """Draw one candidate (S11.5, S11.11). `candidates` is the list [(symbol, W), ...] of
    S8.4, sorted by symbol with Python's string order and without a repeat; `total` is T.
    One call of chooser.choose. Returns (index, symbol)."""
    symbols_in_order = [sym for sym, _w in candidates]
    if any(a >= b for a, b in zip(symbols_in_order, symbols_in_order[1:])):
        raise ValueError("candidates are sorted by symbol, each once (S8.4, S11.8)")
    index = chooser.choose([w for _sym, w in candidates], total)
    return index, candidates[index][0]


def shuffle(items, stream):
    """Fisher-Yates on the stream (S11.10): for i from len - 1 down to 1, j = below(i + 1),
    swap items i and j. Returns a new list; `items` is not changed."""
    out = list(items)
    for i in range(len(out) - 1, 0, -1):
        j = stream.below(i + 1)
        out[i], out[j] = out[j], out[i]
    return out
