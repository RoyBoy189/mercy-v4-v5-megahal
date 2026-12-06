"""Current QA policy: evidence diagnostics never impose a blanket UNKNOWN override.

The v1/v2 sources remain frozen experiment artifacts. This module is the current entry
point. It keeps repaired extraction and diagnostic completeness flags, and requires
response selection to choose an available non-abstaining candidate independently of
the reasoner's internal truth status. It does not implement a general dialogue generator.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import importlib.util
import json
import math
from pathlib import Path
import sys

spec=importlib.util.spec_from_file_location('qa_current_dependencies',Path(__file__).with_name('structured_qa_controlled_v2.py'))
prior=importlib.util.module_from_spec(spec);sys.modules[spec.name]=prior;spec.loader.exec_module(prior)
RepairedExtractor=prior.RepairedExtractor


def execute(events,question,extractor=None):
    """Evidence inference only: partial input cannot replace the supported value."""
    extractor=extractor or RepairedExtractor()
    memory=[];traces=[];rejected=[]
    for event in events:
        parsed=extractor(event['text'],event['speaker'])
        stored=parsed.frame is not None and parsed.frame.kind=='fact'
        if stored:
            memory.append((parsed.frame,event['event_id']))
        else:
            rejected.append(event['event_id'])
        traces.append({'event_id':event['event_id'],'stored':stored,'extraction':asdict(parsed)})
    query=extractor(question['text'],question['speaker'])
    interpreted=query.frame is not None and query.frame.kind in {'yesno','subject','object'}
    answer=prior.v1.answer(memory,query.frame)
    partial=bool(rejected)
    return {'value':answer.value,'supported_value':answer.value,'evidence_ids':answer.evidence_ids,
            'reason':answer.reason,'query_interpretation':'complete' if interpreted else 'failed',
            'input_coverage':'partial' if partial else 'complete',
            'answer_completeness':('unverified' if partial else 'complete_within_input') if interpreted else 'query_uninterpreted',
            'completeness_scope':'provided_input','blanket_unknown_override':False,
            'abstention_allowed':False,'response_required':True,
            'rejected_event_ids':rejected,'events':traces,'question':asdict(query)}


def choose_response(candidates,evidence_state):
    """Choose the best supplied response; evidence gaps cannot cancel this choice.

    Candidate scoring/generation is the caller's job. A missing or wholly abstaining
    menu is an explicit generation failure, never a successful UNKNOWN reply.
    """
    del evidence_state  # Diagnostics have no veto over candidate eligibility.
    valid=[]
    for index,candidate in enumerate(candidates):
        text=candidate.get('text','').strip()
        if candidate.get('abstain',False) or candidate.get('kind')=='abstention':
            continue
        if text.casefold() in {'unknown',"i don't know", "i don't know.",'no answer','cannot answer','cannot answer.'}:
            continue
        if not text:
            continue
        score=float(candidate['score'])
        if not math.isfinite(score):
            raise ValueError('Candidate scores must be finite.')
        valid.append((score,-index,dict(candidate,text=text)))
    if not valid:
        raise ValueError('Generation failed: the menu has no non-abstaining response candidate.')
    return max(valid,key=lambda entry:entry[:2])[2]


def canonical_text(value):
    if value=='YES':return 'Yes.'
    if value=='NO':return 'No.'
    if value=='CONFLICT':return 'The supplied statements make opposing claims.'
    if value.startswith('ENT:'):
        labels={'SELF':'the system','PARTNER':'the partner'}
        words=[labels.get(e,e.replace('_',' ')) for e in value[4:].split('+')]
        text=', '.join(words[:-1])+' and '+words[-1] if len(words)>1 else words[0]
        return text[:1].upper()+text[1:]+'.'
    return None


def ask(args):
    events=[]
    for i,raw in enumerate(args.fact or []):
        who,separator,text=raw.partition('=')
        if not separator or who not in {'SELF','PARTNER'}:
            raise ValueError('--fact requires SELF=text or PARTNER=text')
        events.append({'event_id':f'input:{i}','speaker':who,'text':text})
    state=execute(events,{'speaker':args.speaker,'text':args.question})
    menu=[]
    for i,raw in enumerate(args.candidate or []):
        score,separator,text=raw.partition('|')
        if not separator:raise ValueError('--candidate requires score|response text')
        menu.append({'id':f'candidate:{i}','score':float(score),'text':text})
    if not menu:
        text=canonical_text(state['value'])
        if text is not None:menu=[{'id':'structured_answer','text':text,'score':1.0}]
    response=choose_response(menu,state)
    print(json.dumps({'response':response,'evidence':state},indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fact',action='append')
    parser.add_argument('--question',required=True)
    parser.add_argument('--speaker',choices=['SELF','PARTNER'],default='PARTNER')
    parser.add_argument('--candidate',action='append',help='score|response text; supplies a response menu outside bounded structured answers')
    ask(parser.parse_args())


if __name__=='__main__':main()
