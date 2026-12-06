"""Regressions captured before implementing attributed, question-only learning."""
from mercy_v4.agent import Agent
from mercy_v4.store import BeliefStore
from mercy_v4.persistence import from_dict, to_dict
from mercy_v4.learning import LearningState, source_span
import pytest


def ask(agent, source, span):
    reply = agent._inquire(source, span)
    assert reply is not None and reply.ops is None
    return reply


def train(agent):
    bids = []
    for source, span in [('reading logs carefully', 'logs'),
                         ('reading reports nightly', 'reports')]:
        ask(agent, source, span)
        agent.handle('my work')
        bids.append(agent.last_belief_id)
    return bids


def test_cues_do_not_cross_speakers_even_after_restart():
    a = Agent(speaker='alice', hint=False)
    train(a)
    b = Agent(from_dict(to_dict(a.store)), speaker='bob', hint=False)
    assert b.predict_key('reading traces', 'traces') is None


def test_substring_and_repeated_mentions_are_not_training():
    a = Agent(speaker='roy', hint=False)
    a.store.observe('city', 'york', 3, subject=a.about)
    for _ in range(2):
        a.handle('yorkshire weather')
    assert a.predict_key('weather elsewhere', 'elsewhere') is None


def test_unrelated_assertion_does_not_inherit_pending_source():
    a = Agent(speaker='roy', hint=False)
    for _ in range(2):
        ask(a, 'reading experiment logs', 'logs')
        a.handle('my city is leeds')
    assert a.predict_key('reading traces', 'traces') is None


def test_retraction_removes_the_support_of_a_suggestion():
    a = Agent(speaker='roy', hint=False)
    bids = train(a)
    assert a.predict_key('reading traces', 'traces') is not None
    a.store.retract(bids[-1])
    assert a.predict_key('reading traces', 'traces') is None


def test_bare_yes_to_suggestion_does_not_admit_a_fact():
    a = Agent(speaker='roy', hint=False)
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    ask(a, 'reading logs carefully', 'logs')
    a.session.proposed_key = 'work'
    a.handle('yes')
    assert a.belief('work') is None


def test_plural_binding_answers_the_pending_question():
    a = Agent(speaker='roy', hint=False)
    ask(a, 'reading logs carefully', 'logs')
    reply = a.handle('logs are my work')
    assert reply.ops and reply.ops.get('op') == 'observe'
    assert a.belief('work').value == 'logs'


def test_unattributed_legacy_cues_do_not_predict():
    s = BeliefStore()
    s.observe('cue:reading', 'work', 3, subject='self', provenance='learned')
    a = Agent(s, speaker='roy')
    assert a.predict_key('reading traces', 'traces') is None


@pytest.mark.parametrize('answer', ['my work', 'logs are my work', 'my work is logs',
                                    "it's my work", 'my work are logs'])
def test_explicit_bindings_record_exact_source_and_diagnostics(answer):
    a = Agent(speaker='roy', hint=False)
    ask(a, 'reading logs carefully', 'logs')
    reply = a.handle(answer, event_id='answer-1')
    e, = a.store.learning.examples
    assert e.source.text == 'reading logs carefully'
    assert e.source.span == (8, 12)
    assert e.binding_event_id == 'answer-1'
    assert e.binding_id in a.store.by_id
    assert e.source.subject == a.about
    assert {d['event'] for d in reply.diagnostics} >= {'binding', 'learning'}


@pytest.mark.parametrize('interruption', ['my city is leeds', 'what is my city?',
                                         'hello', 'never mind', "i don't know", ''])
def test_expiry_and_refusal_do_not_leave_training_context(interruption):
    a = Agent(speaker='roy', hint=False)
    ask(a, 'reading logs carefully', 'logs')
    a.handle(interruption)
    a.handle('my work')
    assert not a.store.learning.examples
    assert a.belief('work') is None


@pytest.mark.parametrize('answer', ['yes', 'work means employment', 'my work or hobby',
                                    'my work means employment', 'logs are my work or hobby',
                                    'not my work', 'logs were my work', 'her work',
                                    'logs are not my work'])
