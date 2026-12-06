# Event-record question answering protocol

November 18, 2026

Test whether explicit event records support useful answers to *when* and *where* questions. The test concerns the information stored in memory and the logic that queries it. The original dialogue text, event records, structured query fields, and expected replies were authored for this diagnostic. The authored records are reference inputs supplied without an independent human adjudication round.

## Inputs

Each independently written dialogue stores its utterances and source IDs. An event has an ID, predicate, participant slots, a short description, and optional episode label. One or more source-linked reports can describe the same event. A report gives the event's status from that account and supplies any available time or place. A time may be a literal phrase or a typed link to another event with an optional offset. An explicit correction can replace named fields in a prior report.

The query module receives the requested slot, the actual-or-planned distinction, and a predicate with participant constraints and an episode label where explicitly requested. It receives no target event ID or expected reply. Both the records and the interpreted queries are supplied as reference inputs. The span comparator reads the original utterances and question using its previous frozen weights.

The 19 dialogues contain 33 questions. They exercise details attached to competing events, repeated occurrences, relative time, planned or conditional events, cancellation, contradictions, corrections, and partial answers. One case asks for a start time inferred from a known end time and duration. One has no relevant event in the supplied context.

## Arms

1. **Full records** run the query module with all annotated fields.
2. **Status removed** runs the same module with every report treated as asserting occurrence. Event identities, temporal edges, source references, and field corrections remain available. The original words can still appear in quoted source material.
3. **Prior span ranker** runs the fitted syntax-and-entity model on the raw dialogue. Its model, threshold, and response generator are frozen. This is a reference for what the existing text pipeline produces on these examples. It does not receive the records or query interpretation.

## Scoring

Before scoring, validate source references, literal evidence spans, relative-time anchors, correction targets, the relation between question forms and requested slots, and the earlier model hashes. Freeze the dialogue fixtures, protocol, code, baseline model, and runtime versions by SHA-256.

An accepted direct reply must express one of the allowed exact phrases and cite the predeclared sources. Case and final punctuation are ignored. Relative phrases are direct answers where the record supports them. A qualified, conflict, disambiguation, or follow-up reply must be non-direct, include case-specific content required by the rubric, and cite the predeclared sources. A generic clarification receives no credit when there is no relevant evidence. A failed direct reply can fail content, provenance, or both.

Report reply coverage, exact direct replies, direct replies that miss the rubric, successful non-direct replies, and total passes. Compare the two record arms to see what the stored status contributes in this test. Interpret the raw comparison descriptively because its inputs differ. The rubric checks selected meanings and sources in an authored diagnostic. Naturalness, extraction accuracy, open-domain quality, and the reliability of any particular source are outside the measured outcome.
