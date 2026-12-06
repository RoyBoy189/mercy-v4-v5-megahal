"""PHASE-A fixtures (experiments/phase_a/PREREGISTRATION.md, A1 and A2).

From the second builder-run conversation (experiments/claude_talks/claude_2): a stale
repudiation deleted a true belief, there was no way back, the turn-back ignored what had
just been said, and a statement got "That query didn't land". Regression fixtures on
known cases, not evidence of generalisation.
"""
from mercy_v4 import BeliefStore, genesis
from mercy_v4.agent import Agent

_CLAUDE_2 = [
    "hey mercy. long day. i've been reading about how bees decide where to build a new hive",
    "ha, it's not mine. scout bees go out, find spots, and then basically vote by dancing. "
    "i find that kind of thing fascinating",
    "the bee dance? it's called the waggle dance. the longer they waggle, the better the site. "
    "my favorite thing to read about is animal behavior",
    "yep. what about you, what do you find interesting?",
    "i just told you, animal behavior. anyway. i live near the coast, so i see a lot of seabirds",
    "it wasn't a query. i said i live near the coast",
    "what? no, keep that, animal behavior is right. why did you delete it?",
]   # verbatim


def _agent(gate=True):
    s = BeliefStore(capacity=512)
    genesis(s)
    a = Agent(s, speaker="claude")
    a.HEAR_NO = a.GUESS_ASK = a.PLAIN_VOICE = gate
    return a


def _held(a, key):
    b = a.store.active_for(key, a.about)
    return b.value if b else None


def test_the_second_conversation_no_longer_deletes_a_true_belief():
    a = _agent()
    replies = [a.handle(t) for t in _CLAUDE_2]
    assert "animal behavior" in replies[3].text          # turn-back uses what was said
    assert "query" not in replies[4].text                # no "query didn't land"
    assert replies[5].text.startswith("Want me to drop")  # asks, doesn't delete
    assert replies[6].text.startswith("Okay — keeping")
    assert _held(a, "favorite thing to read about") == "animal behavior"


def test_a_stale_repudiation_deletes_only_after_yes():
    a = _agent()
    a.handle("my city is york")
    a.handle("what is my city?")
    assert a.handle("i never said that").act == "clarify"
    assert _held(a, "city") == "york"
    assert a.handle("yes").act == "retract"
    assert _held(a, "city") is None


def test_an_immediate_repudiation_is_still_one_turn():
    a = _agent()
    a.handle("my city is york")
    assert a.handle("no, i didn't say that").act == "retract"


def test_put_it_back_undoes_a_retraction():
    a = _agent()
    a.handle("my city is york")
    a.handle("no, i didn't say that")
    r = a.handle("wait, put it back")
    assert _held(a, "city") == "york"
    assert "put it back" in r.text.lower()


def test_keep_cue_without_a_recent_retraction_does_nothing_special():
    a = _agent()
    a.handle("my city is york")
    a.handle("what is my city?")
    r = a.handle("keep it simple")
    assert "put it back" not in r.text.lower()


def test_gates_off_keep_the_blind_delete():
    a = _agent(gate=False)
    a.handle("my city is york")
    a.handle("what is my city?")
    assert a.handle("i never said that").act == "retract"


def test_af1_missed_rung_never_repeats_itself():
    # live: "I've missed several in a row now — sorry. Say it another way?" x3 before BYE
    a = _agent()
    replies = [a.handle(t).text for t in (
        "btw, can u help me figure out how this whole mem system thing works?",
        "omg, how do u even do all that work from home?",
        "hmm ok whatever then", "sure sure", "anyway", "yeah")]
    assert all(r1 != r2 for r1, r2 in zip(replies, replies[1:]))
    assert not any("Say it another way" in r for r in replies)


def test_af1_yup_def_is_a_yes_to_a_guess():
    a = _agent()
    a.handle("i got into maps because of a trip to leeds")     # "... leeds ... city?"
    a.handle("yup, def.")
    assert _held(a, "city") == "leeds"


def test_af1_yeah_no_is_not_a_yes():
    a = _agent()
    a.handle("i got into maps because of a trip to leeds")
    a.handle("yeah no")
    assert _held(a, "city") is None
