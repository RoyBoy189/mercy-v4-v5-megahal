"""Layers 0-3 as specified in PREREG_CORE_20261115.md.

Each function returns a dict with "pass" (bool) and the evidence used. The
runner writes these to results/LAYERS_0_3.json; the pytest module asserts the
same booleans. One implementation, two interfaces.
"""
from __future__ import annotations

import math
import random
from typing import Iterable

from .fixtures import personality
from .generate import Generator
from .model import END_ID, Model
from .segment import NONWORD, WORD, join, segment

SEED = 20261115
ORDER = 4
K = 50
BPC_FIXTURE = "a b. a b. a c."

LAYER0_CASES = [
    "",
    "a",
    "...",
    "123",
    "abc123",
    "  leading and trailing  ",
    "double  spaces and\ttab",
    "line one\nline two",
    "café — naïve",
    "日本語のテキスト",
    "🙂 ok 🙂",
    ("the quick brown fox jumps over the lazy dog. " * 9)[:300],
]


def _check(ok: bool, **evidence) -> dict:
    return {"pass": bool(ok), **evidence}


# -- layer 0 -----------------------------------------------------------------
def layer0() -> dict:
    failures = []
    for text in LAYER0_CASES:
        pieces = segment(text)
        rebuilt = join(pieces)
        kinds = [kind for kind, _ in pieces]
        alternating = all(a != b for a, b in zip(kinds, kinds[1:]))
        no_empty = all(piece != "" for _, piece in pieces)
        if rebuilt != text or not alternating or not no_empty:
            failures.append(
                {
                    "input": text,
                    "rebuilt_ok": rebuilt == text,
                    "alternating": alternating,
                    "no_empty": no_empty,
                }
            )

    lines = personality()
    line_failures = [
        line for line in lines if join(segment(line)) != line
    ]

    return _check(
        not failures and not line_failures,
        cases=len(LAYER0_CASES),
        cases_failed=failures,
        personality_lines=len(lines),
        personality_failed=line_failures[:5],
        personality_failed_count=len(line_failures),
    )


# -- layer 1 -----------------------------------------------------------------
def layer1() -> dict:
    model = Model(ORDER)
    model.learn(BPC_FIXTURE)

    a = model.lookup("a")
    space = model.lookup(" ")
    b = model.lookup("b")
    c = model.lookup("c")

    p_b = model.prob(b, [a, space])
    p_c = model.prob(c, [a, space])
    p_space_given_a = model.prob(space, [a])
    # Read the pristine floor first: interning an unknown symbol legitimately
    # grows the vocabulary, which moves the floor. Run 1 read it after interning
    # and failed on that, not on the model.
    floor = 1.0 / (model.total + model.vocab_size + 1)
    z = model.intern("z")
    floor_after_intern = 1.0 / (model.total + model.vocab_size + 1)
    p_unseen = model.prob(z, [a, space])
    p_long = model.prob(b, [c, a, space])

    empty = Model(ORDER)
    skipped = empty.learn("a.")
    learned_two_word = Model(ORDER).learn("a b")
    # D4 replicas: the line is not learned, but its symbols are interned first,
    # as in C where the dictionary is built at read time. The trees stay empty.
    empty_trees = all(not empty.fwd[k] and not empty.bwd[k] for k in range(1, ORDER + 1))

    ok = (
        abs(p_b - 2 / 3) < 1e-12
        and abs(p_c - 1 / 3) < 1e-12
        and abs(p_space_given_a - 1.0) < 1e-12
        and abs(p_unseen - floor_after_intern) < 1e-12
        and abs(floor - 1 / 22) < 1e-12
        and abs(p_long - 2 / 3) < 1e-12
        and skipped is False
        and empty.lines_learned == 0
        and empty_trees
        and learned_two_word is True
    )

    return _check(
        ok,
        order=ORDER,
        unigram_total=model.total,
        vocab_size=model.vocab_size,
        p_b_given_a_space=p_b,
        p_c_given_a_space=p_c,
        p_space_given_a=p_space_given_a,
        floor=floor,
        floor_expected=1 / 22,
        floor_after_intern=floor_after_intern,
        p_unseen=p_unseen,
        p_long_context_falls_back=p_long,
        short_line_learned=skipped,
        short_line_model_lines=empty.lines_learned,
        short_line_model_trees_empty=empty_trees,
        short_line_model_vocab=empty.vocab_size,
        two_word_line_learned=learned_two_word,
    )


# -- layer 2 -----------------------------------------------------------------
def _attestation(model: Model, syms: Iterable[int], n: int) -> tuple[int, int]:
    seq = list(syms)
    grams = [tuple(seq[i:i + n]) for i in range(len(seq) - n + 1)]
    if not grams:
        return 0, 0
    observed = model.attested.get(n, set())
    hits = sum(1 for g in grams if g in observed)
    return hits, len(grams)


