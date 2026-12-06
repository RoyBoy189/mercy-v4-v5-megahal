"""Engineered, bounded structured QA diagnostic. No study learning tables are updated.

Python 3.12 environment from the prior spaCy experiment:
  python structured_qa_diagnostic.py smoke --out OUTPUTS
  python structured_qa_diagnostic.py freeze --out OUTPUTS
  python structured_qa_diagnostic.py run --out OUTPUTS --work WORK --pool POOL
  python structured_qa_diagnostic.py demo --out OUTPUTS

Frames and expected answers in the frozen suite are specified synthetic test fixtures,
not human-labeled natural language or examples used to train this reasoner.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
import hashlib
import importlib.util
import json
import random
from pathlib import Path
import sqlite3
import sys


UNKNOWN, CONFLICT = 'UNKNOWN', 'CONFLICT'


def dump(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclass(frozen=True)
class Frame:
    kind: str
    subject: str | None
    predicate: str
    object: str | None
    negative: bool = False


@dataclass
class Extracted:
    frame: Frame | None
    reason: str
    tokens: list


@dataclass
class Answer:
    value: str
    evidence_ids: list[str]
    reason: str


def answer(memory: list[tuple[Frame, str]], query: Frame | None) -> Answer:
    """This function has no text, expected-answer, fixture-family or parser access."""
    if query is None or query.kind not in {'yesno', 'subject', 'object'}:
        return Answer(UNKNOWN, [], 'unsupported_question')
    facts = defaultdict(lambda: defaultdict(list))
    for fact, event_id in memory:
        if fact.kind == 'fact':
            facts[(fact.subject, fact.predicate, fact.object)][fact.negative].append(event_id)
    if query.kind == 'yesno':
        polarities = facts.get((query.subject, query.predicate, query.object), {})
        if not polarities:
            return Answer(UNKNOWN, [], 'no_explicit_matching_fact')
        ids = sorted({i for entries in polarities.values() for i in entries})
        if len(polarities) > 1:
            return Answer(CONFLICT, ids, 'both_polarities_asserted')
        polarity = next(iter(polarities))
        return Answer('YES' if polarity == query.negative else 'NO', ids, 'explicit_polarity_match')
    values, evidence, conflict = set(), set(), False
    for (subject, predicate, obj), polarities in facts.items():
        if predicate != query.predicate:
            continue
        if query.kind == 'subject' and obj != query.object:
            continue
        if query.kind == 'object' and subject != query.subject:
            continue
        if len(polarities) > 1:
            conflict = True
            evidence.update(i for entries in polarities.values() for i in entries)
        elif query.negative in polarities:
            values.add(subject if query.kind == 'subject' else obj)
            evidence.update(polarities[query.negative])
    if conflict:
        return Answer(CONFLICT, sorted(evidence), 'matching_relation_has_both_polarities')
    if not values:
        return Answer(UNKNOWN, [], 'no_explicit_matching_entity')
    return Answer('ENT:' + '+'.join(sorted(values)), sorted(evidence), 'explicit_role_bindings')


class Extractor:
    """A strict declared grammar over the frozen parser's direct dependencies."""
    def __init__(self):
        import spacy
        self.nlp = spacy.load('en_core_web_sm', disable=['ner'])
        assert self.nlp.meta['version'] == '3.8.0'
        assert 'Transformer' not in self.nlp.config.to_str()

    def __call__(self, text, speaker):
        doc = self.nlp(text)
        tokens = [{'text': t.text, 'lemma': t.lemma_, 'POS': t.pos_, 'dep': t.dep_, 'head': t.head.text} for t in doc]

        def reject(reason):
            return Extracted(None, reason, tokens)

        sentences = list(doc.sents)
        if len(sentences) != 1:
            return reject('requires_one_sentence')
        sent = sentences[0]
        root = sent.root
        verbal_aux = any(t.dep_ == 'aux' and t.lemma_.lower() == 'do' for t in root.children)
        if root.pos_ != 'VERB' and not verbal_aux:
            return reject('root_is_not_a_verb')
        if any(t.dep_ in {'nsubjpass', 'auxpass', 'agent'} for t in doc):
            return reject('passive_not_supported')
        if any(t.dep_ in {'conj', 'cc', 'ccomp', 'xcomp', 'advcl', 'relcl', 'csubj'} for t in doc):
            return reject('multiple_or_embedded_clause_not_supported')
        allowed = {'nsubj', 'dobj', 'obj', 'aux', 'neg', 'punct'}
        if any(child.dep_ not in allowed for child in root.children):
            return reject('unsupported_root_modifier')
        subjects = [t for t in root.children if t.dep_ == 'nsubj']
        objects = [t for t in root.children if t.dep_ in {'dobj', 'obj'}]
        if len(subjects) != 1 or len(objects) != 1:
            return reject('requires_one_direct_subject_and_object')
        if any(t.dep_ == 'aux' and t.lemma_.lower() != 'do' for t in root.children):
            return reject('only_do_auxiliary_supported')
        negators = [t for t in root.children if t.dep_ == 'neg']
        if len(negators) > 1 or any(t.lower_ not in {'not', "n't"} for t in negators):
            return reject('unsupported_negation')

        def entity(token):
            if token.lower_ in {'who', 'whom', 'what'}:
                if list(token.children):
                    return None
                return '?'
            if token.lower_ in {'i', 'me'}:
                return speaker
            if token.lower_ == 'you':
                return 'PARTNER' if speaker == 'SELF' else 'SELF'
            if token.pos_ not in {'NOUN', 'PROPN'}:
                return None
            if any(c.dep_ != 'det' or c.lower_ != 'the' for c in token.children):
                return None
            return (token.lemma_ or token.text).lower()

        subject, obj = entity(subjects[0]), entity(objects[0])
        if subject is None or obj is None:
            return reject('complex_or_unsupported_entity')
        # Reject tokens outside this one declared clause, including unattached fragments.
        admitted = {root.i, subjects[0].i, objects[0].i}
        admitted.update(t.i for t in root.children)
        admitted.update(t.i for e in (subjects[0], objects[0]) for t in e.children)
        if any(t.i not in admitted and not t.is_punct and not t.is_space for t in doc):
            return reject('unaccounted_tokens')
        negative = bool(negators)
        predicate = (root.lemma_ or root.text).lower()
        if subject == '?' and obj == '?':
            return reject('two_unknown_roles_not_supported')
        if subject == '?':
            return Extracted(Frame('subject', None, predicate, obj, negative), 'ok', tokens)
        if obj == '?':
            return Extracted(Frame('object', subject, predicate, None, negative), 'ok', tokens)
        ts = [t for t in sent if not t.is_punct and not t.is_space]
        is_question = '?' in text or (ts and ts[0].dep_ == 'aux')
        kind = 'yesno' if is_question else 'fact'
        return Extracted(Frame(kind, subject, predicate, obj, negative), 'ok', tokens)


