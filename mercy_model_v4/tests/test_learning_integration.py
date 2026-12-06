"""Behavioral contracts for the integrated learning/policy/question path."""
from dataclasses import asdict, replace
import pytest

from mercy_v4.agent import Agent
from mercy_v4.learning import LearningState
from mercy_v4.persistence import from_dict, to_dict, StateFormatError
from mercy_v4.policy import PolicyState
from experiments.frontier.inquiry_outcome_v2 import evaluate, outcome


def heap(agent, value='logs'):
    for i, text in enumerate((f'reading the {value} carefully', f'reading the {value} nightly')):
        agent.store.learning.remember(agent.about, agent.about, text, value, f'source-{i}')


def facts(agent):
    return {k:v for k,v in to_dict(agent.store).items() if k not in ('policy','learning')}


def test_preferences_are_speaker_scoped_persistent_and_latest_wins_without_factual_writes():
    a = Agent(speaker='Alice')
    before = facts(a)
    for _ in range(12):
        a.handle('stop asking questions')
    a.handle('ask me something', event_id='new-directive')
    assert a.prefers('asking') == 'more'
    assert facts(a) == before
    assert a.store.policy.records[-1].event_id == 'new-directive'
    s = from_dict(to_dict(a.store))
    assert Agent(s,speaker='alice').prefers('asking') == 'more'
    assert Agent(s,speaker='bob').prefers('asking') is None


def test_legacy_unowned_preferences_are_preserved_but_ignored():
    a = Agent(speaker='roy')
    a.store.observe('prefers:asking','less',3,subject='self')
    d = to_dict(a.store); d['version'] = 3
    b = Agent(from_dict(d),speaker='roy')
    assert b.prefers('asking') is None
    assert b.store.active_for('prefers:asking','self').value == 'less'


@pytest.mark.parametrize('hint',[True,False])
def test_stop_asking_blocks_forward_heap_focus_and_generic_proactive_questions(hint):
    a = Agent(speaker='roy',hint=hint)
    a.handle('my work is logs')
    a.handle('stop asking questions')
    heap(a,'reports')
    for text in ('the work seems difficult','unrelated token','different blorp', 'blorp again', 'fifth blorp'):
        r = a.handle(text)
        assert a.session.pending is None
        assert not any(d['event']=='question_permitted' for d in r.diagnostics)
    assert a.session.ask_count == 0


def test_stop_asking_still_allows_explicit_correction_and_direct_answers():
    a = Agent(speaker='roy')
    a.handle('my city is leeds')
    a.handle('stop asking questions')
    a.session.ask_count = a.ASK_BUDGET
    reply = a.handle("that's wrong")
    assert reply.act == 'clarify'
    assert a.session.pending.question_class == 'reactive'
    assert a.session.ask_count == a.ASK_BUDGET
    a.handle('york')
    assert a.handle('what is my city?').act == 'answer'


def test_stop_clears_pending_and_reenable_does_not_revive_it():
    a=Agent(speaker='roy',hint=False)
    a._inquire('reading logs carefully','logs')
    a.handle('stop asking questions')
    assert a.session.pending is None
    a.handle('ask me something')
    assert a.session.pending is None
    assert not a.store.learning.examples


def test_heap_uses_original_source_and_separate_trigger_identity():
    a=Agent(speaker='roy',hint=False);heap(a)
    reply=a.handle('unrelated zebra',event_id='trigger')
    p=a.session.pending
    assert p.value=='logs'
    assert p.source_text=='reading the logs nightly'
    assert p.source_event_id=='source-1' and p.trigger_event_id=='trigger'
    assert reply.ops is None
    a.handle('my work',event_id='answer')
    e,=a.store.learning.examples
    assert e.source.text=='reading the logs nightly'
    assert 'unrelated' not in e.source.text


def test_heap_restart_has_no_old_slot_and_no_cross_speaker_candidates():
    a=Agent(speaker='alice',hint=False);heap(a)
    a._inquire('reading logs carefully','logs')
    s=from_dict(to_dict(a.store))
    b=Agent(s,speaker='alice',hint=False)
    assert b.session.pending is None
    assert b._heap_candidate().value=='logs'
    assert Agent(s,speaker='bob',hint=False)._heap_candidate() is None


