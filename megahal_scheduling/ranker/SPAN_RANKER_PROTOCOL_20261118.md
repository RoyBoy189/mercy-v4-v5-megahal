# Probabilistic answer-span experiment

November 18, 2026

The experiment tests whether a small learned ranker can locate time and place details in existing dialogue. It compares word overlap, lexical logistic regression, and logistic regression with syntactic and named-entity features. All three use the same candidates and reply policy. The runtime uses the frozen non-transformer spaCy English model and linear weights.

## Data

Use the original QA-SRL Bank 2.0 train, development, and test partitions. Include questions beginning with *when* or *where*, written by a human worker, with at least two independent judgments and strict majority agreement on an exact span. Sort by SHA-256 of the source ID, predicate index, and question. Cap each question type at 1,000 training, 180 development, and 240 test positives.

Create a companion missing-slot example by deleting all proposed answer spans for the question, including boundary variants. Keep the pair when at least three tokens remain and no consensus phrase survives verbatim. These missing labels come from the deletion procedure. They can contain artifacts and are an imperfect proxy for naturally missing evidence. Use the corpus partitions and exclude exact repeated context across sampled splits, giving priority to the held-out sets.

The separate dialogue set contains 20 manually authored insertion/deletion pairs and eight probes. The plausible alternative time or place is present in both members of each pair. The probes test conditional, expected, and canceled events, weak or absent context, and event selection across separate utterances. The fixtures and their rubric are frozen before the first scoring run. They are synthetic transfer cases, with author involvement in both implementation and fixture design.

## Candidate and reply comparison

Enumerate every contiguous one-to-eight-token span within each parsed source sentence with nonpunctuation endpoints. Candidate generation receives no gold answer, event index, gold predicate, or label. Keep event IDs and character offsets. Measure candidate recall before judging the ranking.

- **Overlap** uses the fraction of question content words outside the span and a smaller term for nearby words. Ties retain source and span order.
- **Lexical logistic regression** learns from surface overlap, length, position, endpoint words, and simple token shape.
- **Syntax logistic regression** adds dependency attachment, overlap within the candidate's nearest governing verb, phrase boundaries, and named-entity features.

The two learned arms see the same labels. Keep all exact gold candidate spans, the 20 highest-overlap negative candidates, and up to 36 other negatives sampled deterministically per question. Fit L2-regularized logistic regression. Export the coefficients as JSON. Because training samples negatives, candidate logits serve as ranking scores and are not interpreted as calibrated probabilities on dialogue.

Choose one threshold per arm on development data. Maximize the mean of exact direct-answer recall and the fraction of derived missing cases routed away from a direct assertion. Prefer the higher threshold on ties. Above threshold, the system responds with the top source span. Otherwise, it quotes the most relevant source sentence by overlap and asks about the missing detail. A generic clarification stays visible as a failure. Thresholds govern which reply to give. Every case receives text.

## Measures

On each held-out set report gold-span availability, exact top-ranked answers before routing, exact direct replies, wrong direct replies, unsupported direct claims on missing cases, and reply coverage. Dialogue exact match uses the specified answer strings and source event. QA-SRL exact match uses source event and character offsets.

Give reply credit for a correct direct answer when the detail is present. When it is missing, require a follow-up citing the predeclared relevant event. Conditional, expected, and canceled scenarios receive no follow-up credit from the fixed wording, since they need a status-sensitive response. Generic or irrelevant clarifications earn no credit. For the 20 dialogue pairs, report how many pass on both members. This is a reproducible check of reply content and source use. Naturalness and pragmatic utility require human assessment.

The baseline, model features, caps, data selection, routing objective, and dialogue scoring are fixed before scoring. Keep the dialogue cases out of training and threshold selection. Compare held-out dialogue performance with the legacy 43-case work only as separate experiments.
