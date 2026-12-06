"""Identity-aware descriptive inquiry outcomes; no partner-as-truth-oracle claim.

Consumes console/replay JSONL with Reply diagnostics. Historical rows lacking
question/binding identities remain unattributable. Optional gold maps question IDs
to independently labeled relation keys; missing labels are never counted correct.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


def norm(value):
    return ' '.join(str(value).casefold().split())


def outcome(rows, index, binding):
    """First attributable later change/support; queries and other subjects do not count."""
    bid = binding.get('binding_id')
    if not bid or not binding.get('subject'):
        return 'unattributable'
    for row in rows[index+1:]:
        ops = row.get('ops') or row.get('replay_ops') or {}
        diagnostics = row.get('diagnostics', [])
        if ops.get('op') == 'retract' and ops.get('target') == bid:
            return 'retracted'
        if any(d.get('event') == 'learning' and d.get('disposition') == 'invalidated'
               and d.get('binding_id') == bid for d in diagnostics):
            return 'interpretation_invalidated'
        if ops.get('op') != 'observe' or ops.get('subject') != binding['subject']:
            continue
        if ops.get('key') != binding['key']:
            continue
        text = row.get('input', row.get('text', row.get('them', '')))
        if norm(ops.get('value', '')) == norm(binding['value']):
            if norm(text) == norm(binding.get('answer_text', '')):
                continue  # a duplicated answer supplies no independent support
            if ops.get('provenance', 'input') != 'input':
                continue
            return 'explicit_reaffirmation'
        if re.search(r"\b(?:misheard|misunderstood|misinterpreted|i meant)\b", text, re.I):
            return 'interpretation_corrected'
        if re.search(r"\b(?:now|changed|moved|used to|no longer)\b", text, re.I):
            return 'factual_change'
        return 'replaced_unclassified'
    return 'unobserved'


def evaluate(rows, gold=None):
    gold = gold or {}
    questions, bindings = {}, []
    counts = Counter()
    for index, row in enumerate(rows):
        text = row.get('input', row.get('text', row.get('them', '')))
        diagnostics = row.get('diagnostics', [])
        question_events = [d for d in diagnostics if d.get('event') == 'question']
        if not question_events and not diagnostics and str(row.get('mercy', row.get('reply', ''))).rstrip().endswith('?'):
            counts['historical_questions_unattributable'] += 1
        for d in diagnostics:
            if d.get('event') == 'question':
                qid = d.get('question_id')
                if not qid:
                    counts['questions_unattributable'] += 1
                    continue
                # Clarification of a question can reuse its identity, but every
                # emitted question is a separate exposure.
                counts['question_exposures'] += 1
                questions.setdefault(qid, {**d, 'row': index})
                suggestion = d.get('suggestion')
                if suggestion:
                    counts['suggestion_exposures'] += 1
                    if qid in gold:
                        counts['labeled_suggestions'] += 1
                        counts['correct_suggestions'] += suggestion['key'] == gold[qid]
                    else:
                        counts['unlabeled_suggestions'] += 1
            elif d.get('event') == 'binding':
                question = questions.get(d.get('question_id'))
                if (question is None or question['row'] >= index or not d.get('binding_id') or
                        not d.get('subject') or question.get('subject') != d['subject']):
                    counts['bindings_unattributable'] += 1
                    continue
                binding = {**d, 'answer_text': text, 'row': index}
                binding['outcome'] = outcome(rows, index, binding)
                bindings.append(binding)
            elif d.get('event') == 'learning' and d.get('disposition') == 'added':
                counts['example_creations'] += 1
            elif d.get('event') == 'fact_observed':
                counts['fact_observations'] += 1
                counts['new_factual_admissions'] += bool(d.get('new_admission'))
    counts['binding_resolutions'] = len(bindings)
    for key in ('question_exposures', 'suggestion_exposures', 'labeled_suggestions',
                'correct_suggestions', 'unlabeled_suggestions', 'example_creations',
                'new_factual_admissions'):
        counts.setdefault(key, 0)
    return {'version': 2, 'turns': len(rows), 'counts': dict(counts),
            'outcomes': dict(Counter(b['outcome'] for b in bindings)), 'bindings': bindings,
            'suggestion_correctness': (counts['correct_suggestions']/counts['labeled_suggestions']
                                       if counts['labeled_suggestions'] else None),
            'warning': 'Descriptive observed outcomes are not independent correctness or causal benefit.'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('input', type=Path)
    parser.add_argument('--gold', type=Path)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.input.read_text(encoding='utf-8').splitlines() if line.strip()]
    gold = json.loads(args.gold.read_text(encoding='utf-8')) if args.gold else None
    print(json.dumps(evaluate(rows, gold), indent=2))


if __name__ == '__main__':
    main()
