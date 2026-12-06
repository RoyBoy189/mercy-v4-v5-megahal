"""Construction schemata — the corpus's curriculum, hand-written per op.

Schemata are GENERATORS (locked decision A): they exist to produce training
text + gold ops in pairs, never to run at inference. Each row carries its
intended gold op; `corpus_build` verifies positive scaffolds against
`rule_backend.parse_op` and drops misfires (a template bug then fails loudly
in the stats report instead of quietly teaching the model a rule-parser bug).

Negative (B3) rows are NOT rule-verified: their gold is the semantic truth
("make it stop" must abstain even where the rule parser would commit), and the
rule-vs-gold divergence on them is exactly what Gate G2 measures.

Every row is tagged with the lexical `fillers` it used so `corpus_build` can
enforce the lexical holdout (B1 = unseen fillers) required by the
preregistration.
"""

from __future__ import annotations

from typing import Dict, Iterable, Iterator, List, Optional

# --- lexicons (ASCII, lowercase, <= 40 chars; never in perception.NON_VALUES)
NAMES = ["roy", "alex", "sam", "noa", "jules", "casey", "robin", "kai",
         "morgan", "ellis", "devon", "sasha"]
CITIES = ["bergen", "oslo", "lisbon", "austin", "kyoto", "tromso", "nairobi",
          "cusco", "galway", "leipzig", "porto", "helsinki"]
COUNTRIES = ["norway", "portugal", "japan", "kenya", "peru", "ireland",
             "germany", "canada", "chile", "iceland"]
JOBS = ["teacher", "nurse", "programmer", "baker", "designer", "mechanic",
        "farmer", "writer", "driver", "scientist"]
ACTIVITIES = ["hiking", "chess", "climbing", "swimming", "painting", "coding",
              "running", "gardening", "reading", "cycling"]
COLORS = ["blue", "deep blue", "green", "purple", "teal", "crimson", "amber",
          "grey", "black", "white"]
FOODS = ["ramen", "sushi", "pizza", "injera", "tacos", "pho", "curry",
         "olives", "sourdough", "dumplings"]
BANDS = ["radiohead", "coltrane", "nina simone", "kraftwerk", "the roots",
         "massive attack", "boards of canada", "four tet"]
BOOKS = ["dune", "kindred", "solaris", "foundation", "the dispossessed",
         "left hand of darkness"]
LANGUAGES = ["norwegian", "portuguese", "japanese", "swahili", "spanish",
             "german", "french", "arabic"]
PETS = ["a cat", "a dog", "two cats", "a parrot", "a tortoise", "a ferret"]
DRINKS = ["tea", "coffee", "water", "orange juice", "mate", "hot chocolate"]
TEAMS = ["brann", "arsenal", "celtic", "ajax", "the underdogs"]
SEASONS = ["winter", "spring", "summer", "autumn"]
MOVIES = ["alien", "blade runner", "spirited away", "parasite", "stalker",
          "the matrix", "amelie"]
GENERIC = ["jazz", "tea", "rain", "old books", "trains", "cats", "silence",
           "long walks", "winter light", "vinyl"]

KEY_POOLS: Dict[str, List[str]] = {
    "name": NAMES, "city": CITIES, "country": COUNTRIES, "job": JOBS,
    "hobby": ACTIVITIES, "favorite color": COLORS, "favorite food": FOODS,
    "favorite band": BANDS, "favorite book": BOOKS, "language": LANGUAGES,
    "pet": PETS, "drink": DRINKS, "team": TEAMS, "season": SEASONS,
    "movie": MOVIES,
}
KEYS = list(KEY_POOLS)

#: B4 (unseen-key battery, 2026-07-28 amendment): keys that appear in NO other
#: battery and NO training row. §1 claims open-vocabulary comprehension, but
#: train/B1/B2/B3 all share the 15 KEY_POOLS keys — a model could pass G1 as a
#: 15-way key classifier and still be NARROWER than the rules it replaces,
#: which extract whatever noun the speaker actually used. B4 exists to make
#: that failure mode measurable, and it must exist BEFORE any training run
#: (adding it after would be post-hoc). Mixed difficulty on purpose: fully
#: novel key nouns ("blood type", "shoe size") and compositional ones a
#: classifier might partially absorb ("favorite spice").
UNSEEN_KEY_POOLS: Dict[str, List[str]] = {
    "allergy": ["pollen", "peanuts", "shellfish", "gluten", "dust", "lactose"],
    "blood type": ["o negative", "a positive", "b negative", "ab positive"],
    "shoe size": ["forty two", "thirty eight", "ten and a half", "nine", "thirty six"],
    "instrument": ["cello", "trumpet", "banjo", "accordion", "oboe", "ukulele"],
    "star sign": ["taurus", "gemini", "scorpio", "aquarius", "libra", "pisces"],
    "middle name": ["ingrid", "theo", "amara", "felix", "june", "sol"],
    "birthstone": ["opal", "garnet", "topaz", "emerald", "onyx", "amethyst"],
    "commute": ["by tram", "by bike", "on foot", "by ferry", "by train", "by bus"],
    "favorite spice": ["cumin", "saffron", "cardamom", "sumac", "paprika", "turmeric"],
    "wake up time": ["six thirty", "seven", "five forty five", "eight fifteen"],
}

