"""The round-trip critic prompt — offline properties only (no model calls).

The load-bearing test is `test_c2_is_byte_identical_to_c1_when_unquantified`:
c2 adds a frequency clause, and the claim that already-vetted UNQUANTIFIED rows
need no re-scoring rests entirely on the prompt being unchanged for them. That
claim is worth enforcing rather than asserting, because re-scoring 8,874 rows
is hours of cloud time.
"""

from __future__ import annotations

from mercy_v4.parser import paraphrase as P

_C1_EXPECTED = (
    'An utterance from casual chat is claimed to express: the speaker\'s '
    'favorite color is purple.\n'
    'Utterance: "purple, all the way"\n'
    'The utterance is a deliberate paraphrase — it will usually NOT name '
    '"favorite color"\n'
    'directly. Strong preference or choice statements COUNT as the claim: "I\'m\n'
    'really into purple", "purple is the one", "I\'m obsessed with purple",\n'
    '"it\'s purple for me", "I spend my time on purple" all express it.\n'
    'Answer NO only on real meaning drift: a negation, a different value, a\n'
    'different attribute, or a mere mention of purple without preferring it.\n'
    'Answer YES or NO only.\n'
)


def _gold(**over):
    g = {"op": "observe", "subject": "user", "strength": "confirmed",
         "key": "favorite color", "value": "purple", "frequency": None}
    g.update(over)
    return g


def test_c2_is_byte_identical_to_c1_when_unquantified():
    """No frequency -> the exact c1 prompt, so vetted unquantified rows stand."""
    got = P.critic_prompt("purple, all the way", _gold(), "speaker's")
    assert got == _C1_EXPECTED


def test_quantified_gold_gets_the_frequency_clause():
    got = P.critic_prompt("purple, now and then", _gold(frequency=0.35), "speaker's")
    assert "QUANTIFIED" in got
    assert "occasionally" in got
    assert got.endswith("Answer YES or NO only.\n")


def test_every_frequency_cue_value_has_wording():
    """The critic must have words for exactly the frequencies perception emits."""
    from mercy_v4.perception import FREQUENCY_CUES
    assert set(FREQUENCY_CUES.values()) <= set(P._FREQ_WORDS)


def test_zero_frequency_is_described_as_denial():
    got = P.critic_prompt("never purple", _gold(frequency=0.0), "speaker's")
    assert "never" in got and "denial" in got


def test_agent_subject_is_addressed_as_the_assistant():
    got = P.critic_prompt("you're called mercy", _gold(key="name", value="mercy",
                                                       subject="agent"), "assistant's")
    assert got.startswith("An utterance from casual chat is claimed to express: "
                          "the assistant's name is mercy.")


def test_non_observe_golds_are_unclear_without_calling_a_model():
    """Only observe golds with a key+value are checkable this way."""
    for gold in ({"op": "abstain"}, {"op": "observe", "key": "", "value": "x"}):
        assert P._critic_verdict("no-such-model", "text", gold,
                                 host="http://127.0.0.1:1") == "unclear"


# --- c3: extraction round-trip (2026-08-10, Roy's call on NO-GO Blocker 1) ---

def _j(ext, **gold_over):
    return P._judge_extraction(ext, _gold(**gold_over))


def test_c3_is_the_active_critic_version():
    assert P.CRITIC_VERSION == "c3"


def test_extraction_prompt_asks_for_structured_read():
    got = P.extraction_prompt("purple, now and then", _gold(frequency=0.35),
                              "speaker's")
    assert "favorite color" in got and "purple" in got
    assert '"value"' in got and '"frequency"' in got
    assert "JSON only" in got


def test_judge_value_is_the_core_drift_check():
    assert _j({"value": "purple", "frequency": "unquantified"}) == "agree"
    assert _j({"value": "green", "frequency": "unquantified"}) == "disagree"
    # normalisation: case, articles, trailing punctuation are not drift
    assert _j({"value": "The Purple.", "frequency": "unquantified"}) == "agree"
    # extraction failures cost a filter, never a row
    assert _j(None) == "unclear"
    assert _j({"value": None, "frequency": None}) == "unclear"
    assert _j({"value": "purple", "frequency": "whenever"}) == "unclear"


def test_judge_frequency_bands():
    # unquantified gold: an ADDED quantifier is drift (freq None reads as 1.0)
    assert _j({"value": "purple", "frequency": "sometimes"}) == "disagree"
    # quantified gold: band match or adjacency holds...
    assert _j({"value": "purple", "frequency": "rarely"},
              frequency=0.2) == "agree"
    assert _j({"value": "purple", "frequency": "occasionally"},
              frequency=0.2) == "agree"          # adjacent band
    # ...but a dropped quantifier silently upgrades 0.2 -> 1.0: drift
    assert _j({"value": "purple", "frequency": "unquantified"},
              frequency=0.2) == "disagree"
    # ...a flip is drift...
    assert _j({"value": "purple", "frequency": "always"},
              frequency=0.2) == "disagree"
    # ...and "never" is strict in both directions (a denial is not a hedge)
    assert _j({"value": "purple", "frequency": "never"},
              frequency=0.0) == "agree"
    assert _j({"value": "purple", "frequency": "never"},
              frequency=0.2) == "disagree"
    assert _j({"value": "purple", "frequency": "rarely"},
              frequency=0.0) == "disagree"


def test_parse_extraction_tolerates_prose_wrapping():
    assert P._parse_extraction('Sure! {"value": "x", "frequency": "often"}') == \
        {"value": "x", "frequency": "often"}
    assert P._parse_extraction("no json here") is None
    assert P._parse_extraction('{"value": "x"') is None
