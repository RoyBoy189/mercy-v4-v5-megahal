"""LEARNING-LOOP v4, increment 1 (experiments/learning_loop_v4/PREREGISTRATION.md).

Mechanics fixtures: the maths of the key vector, persistence of the loop section, and that
each loop stage executes. Regression fixtures, not evidence that Mercy learns (that is L3-L5,
measured as slopes by script).
"""
import json

import pytest

from mercy_v4 import BeliefStore, genesis, persistence
from mercy_v4.agent import Agent
from mercy_v4.episodes import RING, LoopState, key_feats
from mercy_v4.keyprob import M0, KeyProb, MoveStats, shape


@pytest.fixture
def loop_on(monkeypatch):
    monkeypatch.setattr(Agent, "LEARNING_LOOP", True)


def _agent(speaker="roy", store=None):
    if store is None:
        store = BeliefStore(capacity=512)
        genesis(store)
    return Agent(store, speaker=speaker)


def _restart(a, speaker="roy"):
    return _agent(speaker, persistence.from_dict(json.loads(json.dumps(persistence.to_dict(a.store)))))


# -- the key vector --------------------------------------------------------------------

def test_posterior_is_a_distribution_over_every_key_plus_open_column():
    kp = KeyProb()
    kp.learn("a", ["w:latte"], "favorite coffee")
    kp.learn("a", ["w:rex"], "dog")
    post = kp.posterior("a", ["w:latte"])
    assert set(post) == {"favorite coffee", "dog", M0}
    assert abs(sum(post.values()) - 1) < 1e-9
    assert max(post, key=post.get) == "favorite coffee"


def test_one_speakers_key_stays_weak_for_everyone_else():
    """Continuation counts (the CH2b A1.a leak fix): many tellings by ONE speaker are one
    speaker's worth of evidence for a stranger."""
    kp = KeyProb()
    for _ in range(30):
        kp.learn("personal", ["w:late"], "work pattern")
    kp.learn("other", ["w:dog"], "pet")
    mine, theirs = kp.posterior("personal", ["w:late"]), kp.posterior("other", ["w:late"])
    assert mine["work pattern"] > 0.9
    assert theirs["work pattern"] < 2 / 3


def test_rejection_lowers_a_key():
    kp = KeyProb()
    kp.learn("a", ["w:x"], "k1")
    kp.learn("a", ["w:y"], "k2")
    before = kp.posterior("a", ["w:x"])["k1"]
    kp.learn_neg("a", ["w:x"], "k1")
    kp.learn_neg("a", ["w:x"], "k1")
    assert kp.posterior("a", ["w:x"])["k1"] < before


def test_shape_decides_the_kind_of_question():
    assert shape({"city": 0.8, "dog": 0.1, M0: 0.1}) == ("closed", ["city"])
    assert shape({"city": 0.42, "dog": 0.38, M0: 0.2}) == ("choice", ["city", "dog"])
    assert shape({"city": 0.2, "dog": 0.2, "job": 0.2, M0: 0.4})[0] == "open"
    assert shape({M0: 0.7, "city": 0.3}) == ("name", [])


def test_move_usefulness_learns_from_outcomes():
    ms = MoveStats()
    assert ms.usefulness("a", "closed", ["all"]) == 0.5
    for _ in range(5):
        ms.record("a", "closed", ["all"], "bound")
        ms.record("a", "open", ["all"], "ignored")
    assert ms.usefulness("a", "closed", ["all"]) > 0.5 > ms.usefulness("a", "open", ["all"])


def test_key_feats_share_head_word():
    assert key_feats("an iced latte") == ["span:iced latte", "w:latte"]
    assert key_feats("") == []


# -- persistence -----------------------------------------------------------------------

def test_loop_off_writes_no_loop_section():
    a = _agent()
    a.handle("i got into maps because of a trip to leeds")
    assert "loop" not in persistence.to_dict(a.store)


def test_loop_section_round_trips(loop_on):
    a = _agent()
    a.handle("i got into maps because of a trip to leeds")
    a.handle("yes")
    d = persistence.to_dict(a.store)
    assert "loop" in d and d["version"] == persistence.SCHEMA_VERSION
    back = persistence.from_dict(json.loads(json.dumps(d)))
    assert back.loop.to_dict() == a.store.loop.to_dict()


def test_bad_loop_section_is_a_format_error():
    d = persistence.to_dict(_agent().store)
    d["loop"] = {"version": 99}
    with pytest.raises(persistence.StateFormatError):
        persistence.from_dict(d)