def test_ambiguous_or_nonbinding_answers_do_not_train(answer):
    a = Agent(speaker='roy', hint=False)
    ask(a, 'reading logs carefully', 'logs')
    a.handle(answer)
    assert not a.store.learning.examples
    assert a.belief('work or hobby') is None


def test_restart_preserves_learning_but_not_pending():
    a = Agent(speaker='roy', hint=False)
    train(a)
    ask(a, 'reading traces tonight', 'traces')
    b = Agent(from_dict(to_dict(a.store)), speaker='roy', hint=False)
    assert b.session.pending is None
    assert b.suggest_key('reading traces tomorrow', 'traces').key == 'work'
    b.handle('my work')
    assert all(x.value != 'traces' for x in b.store.learning.examples)


def test_restart_repudiation_removes_influence():
    a = Agent(speaker='roy', hint=False)
    train(a)
    b = Agent(from_dict(to_dict(a.store)), speaker='roy', hint=False)
    b.last_belief_id = a.last_belief_id
    r = b.handle("no, i didn't say that", event_id='repudiation')
    if r.act == 'clarify':  # PHASE-A re-pin: a stale repudiation now asks first; the partner confirms
        r = b.handle('yes', event_id='repudiation-confirm')
    assert r.act == 'retract'
    assert b.suggest_key('reading traces', 'traces') is None
    assert any(d.get('disposition') == 'invalidated' for d in r.diagnostics)


def test_world_change_preserves_language_but_mistaken_interpretation_does_not():
    a = Agent(speaker='roy', hint=False)
    train(a)
    a.handle('actually my work is auditing')
    assert a.suggest_key('reading traces', 'traces').key == 'work'
    # Identify the earlier interpretation directly through its retraction handle.
    a.last_belief_id = a.store.learning.examples[-1].binding_id
    a.handle('I meant my hobby is reports', event_id='interpretation-correction')
    assert a.suggest_key('reading traces', 'traces') is None


def test_repeated_text_queries_and_model_output_do_not_add_examples():
    a = Agent(speaker='roy', hint=False)
    for i in range(4):
        ask(a, 'reading logs carefully', 'logs')
        a.handle('my work', event_id=f'answer-{i}')
    assert len(a.store.learning.examples) == 1
    for _ in range(5):
        a.handle('what is my work?')
        a.observe_cues('reading logs carefully')
        a.learn_cues('reading logs carefully', 'work', 'logs')
    assert len(a.store.learning.examples) == 1
    assert a.suggest_key('reading traces', 'traces') is None


def test_suggestions_cannot_touch_fact_state_or_constitution():
    a = Agent(speaker='roy', hint=False)
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    a.store.seed('name', 'Mercy')
    train(a)
    before = to_dict(a.store)
    for _ in range(20):
        assert a.suggest_key('reading traces', 'traces').key == 'work'
    assert to_dict(a.store) == before
    ask(a, 'reading traces tonight', 'traces')
    r = a.handle('yes')
    after = to_dict(a.store)
    for field in ('beliefs', 'constitution', 'n', 'step', 'edges'):
        assert after[field] == before[field]
    assert r.ops is None


def test_token_boundaries_and_excluded_value_and_relation():
    assert source_span('Yorkshire, then YORK.', 'york') == (16, 20)
    assert source_span('Yorkshire', 'york') is None
    a = Agent(speaker='roy', hint=False)
    train(a)
    assert a.suggest_key('proofreading traces', 'traces') is None
    assert a.suggest_key('work traces', 'traces') is None
    assert a.suggest_key('logs traces', 'traces') is None


def test_tied_relations_abstain_and_control_switch_disables_suggestions():
    a = Agent(speaker='roy', hint=False)
    train(a)
    for source, value in [('reading poems quietly', 'poems'), ('reading novels alone', 'novels')]:
        ask(a, source, value)
        a.handle('my hobby')
    assert a.suggest_key('reading traces', 'traces') is None
    a.store.retract(a.last_belief_id)
    assert a.suggest_key('reading traces', 'traces').key == 'work'
    a.cue_suggestions = False
    assert a.suggest_key('reading traces', 'traces') is None


