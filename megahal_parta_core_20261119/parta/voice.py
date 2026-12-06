"""The voice measure (BUILD_SPEC S17; S20.1 and S20.2 row `voice`).

    train(items, name) -> VoiceModel;  chars(text) -> int                    S17.2, S17.3, S17.8
    bpc(model, items) -> float | None                                         S17.4
    D(items, voice_model, heard_model) -> float | None                        S17.5
    equalise(items_a, items_b, stream) -> (list, list, info)                  S17.6, S17.7
    block_statistic(blocks, labels, train_ids, test_ids, stream) -> float     S17.9
    permutation_test(blocks, labels, train_ids, test_ids, B, run_seed, label) -> dict   S17.10

S17.1  The letter model is the vendored LetterPrior (blended PPM-C over characters, context
       up to 5) and the vendored alphabet.normalize, both reached through the hash-checked
       vendor loader (S20.3). They are used as they are: never edited, never copied. The
       measure is offline, over batches of text; nothing here is called inside a turn.
S17.2  chars(text) is the length of normalize(text): 28 symbols, a to z, space and '#'.
S17.3  A line is scored by LetterPrior.bits(text), from an empty context; a model learns
       each line from an empty context too (LetterPrior.update, one call per line).
S17.4  bpc(block) = (sum of bits of its lines) / (sum of chars of its lines); every line is
       scored on its own, lines are never joined; None when the total of chars is 0.
S17.5  D(block) = bpc(block | heard) - bpc(block | voice); None when the heard model was
       trained on no character or the block has no character.
S17.6  equalise keeps the set with the smaller total of chars whole (its total is the
       target), puts the other set in the seeded order of shuffle (S11.10), walks the WHOLE
       order and takes a line when the running total plus its chars is at most the target,
       otherwise skips it and goes on. Equal totals: both whole, no draw.
S17.8  Items are (id, text) pairs. A model remembers the ids it was trained on; scoring an
       item whose id is in the training ids of either model raises VoiceLeakError. There is
       no function here that scores a reply record (S1.5).
S17.9  block_statistic: the training sets from the train blocks by label, in block-id order
       (sorted ids), then line order; one equalising with the given stream; D of each test
       block (a block with no character is left out); T = mean D over the V test blocks
       minus mean D over the H test blocks. ValueError when the train and test ids meet,
       when a training set has no character after equalising, or a test group is empty.
S17.10 permutation_test: T_obs on the given labels (stream label + "|obs"); for r = 1 .. B
       the labels of the train blocks are shuffled among the train blocks and those of the
       test blocks among the test blocks, each in block-id order, with the streams
       label + "|perm|r|train" and "|perm|r|test", and the whole statistic is recomputed with
       label + "|perm|r|eq"; p = (1 + #{r : |T_r| >= |T_obs|}) / (1 + B). ValueError before
       T_obs when a train or test block has no normalised character. A permutation whose
       statistic raises lets the error through; none is skipped.
S17.11 Seed text against pool text has no conversations: for it only D is reported (the
       mean over subsample seeds), never a p-value. _d_over_subsamples gives that D; there is
       no p-value function for it.

Choices this module makes where S17 is silent (each refuses an input the spec does not
define, which the lead's ruling C9 allows): an item that is not a pair of strings, a label
that is not V or H, a train or test id with no block, B that is not a positive integer and
a permutation label that does not start with "voice" (S17.12) raise ValueError.
"""

from parta import errors
from parta import rng
from parta.vendor import load as _vendor

LABELS = ("V", "H")                       # S17.9
LABEL_PREFIX = "voice"                    # S17.12


_VENDORED = {}   # the two vendored modules, loaded once through the hash-checked loader


def _module(name):
    if name not in _VENDORED:
        _VENDORED[name] = _vendor.load(name)
    return _VENDORED[name]


def _letter_prior():
    """The vendored LetterPrior class (S17.1, S20.3)."""
    return _module("letter_prior").LetterPrior


def _normalize(text):
    """The vendored alphabet.normalize (S17.2)."""
    return _module("alphabet").normalize(text)


def _items(items):
    """The items as a list of (id, text) pairs of strings; anything else is refused."""
    out = []
    for item in items:
        if not (isinstance(item, tuple) and len(item) == 2
                and isinstance(item[0], str) and isinstance(item[1], str)):
            raise ValueError("an item is an (id, text) pair of strings (S17.8): %r" % (item,))
        out.append(item)
    return out


