"""Test-side arithmetic of the voice measure (PREREG C9, "Independent backing"): the vendored
LetterPrior and normalize, called directly, never through parta/voice.py.

It imports nothing from the package but the hash-checked vendor loader (the rule of PREREG
C10.6 for test-side helpers, applied here too).

    chars(text)                         len(normalize(text)) (S17.2), with the vendored normalize
    line_score(prior, text)             (bits, chars) of LetterPrior.bits on that line alone
    trained(lines, name)                a vendored LetterPrior that learned each line by update
    statistic(kept_v, kept_h, blocks, labels, test_ids)
                                        S17.9 steps 2 to 4 from the two kept training sets,
                                        written again here: T = mean D (V) - mean D (H)
    equalise_faults(set_a, set_b, kept_a, kept_b, info)
                                        the conditions of C9.6 on one equalise call
"""

from parta.vendor import load as vendor_load

_MODULES = {}
_CHARS = {}


def _module(name):
    if name not in _MODULES:
        _MODULES[name] = vendor_load.load(name)
    return _MODULES[name]


def normalize(text):
    return _module("alphabet").normalize(text)


def letter_prior_class():
    return _module("letter_prior").LetterPrior


def letter_symbols():
    """The 28 symbols of the vendored alphabet, in its order."""
    return _module("alphabet").SYMBOLS


def chars(text):
    """Normalised characters of `text`, counted with the vendored normalize (cached by text)."""
    got = _CHARS.get(text)
    if got is None:
        got = _CHARS[text] = len(normalize(text))
    return got


def trained(lines, name="test side"):
    """A vendored LetterPrior that learned each text of `lines` from an empty context."""
    prior = letter_prior_class()(name)
    for text in lines:
        prior.update(text)
    return prior


def line_score(prior, text):
    """(bits, chars) of one line from an empty context: LetterPrior.bits on that line alone."""
    got = prior.bits(text)
    return got["bits"], got["chars"]


def _bpc(prior, texts):
    bits, total = 0.0, 0
    for text in texts:
        b, c = line_score(prior, text)
        bits += b
        total += c
    return None if total == 0 else bits / total


def statistic(kept_v, kept_h, blocks, labels, test_ids):
    """S17.9 steps 2 (training) to 4, from the kept training sets [(id, text)]: one vendored
    LetterPrior per set; for each test block in sorted id order, D = bpc under the heard
    model - bpc under the voice model, a block with no character left out; T = mean D of
    the V test blocks - mean D of the H test blocks. None when a group has no D."""
    voice, heard = trained([t for _i, t in kept_v]), trained([t for _i, t in kept_h])
    ds = {"V": [], "H": []}
    for block_id in sorted(test_ids):
        texts = [t for _i, t in blocks[block_id]]
        h = _bpc(heard, texts)
        if h is None:
            continue
        ds[labels[block_id]].append(h - _bpc(voice, texts))
    if not ds["V"] or not ds["H"]:
        return None
    return sum(ds["V"]) / len(ds["V"]) - sum(ds["H"]) / len(ds["H"])


def equalise_faults(set_a, set_b, kept_a, kept_b, info):
    """C9.6 on one call of equalise(set_a, set_b, stream) that returned (kept_a, kept_b,
    info): the names of the conditions that fail. chars are counted here, with the vendored
    normalize. The set with the smaller total is returned whole; the other set's kept lines
    are some of its lines; the remaining gap is smaller than the chars of the shortest line
    not taken, or every line was taken; info equals the numbers counted here."""
    faults = []
    total_a = sum(chars(t) for _i, t in set_a)
    total_b = sum(chars(t) for _i, t in set_b)
    if total_a == total_b:
        larger, whole, sub, kept_whole, kept_sub = None, None, None, None, None
        if list(kept_a) != list(set_a) or list(kept_b) != list(set_b):
            faults.append("equal totals: both sets whole")
        taken, target, not_taken = total_a, total_a, []
    else:
        larger = "a" if total_a > total_b else "b"
        whole, sub = (set_b, set_a) if larger == "a" else (set_a, set_b)
        kept_whole, kept_sub = (kept_b, kept_a) if larger == "a" else (kept_a, kept_b)
        target = min(total_a, total_b)
        if list(kept_whole) != list(whole):
            faults.append("the smaller set is returned whole")
        pool = {}
        for item in sub:
            pool[item] = pool.get(item, 0) + 1
        some = True
        for item in kept_sub:
            if pool.get(item, 0) <= 0:
                some = False
                break
            pool[item] -= 1
        if not some:
            faults.append("the kept lines are some of the larger set's lines")
        not_taken = [chars(item[1]) for item, n in pool.items() for _k in range(n)]
        taken = sum(chars(t) for _i, t in kept_sub)
        gap = target - taken
        if not_taken and not gap < min(not_taken):
            faults.append("the gap is smaller than the shortest line not taken")
    want = {"larger": larger, "target": target, "taken": taken, "gap": target - taken,
            "not_taken_min": min(not_taken) if not_taken else None}
    if info != want:
        faults.append("info equals the test-side numbers")
    return faults, want