def frame(value):
    return Frame(**value) if value is not None else None


SURFACE = {
    'SELF': 'the system', 'PARTNER': 'the partner', 'dog':'the dog', 'cat':'the cat', 'bird':'the bird',
    'rabbit':'the rabbit', 'fox':'the fox', 'alice':'Alice', 'ben':'Ben', 'carla':'Carla', 'dylan':'Dylan',
    'eva':'Eva', 'rosa':'Rosa', 'lion':'the lion', 'zebra':'the zebra', 'teacher':'the teacher',
    'student':'the student', 'chef':'the chef', 'artist':'the artist', 'mouse':'the mouse', 'owl':'the owl',
    'guard':'the guard', 'visitor':'the visitor', 'nurse':'the nurse', 'patient':'the patient',
    'horse':'the horse', 'tea':'tea', 'coffee':'coffee', 'music':'music', 'book':'books',
}
WORLDS = [('dog','chase','cat'), ('cat','chase','bird'), ('rabbit','follow','fox'),
          ('alice','help','ben'), ('carla','visit','dylan'), ('eva','admire','rosa'),
          ('lion','follow','zebra'), ('teacher','help','student'), ('chef','visit','artist'),
          ('mouse','chase','owl'), ('guard','follow','visitor'), ('nurse','help','patient')]


def cap(text):
    return text[:1].upper() + text[1:]


def third(verb):
    return verb + ('es' if verb.endswith(('ch', 'sh', 's', 'x', 'z', 'o')) else 's')


def assertion(subject, verb, obj, negative=False):
    return cap(f'{SURFACE[subject]} ' + (f'does not {verb}' if negative else third(verb)) + f' {SURFACE[obj]}.')


