"""Orthogonal extraction/completeness changes, preserving the v1 reasoner and files.

This is bounded engineered grammar repair. No model training or study-table mutation.
"""
from __future__ import annotations

from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
import re
import sys

V1_PATH=Path(__file__).with_name('structured_qa_diagnostic.py')
spec=importlib.util.spec_from_file_location('structured_qa_frozen_v1',V1_PATH)
v1=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=v1
spec.loader.exec_module(v1)

ARMS={'baseline':(False,False),'repairs_only':(True,False),
      'completeness_only':(False,True),'both':(True,True)}
BLOCKED_ENTITIES={'who','whom','what','why','where','when','how','which','every','some','all','each',
                  'no','not','none','any','a','an','the','if','and','or','either','neither',
                  'he','she','it','we','they','him','her','them','that','this','those','these'}
BLOCKED_VERBS={'can','may','might','must','would','could','should','will','shall','be','is','are','was','were',
               'am','not','and','or','if','every','some','all'}
NP=r'(?:the\s+[A-Za-z]+|[A-Za-z]+)'
V=r'[A-Za-z]+'


class RepairedExtractor:
    def __init__(self,original=None):
        self.original=original or v1.Extractor()
        self.nlp=self.original.nlp
        self.lemmatizer=self.nlp.get_pipe('lemmatizer')
        ix=self.lemmatizer.lookups.get_table('lemma_index')
        self.nouns=ix.get('noun',{})
        self.verbs=ix.get('verb',{})
        self.last_detail={}
        self.cache={}

    def lemma(self,word,pos):
        from spacy.tokens import Doc
        doc=Doc(self.nlp.vocab,words=[word.lower()],pos=[pos])
        self.lemmatizer(doc)
        return doc[0].lemma_.lower()

    def entity(self,phrase,speaker,doc):
        pieces=phrase.split()
        word=pieces[-1]
        low=word.lower()
        if low in {'i','me'} and len(pieces)==1:
            return speaker
        if low=='you' and len(pieces)==1:
            return 'PARTNER' if speaker=='SELF' else 'SELF'
        if low in BLOCKED_ENTITIES:
            return None
        if len(pieces)>1 and pieces[0].lower()!='the':
            return None
        noun=self.lemma(word,'NOUN')
        # Preserve proper-name identity rather than singularizing brand/team names.
        matching=[t for t in doc if t.text.lower()==low]
        # Sentence-initial capitalization alone is weak proper-name evidence.
        if word[0].isupper() and any(t.pos_=='PROPN' and t.i>0 for t in matching):
            return low
        if noun in self.nouns:
            return noun
        if word[0].isupper():
            return low
        return None

    def surface(self,text,speaker,doc):
        body=text.strip().replace('’',"'")
        body=re.sub(r"\b(don't|doesn't|didn't)\b",lambda m:{"don't":'do not',"doesn't":'does not',"didn't":'did not'}[m[0].lower()],body,flags=re.I)
        is_question=body.endswith('?')
        body=re.sub(r'[.!?]+$','',body).strip()
        # Full-string patterns cannot ignore extra words, quotes, coordination or modifiers.
        patterns=[
            ('object',rf'(?:who|whom|what)\s+(?:do|does|did)\s+(?P<s>{NP})\s+(?P<n>not\s+)?(?P<v>{V})'),
            ('subject',rf'(?:who|whom|what)\s+(?:do|does|did)\s+(?P<n>not\s+)(?P<v>{V})\s+(?P<o>{NP})'),
            ('subject',rf'(?:who|whom|what)\s+(?P<v>{V})\s+(?P<o>{NP})'),
            ('yesno',rf'(?:do|does|did)\s+(?P<s>{NP})\s+(?P<n>not\s+)?(?P<v>{V})\s+(?P<o>{NP})'),
            ('yesno' if is_question else 'fact',rf'(?P<s>{NP})\s+(?:(?:do|does|did)\s+)?(?P<n>not\s+)?(?P<v>{V})\s+(?P<o>{NP})'),
        ]
        candidates=set()
        for kind,pattern in patterns:
            match=re.fullmatch(pattern,body,flags=re.I)
            if not match:
                continue
            groups=match.groupdict()
            rawverb=groups['v'].lower()
            if rawverb in BLOCKED_VERBS:
                continue
            verb=self.lemma(rawverb,'VERB')
            if verb not in self.verbs:
                continue
            subject=self.entity(groups['s'],speaker,doc) if groups.get('s') else None
            obj=self.entity(groups['o'],speaker,doc) if groups.get('o') else None
            if kind!='subject' and subject is None:
                continue
            if kind!='object' and obj is None:
                continue
            candidates.add(v1.Frame(kind,subject,verb,obj,bool(groups.get('n'))))
        return sorted(candidates,key=lambda x:repr(x))

    def dependency(self,doc,speaker):
        """The original direct-dependency policy, excluding punctuation from all counts."""
        tokens=[{'text':t.text,'lemma':t.lemma_,'POS':t.pos_,'dep':t.dep_,'head':t.head.text} for t in doc]
        def reject(reason):
            return v1.Extracted(None,reason,tokens)
        sentences=list(doc.sents)
        if len(sentences)!=1:
            return reject('requires_one_sentence')
        root=sentences[0].root
        kids=[t for t in root.children if not t.is_punct and not t.is_space]
        ts=[t for t in doc if not t.is_punct and not t.is_space]
        if root.pos_!='VERB' and not any(t.dep_=='aux' and t.lemma_.lower()=='do' for t in kids):
            return reject('root_is_not_a_verb')
        if any(t.dep_ in {'nsubjpass','auxpass','agent'} for t in ts):
            return reject('passive_not_supported')
        if any(t.dep_ in {'conj','cc','ccomp','xcomp','advcl','relcl','csubj'} for t in ts):
            return reject('multiple_or_embedded_clause_not_supported')
        if any(t.dep_ not in {'nsubj','dobj','obj','aux','neg','punct'} for t in kids):
            return reject('unsupported_root_modifier')
        subjects=[t for t in kids if t.dep_=='nsubj']
        objects=[t for t in kids if t.dep_ in {'dobj','obj'}]
        if len(subjects)!=1 or len(objects)!=1:
            return reject('requires_one_direct_subject_and_object')
        if any(t.dep_=='aux' and t.lemma_.lower()!='do' for t in kids):
            return reject('only_do_auxiliary_supported')
        neg=[t for t in kids if t.dep_=='neg']
        if len(neg)>1 or any(t.lower_ not in {'not',"n't"} for t in neg):
            return reject('unsupported_negation')
        def entity(token):
            children=[c for c in token.children if not c.is_punct and not c.is_space]
            if token.lower_ in {'who','whom','what'}:
                return '?' if not children else None
            if token.lower_ in {'i','me'}:
                return speaker
            if token.lower_=='you':
                return 'PARTNER' if speaker=='SELF' else 'SELF'
            if token.pos_ not in {'NOUN','PROPN'} or any(c.dep_!='det' or c.lower_!='the' for c in children):
                return None
            return (token.lemma_ or token.text).lower()
        subject,obj=entity(subjects[0]),entity(objects[0])
        if subject is None or obj is None:
            return reject('complex_or_unsupported_entity')
        admitted={root.i,subjects[0].i,objects[0].i}
        admitted.update(t.i for t in kids)
        admitted.update(t.i for e in (subjects[0],objects[0]) for t in e.children)
        if any(t.i not in admitted for t in ts):
            return reject('unaccounted_tokens')
        predicate=(root.lemma_ or root.text).lower()
        if subject=='?' and obj=='?':
            return reject('two_unknown_roles_not_supported')
        if subject=='?':
            value=v1.Frame('subject',None,predicate,obj,bool(neg))
        elif obj=='?':
            value=v1.Frame('object',subject,predicate,None,bool(neg))
        else:
            kind='yesno' if '?' in doc.text or (ts and ts[0].dep_=='aux') else 'fact'
            value=v1.Frame(kind,subject,predicate,obj,bool(neg))
        return v1.Extracted(value,'ok',tokens)

    def __call__(self,text,speaker):
        key=(text,speaker)
        if key in self.cache:
            result,detail=self.cache[key]
            self.last_detail=detail
            return result
        doc=self.nlp(text)
        dep=self.dependency(doc,speaker)
        surfaces=self.surface(text,speaker,doc) if len(list(doc.sents))==1 else []
        detail={'dependency':asdict(dep),'surface_candidates':[asdict(x) for x in surfaces]}
        if len(surfaces)>1:
            result=v1.Extracted(None,'ambiguous_surface_interpretation',dep.tokens)
        elif dep.frame is not None:
            if len(surfaces)==1 and surfaces[0]!=dep.frame:
                result=v1.Extracted(None,'dependency_surface_disagreement',dep.tokens)
            else:
                result=dep
        elif len(surfaces)==1:
            result=v1.Extracted(surfaces[0],'bounded_surface_repair:'+dep.reason,dep.tokens)
        else:
            result=dep
        self.cache[key]=(result,detail)
        self.last_detail=detail
        return result