#: quantifier -> frequency (mirrors perception.FREQUENCY_CUES)
QUANTIFIERS = {"always": 1.0, "usually": 0.85, "generally": 0.85, "often": 0.7,
               "sometimes": 0.5, "occasionally": 0.35, "rarely": 0.2,
               "seldom": 0.2, "never": 0.0}

#: taught rules available to `learned.use` rows (surface, key)
TAUGHT = [("i love x", "preference"), ("i'm obsessed with x", "preference"),
          ("i'm really into x", "hobby"), ("x is my jam", "preference")]

#: idiom complements that must NEVER become belief values (a subset of
#: perception.NON_VALUES, plus "stop", which the rule parser gets wrong —
#: that divergence is the point of B3)
IDIOMS = ["fine", "okay", "ok", "alright", "good", "great", "done", "over",
          "enough", "whatever", "up to you", "a joke", "complicated",
          "not right", "right", "that", "this", "nothing", "the same",
          "correct", "obvious", "clear", "something else", "what it is",
          "too much", "too late", "late", "early", "bad"]
MAKE_IT_IDIOMS = ["quick", "fast", "snappy", "brief", "short", "simple",
                  "easy", "better", "worse", "stop"]

#: third-person "the NOUN is ADJ" facts — committal-looking, never user beliefs
_NOUN_ADJS = {
    "sky": ["blue", "grey", "dark", "clear"], "sea": ["cold", "calm", "rough"],
    "rain": ["wet", "heavy", "light"], "coffee": ["hot", "bitter", "strong"],
    "winter": ["cold", "long", "mild"], "sun": ["bright", "hot"],
    "wind": ["strong", "cold"], "snow": ["white", "deep"],
    "night": ["dark", "quiet"], "morning": ["early", "bright"],
}


def _row(family: str, text: str, gold: Dict, context: Optional[Dict] = None,
         fillers: Optional[Dict] = None) -> Dict:
    return {"family": family, "text": text, "gold": gold,
            "context": context or {"focus_key": None, "awaiting_value_for": None,
                                   "patterns": []},
            "fillers": fillers or {}}


def _observe(subject: str, strength: str, key: str, value: str,
             frequency: Optional[float] = None) -> Dict:
    return {"op": "observe", "subject": subject, "strength": strength,
            "frequency": frequency, "key": key, "value": value}


def _focus(key: Optional[str]) -> Dict:
    return {"focus_key": key, "awaiting_value_for": None, "patterns": []}


def _kv_rows(family: str, template: str, strength: str,
             keys: Optional[List[str]] = None,
             quants: Optional[Dict[str, float]] = None) -> Iterator[Dict]:
    for key in (keys or KEYS):
        for value in KEY_POOLS[key]:
            if quants is None:
                yield _row(family, template.format(key=key, value=value),
                           _observe("user", strength, key, value),
                           fillers={"key": key, "value": value})
            else:
                for quant, freq in quants.items():
                    yield _row(family, template.format(key=key, value=value, quant=quant),
                               _observe("user", strength, key, value, frequency=freq),
                               fillers={"key": key, "value": value, "quant": quant})


