"""parta/rng.py: the stream, the chooser, the sampler and shuffle (BUILD_SPEC S11).

Development only; only the development seed of PREREG P4.3.1 is used. The independent
reference is tests/hashstream.py (hashlib alone) and expected values written out here by
hand from the text of S11.
"""

import ast
import hashlib
import itertools

import pytest

from parta import paths
from parta import rng
from parta import symbols
from tests import hashstream
from tests import tape

DEV = "dev-20261119"


def hand_key(run_seed, label):
    return hashlib.sha256(("parta-core-v1|" + run_seed + "|" + label).encode("utf-8")).digest()


def hand_u(key, i):
    return int.from_bytes(hashlib.sha256(key + i.to_bytes(8, "big")).digest()[:16], "big")


# ---------------------------------------------------------------- S11.1 to S11.4
def test_the_names_of_s20_2():
    st = rng.Stream.for_walk(DEV, 0)
    assert isinstance(st.key_hex, str) and st.draws == 0
    assert callable(rng.Stream.labelled) and callable(rng.StreamChooser(st).choose)
    assert callable(rng.shuffle) and symbols.STREAM_PREFIX == "parta-core-v1"


def test_the_literal_of_fx4(fixtures):
    """tiny.sampler_literal (S21.4): key, block 0, u and below(12) = 7; the weights
    [cat 5, dog 5, name 2] then give index 1, dog."""
    lit = fixtures["groups"]["tiny"]["items"]["sampler_literal"]
    st = rng.Stream.for_walk(lit["run_seed"], 0, 0)
    assert st.key_hex == lit["key_hex"] == "7ef969b61272a954c751937971dc2f133b43c867599f9253e01e0d52b94e0004"
    assert st.block(0).hex() == lit["block0_hex"]
    assert str(int.from_bytes(st.block(0)[:16], "big")) == lit["u"]
    assert st.draws == 0                        # block() reads nothing from the stream
    assert st.below(12) == lit["below"] == 7 and st.draws == 1
    chooser = rng.StreamChooser(rng.Stream.for_walk(DEV, 0))
    assert chooser.choose([5, 5, 2], 12) == lit["choice_index"] == 1


def test_the_key_is_the_plain_join_of_s11_1():
    assert rng.Stream.labelled(DEV, "gentext|3").key_hex == hand_key(DEV, "gentext|3").hex()
    assert rng.Stream.for_walk(DEV, 17, 0).key_hex == hand_key(DEV, "17|0").hex()
    assert rng.Stream.for_walk(DEV, 17).key_hex == rng.Stream.labelled(DEV, "17|0").key_hex
    assert rng.Stream.for_walk(DEV, 1, 2).key_hex == hand_key(DEV, "1|2").hex()
    # S11.1: two different run seeds holding "|" can meet; the clause says so
    assert rng.Stream.for_walk("x|voice", 3).key_hex == rng.Stream.labelled("x", "voice|3|0").key_hex
    assert rng.Stream.labelled("café", "—").key_hex == hand_key("café", "—").hex()


@pytest.mark.parametrize("bad", [-1, True, False, 1.0, "0", None])
def test_for_walk_needs_a_non_negative_integer_turn_and_walk(bad):
    with pytest.raises(ValueError):
        rng.Stream.for_walk(DEV, bad)
    with pytest.raises(ValueError):
        rng.Stream.for_walk(DEV, 0, bad)


def test_labelled_needs_strings():
    for args in ((1, "a"), (DEV, 1), (b"x", "a"), (DEV, None)):
        with pytest.raises(ValueError):
            rng.Stream.labelled(*args)


@pytest.mark.parametrize("total", [1, 2, 3, 7, 12, 1000, 2 ** 32 + 15, 2 ** 64, 2 ** 127 + 1,
                                   2 ** 128 - 1])
def test_below_equals_the_hashlib_copy(total):
    st = rng.Stream.for_walk(DEV + "|test", 5)
    twin = hashstream.HashStream(DEV + "|test", "5|0")
    assert [st.below(total) for _ in range(300)] == [twin.below(total) for _ in range(300)]
    assert st.draws == twin.draws == 300