def question(kind, subject, verb, obj, negative=False):
    if kind == 'yesno':
        return f'Does {SURFACE[subject]} ' + ('not ' if negative else '') + f'{verb} {SURFACE[obj]}?'
    if kind == 'subject':
        return 'Who ' + (f'does not {verb}' if negative else third(verb)) + f' {SURFACE[obj]}?'
    return f'Who does {SURFACE[subject]} ' + ('not ' if negative else '') + f'{verb}?'


def answer_text(value):
    if value == 'YES':
        return 'Yes.'
    if value == 'NO':
        return 'No.'
    if value == UNKNOWN:
        return "I don't know."
    if value == CONFLICT:
        return 'The statements conflict.'
    return cap(' and '.join(SURFACE.get(v, v) for v in value[4:].split('+'))) + '.'


def make_suite():
    """Expected answers are declared by scenario construction, never by answer()."""
    suite = []

    def event(text, fact=None, speaker='PARTNER'):
        return {'text': text, 'speaker': speaker, 'reference_frame': asdict(fact) if fact else None}

    def add(family, events, text, q, expected, pair=None, entities=()):
        case_id = f'{family}-{sum(c["family"] == family for c in suite):03d}'
        events = [dict(e, event_id=f'{case_id}:event:{i}') for i,e in enumerate(events)]
        options = {'YES','NO',UNKNOWN,CONFLICT} if q is not None and q.kind == 'yesno' else {UNKNOWN,CONFLICT}
        if q is None:
            options |= {'YES','NO'}
        if q is not None and q.kind in {'subject','object'}:
            options.update('ENT:'+e for e in set(entities) | {'horse'})
        options.add(expected)
        options = sorted(options)
        random.Random(int(hashlib.sha256(case_id.encode()).hexdigest()[:12],16)).shuffle(options)
        suite.append({'id':case_id, 'family':family, 'pair_id':pair,
                      'events':events, 'question':{'text':text, 'speaker':'PARTNER',
                      'reference_frame':asdict(q) if q else None},
                      'expected_answer':expected, 'options':[{'value':o,'text':answer_text(o)} for o in options]})

    for i,(s,v,o) in enumerate(WORLDS):
        for flipped in (False,True):
            a,b = (o,s) if flipped else (s,o)
            events = [event(assertion(a,v,b),Frame('fact',a,v,b))]
            for name, q, expected in [
                ('direct',Frame('yesno',s,v,o), UNKNOWN if flipped else 'YES'),
                ('inverse',Frame('yesno',o,v,s), 'YES' if flipped else UNKNOWN),
                ('subject',Frame('subject',None,v,o), UNKNOWN if flipped else 'ENT:'+s),
                ('object',Frame('object',s,v,None), UNKNOWN if flipped else 'ENT:'+o),
            ]:
                add('roles',events,question(q.kind,q.subject,v,q.object),q,expected,
                    pair=f'roles:{i}:{name}',entities=(s,o))
        for neg in (False,True):
            events = [event(assertion(s,v,o,neg),Frame('fact',s,v,o,neg))]
            for qneg in (False,True):
                q=Frame('yesno',s,v,o,qneg)
                add('negation',events,question('yesno',s,v,o,qneg),q,'YES' if neg == qneg else 'NO',
                    pair=f'negation:{i}:{qneg}')
        events=[event(assertion(s,v,o),Frame('fact',s,v,o)),
                event(assertion('horse',v,s),Frame('fact','horse',v,s))]
        for kind, expected in [('subject','ENT:horse'),('object','ENT:'+o)]:
            q=Frame(kind,None if kind=='subject' else s,v,s if kind=='subject' else None)
            add('question_type',events,question(kind,q.subject,v,q.object),q,expected,
                pair=f'question_type:{i}',entities=(s,o,'horse'))
        # A missing relation is unknown, never false by absence.
        other='admire' if v != 'admire' else 'help'
        q=Frame('yesno',s,other,o)
        add('unknown', [event(assertion(s,v,o),Frame('fact',s,v,o))],question('yesno',s,other,o),q,UNKNOWN)
    for obj in ('tea','coffee','music','book','cat','dog'):
        for actor in ('SELF','PARTNER'):
            for target,pronoun in [('SELF','you'),('PARTNER','I')]:
                q=Frame('yesno',target,'like',obj)
                add('speaker',[event(f'I like {SURFACE[obj]}.',Frame('fact',actor,'like',obj),actor)],
                    f'Do {pronoun} like {SURFACE[obj]}?',q,'YES' if actor==target else UNKNOWN,
                    pair=f'speaker:{obj}:{target}')
        for flipped in (False,True):
            events=[event(f'I '+('do not like' if flipped else 'like')+f' {SURFACE[obj]}.',
                          Frame('fact','SELF','like',obj,flipped),'SELF'),
                    event(f'I '+('like' if flipped else 'do not like')+f' {SURFACE[obj]}.',
                          Frame('fact','PARTNER','like',obj,not flipped),'PARTNER')]
            for target,pronoun in [('SELF','you'),('PARTNER','I')]:
                q=Frame('yesno',target,'like',obj)
                negative=flipped if target=='SELF' else not flipped
                add('speaker_conflicting_preferences',events,f'Do {pronoun} like {SURFACE[obj]}?',q,
                    'NO' if negative else 'YES',pair=f'speaker_prefs:{obj}:{target}')
    for i,(s,v,o) in enumerate(WORLDS[:6]):
        both=[event(assertion(s,v,o),Frame('fact',s,v,o)),event(assertion(s,v,o,True),Frame('fact',s,v,o,True))]
        for kind in ('yesno','subject'):
            q=Frame(kind,s if kind=='yesno' else None,v,o)
            add('contradiction',both,question(kind,q.subject,v,o),q,CONFLICT,entities=(s,o))
        for kind in ('subject','object'):
            a,b=(s,'horse') if kind=='subject' else (o,'horse')
            events=[event(assertion(s,v,o),Frame('fact',s,v,o)),
                    event(assertion('horse',v,o) if kind=='subject' else assertion(s,v,'horse'),
                          Frame('fact','horse' if kind=='subject' else s,v,o if kind=='subject' else 'horse'))]
            q=Frame(kind,None if kind=='subject' else s,v,o if kind=='subject' else None)
            add('multiple_answers',events,question(kind,q.subject,v,q.object),q,'ENT:'+'+'.join(sorted((a,b))),entities=(s,o,'horse'))
    shorts=[('Dogs chase cats.','dog','chase','cat',False),('Cats chase dogs.','cat','chase','dog',False),
            ('Dogs do not chase cats.','dog','chase','cat',True),('Cats do not chase dogs.','cat','chase','dog',True),
            ('Birds follow dogs.','bird','follow','dog',False),('Dogs help cats.','dog','help','cat',False),
            ('Cats help dogs.','cat','help','dog',False),('Dogs admire cats.','dog','admire','cat',False)]
    for text,s,v,o,n in shorts:
        q=Frame('subject',None,v,o,n)
        object_surface={'dog':'dogs','cat':'cats'}[o]
        qtext='Who '+('does not '+v if n else third(v))+' '+object_surface+'?'
        add('short_wording',[event(text,Frame('fact',s,v,o,n))],qtext,q,'ENT:'+s,entities=(s,o))
    unsupported=[
        'The dog may chase the cat.', 'The dog can chase the cat.', 'The cat is chased by the dog.',
        'Every dog chases the cat.', 'Some dogs chase the cat.', 'The dog chases the cat and the bird.',
        'Ben says that the dog chases the cat.', 'If the dog sees the cat, the dog chases the cat.',
        'The dog or the cat chases the bird.', 'The small dog chases the cat.',
        'The dog chases the small cat.', 'The dog chased the cat yesterday.',
        "Maya's dog chases the cat.", 'Hello there.',
    ]
    for text in unsupported:
        q=Frame('yesno','dog','chase','cat')
        add('unsupported_fact',[event(text)],'Does the dog chase the cat?',q,UNKNOWN)
    for text in ['Can the dog chase the cat?','Why does the dog chase the cat?',
                 'Which animal chases the cat?','Is the cat chased by the dog?',
                 'Does every dog chase the cat?','Does the dog chase the cat or the bird?']:
        add('unsupported_question',[event(assertion('dog','chase','cat'),Frame('fact','dog','chase','cat'))],text,None,UNKNOWN)
    return suite