def test_heap_deduplicates_repeated_sources_and_evicts_deterministically():
    a=Agent(speaker='roy',hint=False)
    a.store.learning=LearningState(unresolved_limit=1,contexts_per_item=2)
    for i in range(6):
        a.store.learning.remember(a.about,a.about,'reading logs carefully','logs',str(i))
    assert a._heap_candidate() is None
    heap(a)
    assert a._heap_candidate().value=='logs'
    a.store.learning.remember(a.about,a.about,'checking reports','reports','new')
    assert a._heap_candidate() is None
    assert a._inquire('unrelated input',None) is None


def test_corrupt_missing_source_is_not_replaced_by_current_input():
    a=Agent(speaker='roy',hint=False);heap(a)
    item=a.store.learning.unresolved[0]
    item.contexts[:]=[replace(c,span=(0,1)) for c in item.contexts]
    assert a._inquire('unrelated input',None) is None
    assert a.session.pending is None


@pytest.mark.parametrize('text',['what is my work?', '"reading logs"', 'assistant: reading logs', 'stop asking questions'])
def test_queries_quotes_generated_output_and_directives_are_not_source_contexts(text):
    a=Agent(speaker='roy',hint=False)
    for _ in range(3):a.handle(text)
    assert not a.store.learning.examples
    assert not a.store.learning.unresolved


def test_known_propositions_are_not_heap_candidates():
    a=Agent(speaker='roy',hint=False)
    a.handle('my favorite color is blue')
    a.handle('my favorite color is blue')
    assert a._heap_candidate() is None


def test_hint_and_reply_history_are_session_only():
    a=Agent(speaker='roy')
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    first=a.handle('unparseable gibbet')
    assert 'Try:' in first.text
    a.handle('my city is leeds')
    assert 'Try:' not in a.handle('different gibbet').text
    for _ in range(8):a.handle('hello')
    assert len(a.session.recent_replies)==4
    b=Agent(from_dict(to_dict(a.store)),speaker='roy')
    assert not b.session.taught_format and not b.session.recent_replies


def test_policy_bound_and_validation():
    p=PolicyState(limit=2)
    for speaker in ('user:a','user:b','user:c'):
        p.set(speaker,'asking','less','stop',speaker)
    assert [x.speaker for x in p.records]==['user:b','user:c']
    p.set('user:b','asking','more','ask','b2')
    assert [x.speaker for x in p.records]==['user:c','user:b']
    assert PolicyState.from_dict(p.to_dict())==p
    with pytest.raises(ValueError):PolicyState(limit=-1)
    a=Agent();d=to_dict(a.store);d['policy']['version']=99
    with pytest.raises(StateFormatError):from_dict(d)


def test_v4_migration_keeps_learning_and_clears_missing_policy():
    a=Agent(speaker='roy');heap(a)
    a.handle('stop asking questions')
    d=to_dict(a.store);d['version']=4;d.pop('policy')
    s=from_dict(d)
    assert s.learning.to_dict()==a.store.learning.to_dict()
    assert not s.policy.records


def binding():
    return {'binding_id':'b1','subject':'user:alice','key':'city','value':'leeds','answer_text':'my city is leeds'}


@pytest.mark.parametrize('later,expected',[
    ({'ops':{'op':'query','key':'city'}},'unobserved'),
    ({'ops':{'op':'observe','key':'city','value':'leeds','subject':'user:bob'}},'unobserved'),
    ({'ops':{'op':'retract','target':'b1'}},'retracted'),
    ({'input':'my city is leeds','ops':{'op':'observe','key':'city','value':'leeds','subject':'user:alice'}},'unobserved'),
    ({'input':'I live in Leeds','ops':{'op':'observe','key':'city','value':'leeds','subject':'user:alice'}},'explicit_reaffirmation'),
    ({'input':'now my city is york','ops':{'op':'observe','key':'city','value':'york','subject':'user:alice'}},'factual_change'),
    ({'input':'my city is york','ops':{'op':'observe','key':'city','value':'york','subject':'user:alice'}},'replaced_unclassified'),
])
def test_outcome_distinguishes_support_queries_subjects_retraction_and_change(later,expected):
    assert outcome([{},later],0,binding())==expected


