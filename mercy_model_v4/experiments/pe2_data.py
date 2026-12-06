"""PE-2 data: the round-trip corpus (templates) and the held-out evaluation sets.

METHODOLOGICAL NOTE (important, stated up front):
The templates below are FROZEN FIRST. The "human-style" held-out set is written
afterwards in a deliberately different register (contractions, ellipsis, indirect
speech, filler, different lexical choices, typos) WITHOUT reusing template
surface forms. Because the same author wrote both, this is a *weak proxy* for
genuinely external human data — it is biased toward optimism. A stronger version
requires phrasings written by someone who has never seen the templates.
"""

from __future__ import annotations

import random

# ---------------------------------------------------------------------------
# ontology: keys the being can hold beliefs about
# ---------------------------------------------------------------------------
KEYS = {
    "preference:color": ["colour", "color"],
    "preference:food": ["food", "meal"],
    "identity:name": ["name"],
    "identity:city": ["city", "town"],
    "preference:music": ["music", "genre"],
}
KEY_LIST = sorted(KEYS)

VALUES = {
    "preference:color": ["blue", "green", "red", "purple", "teal", "amber", "crimson"],
    "preference:food": ["sushi", "ramen", "tacos", "pho", "curry", "falafel"],
    "identity:name": ["roy", "sam", "alex", "jordan", "nadia", "kai"],
    "identity:city": ["boston", "lisbon", "osaka", "cairo", "oslo", "lima"],
    "preference:music": ["jazz", "techno", "folk", "metal", "soul", "ambient"],
}

STRENGTHS = ["weak", "confirmed", "correction"]

# ---------------------------------------------------------------------------
# FROZEN TEMPLATES  (the "pure" round-trip realizer — no external model)
# {n} = a noun for the key, {v} = the value
# ---------------------------------------------------------------------------
TEMPLATES = {
    "weak": [
        "maybe my {n} is {v}",
        "i think my {n} is {v}",
        "my {n} might be {v}",
        "possibly {v} for my {n}",
        "i guess my {n} is {v}",
        "my {n} is probably {v}",
        "perhaps my {n} is {v}",
    ],
    "confirmed": [
        "my {n} is {v}",
        "my {n} is definitely {v}",
        "set my {n} to {v}",
        "my {n} is certainly {v}",
        "for the record my {n} is {v}",
        "please remember my {n} is {v}",
        "my {n} is {v} for sure",
    ],
    "correction": [
        "actually my {n} is {v}",
        "no my {n} is {v}",
        "correction my {n} is {v}",
        "i was wrong my {n} is {v}",
        "change my {n} to {v}",
        "update my {n} to {v}",
        "my {n} is not that it is {v}",
    ],
}


def generate_corpus(n_per_combo: int = 40, seed: int = 7):
    """The round-trip corpus: content-spec -> template -> text (+ gold ops)."""
    rng = random.Random(seed)
    rows = []
    for key in KEY_LIST:
        for strength in STRENGTHS:
            for _ in range(n_per_combo):
                noun = rng.choice(KEYS[key])
                value = rng.choice(VALUES[key])
                text = rng.choice(TEMPLATES[strength]).format(n=noun, v=value)
                rows.append({"text": text, "key": key, "value": value, "strength": strength})
    rng.shuffle(rows)
    return rows


# ---------------------------------------------------------------------------
# HELD-OUT SET A — same templates, UNSEEN value fillers (in-distribution check)
# ---------------------------------------------------------------------------
HELDOUT_VALUES = {
    "preference:color": ["magenta", "ochre"],
    "preference:food": ["laksa", "gnocchi"],
    "identity:name": ["priya", "tomas"],
    "identity:city": ["quito", "bergen"],
    "preference:music": ["bluegrass", "dubstep"],
}


def generate_indist(n_per_combo: int = 8, seed: int = 99):
    rng = random.Random(seed)
    rows = []
    for key in KEY_LIST:
        for strength in STRENGTHS:
            for _ in range(n_per_combo):
                noun = rng.choice(KEYS[key])
                value = rng.choice(HELDOUT_VALUES[key])
                text = rng.choice(TEMPLATES[strength]).format(n=noun, v=value)
                rows.append({"text": text, "key": key, "value": value, "strength": strength})
    return rows


# ---------------------------------------------------------------------------
# HELD-OUT SET B — "human-style" phrasings.
# Written AFTER freezing the templates, in a different register: contractions,
# ellipsis, hedging particles, indirect/embedded clauses, filler words, typos,
# and lexical items absent from the templates. No template surface form reused.
# ---------------------------------------------------------------------------
HUMAN = [
    # weak
    ("hmm i'd probably say blue when it comes to colour", "preference:color", "blue", "weak"),
    ("not totally sure but i lean towards ramen", "preference:food", "ramen", "weak"),
    ("kind of feels like jazz is my thing", "preference:music", "jazz", "weak"),
    ("i'm leaning green these days honestly", "preference:color", "green", "weak"),
    ("could be osaka, i've not decided", "identity:city", "osaka", "weak"),
    ("something like tacos i suppose", "preference:food", "tacos", "weak"),
    ("folk maybe? hard to say", "preference:music", "folk", "weak"),
    ("i'd guess purple if i had to pick", "preference:color", "purple", "weak"),
    ("leaning towards lisbon i think", "identity:city", "lisbon", "weak"),
    ("sorta into metal lately", "preference:music", "metal", "weak"),
    # confirmed
    ("call me roy", "identity:name", "roy", "confirmed"),
    ("it's red, no question", "preference:color", "red", "confirmed"),
    ("i live in boston", "identity:city", "boston", "confirmed"),
    ("sushi. always has been", "preference:food", "sushi", "confirmed"),
    ("techno is what i listen to", "preference:music", "techno", "confirmed"),
    ("the name's alex", "identity:name", "alex", "confirmed"),
    ("i'm based out of cairo", "identity:city", "cairo", "confirmed"),
    ("curry, hands down", "preference:food", "curry", "confirmed"),
    ("teal. write that down", "preference:color", "teal", "confirmed"),
    ("soul music, that's me", "preference:music", "soul", "confirmed"),
    # correction
    ("scratch that, it's green", "preference:color", "green", "correction"),
    ("wait no, i meant pho", "preference:food", "pho", "correction"),
    ("hold on that's wrong - it's oslo", "identity:city", "oslo", "correction"),
    ("nah, ambient not techno", "preference:music", "ambient", "correction"),
    ("i misspoke, my name is jordan", "identity:name", "jordan", "correction"),
    ("forget what i said, crimson", "preference:color", "crimson", "correction"),
    ("that's not right, falafel", "preference:food", "falafel", "correction"),
    ("let me fix that - lima", "identity:city", "lima", "correction"),
    ("actually scratch it, kai", "identity:name", "kai", "correction"),
    ("i take it back, amber", "preference:color", "amber", "correction"),
]


def generate_human():
    return [{"text": t, "key": k, "value": v, "strength": s} for t, k, v, s in HUMAN]