def smoke(args):
    extractor=Extractor()
    utterances=[('The otter follows the fox.','SELF',Frame('fact','otter','follow','fox')),
                ('The otter does not follow the fox.','SELF',Frame('fact','otter','follow','fox',True)),
                ('Does the otter follow the fox?','PARTNER',Frame('yesno','otter','follow','fox')),
                ('Who follows the fox?','PARTNER',Frame('subject',None,'follow','fox')),
                ('Who does the otter follow?','PARTNER',Frame('object','otter','follow',None)),
                ('I like tea.','SELF',Frame('fact','SELF','like','tea')),
                ('Do you like tea?','PARTNER',Frame('yesno','SELF','like','tea'))]
    for text,speaker,expected in utterances:
        actual=extractor(text,speaker)
        assert actual.frame==expected,(text,actual,expected)
    mem=[(Frame('fact','otter','follow','fox'),'dev1')]
    assert answer(mem,Frame('yesno','otter','follow','fox')).value=='YES'
    assert answer(mem,Frame('yesno','fox','follow','otter')).value==UNKNOWN
    assert answer(mem,Frame('object','otter','follow',None)).value=='ENT:fox'
    assert answer(mem+[(Frame('fact','otter','follow','fox',True),'dev2')],Frame('yesno','otter','follow','fox')).value==CONFLICT
    print('Development extraction and answering smoke checks passed.',flush=True)


