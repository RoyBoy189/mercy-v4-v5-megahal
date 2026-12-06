"""A chooser that replays a list of choices (the tape), and an enumeration of every branch.
Test code (BUILD_SPEC S11.6; PREREG C3 inputs (b)). It imports nothing from the package.

    Tape(choices)                 choose(weights, total) returns the next choice of the list
                                  and records (weights, total) as the chooser received them
    enumerate_branches(process)   -> [(output, mass, tape), ...] for every branch

`process(chooser)` runs the real code with the given chooser and returns its output. The
enumeration visits only choices whose weight is above 0 (S11.5: an entry of weight 0 is
never returned). The mass of a branch is the product, over the choices it made, of
weights[choice] / total as the chooser received them (PREREG C3.3). Branches come in the
order of their tapes, compared as lists.
"""

from fractions import Fraction


class Tape:
    """Replays `choices` in order (S11.6)."""

    def __init__(self, choices):
        self.choices = list(choices)
        self.calls = []          # (weights, total) of each call, as received

    def choose(self, weights, total):
        weights = list(weights)
        place = len(self.calls)
        if place >= len(self.choices):
            raise IndexError("the tape has no choice left")
        choice = self.choices[place]
        if not 0 <= choice < len(weights) or weights[choice] <= 0:
            raise ValueError("a tape choice must name an entry of weight above 0")
        self.calls.append((weights, total))
        return choice


class _Growing(Tape):
    """A tape that, past its end, takes the first entry of weight above 0."""

    def choose(self, weights, total):
        if len(self.calls) == len(self.choices):
            self.choices.append(next(i for i, w in enumerate(weights) if w > 0))
        return Tape.choose(self, weights, total)


def enumerate_branches(process, limit=1_000_000, with_calls=False):
    """Every branch of `process` (see the module docstring). With with_calls=True each
    branch also carries its list of (weights, total, choice), as the chooser received
    them, so that the mass of one choice (the seed choice, PREREG C3.5) can be read."""
    leaves, prefix = [], []
    while True:
        t = _Growing(prefix)
        output = process(t)
        mass = Fraction(1)
        for choice, (weights, total) in zip(t.choices, t.calls):
            mass *= Fraction(weights[choice], total)
        leaf = (output, mass, list(t.choices[:len(t.calls)]))
        if with_calls:
            leaf += ([(w, total, c) for c, (w, total) in zip(t.choices, t.calls)],)
        leaves.append(leaf)
        if len(leaves) > limit:
            raise RuntimeError("more branches than the limit")
        # the next tape: advance the last choice that has a later entry of weight above 0
        prefix = None
        for place in range(len(t.calls) - 1, -1, -1):
            weights = t.calls[place][0]
            later = [i for i in range(t.choices[place] + 1, len(weights)) if weights[i] > 0]
            if later:
                prefix = t.choices[:place] + [later[0]]
                break
        if prefix is None:
            return leaves
