"""A copy of the stream of BUILD_SPEC S11.1 to S11.3, written with hashlib alone. Test code.

It imports nothing from the package. PREREG C3.2 tests the package's Stream against such
a copy. Here it also lets the tests of GENTEXT and of check C0 run their draws
independently of the package's Stream.

    S11.1  key = sha256(("parta-core-v1|" + run_seed + "|" + label).encode("utf-8")).digest()
    S11.2  block i = sha256(key + i.to_bytes(8, "big")).digest(); u = its first 16 bytes,
           read as a big-endian integer
    S11.3  below(T): limit = (2**128 // T) * T; read blocks until u < limit; return u % T.
           Every block read is consumed, also a rejected one.
"""

import hashlib

PREFIX = "parta-core-v1"  # S11.1, written out here and not taken from parta.symbols


class HashStream:
    """HashStream(run_seed, label): the stream Stream.labelled(run_seed, label) must equal."""

    def __init__(self, run_seed, label):
        self.key = hashlib.sha256((PREFIX + "|" + run_seed + "|" + label).encode("utf-8")).digest()
        self.blocks = 0  # blocks read so far
        self.draws = 0   # calls of below (S11.4)

    def block(self, i):
        """Block i as bytes (S11.2). Reads nothing from the stream."""
        return hashlib.sha256(self.key + i.to_bytes(8, "big")).digest()

    def below(self, total):
        if not 1 <= total < 2 ** 128:
            raise ValueError("below needs 1 <= total < 2**128")
        limit = (2 ** 128 // total) * total
        self.draws += 1
        while True:
            u = int.from_bytes(self.block(self.blocks)[:16], "big")
            self.blocks += 1
            if u < limit:
                return u % total