def freeze(args):
    suite=make_suite()
    path=args.out/'STRUCTURED_QA_FIXTURES_20261116.jsonl'
    with path.open('w',encoding='utf-8') as stream:
        for case in suite:
            stream.write(json.dumps(case,ensure_ascii=False,separators=(',',':'))+'\n')
    from collections import Counter
    metadata={'case_count':len(suite),'families':dict(Counter(c['family'] for c in suite)),
              'fixtures_sha256':digest(path),'source_sha256':digest(__file__),
              'plan_sha256':digest(args.out/'STRUCTURED_QA_PLAN_20261116.md'),
              'origin':'specified synthetic test fixtures; not human labels or model training data'}
    dump(args.out/'STRUCTURED_QA_FROZEN_MANIFEST_20261116.json',metadata)
    print(json.dumps(metadata,indent=2),flush=True)


def compare_frame(extracted,expected):
    return (asdict(extracted) if extracted else None)==expected


def execute(case, extractor=None):
    memory=[]
    trace=[]
    for event in case['events']:
        if extractor:
            parsed=extractor(event['text'],event['speaker'])
        else:
            parsed=Extracted(frame(event['reference_frame']),'specified_frame',[])
        accepted=parsed.frame is not None and parsed.frame.kind=='fact'
        if accepted:
            memory.append((parsed.frame,event['event_id']))
        trace.append({'event_id':event['event_id'],'extraction':asdict(parsed),'stored':accepted,
                      'reference_match':compare_frame(parsed.frame,event['reference_frame'])})
    q=case['question']
    parsed=extractor(q['text'],q['speaker']) if extractor else Extracted(frame(q['reference_frame']),'specified_frame',[])
    response=answer(memory,parsed.frame)
    return {'answer':asdict(response),'fact_traces':trace,'question_extraction':asdict(parsed),
            'question_frame_match':compare_frame(parsed.frame,q['reference_frame']),
            'all_frames_match':all(e['reference_match'] for e in trace) and compare_frame(parsed.frame,q['reference_frame'])}


def menu_result(case,scores):
    import numpy as np
    scores=np.asarray(scores,dtype=float)
    labels=[o['value'] for o in case['options']]
    true=labels.index(case['expected_answer'])
    top=np.flatnonzero(scores==scores.max()).tolist()
    chosen=min(top,key=lambda i:hashlib.sha256((case['id']+'|'+labels[i]).encode()).hexdigest())
    return {'answer':labels[chosen],'tie_adjusted_credit':float(true in top)/len(top),
            'top_tie_size':len(top),'scores':scores.tolist()}