def execute(events,question,extractor,completeness=False):
    """Inputs contain only text, speaker and source IDs, never gold frames or expected answers."""
    memory=[]
    event_traces=[]
    rejected=[]
    for event in events:
        result=extractor(event['text'],event['speaker'])
        accepted=result.frame is not None and result.frame.kind=='fact'
        if accepted:
            memory.append((result.frame,event['event_id']))
        else:
            rejected.append(event['event_id'])
        event_traces.append({'event_id':event['event_id'],'stored':accepted,'extraction':asdict(result),
                             'repair_detail':extractor.last_detail if isinstance(extractor,RepairedExtractor) else None})
    query=extractor(question['text'],question['speaker'])
    q_ok=query.frame is not None and query.frame.kind in {'yesno','subject','object'}
    raw=v1.answer(memory,query.frame)
    value=raw.value
    if completeness and rejected and raw.value not in {v1.UNKNOWN,v1.CONFLICT}:
        value=v1.UNKNOWN
        reason='full_answer_withheld_due_to_rejected_input'
    else:
        reason=raw.reason
    partial=bool(rejected)
    return {'value':value,'supported_value':raw.value,'evidence_ids':raw.evidence_ids,'reason':reason,
            'query_interpretation':'complete' if q_ok else 'failed',
            'input_coverage':'partial' if partial else 'complete',
            'answer_completeness':('unverified' if partial else 'complete_within_input') if q_ok else 'query_uninterpreted',
            'completeness_policy_enabled':completeness,
            'full_answer_claimed':value!=v1.UNKNOWN,
            'rejected_event_ids':rejected,'events':event_traces,'question':asdict(query)}


def demo():
    original=v1.Extractor(); repaired=RepairedExtractor(original)
    events=[{'event_id':'example:1','speaker':'PARTNER','text':'Nora calls Omar.'},
            {'event_id':'example:2','speaker':'PARTNER','text':'Priya also calls Omar.'}]
    question={'speaker':'PARTNER','text':'Who calls Omar?'}
    for name,(repair,complete) in ARMS.items():
        result=execute(events,question,repaired if repair else original,complete)
        print(json.dumps({'arm':name,**result},indent=2))


if __name__=='__main__':
    demo()