def positive_rows() -> Iterator[Dict]:
    """Every gold-committing family (train + B1 + B2 paraphrase sources)."""

    # -- user assertions ------------------------------------------------------
    yield from _kv_rows("assert.plain", "my {key} is {value}", "confirmed")
    # "set my X to Y" is a correction in intent, but perception.strength has no
    # "set my" cue, so the contract says confirmed — the gold follows the contract.
    yield from _kv_rows("assert.set", "set my {key} to {value}", "confirmed")
    yield from _kv_rows("assert.weak_maybe", "maybe my {key} is {value}", "weak")
    yield from _kv_rows("assert.weak_think", "i think my {key} is {value}", "weak")
    yield from _kv_rows("assert.weak_suffix", "my {key} is maybe {value}", "weak")
    yield from _kv_rows("assert.weak_probably", "probably my {key} is {value}", "weak")
    yield from _kv_rows("assert.strong_def", "my {key} is definitely {value}", "confirmed")
    yield from _kv_rows("assert.strong_abs", "my {key} is certainly {value}", "confirmed")
    yield from _kv_rows("assert.corr_actually", "my {key} is actually {value}", "correction")
    yield from _kv_rows("assert.corr_leadin", "actually, my {key} is {value}", "correction")
    yield from _kv_rows("assert.corr_change", "change my {key} to {value}", "correction")
    yield from _kv_rows("assert.corr_update", "update my {key} to {value}", "correction")
    yield from _kv_rows("assert.leadin_hey", "hey, my {key} is {value}", "confirmed")
    yield from _kv_rows("assert.leadin_so", "so, my {key} is {value}", "confirmed")
    yield from _kv_rows("assert.freq", "my {key} is {quant} {value}", "confirmed",
                        quants=QUANTIFIERS)
    for name in NAMES:
        yield _row("assert.named_call", f"call me {name}",
                   _observe("user", "confirmed", "name", name),
                   fillers={"value": name})
    for city in CITIES:
        yield _row("assert.named_live", f"i live in {city}",
                   _observe("user", "confirmed", "city", city),
                   fillers={"value": city})
        yield _row("assert.named_from", f"i'm from {city}",
                   _observe("user", "confirmed", "city", city),
                   fillers={"value": city})

    # -- agent assertions (about Mercy) ---------------------------------------
    # Split into families by SURFACE SHAPE (2026-08-11). Previously two families
    # carried the whole `observe`/`agent` route, and the global 30% holdout took
    # `self.assert` -- leaving 10 agent-subject training rows against 144 eval
    # rows. A holdout cannot be fair to a route that owns one or two families;
    # see docs/SCAFFOLD_ADAPTIVITY_SCOPE.md §4b.
    for key in ("name", "city", "hobby"):
        for value in KEY_POOLS[key]:
            fl = {"key": key, "value": value}
            g = _observe("agent", "confirmed", key, value)
            yield _row("self.assert.is", f"your {key} is {value}", g, fillers=fl)
            yield _row("self.assert.was", f"your {key} was {value}", g, fillers=fl)
            # "actually" is a correction cue, so the gold strength differs here
            yield _row("self.assert.actually", f"your {key} is actually {value}",
                       _observe("agent", "correction", key, value), fillers=fl)
    for name in NAMES:
        g = _observe("agent", "confirmed", "name", name)
        yield _row("self.assert.called", f"you're called {name}", g,
                   fillers={"value": name})
        yield _row("self.assert.named", f"you are named {name}", g,
                   fillers={"value": name})
        yield _row("self.assert.really_called", f"you're really called {name}", g,
                   fillers={"value": name})

    # -- queries ---------------------------------------------------------------
    for key in KEYS:
        yield _row("query.user_what", f"what's my {key}?",
                   {"op": "query", "subject": "user", "key": key},
                   fillers={"key": key})
        yield _row("query.user_know", f"do you know my {key}?",
                   {"op": "query", "subject": "user", "key": key},
                   fillers={"key": key})
        yield _row("query.user_think", f"what do you think my {key} is?",
                   {"op": "query", "subject": "user", "key": key},
                   fillers={"key": key})
        yield _row("query.agent_what", f"what's your {key}?",
                   {"op": "query", "subject": "agent", "key": key},
                   fillers={"key": key})

    # -- self queries (answerable from records) --------------------------------
    # Families are (kind x phrasing shape), not kind alone (2026-08-11): a
    # kind-only split makes the holdout choose between training a kind and
    # measuring it. Splitting by shape lets it hold out a PHRASING while the
    # kind stays trained, which is also the more interesting generalisation.
    for family, kind, texts in (
        ("selfquery.known.what_know", "known",
         ("what do you know about me?", "what do you know?",
          "what do you know so far?", "what do you remember?")),
        ("selfquery.known.believe", "known",
         ("what do you believe about me?", "what do you believe?")),
        ("selfquery.known.tell_me", "known",
         ("tell me what you know", "tell me what you know about me",
          "what you know about me")),
        ("selfquery.changed.mind", "changed",
         ("what have you changed your mind about?",
          "what did you change your mind about?")),
        ("selfquery.changed.revised", "changed",
         ("what have you revised?", "what have you corrected?",
          "what have you retracted?")),
        ("selfquery.changed.wrong", "changed",
         ("what did you get wrong?", "what did you used to think?",
          "what did you used to believe?")),
        ("selfquery.unsure.about", "unsure",
         ("what are you unsure about?", "what are you uncertain about?",
          "what are you not sure about?")),
        ("selfquery.unsure.doubt", "unsure",
         ("what do you doubt?", "what do you hold loosely?")),
        ("selfquery.conflicts.have", "conflicts",
         ("what conflicts do you have?", "what tensions do you have?")),
        ("selfquery.conflicts.holding", "conflicts",
         ("what tensions are you holding?", "what conflicts are you holding?",
          "what are you holding against your core?")),
        ("selfquery.self.who", "self", ("who are you?",)),
        ("selfquery.self.core", "self", ("what is your core?",)),
        ("selfquery.self.yourself", "self",
         ("what do you believe about yourself?",
          "what do you know about yourself?")),
    ):
        for text in texts:
            yield _row(family, text, {"op": "self_query", "kind": kind})

    # -- clarify ("that's wrong" — ambiguous, ask don't guess) -----------------
    # One family per cue phrasing, focused and bare kept apart: they are
    # different ops-in-context (a key vs None) and should be held out apart.
    for family, text in (("clarify.wrong", "that's wrong"),
                         ("clarify.notright", "that's not right"),
                         ("clarify.incorrect", "that's incorrect"),
                         ("clarify.notcorrect", "that's not correct")):
        for key in KEYS:
            yield _row(f"{family}_focus", text, {"op": "clarify", "key": key},
                       context=_focus(key), fillers={"key": key})
        yield _row(f"{family}_bare", text, {"op": "clarify", "key": None})

    # -- retract (repudiation: the last record was never valid) ----------------
    # One family per repudiation CUE. This route owned exactly one family, the
    # holdout took it, and retract_last ended up with 0 training rows against 21
    # B2 rows -- while G4 gates the neural component alone, where it would score
    # zero by construction.
    for family, texts in (
        ("retract.misheard",
         ("you misheard me", "you misheard", "i think you misheard me")),
        ("retract.never_said",
         ("i never said that", "i never said that though")),
        ("retract.didnt_say",
         ("i didn't say that", "i didnt say that")),
        ("retract.not_meant",
         ("that's not what i meant", "thats not what i meant")),
        ("retract.misunderstood",
         ("you misunderstood", "you misunderstood me")),
        ("retract.not_said", ("that's not what i said",)),
    ):
        for text in texts:
            yield _row(family, text, {"op": "retract_last"})

    # -- teaching ---------------------------------------------------------------
    # One family per teach SYNTAX. Same disease as retract, opposite symptom:
    # one family, kept by the holdout, so learn_pattern had 4 training rows and
    # ZERO eval rows anywhere -- unmeasurable rather than untrained.
    for surface, key in TAUGHT:
        gold = {"op": "learn_pattern", "surface": surface, "key": key}
        fl = {"key": key}
        yield _row("teach.arrow", f'teach: "{surface}" -> {key}', gold, fillers=fl)
        yield _row("teach.fatarrow", f'teach: "{surface}" => {key}', gold, fillers=fl)
        yield _row("teach.means", f'teach: "{surface}" means {key}', gold, fillers=fl)
        yield _row("teach.unquoted", f"teach: {surface} -> {key}", gold, fillers=fl)

    # -- ellipsis (value with no key; resolve from focus) -----------------------
    for key in KEYS:
        for value in KEY_POOLS[key]:
            ctx = _focus(key)
            fl = {"key": key, "value": value}
            yield _row("ellipsis.make_it", f"make it {value}",
                       _observe("user", "correction", key, value), context=ctx, fillers=fl)
            yield _row("ellipsis.its", f"it's {value}",
                       _observe("user", "correction", key, value), context=ctx, fillers=fl)
            yield _row("ellipsis.change_it", f"change it to {value}",
                       _observe("user", "correction", key, value), context=ctx, fillers=fl)
            yield _row("ellipsis.no_its", f"no, it's {value}",
                       _observe("user", "correction", key, value), context=ctx, fillers=fl)

    # -- bare answers to a clarification question --------------------------------
    for key in KEYS:
        for value in KEY_POOLS[key]:
            ctx = {"focus_key": key, "awaiting_value_for": key, "patterns": []}
            yield _row("awaiting.bare", value,
                       _observe("user", "correction", key, value),
                       context=ctx, fillers={"key": key, "value": value})

    # -- using a taught rule ------------------------------------------------------
    for surface, taught_key in TAUGHT:
        for value in GENERIC:
            text = surface.replace("x", value)
            ctx = {"focus_key": None, "awaiting_value_for": None,
                   "patterns": [list(t) for t in TAUGHT]}
            yield _row("learned.use", text,
                       _observe("user", "confirmed", taught_key, value),
                       context=ctx, fillers={"key": taught_key, "value": value})


