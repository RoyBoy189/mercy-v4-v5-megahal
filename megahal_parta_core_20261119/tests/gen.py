"""GEN(name, j): the corpus generator parta-gen-v1 of PREREG P4.4.1. Test code.

The rule is FIXTURES.json, group `generators`, item `generator_rule`, clauses G1 to G6.
The parameters of each name are read from that item.

    gen(base, name, j, rule) -> [(class, text), ...]     the lines of corpus j, in order
    anchors_differ(fixtures) -> list                     [] when the 15 anchor corpora agree

G1  st = Stream.labelled(base, "gen|" + name + "|" + str(j))
G2  A = alphabet_min + below(alphabet_max - alphabet_min + 1); the first A letters of "abcdefgh"
G3  L = lines_min + below(lines_max - lines_min + 1) lines
G4  for each line j = 0 .. L-1: m = words_min + below(words_max - words_min + 1); m draws,
    each word = alphabet[below(A)]; then, only if heard_num > 0 and j > 0, one draw
    c = below(heard_den): class partner:human if c < heard_num, otherwise seed.
    Line 0 is always class seed.
G5  a line's text is its words joined by single spaces
G6  the draws are made in exactly this order and no other draw is made on the stream

The stream is the package's own (P4.3.6), reached through tests.gentext.labelled, so one
replacement there serves GEN and GENTEXT.

Every run makes the 15 anchor corpora again with the run seed "dev-20261119" and compares
them with `generators.anchors_dev_seed` before a check uses GEN (P4.4.1). A check that
finds a difference fails with the reason ANCHORS_DIFFER.
"""

from tests import gentext

LETTERS = "abcdefgh"
ANCHOR_SEED = "dev-20261119"  # P4.4.1: the anchors are tied to the development seed
ANCHORS_DIFFER = "generator differs from its anchors"


def gen(base, name, j, rule):
    """The lines of GEN(name, j) as (class, text), in order. `rule` is the fixture item
    generators.generator_rule."""
    p = rule["parameters"][name]
    st = gentext.labelled(base, "gen|" + name + "|" + str(j))
    size = p["alphabet_min"] + st.below(p["alphabet_max"] - p["alphabet_min"] + 1)
    alphabet = LETTERS[:size]
    n_lines = p["lines_min"] + st.below(p["lines_max"] - p["lines_min"] + 1)
    lines = []
    for index in range(n_lines):
        m = p["words_min"] + st.below(p["words_max"] - p["words_min"] + 1)
        words = [alphabet[st.below(size)] for _ in range(m)]
        cls = "seed"
        if p["heard_num"] > 0 and index > 0:
            if st.below(p["heard_den"]) < p["heard_num"]:
                cls = "partner:human"
        lines.append((cls, " ".join(words)))
    return lines


def anchors_differ(fixtures):
    """The anchor corpora that GEN does not reproduce, as [name, index]; [] when all 15
    agree. `fixtures` is the loaded FIXTURES.json."""
    items = fixtures["groups"]["generators"]["items"]
    rule, anchors = items["generator_rule"], items["anchors_dev_seed"]
    if anchors["run_seed"] != ANCHOR_SEED:
        return [["run_seed", anchors["run_seed"]]]
    wrong = []
    for name, rows in sorted(anchors["corpora"].items()):
        for index, lines in rows:
            got = [list(line) for line in gen(ANCHOR_SEED, name, index, rule)]
            if got != lines:
                wrong.append([name, index])
    return wrong