def run(args):
    import numpy as np
    from collections import Counter
    frozen=json.loads((args.out/'STRUCTURED_QA_FROZEN_MANIFEST_20261116.json').read_text())
    path=args.out/'STRUCTURED_QA_FIXTURES_20261116.jsonl'
    assert digest(path)==frozen['fixtures_sha256']
    assert digest(__file__)==frozen['source_sha256']
    assert digest(args.out/'STRUCTURED_QA_PLAN_20261116.md')==frozen['plan_sha256']
    cases=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    extractor=Extractor()
    records=[]
    for case in cases:
        records.append({'id':case['id'],'family':case['family'],'pair_id':case['pair_id'],
                        'expected':case['expected_answer'],'reference':execute(case),
                        'spacy':execute(case,extractor),'selectors':{}})
    print(f'Executed reference and parser paths for {len(cases)} cases.',flush=True)
    # Baselines are frozen transfer models from the prior natural-dialogue experiment.
    source=args.out/'spacy_relations_experiment.py'
    spec=importlib.util.spec_from_file_location('count_baseline',source)
    baseline=importlib.util.module_from_spec(spec); spec.loader.exec_module(baseline)
    manifest=json.loads((args.out/'SPACY_SPLIT_AND_MENUS_20261116.json').read_text())
    assert baseline.sha(args.pool)==manifest['pool_sha256']
    rows=baseline.read_rows(args.pool)
    train=[rows[i] for i in manifest['train_rows']]
    texts={row[field] for row in train for field in ('context','response')}
    db=sqlite3.connect(args.work/'spacy_relations'/'spacy_features.sqlite')
    lemmas={text:json.loads(payload)['lemmas'] for text,payload in db.execute('SELECT text,payload FROM features') if text in texts}
    db.close()
    input_texts=[' '.join(e['text'] for e in c['events'])+' '+c['question']['text'] for c in cases]
    menu_texts=[[o['text'] for o in c['options']] for c in cases]
    unique_new=sorted(set(input_texts)|{t for menu in menu_texts for t in menu})
    for text,doc in zip(unique_new,extractor.nlp.pipe(unique_new,batch_size=128)):
        lemmas[text]=[(t.lemma_ or t.text).lower() for t in doc if not t.is_punct and not t.is_space]
    for kind in ('words','lemmas'):
        units=baseline.words if kind=='words' else lambda text:lemmas[text]
        model=baseline.Lift([units(r['context']) for r in train],[units(r['response']) for r in train],
                            kind,manifest['shuffled_reply_permutation'],[r['corpus'] for r in train])
        for case,record,text,menu in zip(cases,records,input_texts,menu_texts):
            cue=units(text)
            replies=[units(t) for t in menu]
            scores,_=model.score(cue,replies,[set(cue)]*len(replies))
            for masked in (False,True):
                name=kind+('_masked' if masked else '_unmasked')
                record['selectors'][name]=menu_result(case,scores[int(masked)])
            if kind=='words':
                query=set(cue)
                lexical=[]
                for reply in replies:
                    rs=set(reply)
                    lexical.append(sum(model.idf[model.vocab[w]] if w in model.vocab else np.log(model.number_lines+1)
                                       for w in rs&query)/(len(rs) or 1))
                record['selectors']['context_overlap']=menu_result(case,lexical)
        del model
    arms=['reference','spacy','always_unknown','context_overlap','words_masked','words_unmasked','lemmas_masked','lemmas_unmasked']

    def value(record,arm):
        if arm=='always_unknown':
            return UNKNOWN
        if arm in {'reference','spacy'}:
            return record[arm]['answer']['value']
        return record['selectors'][arm]['answer']

    def summarize(records):
        result={}
        for arm in arms:
            exact=[value(r,arm)==r['expected'] for r in records]
            non_unknown=[value(r,arm)!=UNKNOWN for r in records]
            credits=[r['selectors'][arm]['tie_adjusted_credit'] if arm in r['selectors'] else float(v) for r,v in zip(records,exact)]
            result[arm]={'exact_accuracy':float(np.mean(exact)),'tie_adjusted_accuracy':float(np.mean(credits)),
                         'unknown_rate':float(1-np.mean(non_unknown)),
                         'wrong_non_abstaining_rate':float(np.mean([not e and n for e,n in zip(exact,non_unknown)])),
                         'accuracy_when_answering':float(np.mean([e for e,n in zip(exact,non_unknown) if n])) if any(non_unknown) else None}
        return result

    overall=summarize(records)
    families={f:summarize([r for r in records if r['family']==f]) for f in sorted({r['family'] for r in records})}
    pairs=defaultdict(list)
    for r in records:
        if r['pair_id']:
            pairs[r['pair_id']].append(r)
    assert all(len(group)==2 for group in pairs.values())
    pair_accuracy={arm:float(np.mean([all(value(r,arm)==r['expected'] for r in group) for group in pairs.values()])) for arm in arms}
    supported=[r for r in records if not r['family'].startswith('unsupported')]
    exact_frames=[r for r in records if r['spacy']['all_frames_match']]
    decomposition={'supported_case_count':len(supported),
                   'supported_all_frames_exact_fraction':float(np.mean([r['spacy']['all_frames_match'] for r in supported])),
                   'all_frames_exact_cases':len(exact_frames),
                   'answer_accuracy_when_all_frames_exact':float(np.mean([value(r,'spacy')==r['expected'] for r in exact_frames])),
                   'wrong_answers_despite_exact_frames':[r['id'] for r in exact_frames if value(r,'spacy')!=r['expected']],
                   'correct_answers_despite_frame_mismatch':[r['id'] for r in records if not r['spacy']['all_frames_match'] and value(r,'spacy')==r['expected']],
                   'extraction_rejection_reasons':dict(Counter(t['extraction']['reason'] for r in records for t in r['spacy']['fact_traces'] if t['extraction']['frame'] is None))}
    metric={'overall':overall,'families':families,'family_sizes':dict(Counter(r['family'] for r in records)),
            'contrast_pairs':len(pairs),'both_pair_members_correct':pair_accuracy,'decomposition':decomposition,
            'nominal_random_menu_accuracy':float(np.mean([1/len(c['options']) for c in cases])),
            'reference_all_fixtures_pass':overall['reference']['exact_accuracy']==1,
            'fixture_sha256':digest(path),'evaluated_source_sha256':digest(__file__),
            'baseline_source_sha256':digest(source),'parser_config_sha256':hashlib.sha256(extractor.nlp.config.to_str().encode()).hexdigest(),
            'parser_version':extractor.nlp.meta['version'],'case_count':len(cases),
            'synthetic_count_training_rows':0,'reserved_dialogue_evaluation_rows':0}
    dump(args.out/'STRUCTURED_QA_RESULTS_20261116.json',metric)
    with (args.out/'STRUCTURED_QA_TRACES_20261116.jsonl').open('w',encoding='utf-8') as stream:
        for record in records:
            stream.write(json.dumps(record,ensure_ascii=False,separators=(',',':'))+'\n')
    print(json.dumps({'overall':overall,'families':{f:{a:values[a]['exact_accuracy'] for a in ['reference','spacy']} for f,values in families.items()},'decomposition':decomposition},indent=2),flush=True)