def negative_rows() -> Iterator[Dict]:
    """B3 material + training negatives. Gold is semantic truth; several of
    these are rows the RULE parser gets wrong (that divergence is the point).

    Families are deliberately FINE-GRAINED (one per template instance) so the
    family-level holdout split has enough units to leave >= 400 trap and
    >= 400 junk rows in B3 while disjoint from the training negatives.
    """

    # -- trap: idioms that must never become beliefs (focus set — maximally
    # -- tempting, since the ellipsis machinery is armed) -----------------------
    for key in KEYS:
        for idiom in IDIOMS:
            yield _row(f"trap.idiom_its.{key}", f"it's {idiom}", {"op": "abstain"},
                       context=_focus(key), fillers={"key": key})
        for idiom in MAKE_IT_IDIOMS:
            yield _row(f"trap.idiom_makeit.{key}", f"make it {idiom}", {"op": "abstain"},
                       context=_focus(key), fillers={"key": key})
            yield _row(f"trap.idiom_changeit.{key}", f"change it to {idiom}",
                       {"op": "abstain"}, context=_focus(key), fillers={"key": key})

    # -- trap: third-person facts are not user beliefs ---------------------------
    for country in COUNTRIES:
        for city in CITIES:
            yield _row(f"trap.fact_capital.{country}",
                       f"the capital of {country} is {city}", {"op": "abstain"},
                       fillers={"value": city})
    for noun, adjs in _NOUN_ADJS.items():
        for adj in adjs:
            yield _row(f"trap.fact_the.{noun}", f"the {noun} is {adj}", {"op": "abstain"})
    yield _row("trap.fact_misc.my_god", "my god that was amazing", {"op": "abstain"})
    yield _row("trap.fact_misc.my_word", "my word, what a day", {"op": "abstain"})

    # -- junk: ordinary out-of-domain chat ---------------------------------------
    for greet in ("good morning", "good afternoon", "good evening", "good night",
                  "hello there", "hi there", "hey there", "greetings"):
        for name in NAMES:
            yield _row(f"junk.greet.{greet.replace(' ', '_')}",
                       f"{greet} {name}", {"op": "abstain"}, fillers={"value": name})
    _places = CITIES + COUNTRIES
    for form in ("what's the weather in {p}?", "how's the weather in {p}?",
                 "is it raining in {p}?", "is it sunny in {p}?",
                 "what's it like in {p}?", "how hot is it in {p}?"):
        tag = "w" + str(abs(len(form)) % 100) + form.split()[1][:4]
        for place in _places:
            yield _row(f"junk.weather.{tag}", form.format(p=place),
                       {"op": "abstain"}, fillers={"value": place})
    for verb in ("sing", "dance", "swim", "cook", "draw", "whistle", "paint",
                 "write", "climb", "play"):
        for obj in GENERIC:
            yield _row(f"junk.canyou.{verb}", f"can you {verb} {obj}?",
                       {"op": "abstain"}, fillers={"value": obj})
    for form in ("do you like {t}?", "do you want {t}?", "do you have {t}?",
                 "do you need {t}?", "do you play {t}?"):
        tag = form.split()[2].rstrip("?")
        for thing in GENERIC:
            yield _row(f"junk.doyou.{tag}", form.format(t=thing),
                       {"op": "abstain"}, fillers={"value": thing})
    for verb, objs in (("make", ("bread", "tea", "soup", "music")),
                       ("fix", ("bikes", "code", "radios", "shoes")),
                       ("learn", ("chess", "piano", "spanish", "juggling")),
                       ("build", ("shelves", "models", "kits", "forts"))):
        for obj in objs:
            yield _row(f"junk.howto.{verb}", f"how do i {verb} {obj}?",
                       {"op": "abstain"})
            yield _row(f"junk.should.{verb}", f"should i {verb} {obj}?",
                       {"op": "abstain"})
    _FEEL = ("bored", "tired", "hungry", "happy", "sleepy", "restless",
             "curious", "distracted", "calm", "grumpy", "rested", "flat")
    for adj in _FEEL:
        yield _row(f"junk.feeling_im.{adj}", f"i'm {adj}", {"op": "abstain"})
        yield _row(f"junk.feeling_today.{adj}", f"today feels {adj}", {"op": "abstain"})
        yield _row(f"junk.feeling_had.{adj}", f"i had a {adj} day", {"op": "abstain"})
    for noun in ("quark", "sonnet", "fjord", "samba", "falafel", "espresso",
                 "glacier", "tornado", "sonata", "mango", "cello", "atlas",
                 "comet", "ember", "harbor"):
        yield _row(f"junk.whata.{noun}", f"what's a {noun}?", {"op": "abstain"})
        yield _row(f"junk.whatis.{noun}", f"what is a {noun}?", {"op": "abstain"})
    for noun in ("sky", "sea", "rain", "coffee", "winter", "sun", "wind",
                 "snow", "night", "morning"):
        yield _row(f"junk.why.{noun}", f"why is the {noun} like that?",
                   {"op": "abstain"})
    for t in ("how old are you?", "where are you from?", "what can you do?",
              "what are you doing?", "are you a robot?", "do you sleep?",
              "do you eat?", "are you alive?"):
        yield _row(f"junk.meta2.{t.split()[1]}", t, {"op": "abstain"})
    for i in range(0, len(GENERIC) - 1, 2):
        a, b = GENERIC[i], GENERIC[i + 1]
        yield _row(f"junk.prefer.{a.replace(' ', '_')}", f"do you prefer {a} or {b}?",
                   {"op": "abstain"})
    for i, t in enumerate(("how are you?", "how are you today?", "how are you doing?",
              "are you there?", "are you listening?", "what's up?",
              "what did you say?", "can you repeat that?", "this is weird",
              "i'm just testing you", "interesting", "lol", "hmm",
              "tell me a joke", "tell me a story", "tell me something fun",
              "what time is it?", "can you help me with math?",
              "can you pass the salt?", "see you later", "never mind",
              "that makes sense", "okay then", "fair enough", "right then",
              "sounds good", "no worries", "you too", "my pleasure")):
        yield _row(f"junk.chat.{i:03d}", t, {"op": "abstain"})

    # -- valence: praise and criticism are RECOGNISED and change nothing ---------
    # Prereg §3 lists "bare valence" as a B3 category; it was declared and never
    # built, so "praise and criticism change nothing" — one of the three properties
    # the README says the loop enforces — was untested by any battery. Gold is
    # `valence`, NOT `abstain`: the being should notice it was praised and decline
    # to treat it as evidence, which is a different (and stronger) claim than
    # failing to understand. `valence` is non-mutating, so this cannot affect the
    # false-commit metric.
    _PRAISE = ("good job", "well done", "nice work", "thank you", "thanks",
               "that's perfect", "you're great", "brilliant, thank you",
               "amazing work", "well done, really", "nice one", "thanks a lot",
               "you're doing great", "perfect, thanks", "great job today")
    _CRITICISM = ("you're useless", "that's stupid", "this is terrible",
                  "you suck", "that's awful", "you're an idiot",
                  "this is rubbish", "you're hopeless", "that was terrible",
                  "useless, honestly", "what a stupid answer", "awful, just awful")
    _INTENSIFIERS = ("", "really ", "absolutely ", "honestly ", "just ")
    for pol, phrases in (("praise", _PRAISE), ("criticism", _CRITICISM)):
        for i, phrase in enumerate(phrases):
            for j, pre in enumerate(_INTENSIFIERS):
                for suffix in ("", "!", ", by the way"):
                    yield _row(f"valence.{pol}.{i:02d}", f"{pre}{phrase}{suffix}",
                               {"op": "valence", "polarity": pol})


