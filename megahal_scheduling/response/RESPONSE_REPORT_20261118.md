# MegaHAL response-generation experiment

November 18, 2026 · Offline prototype

The rule-based generator produced a reply on **43/43** new synthetic cases. **33/43** met the predeclared rubric, versus **8/43** for the current bounded renderer with its default menu. The generator reused the same frozen parser and reasoner. Runtime and scoring used deterministic rules and the existing spaCy parser, with no LLM component or LLM judge.

## First-pass results

| Scenario | Cases | Current renderer passed | Generator passed |
| --- | ---: | ---: | ---: |
| Direct answer | 8 | 7 | 8 |
| Conflicting assertions | 6 | 0 | 6 |
| Related evidence with a missing answer | 8 | 0 | 7 |
| Source statement rejected by the extractor | 8 | 1 | 8 |
| Questions outside the supported frame types | 7 | 0 | 4 |
| No relevant evidence or general dialogue opening | 6 | 0 | 0 |
| **Total** | **43** | **8** | **33** |

The existing renderer emitted 21 replies. Its bare conflict message did not meet the requirement to show the statements on each side. Six of its categorical answers in the rejected-source family missed the relevant qualifier or competing account required by the rubric.

The generator emitted nine direct answers, six conflict replies, six replies quoting both accepted and rejected context, 14 follow-up attempts with quoted evidence, and eight generic clarifications. All 35 replies with factual or quoted material passed the specified source checks. Two of those 35 still failed the overall rubric because the source already contained the requested detail.

## What the generator did

- **Direct answer.** “Who sorts the tiles?” yielded “Nadia and Omar.” For “Who paints the gate?” a partner's first-person statement yielded “You.”
- **Conflict.** “Who carries the trunk?” surfaced the positive and negative statements about the porter as well as the uncontested statement about the apprentice. The original evidence result still records the conflict.
- **Partial evidence.** “Who restores the bust?” yielded “You said, ‘The curator inspects the bust.’ Could you confirm whether the answer includes the curator?” This proposes a specific person to check while preserving the distinction between inspection and restoration.
- **Rejected context.** “Who approves the request?” surfaced the statement that the supervisor approves it alongside the statement that the intern *might* approve it. The reply preserved the modal qualification by quoting the source. The extractor still rejected that second statement.

Relevant rejected sources are identified by lexical anchors. They can enter the reply as attributed quotations and remain rejected in structured memory. The policy keeps both the generated reply and the reasoner's original evidence diagnostics. The implementation selects its own generated candidate through the existing selection API.

## Failures and interpretation

Eight generic clarifications contributed no case-specific evidence and received no credit. That includes the two general dialogue openings, which were included to probe the edge of this QA experiment. The other two misses were answerable questions about time and place. One reply quoted “yesterday” and then asked for a date or time. The other quoted “in the chapel” and then asked for a location. The current generator still needs to extract those answer slots.

The rubric credited exact attributed quotation in six cases where the extractor dropped relevant context. Those passes measure whether the evidence reached the reply. Naturalness, an explanation of how the claims relate, and a general no-echo policy remain unevaluated. Some follow-ups expose the underlying template, such as referring to an action by its bare verb.

This is a small synthetic comparison authored by the implementer. Fixtures, expected reply kinds, categorical answers, required quotations, relevant source IDs, and focus phrases were fixed before the first scoring run. The scorer checks those fields and quotation attribution. The results apply to this case mixture and rubric. Quality on natural dialogue remains unmeasured.

The historical 200-case no-blanket regression reproduced its recorded JSON byte for byte in a staged copy. All original checks passed, including preservation of evidence IDs and completeness markers. The historical full-answer result remains **184/200**, with 16 wrong non-`UNKNOWN` answers. The 43-case experiment was then rerun from its freeze and reproduced its own trace byte for byte. The two replay checks are separate from the first-pass comparison.

## Run the prototype

Extract the ZIP. Run from the extracted directory using the earlier study's Python 3.12.10 environment, with spaCy 3.8.18 and `en_core_web_sm` 3.8.0.

~~~powershell
$qaPython = 'C:\Users\roypo\Documents\Codex\2026-11-15\megahal-study-20261115-proposal-detailed-logic\work\spacy-env\Scripts\python.exe'

& $qaPython '.\structured_qa_response.py' `
  --fact 'PARTNER=The mechanic inspected the bicycle.' `
  --question 'Who repaired the bicycle?'

& $qaPython '.\evaluate_response.py' --out '.\reproduced-results.json'
~~~

The Python entry point is `respond(events, question, extractor=None)`. Each event has `event_id`, `speaker`, and `text`. The question has `speaker` and `text`. It returns `response` and `evidence`. The included CLI treats the question as a message from `PARTNER`.

The package includes the generator, the historical parser and reasoner modules it imports, the fixtures and rubric, the scorer, the freeze manifest, and the full per-case traces from both arms.