def test_independent_storage_bounds_and_deterministic_eviction():
    a = Agent(speaker='roy', hint=False)
    a.store.learning = LearningState(unresolved_limit=2, contexts_per_item=2, examples_limit=2)
    train(a)
    facts = to_dict(a.store)['beliefs']
    for i in range(5):
        a.store.learning.remember(a.about, a.about, f'context {i} item', 'item', str(i))
    assert len(a.store.learning.unresolved[-1].contexts) == 2
    for value in ('alpha', 'beta', 'gamma'):
        a.store.learning.remember(a.about, a.about, 'context '+value, value, value)
    assert [x.value for x in a.store.learning.unresolved] == ['beta', 'gamma']
    source = a.store.learning.remember(a.about, a.about, 'writing poems', 'poems', 'third')
    a.store.learning.resolve(source, 'hobby', 'poems', 'binding-third', 'external-binding', 'q3')
    assert len(a.store.learning.examples) == 2
    assert a.suggest_key('reading traces', 'traces') is None
    assert to_dict(a.store)['beliefs'] == facts
    assert from_dict(to_dict(a.store)).learning.to_dict() == a.store.learning.to_dict()


@pytest.mark.parametrize('version', [1, 2, 3])
def test_legacy_schema_migration_preserves_facts_and_excludes_legacy_cues(version):
    a = Agent(speaker='roy')
    a.store.seed('name', 'Mercy')
    a.store.observe('cue:reading', 'work', 3)
    d = to_dict(a.store)
    d['version'] = version
    del d['learning']
    restored = from_dict(d)
    assert not restored.learning.examples
    assert to_dict(restored)['beliefs'] == d['beliefs']
    assert to_dict(restored)['constitution'] == d['constitution']


@pytest.mark.parametrize('source', ['not reading logs', "Alice's reading logs", 'reading logs last year'])
def test_scope_qualifications_require_full_binding(source):
    a = Agent(speaker='roy', hint=False)
    ask(a, source, 'logs')
    r = a.handle('my work')
    assert r.ops is None
    assert not a.store.learning.examples
    assert a.belief('work') is None


def test_need_key_and_need_value_share_one_budget_and_one_slot():
    a = Agent(speaker='roy', hint=False)
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    a.awaiting_value_for = 'city'
    ask(a, 'reading logs carefully', 'logs')
    assert a.awaiting_value_for is None
    for _ in range(a.ASK_BUDGET):
        a.handle('yes')
    assert a.session.pending is None
    assert a.session.ask_count == a.ASK_BUDGET
    assert a._inquire('reading traces', 'traces') is None


def test_explicit_event_ids_connect_source_question_and_answer():
    a = Agent(speaker='roy', hint=False)
    a.handle('reading the logs carefully', event_id='source-1')
    question = a.handle('reading the logs nightly', event_id='source-2')
    assert question.ops is None
    q, = [d for d in question.diagnostics if d['event'] == 'question']
    a.handle('my work', event_id='binding-1')
    e, = a.store.learning.examples
    assert e.source.event_id == q['source_event_id'] == 'source-2'
    assert e.question_id == q['question_id']
    assert e.binding_event_id == 'binding-1'


def test_rejected_example_does_not_recover_from_repeated_wrong_value():
    a = Agent(speaker='roy', hint=False)
    train(a)
    a.store.retract(a.store.learning.examples[-1].binding_id)
    for _ in range(3):
        ask(a, 'reading reports nightly', 'reports')
        a.handle('my work')
    assert a.suggest_key('reading traces', 'traces') is None
    assert sum(e.valid for e in a.store.learning.examples) == 1


def test_correction_of_unrelated_fact_does_not_blame_last_interpretation():
    a = Agent(speaker='roy', hint=False)
    train(a)
    a.handle('I meant my city is leeds')
    assert a.suggest_key('reading traces', 'traces').key == 'work'