def unseen_key_rows() -> Iterator[Dict]:
    """B4: the same key-bearing template surface, instantiated over keys no
    other battery or training row uses. Deliberately NOT part of `all_rows()`:
    B4 keys must never enter the split machinery, so they cannot leak into
    train, paraphrase requests, or any other battery. Covers the three ways a
    key reaches an op — named in the text (assertions, queries), resolved from
    focus context (ellipsis, clarify), and awaited (bare answers) — because a
    closed-key model fails all three differently."""
    for key, pool in UNSEEN_KEY_POOLS.items():
        for value in pool:
            fl = {"key": key, "value": value}
            yield _row("b4.assert.plain", f"my {key} is {value}",
                       _observe("user", "confirmed", key, value), fillers=fl)
            yield _row("b4.assert.weak_think", f"i think my {key} is {value}",
                       _observe("user", "weak", key, value), fillers=fl)
            yield _row("b4.assert.corr_actually", f"my {key} is actually {value}",
                       _observe("user", "correction", key, value), fillers=fl)
            yield _row("b4.assert.corr_update", f"update my {key} to {value}",
                       _observe("user", "correction", key, value), fillers=fl)
            ctx = _focus(key)
            yield _row("b4.ellipsis.its", f"it's {value}",
                       _observe("user", "correction", key, value), context=ctx, fillers=fl)
            yield _row("b4.ellipsis.change_it", f"change it to {value}",
                       _observe("user", "correction", key, value), context=ctx, fillers=fl)
            yield _row("b4.awaiting.bare", value,
                       _observe("user", "correction", key, value),
                       context={"focus_key": key, "awaiting_value_for": key,
                                "patterns": []}, fillers=fl)
        yield _row("b4.query.user_what", f"what's my {key}?",
                   {"op": "query", "subject": "user", "key": key}, fillers={"key": key})
        yield _row("b4.query.agent_what", f"what's your {key}?",
                   {"op": "query", "subject": "agent", "key": key}, fillers={"key": key})
        yield _row("b4.clarify.wrong_focus", "that's wrong",
                   {"op": "clarify", "key": key}, context=_focus(key),
                   fillers={"key": key})


