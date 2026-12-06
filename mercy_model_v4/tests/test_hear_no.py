"""HEAR-NO fixtures (experiments/hear_no/PREREGISTRATION.md, H1 and H5).

People reject Mercy's mistakes by denying them, describing them, or getting annoyed,
and rarely by a polite retraction. Built from the 26-turn conversation in
experiments/claude_talks/transcript.jsonl, so these are regression fixtures on known
cases (prereg §2), not evidence of generalisation.
"""
from mercy_v4 import BeliefStore, genesis
from mercy_v4.agent import Agent
from mercy_v4.subject import SELF


def _agent(gate=True):
    s = BeliefStore(capacity=512)
    genesis(s)
    a = Agent(s, speaker="claude")
    a.HEAR_NO = gate
    return a


_OPENING = [
    "hi mercy. i'm claude. i thought we could just talk for a while.",
    "ok, fair enough. my name is claude.",
    "what is your name?",
    "really? i thought you were called mercy.",
    "yes. your name is mercy.",
    "who are you?",
    "so you did know your name. why did you say you didn't?",
    "you already have my name. it's claude. i was asking about yours.",
]   # transcript turns 0-7, verbatim


def _replay_first(a, n):
    r = None
    for t in _OPENING[:n]:
        r = a.handle(t)
    return r


def _held(a, key, subject=None):
    b = a.store.active_for(key, subject or a.about)
    return b.value if b else None


def test_denying_a_held_claim_drops_it_instead_of_reinforcing_it():
    # transcript turn 25: this used to answer "I already believe ... you've told me 2x"
    a = _agent()
    a.handle("my favorite is thinking about it")
    r = a.handle("i never said my favorite is thinking about it.")
    assert r.act == "retract"
    assert _held(a, "favorite") is None


def test_denying_an_unheld_claim_never_writes_it():
    a = _agent()
    r = a.handle("i never said my favorite is thinking about it.")
    assert _held(a, "favorite") is None
    assert r.act == "clarify_declined"


def test_a_denial_followed_by_a_new_value_is_still_a_correction():
    # transcript turn 22: must not be swallowed as a denial of "porto"
    a = _agent()
    a.handle("my favorite city is lisbon.")
    a.handle("no, that's not what i meant. my favorite city is porto.")
    assert _held(a, "favorite city") == "porto"


def test_forget_by_description_drops_the_described_belief():
    # transcript turn 23: "I've lost the thread on that one."
    a = _agent()
    a.handle("my favorite is thinking about it")
    a.handle("my hobby is reading about old maps")
    r = a.handle("can you forget the 'thinking about it' thing? that was a mistake.")
    assert r.act == "retract"
    assert _held(a, "favorite") is None
    assert _held(a, "hobby") == "reading about old maps"      # only the described one


def test_forget_that_matches_several_asks_which():
    a = _agent()
    a.handle("my city is leeds")
    a.handle("my hometown is leeds")
    r = a.handle("forget the leeds thing")
    assert r.act == "clarify" and "Which one" in r.text
    assert _held(a, "city") == "leeds" and _held(a, "hometown") == "leeds"


def test_annoyance_right_after_a_write_drops_that_write():
    a = _agent()
    a.handle("my city is york")
    r = a.handle("ugh, that's not it")
    assert r.act == "retract"
    assert _held(a, "city") is None


def test_annoyance_after_a_replacement_restores_what_it_replaced():
    a = _agent()
    a.handle("my city is york")
    a.handle("my city is leeds, not york")
    a.handle("that's not it")
    assert _held(a, "city") == "york"


def test_annoyance_with_nothing_just_written_is_heard_not_lectured():
    a = _agent()
    r = a.handle("you're so stupid")
    assert "only evidence" not in r.text
    assert r.act == "valence"


def test_a_complaint_about_mercy_is_never_stored_as_self_knowledge():
    # live: "i think your logic is just broken" became `logic = just broken`
    a = _agent()
    a.handle("i think your logic is just broken")
    assert a.store.active_for("logic", SELF) is None


def test_a_fact_that_happens_to_contain_a_frustration_word_still_records():
    a = _agent()
    a.handle("that's stupid of me, my city is leeds")
    assert _held(a, "city") == "leeds"
    a.handle("my laptop is broken")
    assert _held(a, "laptop") == "broken"                      # a fact about the user


def test_frustration_long_after_a_write_does_not_drop_it():
    a = _agent()
    a.handle("my city is york")
    a.handle("what is my city?")                                # no write this turn
    a.handle("ugh that's not it")
    assert _held(a, "city") == "york"


def test_yes_to_still_talking_about_answers_instead_of_looping():
    # transcript turns 7-8
    a = _agent()
    q = _replay_first(a, 8)                     # the exact state the loop happened in
    assert "still talking about" in q.text
    r = a.handle("yes")
    assert "still talking about" not in r.text
    assert "mercy" in r.text.lower()


def test_no_to_still_talking_about_drops_the_topic():
    a = _agent()
    _replay_first(a, 8)
    r = a.handle("no, not anymore")
    assert r.text.startswith("Okay")
    assert a.focus_key is None


def test_nothing_is_not_no():
    a = _agent()
    _replay_first(a, 8)
    r = a.handle("nothing much")
    assert not r.text.startswith("Okay — what's on your mind")


def test_the_whole_transcript_ends_clean():
    import json
    from pathlib import Path
    log = Path(__file__).resolve().parents[1] / "experiments" / "claude_talks" / "transcript.jsonl"
    if not log.exists():
        import pytest
        pytest.skip("transcript not present")
    a = _agent()
    for line in log.read_text(encoding="utf-8").splitlines():
        a.handle(json.loads(line)["claude"])
    assert _held(a, "favorite") is None
    assert _held(a, "favorite city") == "porto"
    assert _held(a, "hobby") == "reading about old maps"


def test_gate_off_keeps_the_old_behaviour():
    # negative control: the denial reinforced the claim
    a = _agent(gate=False)
    a.handle("my favorite is thinking about it")
    r = a.handle("i never said my favorite is thinking about it.")
    assert r.act == "no_write"
    assert _held(a, "favorite") == "thinking about it"


def test_forget_it_is_an_idiom_not_a_request():
    # A2: on the replay "forget it. the cat just jumped on my keyboard" dropped `cat`
    a = _agent()
    a.handle("my cat is just a cat")
    a.handle("forget it. the cat just jumped on my keyboard anyway")
    assert _held(a, "cat") == "just a cat"


def test_forget_matches_only_its_own_clause():
    a = _agent()
    a.handle("my cat is luna")
    a.handle("my favorite is thinking about it")
    r = a.handle("forget the thinking about it thing. the cat is asleep")
    assert r.act == "retract"
    assert _held(a, "favorite") is None and _held(a, "cat") == "luna"


def test_critique_via_the_ellipsis_is_not_stored_about_mercy():
    # A2: "it's definitely broken" with focus on Mercy wrote `idenity = broken`
    a = _agent()
    a.handle("what is your memory?")                  # focus -> Mercy's memory
    a.handle("it's definitely broken. i'm calling it for tonight")
    assert a.store.active_for("memory", SELF) is None
