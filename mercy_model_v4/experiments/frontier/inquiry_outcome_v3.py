"""Exposure-aware inquiry receipts; replayed answers are not new confirmations.

Version 2 describes what executed. Version 3 retains those counts separately and
labels whether a binding answered the question actually present in the source log.
Even exact wording matches do not turn non-adaptive replay into causal evidence.
"""
from __future__ import annotations
import argparse
import json
from collections import Counter
from pathlib import Path
from experiments.frontier.inquiry_outcome_v2 import evaluate as mechanisms, norm

MODES = ('recorded_dialogue', 'scripted_fixture', 'archived_replay')


def evaluate(rows, *, mode, gold=None):
    if mode not in MODES:
        raise ValueError('explicit recorded_dialogue, scripted_fixture or archived_replay mode required')
    raw = mechanisms(rows, gold)
    questions = {}
    for index, row in enumerate(rows):
        for event in row.get('diagnostics', []):
            if event.get('event') == 'question' and event.get('question_id'):
                questions.setdefault(event['question_id'], []).append((index, row))
    bindings = []
    example_ids = set()
    creation_counts = Counter()
    for binding in raw['bindings']:
        question = next(row for index, row in reversed(questions[binding['question_id']])
                        if index < binding['row'])
        if mode == 'archived_replay':
            replay_text = question.get('reply')
            original_text = question.get('historical_reply')
            if not replay_text or not original_text:
                exposure = 'unknown'
            elif norm(replay_text) == norm(original_text):
                exposure = 'wording_matched_replay'
            else:
                exposure = 'counterfactual_question'
        else:
            exposure = mode
        result = {**binding, 'exposure': exposure}
        bindings.append(result)
        # The creation event and the binding must occur on the same logged turn.
        for event in rows[binding['row']].get('diagnostics', []):
            eid = event.get('example_id')
            if event.get('event') == 'learning' and event.get('disposition') == 'added' and eid and eid not in example_ids:
                example_ids.add(eid)
                creation_counts[exposure] += 1
    return {'version': 3, 'mode': mode, 'turns': len(rows),
            'mechanism_counts': raw['counts'],
            'binding_exposure': dict(Counter(b['exposure'] for b in bindings)),
            'example_creation_exposure': dict(creation_counts), 'bindings': bindings,
            'suggestion_correctness': raw['suggestion_correctness'],
            'warning': ('Exposure categories are not correctness labels. Wording-matched replay is '
                        'still non-adaptive. Scripted fixtures establish mechanisms, not conversational benefit. '
                        'Records without binding IDs cannot establish an attributable learning opportunity.')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('--mode', choices=MODES, required=True)
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.input.read_text(encoding='utf-8').splitlines() if line.strip()]
    print(json.dumps(evaluate(rows, mode=args.mode), indent=2))


if __name__ == '__main__':
    main()