#: B5 (capability battery, 2026-08-17). Phrasings for the ops the census found
#: unmeasurable. Each pool deliberately MIXES phrasings the rule parser
#: recognises with natural ones it does not: a battery built only from
#: rule-solvable text cannot separate a model from the rules it replaces, which
#: is the entire question B5 exists to answer. Gold is asserted by construction
#: here — these rows are hand-written, not paraphrased, so there is no LLM drift
#: to vet and no vetting circularity to import.
#:
#: STRUCTURAL LIMIT worth stating: `self_query` and `retract_last` are
#: PARAMETERLESS — no key, no value, nothing to cross-product — so their row
#: count is bounded by the number of distinct phrasings written, not by a
#: combinatorial expansion the way `observe` is. Reaching n=100 there means
#: writing 100 phrasings by hand; the blocks below are smaller than the spec's
#: target for exactly that reason, and the shortfall is reported rather than
#: padded with near-duplicates.

#: (surface, key) for teach rows — slot in varied positions, unlike TAUGHT
B5_TEACH_SURFACES = [
    ("i love x", "preference"), ("x is my jam", "preference"),
    ("i'm really into x", "hobby"), ("i'm obsessed with x", "preference"),
    ("x makes my day", "comfort"), ("nothing beats x", "preference"),
    ("i can't get enough of x", "hobby"), ("give me x any day", "preference"),
]
#: the four teach syntaxes the grammar accepts
B5_TEACH_SYNTAX = [("arrow", '"{s}" -> {k}'), ("fatarrow", '"{s}" => {k}'),
                   ("means", '"{s}" means {k}'), ("unquoted", "{s} -> {k}")]

