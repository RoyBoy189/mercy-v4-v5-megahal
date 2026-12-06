"""Normal-route learning contracts and counterfactual replay attribution."""
import json
from dataclasses import asdict
import pytest
from mercy_v4.agent import Agent
from mercy_v4.persistence import to_dict, from_dict
from experiments.frontier.inquiry_outcome_v3 import evaluate


def train():
    a = Agent(speaker='roy')
    rows = []
    for i, text in enumerate(('reading the logs carefully', 'reading the logs nightly', 'my work',
                              'quietly reading the reports', 'carefully reading the reports', 'my work')):
        reply = a.handle(text, event_id=f'train/{i}')
        rows.append({'input': text, 'reply': reply.text, **asdict(reply)})
    assert len(a.store.learning.examples) == 2
    return a, rows


def question(agent, value):
    rows = []
    for text in (f'reading the {value} outside', f'reading the {value} indoors'):
        reply = agent.handle(text)
        rows.append({'input': text, **asdict(reply)})
    events = [d for row in rows for d in row['diagnostics']
              if d['event'] == 'question' and d.get('value') == value]
    return events[-1], rows


@pytest.mark.parametrize('value', ['traces', 'audits', 'manuals'])
def test_retained_learning_improves_normal_turn_question_after_restart_without_admission(value):
    a, _ = train()
    state = to_dict(a.store)
    for retained in (True, False):
        s = json.loads(json.dumps(state))
        if not retained:
            s['learning']['examples'] = []
        b = Agent(from_dict(s), speaker='roy')
        b.GUESS_ASK = b.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
        assert b.session.pending is None
        before = {bid: x.snapshot() for bid, x in b.store.by_id.items()}
        q, _ = question(b, value)
        assert bool(q['suggestion']) == retained
        if retained:
            assert q['suggestion']['key'] == 'work'
            assert len(q['suggestion']['supporting_example_ids']) == 2
        b.handle('yes')
        assert {bid: x.snapshot() for bid, x in b.store.by_id.items()} == before
        assert len(b.store.learning.examples) == (2 if retained else 0)


def test_normal_turn_repudiation_removes_later_suggestion_and_cancel_does_not():
    a, _ = train()
    last = a.last_belief_id
    b = Agent(from_dict(to_dict(a.store)), speaker='roy')
    b.last_belief_id = last  # Same documented restoration used by run.py.
    b.handle('never mind')
    assert all(e.valid for e in b.store.learning.examples)
    reply = b.handle("no, i didn't say that")
    if reply.act == 'clarify':  # PHASE-A re-pin: a stale repudiation now asks first; the partner confirms
        reply = b.handle('yes')
    assert reply.act == 'retract'
    assert sum(e.valid for e in b.store.learning.examples) == 1
    c = Agent(from_dict(to_dict(b.store)), speaker='roy')
    q, _ = question(c, 'traces')
    assert q['suggestion'] is None


def test_normal_turn_learning_remains_speaker_scoped():
    a, _ = train()
    bob = Agent(from_dict(to_dict(a.store)), speaker='bob')
    q, _ = question(bob, 'traces')
    assert q['suggestion'] is None


def test_replay_new_question_cannot_claim_historical_answer_as_learning_support():
    _, rows = train()
    for row in rows:
        row['historical_reply'] = 'Say something else?'
    result = evaluate(rows, mode='archived_replay')
    assert result['mechanism_counts']['example_creations'] == 2
    assert result['example_creation_exposure'] == {'counterfactual_question': 2}
    assert result['binding_exposure'] == {'counterfactual_question': 2}


def test_matching_question_wording_is_replay_not_recorded_confirmation():
    _, rows = train()
    for row in rows:
        row['historical_reply'] = row['text']
        row['reply'] = row['text']
    result = evaluate(rows, mode='archived_replay')
    assert result['binding_exposure'] == {'wording_matched_replay': 2}
    assert 'recorded_dialogue' not in result['example_creation_exposure']


def test_missing_replay_question_text_is_unknown_and_fixture_is_explicit():
    _, rows = train()
    assert evaluate(rows, mode='archived_replay')['binding_exposure'] == {'unknown': 2}
    assert evaluate(rows, mode='scripted_fixture')['example_creation_exposure'] == {'scripted_fixture': 2}
    with pytest.raises(ValueError):
        evaluate(rows, mode='guess')


def test_reasked_question_uses_latest_exposure_before_binding():
    q = {'event': 'question', 'question_id': 'q', 'subject': 'user:roy'}
    rows = [
        {'reply': 'Original?', 'historical_reply': 'Original?', 'diagnostics': [q]},
        {'reply': 'Different?', 'historical_reply': 'Unrelated?', 'diagnostics': [q]},
        {'input': 'my work', 'diagnostics': [
            {'event': 'binding', 'question_id': 'q', 'binding_id': 'b', 'subject': 'user:roy',
             'key': 'work', 'value': 'logs'},
            {'event': 'learning', 'disposition': 'added', 'example_id': 'e'}]},
    ]
    assert evaluate(rows, mode='archived_replay')['example_creation_exposure'] == {'counterfactual_question': 1}