def test_episode_ring_is_bounded():
    s = LoopState()
    for i in range(RING + 7):
        s.log({"t": i})
    assert len(s.episodes) == RING and s.episodes[0]["t"] == 7


# -- the loop executes (L1's stages as fixtures) ---------------------------------------

def test_every_turn_is_an_episode_even_a_miss(loop_on):
    a = _agent()
    for t in ("lol", "the weather is weird", "i spent the weekend with juniper", "", "?"):
        a.handle(t)
    assert len(a.loop.episodes) == 5


def test_question_comes_from_the_vector_and_the_answer_teaches_it(loop_on):
    a = _agent()
    q = a.handle("i spent the weekend with juniper")
    assert "juniper" in q.text and q.text.endswith("?")
    assert a.loop.episodes[-1]["move"] in ("closed", "choice", "open", "name")
    a.handle("she's my dog")
    assert a.store.active_for("dog", a.about).value == "juniper"
    assert a.loop.episodes[-2]["out"] == "bound"
    post = a.loop.kp.posterior(a.about, key_feats("juniper"))
    assert max(post, key=post.get) == "dog"


def test_a_no_to_a_vector_guess_counts_against_it(loop_on):
    a = _agent()
    a.handle("i got into maps because of a trip to leeds")
    before = a.loop.kp.posterior(a.about, key_feats("leeds"))["city"]
    a.handle("no")
    assert a.loop.episodes[-2]["out"] == "rejected"
    assert a.loop.kp.posterior(a.about, key_feats("leeds"))["city"] < before
    assert a.store.active_for("city", a.about) is None


def test_choice_answer_is_read_against_the_offered_keys(loop_on, monkeypatch):
    monkeypatch.setattr(Agent, "LOOP_EPSILON", 0.0)
    a = _agent()
    kp = a.loop.kp
    for _ in range(2):
        kp.learn(a.about, ["span:mocha", "w:mocha"], "favorite drink")
        kp.learn(a.about, ["span:mocha", "w:mocha"], "favorite dessert")
    # a fragment this speaker taught survives inside "mocha after lunch", and two close
    # peaks make a choice question
    q = a.handle("had a mocha after lunch")
    assert "mocha" in q.text and " or " in q.text
    second = a.session.pending.loop_keys[1]
    a.handle("the second one")
    held = a.store.active_for(second, a.about)
    assert held is not None and held.value == "mocha"


def test_dream_queues_a_returning_peaked_candidate_and_next_session_asks_it(loop_on):
    a = _agent()
    a.loop.kp.learn(a.about, key_feats("biscuit"), "dog")
    a.loop.kp.learn(a.about, key_feats("biscuit"), "dog")
    a.store.learning.remember(a.about, a.about, "walked biscuit", "biscuit", "e1")
    a.loop.saw(a.about, "biscuit")
    a.dream()
    b = _restart(a)
    b.store.learning.remember(b.about, b.about, "biscuit again", "biscuit", "e2")
    b.loop.saw(b.about, "biscuit")
    receipt = b.dream()
    assert receipt["queued"] == ["biscuit"]
    c = _restart(b)
    r = c.handle("hmm")
    assert "biscuit" in r.text and "dog" in r.text
    c.handle("yes")
    assert c.store.active_for("dog", c.about).value == "biscuit"


def test_dream_never_writes_a_belief(loop_on):
    a = _agent()
    for t in ("i spent the weekend with juniper", "lol", "i went hiking with biscuit"):
        a.handle(t)
    before = {(b.bid, b.status) for b in a.store.by_id.values()}
    a.dream()
    assert {(b.bid, b.status) for b in a.store.by_id.values()} == before


def test_dream_forgets_candidates_unheard_for_three_sessions(loop_on):
    a = _agent()
    a.store.learning.remember(a.about, a.about, "walked biscuit", "biscuit", "e1")
    a.loop.saw(a.about, "biscuit")
    for _ in range(3):                # heard in session 1; silent in 2 and 3: kept
        a.dream()
        a = _restart(a)
    assert any(x.value == "biscuit" for x in a.store.learning.unresolved)
    a.dream()                         # silent in 4 as well: three sessions unheard
    assert all(x.value != "biscuit" for x in a.store.learning.unresolved)


def test_unended_session_is_dreamed_on_next_load(loop_on):
    a = _agent()
    a.handle("i went hiking with biscuit")
    b = _restart(a)                   # no a.dream(): the partner just closed the window
    assert b.loop.dreamed_through == 1 and b.loop.session_no == 2
    assert b.loop.dreams[-1]["session"] == 1