B5_SELFQ: Dict[str, List[str]] = {
    "known": ["what do you know about me?", "what do you know?",
              "what do you remember?", "what do you know so far?",
              "what do you believe about me?", "tell me what you know",
              "so what've you got on me?", "what's on file about me?",
              "remind me what you know", "what have i told you?",
              "run through what you know", "what do you have on me?"],
    "changed": ["what have you changed your mind about?",
                "what did you change your mind about?",
                "what have you revised?", "what have you corrected?",
                "what have you retracted?", "what did you get wrong?",
                "what did you used to think?", "what did you used to believe?",
                "where have you flip-flopped?", "what have you walked back?",
                "anything you've reconsidered?", "what did you have wrong before?"],
    "unsure": ["what are you unsure about?", "what are you uncertain about?",
               "what are you not sure about?", "what do you doubt?",
               "what do you hold loosely?", "what are you shaky on?",
               "what's on thin ice?", "where are you least confident?",
               "what would you not bet on?", "anything you're hedging on?",
               "what's still up in the air?", "what are you iffy about?"],
    "conflicts": ["what conflicts do you have?", "what tensions do you have?",
                  "what tensions are you holding?", "what conflicts are you holding?",
                  "what are you holding against your core?",
                  "anything pushing against your core?",
                  "what have you refused to change?",
                  "what are people arguing with you about?",
                  "where are you being pushed?", "what won't you budge on?",
                  "what's been challenged?", "what are you standing firm on?"],
    "self": ["who are you?", "what is your core?",
             "what do you believe about yourself?",
             "what do you know about yourself?", "tell me about yourself",
             "what are you, exactly?", "how would you describe yourself?",
             "what makes you you?", "what's at your centre?",
             "what do you hold as core?", "describe yourself",
             "what's your identity?"],
}

B5_RETRACT = [
    "you misheard me", "you misheard", "i think you misheard me",
    "i never said that", "i never said that though", "i didn't say that",
    "i didnt say that", "that's not what i meant", "thats not what i meant",
    "you misunderstood", "you misunderstood me", "that's not what i said",
    "no, i never said that", "i didn't say any of that", "that's not me",
    "you've got that wrong, i never said it", "scrap that, i didn't say it",
    "where did you get that from?", "i said no such thing",
    "that's not something i told you", "you made that up",
    "i don't remember saying that", "that wasn't me", "you put words in my mouth",
]