def layer2(replies: int = 200) -> dict:
    model = Model(ORDER)
    for line in personality():
        model.learn(line)

    rng = random.Random(SEED)
    generator = Generator(model, rng, k=K)
    lines = personality()

    unattested: list[dict] = []
    leakage = 0
    oov = 0
    statuses: dict[str, int] = {}
    per_reply: list[dict] = []
    tri_hit = tri_total = four_hit = four_total = five_hit = five_total = 0
    examples: list[str] = []

    for i in range(replies):
        reply = generator.reply(lines[i % len(lines)])
        statuses[reply.status] = statuses.get(reply.status, 0) + 1
        if reply.status != "ok":
            continue
        if END_ID in reply.symbols:
            leakage += 1
        if any(s < 0 or s >= model.vocab_size for s in reply.symbols):
            oov += 1
        if len(examples) < 3:
            examples.append(reply.text)

        seq = list(reply.symbols)
        for left, right in zip(seq, seq[1:]):
            if (left, right) not in model.attested[2]:
                unattested.append(
                    {"text": reply.text, "pair": [model.text(left), model.text(right)]}
                )
        h3, t3 = _attestation(model, seq, 3)
        h4, t4 = _attestation(model, seq, 4)
        h5, t5 = _attestation(model, seq, 5)
        tri_hit += h3
        tri_total += t3
        four_hit += h4
        four_total += t4
        five_hit += h5
        five_total += t5
        per_reply.append({"pair_rate": 1.0, "len": len(seq)})

    ok = (
        not unattested
        and leakage == 0
        and oov == 0
        and statuses.get("ok", 0) == replies
    )

    return _check(
        ok,
        replies=replies,
        k=K,
        model=model.stats(),
        statuses=statuses,
        unattested_pairs=len(unattested),
        unattested_examples=unattested[:5],
        sentinel_leakage=leakage,
        out_of_vocabulary=oov,
        pair_attestation_rate=1.0 if not unattested else 0.0,
        trigram_attestation_rate=(tri_hit / tri_total) if tri_total else None,
        fourgram_attestation_rate=(four_hit / four_total) if four_total else None,
        fivegram_attestation_rate=(five_hit / five_total) if five_total else None,
        examples=examples,
    )


# -- layer 3 -----------------------------------------------------------------
def _oov_inputs(model: Model, count: int, rng: random.Random) -> list[str]:
    out: list[str] = []
    alphabet = "qzxjvw"
    while len(out) < count:
        word = "".join(rng.choice(alphabet) for _ in range(7))
        if model.lookup(word) is None:
            out.append(f"{word} {word[::-1]}")
    return out


def layer3(inputs: int = 1000, oov: int = 50, guard: int = 500) -> dict:
    if not 0 <= oov <= inputs:
        raise ValueError("oov must be within inputs")

    model = Model(ORDER)
    for line in personality():
        model.learn(line)
    lines = personality()

    rng = random.Random(SEED)
    generator = Generator(model, rng, k=K, max_len=guard)

    oov_rng = random.Random(SEED + 1)
    oov_lines = _oov_inputs(model, oov, oov_rng)
    corpus_lines = [lines[rng.randrange(len(lines))] for _ in range(inputs - oov)]
    cases = corpus_lines + oov_lines

    empty = 0
    identical = 0
    truncated = 0
    bad_edge = 0
    failures: list[dict] = []
    examples: list[str] = []

    for text in cases:
        reply = generator.reply(text)
        input_ids = [
            sid for sid in (model.lookup(p) for _, p in segment(text)) if sid is not None
        ]
        if reply.status != "ok" or not reply.text:
            empty += 1
            failures.append({"input": text, "status": reply.status})
            continue
        if tuple(reply.symbols) == tuple(input_ids):
            identical += 1
            failures.append({"input": text, "why": "identical"})
        if reply.truncated:
            truncated += 1
        if not model.text(reply.symbols[0]) or not model.text(reply.symbols[-1]):
            bad_edge += 1
            failures.append({"input": text, "why": "sentinel at edge"})
        if len(examples) < 3:
            examples.append(reply.text)

    nondeterministic = 0
    for i in range(10):
        text = lines[i % len(lines)]
        first = Generator(model, random.Random(SEED + i), k=K, max_len=guard).reply(text)
        second = Generator(model, random.Random(SEED + i), k=K, max_len=guard).reply(text)
        if first.text != second.text or first.symbols != second.symbols:
            nondeterministic += 1

    truncated_rate = truncated / len(cases)
    ok = (
        empty == 0
        and identical == 0
        and bad_edge == 0
        and truncated_rate <= 0.01
        and nondeterministic == 0
    )

    return _check(
        ok,
        inputs=len(cases),
        oov_inputs=oov,
        guard_symbols=guard,
        k=K,
        empty=empty,
        identical_to_input=identical,
        truncated=truncated,
        truncated_rate=truncated_rate,
        sentinel_at_edge=bad_edge,
        nondeterministic_pairs=nondeterministic,
        failures=failures[:5],
        examples=examples,
    )


def all_layers() -> dict:
    layers = {
        "layer0_segmentation": layer0(),
        "layer1_probabilities": layer1(),
        "layer2_attestation": layer2(),
        "layer3_coverage": layer3(),
    }
    return {
        "pass": all(layer["pass"] for layer in layers.values()),
        "layers": layers,
    }