def chars(text):
    """The number of normalised characters of `text` (S17.2)."""
    if not isinstance(text, str):
        raise ValueError("chars takes a string (S17.2)")
    return len(_normalize(text))


class VoiceModel:
    """A letter model trained on a list of items (S17.3, S17.8): the vendored LetterPrior
    that learned each line from an empty context, the ids it was trained on, and the total
    number of normalised characters it learned."""

    __slots__ = ("name", "prior", "ids", "chars")

    def __init__(self, name, prior, ids, total):
        self.name = name
        self.prior = prior
        self.ids = ids
        self.chars = total


def train(items, name):
    """A model trained on `items`, each line learned from an empty context (S17.3)."""
    if not isinstance(name, str):
        raise ValueError("a model's name is a string")
    items = _items(items)
    prior = _letter_prior()(name)
    total = 0
    for _id, text in items:
        total += prior.update(text)            # update returns the line's chars (S17.2)
    return VoiceModel(name, prior, frozenset(item_id for item_id, _text in items), total)


def _refuse_leaks(items, models):
    """S17.8: an item whose id a model was trained on may not be scored by any of them."""
    for item_id, _text in items:
        for model in models:
            if item_id in model.ids:
                raise errors.VoiceLeakError(
                    "item %r is in the training ids of model %r (S17.8)" % (item_id, model.name))


def _bpc(model, items):
    """S17.4 on items already checked: each line scored on its own from an empty context."""
    bits, total = 0.0, 0
    for _id, text in items:
        scored = model.prior.bits(text)
        bits += scored["bits"]
        total += scored["chars"]
    if total == 0:
        return None
    return bits / total


def bpc(model, items):
    """Bits per normalised character of the block `items` under `model` (S17.4); None when
    the block has no character. Scoring an item the model was trained on raises (S17.8)."""
    if not isinstance(model, VoiceModel):
        raise ValueError("bpc takes a VoiceModel (S17.4)")
    items = _items(items)
    _refuse_leaks(items, (model,))
    return _bpc(model, items)


def D(items, voice_model, heard_model):
    """D(block) = bpc(block | heard) - bpc(block | voice) (S17.5). None when the heard model
    was trained on no character or the block has no character. An item in the training
    ids of either model raises VoiceLeakError (S17.8)."""
    if not (isinstance(voice_model, VoiceModel) and isinstance(heard_model, VoiceModel)):
        raise ValueError("D takes two VoiceModels (S17.5)")
    items = _items(items)
    _refuse_leaks(items, (voice_model, heard_model))
    if heard_model.chars == 0:
        return None
    heard = _bpc(heard_model, items)
    if heard is None:
        return None
    return heard - _bpc(voice_model, items)


def equalise(items_a, items_b, stream):
    """Equal sizes (S17.6). Returns (kept a, kept b, info). The set with the smaller total of
    chars is kept whole, in its given order; the other is put in the seeded order of
    shuffle (S11.10) and the WHOLE order is walked: a line is taken when the running total
    plus its chars is at most the target, otherwise it is skipped. The subsampled set is
    returned in the order its lines were taken. Equal totals: both whole, no draw."""
    items_a, items_b = _items(items_a), _items(items_b)
    total_a = sum(chars(text) for _id, text in items_a)
    total_b = sum(chars(text) for _id, text in items_b)
    if total_a == total_b:
        return list(items_a), list(items_b), {"larger": None, "target": total_a,
                                              "taken": total_a, "gap": 0, "not_taken_min": None}
    larger = "a" if total_a > total_b else "b"
    whole, other = (items_b, items_a) if larger == "a" else (items_a, items_b)
    target = min(total_a, total_b)
    kept, taken, not_taken = [], 0, []
    for item in rng.shuffle(other, stream):
        size = chars(item[1])
        if taken + size <= target:
            kept.append(item)
            taken += size
        else:
            not_taken.append(size)                       # skip it and go on (S17.6)
    info = {"larger": larger, "target": target, "taken": taken, "gap": target - taken,
            "not_taken_min": min(not_taken) if not_taken else None}
    if larger == "a":
        return kept, list(whole), info
    return list(whole), kept, info


def _split(blocks, labels, train_ids, test_ids):
    """The checked inputs of S17.9: (train ids sorted, test ids sorted). Raises ValueError
    when the two sets meet (S17.9) or an id has no block or no label V or H."""
    train_ids, test_ids = set(train_ids), set(test_ids)
    if train_ids & test_ids:
        raise ValueError("the train ids and the test ids must be disjoint (S17.9)")
    for block_id in train_ids | test_ids:
        if block_id not in blocks:
            raise ValueError("block %r is not among the blocks" % (block_id,))
        if labels.get(block_id) not in LABELS:
            raise ValueError("block %r has no label V or H (S17.9)" % (block_id,))
    return sorted(train_ids), sorted(test_ids)