def test_evaluator_joins_actual_question_binding_and_example_without_claiming_truth():
    a=Agent(speaker='roy',hint=False);rows=[]
    for i,text in enumerate(('reading the logs carefully','reading the logs nightly','my work')):
        r=a.handle(text,event_id=f'e{i}');rows.append({'input':text,**asdict(r)})
    report=evaluate(rows)
    assert report['counts']['binding_resolutions']==1
    assert report['counts']['example_creations']==1
    assert report['outcomes']=={'unobserved':1}
    assert report['suggestion_correctness'] is None


def test_historical_question_and_unrelated_assertion_are_not_a_resolved_pair():
    rows=[{'mercy':'Is that your work?'},{'ops':{'op':'observe','key':'city','value':'leeds'}}]
    report=evaluate(rows)
    assert report['counts']['historical_questions_unattributable']==1
    assert report['counts']['binding_resolutions']==0


def test_console_restart_does_not_share_retraction_handle_between_speakers(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    from mercy_v4.persistence import load
    root = Path(__file__).resolve().parents[1]
    state = tmp_path / 'state.json'
    for speaker, text in [('alice', 'my city is leeds'), ('bob', "no, i didn't say that")]:
        result = subprocess.run([sys.executable, str(root/'run.py'), '--state', str(state),
                                 '--speaker', speaker, '--no-traces'],
                                input=text+'\n/quit\n', capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    assert load(state).active_for('city', 'user:alice').value == 'leeds'


def test_agreement_cannot_reask_after_proactive_budget_expires():
    a = Agent(speaker='roy', hint=False)
    a.GUESS_ASK = a.PLAIN_VOICE = False  # FIRST-TURNS re-pin: legacy contract, run on the gate-off arm (experiments/first_turns)
    a._inquire('reading logs carefully', 'logs')
    a.session.ask_count = a.ASK_BUDGET
    reply = a.handle('yes')
    assert a.session.pending is None
    assert 'Please name' not in reply.text
    assert not a.store.learning.examples


def test_direct_preference_setter_clears_proactive_pending_only():
    a = Agent(speaker='roy', hint=False)
    a._inquire('reading logs carefully', 'logs')
    a.learn_preference('asking', 'less')
    assert a.session.pending is None
    a.handle('my city is leeds')
    a.handle("that's wrong")
    assert a.session.pending.question_class == 'reactive'
    a.learn_preference('asking', 'less')
    assert a.session.pending.question_class == 'reactive'


def test_retraction_takes_precedence_over_its_learning_invalidation():
    row = {'ops': {'op': 'retract', 'target': 'b1'},
           'diagnostics': [{'event': 'learning', 'disposition': 'invalidated', 'binding_id': 'b1'}]}
    assert outcome([{}, row], 0, binding()) == 'retracted'


def test_concurrent_dispute_behavior_uses_reactive_gate_and_preserves_ages():
    a = Agent(speaker='roy')
    a.handle('my city is leeds')
    first = a.store.active_for('city', a.about).first_step
    a.handle('my city is leeds')
    belief = a.store.active_for('city', a.about)
    assert belief.last_step > first
    b = Agent(from_dict(to_dict(a.store)), speaker='roy')
    assert b.store.active_for('city', b.about).first_step == first
    b.handle('stop asking questions')
    reply = b.handle('actually my city is york')
    assert reply.act == 'dispute'
    assert any(d.get('route') == 'dispute' and d.get('question_class') == 'reactive'
               for d in reply.diagnostics)
    assert b.store.active_for('city', b.about).value == 'leeds'
    assert b.handle('actually my city is york').act != 'dispute'


def test_concurrent_bounded_silence_expires_in_policy_without_fact_writes():
    a = Agent(speaker='roy', hint=False)
    before = facts(a)
    a.learn_preference('talking', 'less')
    for _ in range(a.SILENCE_TURNS):
        assert a.handle('opaque zzq nish').act == 'silent'
    assert a.handle('opaque zzq nish').act != 'silent'
    assert a.prefers('talking') is None
    assert facts(a) == before
    a.learn_preference('talking', 'less')
    assert a.handle('opaque zzq nish').act == 'silent'
