"""Coverage repair must resolve an actual question without inventing its answer."""
import pytest

from mercy_v4.agent import Agent
from mercy_v4.persistence import from_dict, to_dict


def pending(value='briefings'):
    a = Agent(speaker='alice')
    a.handle('my work is logs')
    a.handle(f'reading the {value} outside', event_id='source/1')
    a.handle(f'reading the {value} indoors', event_id='source/2')
    assert a.session.pending.value == value
    return a


@pytest.mark.parametrize('answer', [
    'briefings are work', 'briefings are my work',
    "briefings are work, and i've been doing a lot of them",
    'please file briefings under my work',
    'you should put down "briefings" as my work',
])
def test_named_answer_retains_original_attribution_and_survives_restart(answer):
    a = pending()
    r = a.handle(answer, event_id='answer/1')
    assert r.ops['op'] == 'observe'
    assert (r.ops['subject'], r.ops['key'], r.ops['value']) == ('user:alice', 'work', 'briefings')
    e, = a.store.learning.examples
    assert (e.source.text, e.source.event_id, e.binding_event_id) == (
        'reading the briefings indoors', 'source/2', 'answer/1')
    b = Agent(from_dict(to_dict(a.store)), speaker='alice')
    assert b.session.pending is None
    assert b.store.live_for_key_value('work', 'briefings', b.about)
    assert b.store.learning.examples[0].example_id == e.example_id


@pytest.mark.parametrize('answer', [
    'work', 'yes', 'file it under work', 'briefings are not work',
    'briefings were my work yesterday', 'briefings are her work',
    'briefings are work or hobby', 'briefings are maybe work',
    'are briefings my work?', 'briefings are work, and i do not mean it',
    'briefings are work, and i used to do them', 'please file reports under my work',
])
def test_unsupported_answer_cannot_bind_the_pending_value(answer):
    a = pending()
    r = a.handle(answer)
    assert not any(d['event'] == 'binding' for d in r.diagnostics)
    assert not a.store.learning.examples
    assert a.store.live_for_key_value('work', 'briefings', a.about) is None


@pytest.mark.parametrize('interruption', ['never mind', 'my city is leeds', 'what is my work?'])
def test_named_answer_does_not_reuse_expired_context(interruption):
    a = pending()
    a.handle(interruption)
    r = a.handle('briefings are work')
    assert not any(d['event'] == 'binding' for d in r.diagnostics)
    assert not a.store.learning.examples


def train():
    a = Agent(speaker='alice')
    for t in ('reading the logs carefully', 'reading the logs nightly', 'my work',
              'quietly reading the reports', 'carefully reading the reports', 'my work'):
        a.handle(t)
    assert len(a.store.learning.examples) == 2
    return a


@pytest.mark.parametrize('clear_examples', [False, True])
def test_resolved_source_context_is_not_recycled_as_a_new_value(clear_examples):
    a = train()
    state = to_dict(a.store)
    if clear_examples:
        state['learning']['examples'] = []
    b = Agent(from_dict(state), speaker='alice', hint=False)
    before = {bid: x.snapshot() for bid, x in b.store.by_id.items()}
    replies = [b.handle(t) for t in ('hello there', 'nothing to add')]
    assert not any(d['event'] == 'question' and d.get('value') in ('reading', 'carefully', 'quietly')
                   for r in replies for d in r.diagnostics)
    assert before == {bid: x.snapshot() for bid, x in b.store.by_id.items()}
    assert not b.store.live_for_key_value('work', 'carefully', b.about)


def test_same_word_in_a_new_nominal_context_remains_askable():
    b = Agent(from_dict(to_dict(train().store)), speaker='alice')
    replies = [b.handle(t) for t in ('the reading relaxes me', 'the reading calms me')]
    assert any(d['event'] == 'question' and d.get('value') == 'reading'
               for r in replies for d in r.diagnostics)


def test_old_modifier_occurrences_do_not_count_as_new_activity_occurrences():
    b = Agent(from_dict(to_dict(train().store)), speaker='alice', hint=False)
    first = b.handle('the reading relaxes me')
    assert not any(d['event'] == 'question' and d.get('value') == 'reading' for d in first.diagnostics)
    second = b.handle('the reading calms me')
    assert any(d['event'] == 'question' and d.get('value') == 'reading' for d in second.diagnostics)


def test_unanchored_object_is_not_globally_excluded():
    a = Agent(speaker='alice')
    replies = [a.handle(t) for t in ('reading experiment logs', 'checking experiment logs')]
    assert any(d['event'] == 'question' and 'logs' in d.get('value', '')
               for r in replies for d in r.diagnostics)


def test_named_answers_teach_question_only_transfer_and_repudiation_removes_support():
    a = Agent(speaker='alice')
    for t in ('my work is logs', 'sorting the invoices outside', 'sorting the invoices indoors',
              'invoices are work', 'carefully sorting the manifests', 'sorting the manifests nightly',
              'manifests are work'):
        a.handle(t)
    assert len(a.store.learning.examples) == 2
    state, last = to_dict(a.store), a.last_belief_id
    for mode in ('retained', 'cleared', 'repudiated', 'other_speaker'):
        s = from_dict(state)
        if mode == 'cleared':
            s.learning.examples.clear()
        b = Agent(s, speaker='bob' if mode == 'other_speaker' else 'alice')
        b.last_belief_id = last
        if mode == 'repudiated':
            r = b.handle("no, i didn't say that")
            if r.act == 'clarify':  # PHASE-A re-pin: a stale repudiation now asks first; the partner confirms
                r = b.handle('yes')
            assert r.act == 'retract'
        before = {bid: x.snapshot() for bid, x in b.store.by_id.items()}
        replies = [b.handle(t) for t in ('sorting the ledgers slowly', 'sorting the ledgers gently')]
        suggestions = [d['suggestion'] for r in replies for d in r.diagnostics
                       if d['event'] == 'question' and d.get('value') == 'ledgers' and d.get('suggestion')]
        assert bool(suggestions) == (mode == 'retained')
        if suggestions:
            assert suggestions[0]['key'] == 'work'
        assert before == {bid: x.snapshot() for bid, x in b.store.by_id.items()}
