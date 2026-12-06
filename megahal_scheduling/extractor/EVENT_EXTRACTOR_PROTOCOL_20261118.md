# Learned event extraction protocol

November 18, 2026

This offline experiment supplies raw dialogue to an extractor and interpreted *when* and *where* queries to the event answerer. Targets include explicit source phrases and stance reported by the speaker. Relative anchors, report merging, correction resolution, and raw-question interpretation are outside this extraction slice. The frozen earlier 33-question test is replayed for compatibility.

## Extractor and training

Keep all supplied source turns. Use Mercy's exact-offset units alongside the original utterance and spaCy sentence parse. Use non-auxiliary verb tokens as event trigger candidates and project participants from the existing dependency parser. Enumerate the same bounded one-to-eight-token phrase spans used by the existing ranker. Preserve and check the trigger, selected span, and status-evidence source offsets against the exact utterance. The status trace points to the source sentence.

Fit a balanced L2 logistic model per role on up to 900 event-role cases per role from original QA-SRL training. Use human-authored *when* and *where* questions with strict majority exact-span agreement and at least two annotators. Sample deterministically using case-ID hashes. Include competing event links in the same sentence and up to 36 other phrases per annotated trigger. The voted span and the verb index are training labels. Unlisted sampled phrases supply contrasting examples under the exact-span objective. Tune the role thresholds on 180 original development examples per role plus variants with the voted target spans removed. Maximize the mean of correct exact attachments and correct empty-slot decisions. These deletions are a proxy for missing details.

Learn stance with a class-balanced multiclass logistic model on 252 authored training utterances. Use 84 independently templated development utterances with separate scenario vocabulary. Select a development confidence cutoff of at least 0.33 using +1 for correct resolved predictions, −1 for false occurred predictions, and −0.5 for other resolved errors. Ties prefer lower cutoffs. Pass unresolved status to the record layer as unresolved. A reported time or place can still support a qualified reply.

For decoding, sort candidate edges by margin above their role cutoff. Give each event at most one phrase per role. A chosen span excludes overlapping spans in the same utterance sentence. Maintain separate trigger occurrences and source reports. For the requested basis, prefer compatible occurrences or plans. Preserve competing explicit denials in the reply. The nearest-verb comparison uses the same phrase candidates, weights, thresholds, and stance model, restricting attachment to the nearest governing verb with a token-distance fallback.

## Frozen dialogue test

The 64 questions cover 32 authored pairs. Each pair swaps explicit times or places, changes the event's reported status or the requested basis, or removes the target detail while preserving other context. These examples and stance fixtures are separate from the original human-annotated corpus. Author involvement in both implementation and fixtures limits generalization.

Score five comparisons on identical questions and source text. The frozen span ranker uses only raw dialogue and raw question text. The learned extractor, its nearest-verb comparison, and its status-removed comparison all get the same interpreted query. The status-removed arm treats every extracted report as occurred. The supplied-record arm gives the answerer the reference records and the same interpreted query. Raw-ranker and supplied-record comparisons are descriptive because their inputs differ.

Count exact supported direct replies, direct replies failing the content or source criteria, and non-direct replies that use the required evidence to make progress. A generic clarification gets no credit. Count questions on which each arm emits text. Report both members of each pair, offered gold fields, exact event attachments, participant alignment, stance accuracy, and false occurred predictions. The direct-reply rubric also checks the source turn.

The first-pass screen requires the learned arm to deliver at least eight more total substantive replies than the frozen span ranker, at least as many supported direct replies, and fewer unsupported direct replies. Freeze code, protocol, fixtures, fitted weights, and runtime versions before scoring. Keep the first-pass result even if the screen fails.