def test_below_by_hand_with_rejection():
    """S11.3 at T = 2**127 + 1: limit == T, about half of the blocks are rejected, and every
    block read is consumed."""
    total = 2 ** 127 + 1
    st = rng.Stream.labelled(DEV, "reject")
    key = hand_key(DEV, "reject")
    us = [hand_u(key, i) for i in range(300)]
    kept = [u for u in us if u < total]
    assert 50 < len(kept) < 250
    assert [st.below(total) for _ in range(40)] == [u % total for u in kept[:40]]
    assert st.draws == 40
    # the next draw starts at the block after the 40th kept one
    after = us.index(kept[39]) + 1
    assert st.below(2 ** 64) == next(u % 2 ** 64 for u in us[after:]
                                     if u < (2 ** 128 // 2 ** 64) * 2 ** 64)


def test_below_with_a_total_that_rejects_nothing_uses_one_block_per_draw():
    st = rng.Stream.labelled(DEV, "plain")
    key = hand_key(DEV, "plain")
    assert [st.below(2 ** 64) for _ in range(10)] == [hand_u(key, i) % 2 ** 64 for i in range(10)]
    assert [st.below(1) for _ in range(5)] == [0] * 5 and st.draws == 15


@pytest.mark.parametrize("bad", [0, -1, 2 ** 128, 2 ** 200, 1.0, True, "3", None])
def test_below_refuses_a_total_outside_1_to_2_128(bad):
    st = rng.Stream.labelled(DEV, "bad")
    with pytest.raises(ValueError):
        st.below(bad)
    assert st.draws == 0
    assert st.below(5) == hashstream.HashStream(DEV, "bad").below(5)   # nothing was consumed


def test_block_is_pure_and_refuses_a_bad_index():
    st = rng.Stream.labelled(DEV, "x")
    assert st.block(3) == st.block(3) == hashlib.sha256(hand_key(DEV, "x") + (3).to_bytes(8, "big")).digest()
    for bad in (-1, 2 ** 64, True, 1.5):
        with pytest.raises(ValueError):
            st.block(bad)
    with pytest.raises(ValueError):
        rng.Stream(b"short")


def test_a_stream_holds_no_other_state():
    assert rng.Stream.__slots__ == ("_key", "_next_block", "draws")
    assert rng.StreamChooser.__slots__ == ("stream",)


# ---------------------------------------------------------------- S11.5, S11.6: the chooser
class Fixed:
    def __init__(self, u):
        self.u, self.totals = u, []

    def below(self, total):
        self.totals.append(total)
        return self.u


@pytest.mark.parametrize("weights", [[0, 3, 0, 2], [5, 0], [0, 0, 1], [1], [2, 0, 0, 7, 0],
                                     [1, 1, 1, 1], [3, 0, 0, 0, 0, 0, 1]])
def test_the_chooser_returns_the_smallest_index_with_u_below_the_running_sum(weights):
    total = sum(weights)
    bounds = list(itertools.accumulate(weights))
    hits = [0] * len(weights)
    for u in range(total):
        stand_in = Fixed(u)
        got = rng.StreamChooser(stand_in).choose(weights, total)
        assert got == min(i for i, b in enumerate(bounds) if u < b)
        assert stand_in.totals == [total]         # one draw, with the total given
        hits[got] += 1
    assert hits == weights                        # exactly W_i values of u give index i


def test_the_chooser_refuses_weights_that_are_not_s11_5():
    stand_in = Fixed(0)
    for weights, total in (([1, 2], 4), ([1, 2], 2), ([0, 0], 0), ([1, -1, 1], 1), ([1.0], 1),
                           ([True], 1), ([1], True), ([], 0), ([2], 2.0)):
        with pytest.raises(ValueError):
            rng.StreamChooser(stand_in).choose(weights, total)
    assert stand_in.totals == []                  # a refused call draws nothing


def test_the_chooser_on_the_package_stream_equals_the_rule_on_the_hashlib_copy():
    weights = [3, 0, 5, 1, 0, 7]
    chooser = rng.StreamChooser(rng.Stream.for_walk(DEV + "|chooser", 9))
    twin = hashstream.HashStream(DEV + "|chooser", "9|0")
    bounds = list(itertools.accumulate(weights))
    for _ in range(500):
        u = twin.below(16)
        assert chooser.choose(weights, 16) == min(i for i, b in enumerate(bounds) if u < b)
    assert chooser.stream.draws == 500


def test_sample_draws_one_candidate_from_sorted_candidates():
    candidates = [("cat", 5), ("dog", 5), ("name", 2)]
    st = rng.Stream.for_walk(DEV, 0)
    assert rng.sample(candidates, 12, rng.StreamChooser(st)) == (1, "dog")   # S21.4
    assert st.draws == 1
    seen = []

    class Record:
        def choose(self, weights, total):
            seen.append((list(weights), total))
            return 2

    assert rng.sample(candidates, 12, Record()) == (2, "name")
    assert seen == [([5, 5, 2], 12)]
    for bad in ([("dog", 5), ("cat", 5)], [("cat", 5), ("cat", 2)]):
        with pytest.raises(ValueError):
            rng.sample(bad, 10, Record())
    assert len(seen) == 1


# ---------------------------------------------------------------- S11.10: shuffle
def test_shuffle_is_fisher_yates_on_the_stream():
    items = list("abcdefg")
    twin = hashstream.HashStream(DEV, "voice|shuffle")
    want = list(items)
    for i in range(len(want) - 1, 0, -1):
        j = twin.below(i + 1)
        want[i], want[j] = want[j], want[i]
    st = rng.Stream.labelled(DEV, "voice|shuffle")
    got = rng.shuffle(items, st)
    assert got == want and items == list("abcdefg") and st.draws == 6 == twin.draws


def test_shuffle_by_a_script_of_draws():
    class Script:
        def __init__(self, values):
            self.values, self.totals = list(values), []

        def below(self, total):
            self.totals.append(total)
            return self.values.pop(0)

    st = Script([0, 2, 1])               # i = 3: j = 0; i = 2: j = 2; i = 1: j = 1
    assert rng.shuffle(("a", "b", "c", "d"), st) == ["d", "b", "c", "a"]
    assert st.totals == [4, 3, 2]
    assert rng.shuffle([], Script([])) == [] and rng.shuffle(["x"], Script([])) == ["x"]


# ---------------------------------------------------------------- S11.9, C10.5
def test_rng_imports_hashlib_and_parta_only_and_reads_no_clock():
    tree = ast.parse((paths.HERE / "parta" / "rng.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
    assert names == {"hashlib", "parta"}


# ---------------------------------------------------------------- tests/tape.py
def test_the_tape_enumerates_every_branch_with_its_mass():
    """A two-step process through rng.sample: the tape visits each branch whose weights are
    above 0 once, and the masses sum to exactly 1."""
    first = [("a", 1), ("b", 0), ("c", 3)]
    second = {"a": [("x", 2), ("y", 2)], "c": [("x", 1)]}

    def process(chooser):
        _i, s1 = rng.sample(first, 4, chooser)
        _j, s2 = rng.sample(second[s1], sum(w for _s, w in second[s1]), chooser)
        return s1 + s2

    leaves = tape.enumerate_branches(process)
    from fractions import Fraction
    assert [(out, mass) for out, mass, _tape in leaves] == [
        ("ax", Fraction(1, 8)), ("ay", Fraction(1, 8)), ("cx", Fraction(3, 4))]
    assert sum(mass for _o, mass, _t in leaves) == 1
    assert [t for _o, _m, t in leaves] == [[0, 0], [0, 1], [2, 0]]


def test_the_tape_replays_a_given_list_and_records_what_it_was_given():
    t = tape.Tape([2, 0])
    assert t.choose([1, 0, 3], 4) == 2 and t.choose([5], 5) == 0
    assert t.calls == [([1, 0, 3], 4), ([5], 5)]
    with pytest.raises(IndexError):
        t.choose([1], 1)
    with pytest.raises(ValueError):
        tape.Tape([1]).choose([1, 0], 1)       # a choice of weight 0 is never replayed