def demo(args):
    extractor=Extractor()
    events=[('SELF','I like tea.'),('PARTNER','I do not like tea.')]
    memory=[]
    for i,(speaker,text) in enumerate(events):
        result=extractor(text,speaker)
        if result.frame and result.frame.kind=='fact':
            memory.append((result.frame,f'demo:{i}'))
        print(speaker,text,'->',result.frame or result.reason)
    for text in ['Do you like tea?','Do I like tea?','Do you like coffee?']:
        query=extractor(text,'PARTNER')
        print(text,'->',asdict(answer(memory,query.frame)))


def ask(args):
    extractor=Extractor()
    memory=[]
    events=[]
    for i,raw in enumerate(args.fact or []):
        speaker,sep,text=raw.partition('=')
        if not sep or speaker not in {'SELF','PARTNER'}:
            raise ValueError('Each --fact must be SELF=text or PARTNER=text.')
        parsed=extractor(text,speaker)
        stored=parsed.frame is not None and parsed.frame.kind=='fact'
        if stored:
            memory.append((parsed.frame,f'input:{i}'))
        events.append({'event_id':f'input:{i}','speaker':speaker,'text':text,'stored':stored,'extraction':asdict(parsed)})
    if not args.question:
        raise ValueError('--question is required for ask.')
    query=extractor(args.question,args.question_speaker)
    print(json.dumps({'events':events,'question':args.question,'question_extraction':asdict(query),
                      'answer':asdict(answer(memory,query.frame))},indent=2))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['smoke','freeze','run','demo','ask'])
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--work',type=Path)
    parser.add_argument('--pool',type=Path)
    parser.add_argument('--fact',action='append')
    parser.add_argument('--question')
    parser.add_argument('--question-speaker',choices=['SELF','PARTNER'],default='PARTNER')
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    {'smoke':smoke,'freeze':freeze,'run':run,'demo':demo,'ask':ask}[args.stage](args)


if __name__=='__main__':
    main()
