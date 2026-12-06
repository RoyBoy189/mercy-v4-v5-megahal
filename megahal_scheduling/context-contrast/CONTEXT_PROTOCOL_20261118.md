# Same-message dialogue context test

November 18, 2026

Run the delivered offline MegaHAL chat on 16 authored pairs, for 32 conversations in total. Replay each raw history in a new conversation. Then send the pair's single fixed target turn to both conversations. The runtime receives only raw messages. No runtime code or weights are fitted or changed for this test.

The scenarios cover topic focus, the action a turn is taking, the difference between a plan and an outcome, and clarification or repair. In several pairs the scheduled facts are identical. The history changes which event the partner is talking about, or which conversational move is appropriate. Other pairs contrast different evidence, such as an expected delivery and a reported completion.

Each fixture defines observable setup checks, an acceptable response kind, case-specific words or phrases, required source turns, and expected memory effects. A nonmutating turn permits no edits to the stored schedule or event records. A permitted edit is scoped to its named field or supply note. A reply cannot earn credit by merely echoing the question or by giving a generic clarification. The script also validates every emitted source ID and every traced source slice.

Score a case only when the setup checks and all target checks pass. Report target-only results and setup failures separately. A pair passes when both of its histories pass. Report pairs with equal stored facts before the target, pairs with different reply text, incorrect state effects, and examples where the reply and state disagree. Phrase and kind checks implement an authored rubric. They are not a substitute for human conversational assessment.

Freeze the fixtures, evaluator, protocol, runtime environment, and delivered runtime hashes before the first scored replay. Preserve failed cases and the first score. A byte-identical replay checks reproducibility. This is an offline diagnostic of the current prototype on short authored histories.