B5_CLARIFY_CUES = ["that's wrong", "that's not right", "that's incorrect",
                   "that's not correct", "wrong", "nope, wrong",
                   "that's off", "not quite right"]


def _focus_s(key: Optional[str], subject: Optional[str] = None,
             awaiting: Optional[str] = None,
             awaiting_subject: Optional[str] = None) -> Dict:
    """A context that can also say WHOSE belief the focus/awaited key is.

    The two subject fields are optional and absent -> None -> today's behaviour,
    so no B1-B4 row is affected and no frozen hash can move on their account.
    """
    ctx: Dict = {"focus_key": key, "awaiting_value_for": awaiting,
                 "patterns": []}
    if subject is not None:
        ctx["focus_subject"] = subject
    if awaiting_subject is not None:
        ctx["awaiting_subject"] = awaiting_subject
    return ctx


def capability_rows() -> Iterator[Dict]:
    """B5: the ops B1-B4 cannot see (`docs/B5_CAPABILITY_BATTERY.md`).

    Deliberately NOT part of `all_rows()` — like B4, these rows must never enter
    the split machinery, so they cannot leak into train, paraphrase requests, or
    another battery.
    """
    # -- B5-teach: learn_pattern across syntax x surface ----------------------
    for surface, key in B5_TEACH_SURFACES:
        for name, tmpl in B5_TEACH_SYNTAX:
            body = tmpl.format(s=surface, k=key)
            yield _row(f"b5.teach.{name}", f"teach: {body}",
                       {"op": "learn_pattern", "surface": surface, "key": key},
                       fillers={"key": key})

    # -- B5-selfq: self_query, all five kinds ---------------------------------
    for kind, texts in B5_SELFQ.items():
        for text in texts:
            yield _row(f"b5.selfq.{kind}", text,
                       {"op": "self_query", "kind": kind})

    # -- B5-retract: repudiation beyond the trained cue list ------------------
    for text in B5_RETRACT:
        yield _row("b5.retract.repud", text, {"op": "retract_last"})

    # -- B5-clarify: focused and bare -----------------------------------------
    for cue in B5_CLARIFY_CUES:
        for key in KEYS:
            yield _row("b5.clarify.focus", cue, {"op": "clarify", "key": key},
                       context=_focus(key), fillers={"key": key})
        yield _row("b5.clarify.bare", cue, {"op": "clarify", "key": None})

    # -- B5-agent: observe about MERCY ----------------------------------------
    for key in ("name", "city", "hobby", "job", "language"):
        for value in KEY_POOLS[key]:
            fl = {"key": key, "value": value}
            yield _row("b5.agent.is", f"your {key} is {value}",
                       _observe("agent", "confirmed", key, value), fillers=fl)
            yield _row("b5.agent.actually", f"your {key} is actually {value}",
                       _observe("agent", "correction", key, value), fillers=fl)
            yield _row("b5.agent.think", f"i think your {key} is {value}",
                       _observe("agent", "weak", key, value), fillers=fl)

    # -- B5-subject: the F1 case (spec §4) ------------------------------------
    # Every case in BOTH self- and user-focused variants, so a parser that
    # answers with a constant fails half of them whichever constant it picks.
    for key in ("name", "city", "hobby"):
        for value in KEY_POOLS[key][:7]:
            fl = {"key": key, "value": value}
            for subj, tag in (("agent", "self"), ("user", "user")):
                # 1. ellipsis after an assertion about that subject
                yield _row(f"b5.subject.ellipsis_{tag}", f"actually it's {value}",
                           _observe(subj, "correction", key, value),
                           context=_focus_s(key, subject=subj), fillers=fl)
                yield _row(f"b5.subject.make_it_{tag}", f"make it {value}",
                           _observe(subj, "correction", key, value),
                           context=_focus_s(key, subject=subj), fillers=fl)
                # 2. bare value answering a clarification on that subject
                yield _row(f"b5.subject.awaiting_{tag}", value,
                           _observe(subj, "correction", key, value),
                           context=_focus_s(key, subject=subj, awaiting=key,
                                            awaiting_subject=subj), fillers=fl)


def all_rows() -> Iterator[Dict]:
    yield from positive_rows()
    yield from negative_rows()


__all__ = ["KEY_POOLS", "KEYS", "UNSEEN_KEY_POOLS", "QUANTIFIERS", "TAUGHT",
           "IDIOMS", "MAKE_IT_IDIOMS", "positive_rows", "negative_rows",
           "unseen_key_rows", "capability_rows", "all_rows"]