def _set(blocks, labels, ids, label):
    """The lines of the blocks `ids` (in block-id order) labelled `label`, in line order."""
    return [item for block_id in ids if labels[block_id] == label
            for item in _items(blocks[block_id])]


def _statistic(blocks, labels, train_order, test_order, stream):
    """S17.9 steps 1 to 4 on checked inputs (train and test ids in block-id order)."""
    voice_set = _set(blocks, labels, train_order, "V")
    heard_set = _set(blocks, labels, train_order, "H")
    kept_v, kept_h, _info = equalise(voice_set, heard_set, stream)
    voice_model, heard_model = train(kept_v, "voice"), train(kept_h, "heard")
    if voice_model.chars == 0 or heard_model.chars == 0:
        raise ValueError("a training set has no character after equalising: the statistic "
                         "is undefined (S17.9)")
    by_label = {"V": [], "H": []}
    for block_id in test_order:
        d = D(blocks[block_id], voice_model, heard_model)
        if d is not None:                                # a block with no character is left out
            by_label[labels[block_id]].append(d)
    if not by_label["V"] or not by_label["H"]:
        raise ValueError("a test group is empty: the statistic is undefined (S17.9)")
    return (sum(by_label["V"]) / len(by_label["V"])) - (sum(by_label["H"]) / len(by_label["H"]))


def block_statistic(blocks, labels, train_ids, test_ids, stream):
    """The block statistic T of S17.9 (a float)."""
    train_order, test_order = _split(blocks, labels, train_ids, test_ids)
    return _statistic(blocks, labels, train_order, test_order, stream)


def permutation_test(blocks, labels, train_ids, test_ids, B, run_seed, label):
    """The block permutation test of S17.10. Returns {"T_obs", "B", "count_ge", "p"}."""
    if not (isinstance(B, int) and not isinstance(B, bool) and B >= 1):
        raise ValueError("B is a positive integer (S17.10)")
    if not (isinstance(run_seed, str) and isinstance(label, str)
            and label.startswith(LABEL_PREFIX)):
        raise ValueError("the run seed is a string and the label starts with 'voice' (S17.12)")
    train_order, test_order = _split(blocks, labels, train_ids, test_ids)
    for block_id in train_order + test_order:            # before step 1 (S17.10)
        if sum(chars(text) for _id, text in _items(blocks[block_id])) == 0:
            raise ValueError("block %r has no normalised character (S17.10)" % (block_id,))
    t_obs = _statistic(blocks, labels, train_order, test_order,
                       rng.Stream.labelled(run_seed, label + "|obs"))
    count = 0
    for r in range(1, B + 1):
        base = label + "|perm|" + str(r)
        new = dict(labels)
        for ids, part in ((train_order, "|train"), (test_order, "|test")):
            shuffled = rng.shuffle([labels[block_id] for block_id in ids],
                                   rng.Stream.labelled(run_seed, base + part))
            new.update(zip(ids, shuffled))
        t_r = _statistic(blocks, new, train_order, test_order,
                         rng.Stream.labelled(run_seed, base + "|eq"))
        if abs(t_r) >= abs(t_obs):
            count += 1
    return {"T_obs": t_obs, "B": B, "count_ge": count, "p": (1 + count) / (1 + B)}


def _d_over_subsamples(voice_items, heard_items, held_out, run_seed, labels):
    """S17.11: D only, for text with no conversations (the seed against pool text). For each
    stream label: equalise the two training sets with Stream.labelled(run_seed, label),
    train one model on each and take D of each held-out block (`held_out`: name -> items).
    Returns {"values": {name: [D per label]}, "mean": {name: mean of those D}}. No p-value
    is made (S17.11). A D that is undefined makes the mean undefined (None)."""
    values = {name: [] for name in held_out}
    for label in labels:
        kept_v, kept_h, _info = equalise(voice_items, heard_items,
                                         rng.Stream.labelled(run_seed, label))
        voice_model, heard_model = train(kept_v, "voice"), train(kept_h, "heard")
        for name, items in held_out.items():
            values[name].append(D(items, voice_model, heard_model))
    mean = {name: (None if not vals or any(v is None for v in vals) else sum(vals) / len(vals))
            for name, vals in values.items()}
    return {"values": values, "mean": mean}
