SUMMARY
I built a pure-Python MegaHAL-style probe and ran it on two stand-in corpora from the repo (both LLM-written text, not human chat): 5 orders x 4 sizes x 500 replies, fixed seed, reruns byte-identical.

- **Attestation:** exactly 1.0 for every n <= order+1 (1,867,507 n-grams, 0 unattested). The first n below 1.0 is always order+2, so at order 4 recombination shows only from 6-grams.
- **Replay at the study's scale:** at ~350 lines and order 4, 47% of replies are verbatim training lines on the persona corpus (37-47% over four resamples) and 27% on the paraphrase corpus. Mean switch points are 0.57 and 0.73.
- **Order parity:** odd orders add only separator context. Orders 2-3 copy 1-5% at 350 lines; orders 4-5 copy 27-60%.
- **PPM back-off:** cuts copying to 6-7% at 350 lines and order 4, at the cost of 5-gram attestation falling to 0.72. Adjacent pairs stay 100% attested only if back-off stops at depth 1.
- **Study port:** its backward walk starts from the seed alone (`generate.py:96-97`). My probe with that change reproduces the report's sub-1.0 4- and 5-gram rates, so its "1.71% recombination" is probably a seed-junction artifact. I did not run the study's code.

Script: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/megahal_probe.py

- [verified] Corpus and method used. No human conversational corpus was found under mercy_search or mercy_model_v4 in the time allowed, so two repo files of short LLM-written lines served as stand-ins (text field only, de-duplicated, shuffled with seed 20261115, nested training prefixes, last 500 lines held out as inputs for seeding). No synthetic corpus was generated. The study folder was not used as data and its code was not imported.
    IMPL: Every number below is for templated or persona-style LLM text; it should be re-measured on the real corpus before being used as a design constant.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/megahal_probe.py ; extract_corpus.py ; res_cloud.json ; res_paraphrase.json (sam
- [verified] Settled: with deepest-context sampling and a C-style backward re-seed (backward context = first order+1 symbols of the forward reply), n-gram attestation is exactly 1.0 for every n <= order+1, and the first n that falls below 1.0 is always order+2.
    IMPL: Any recombination diagnostic or ledger must work at n >= order+2 or on switch points; attestation at n <= order+1 is a join-bug test, not a measure of novelty.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_*.json (totals printed by the last check run)
- [verified] Table 1a - n-gram attestation, copying and switch points, deepest-context variant, cloud (persona-line) corpus.
    IMPL: At order 4 a reply on a few hundred lines is one or two training fragments glued once, so sub-line recombination is a minority event the successor has to create deliberately.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_cloud.json
- [verified] Table 1b - same measurements, deepest-context variant, paraphrase corpus (templated, small vocabulary, the favourable case for recombination).
    IMPL: Even with 5000 near-duplicate lines and a 624-word vocabulary, an order-4 reply averages under one switch point, so more data of the same kind does not turn the stock generator into a composer.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_paraphrase.json
- [verified] At the study's scale (about 350 lines, order 4) a stock deepest-context generator mostly replays: roughly half of replies on the persona corpus and a quarter on the paraphrase corpus are verbatim training lines, and the total sampling freedom per reply is only a few bits.
    IMPL: With about 4 bits of freedom per reply, picking among K candidates is close to picking among stored lines, so a successor should budget where choice enters (seed, switch points) rather than rely on the order-4 walk to supply it.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_cloud.json, res_paraphrase.json, res_cloud_seed1-3.json, res_para_seed1-3.js
- [verified] Table 2 - share of trained forward contexts with more than one continuation, by depth (END counts as a continuation). Branching thins quickly with depth and is concentrated in frequent contexts.
    IMPL: At 350 lines only 7-12% of depth-4 contexts offer any choice, so the usable branch points are few enough to enumerate and record explicitly.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_cloud.json, res_paraphrase.json (branching_forward, branching_backward)
- [verified] Surprise: because symbols alternate word / separator, odd orders add only separator context. Word choice sees 0 prior words at order 1, 1 word at orders 2-3 and 2 words at orders 4-5, which produces a cliff in replay between order 3 and order 4. Separator-level n-gram rates also overstate coherence.
    IMPL: A successor should condition word choice and punctuation choice separately and state its order in words, since the single mixed symbol order hides a jump from one word of context to two.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_cloud.json, res_paraphrase.json (word_ngram_attestation, attestation_word_in
- [verified] Table 3 - PPM-style stochastic back-off variant (escape probability = distinct / (count + distinct), no exclusion, never below depth 1). It trades replay for joins: verbatim copying drops several-fold, switch points roughly double to quadruple, and attestation is no longer 1.0 beyond pairs.
    IMPL: Back-off is a working dial for how often the generator switches source, but in its plain form it spends the dial blindly, so a successor should control where switches happen rather than escape at random.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_cloud.json, res_paraphrase.json (variants.ppm)
- [verified] The layer-2 invariant (every adjacent pair attested) survives back-off only if back-off stops at depth 1. Letting it reach the unigram level breaks pair attestation.
    IMPL: A provenance ledger can keep a hard 'every join is attested at depth >= 1' guarantee while still allowing variable-depth joins.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_cloud.json, res_paraphrase.json (variants.ppm, variants.ppm0)
- [unverified] Selecting the max-surprise reply among 10 candidates barely changes replay on the persona corpus and reduces it modestly on the paraphrase corpus. The scorer is my reconstruction of C's evaluate_reply from memory, so treat this as indicative only.
    IMPL: Keyword-surprise selection chooses among walks that are already mostly replays, so it cannot be the mechanism that produces composition.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_cloud.json, res_paraphrase.json (variants.k10); megahal_probe.py surprise()
- [likely] The study's port starts the backward walk from the seed alone, not from the first order+1 symbols of the forward reply. This matches neither the C behaviour as I remember it (C source not on disk) nor the Ruby rewrite on disk, and it is not among the declared deviations D1-D7. My probe with that one change reproduces the pattern in the study's report, so the report's '1.71% recombination' at the 5-gram level is probably a seed-junction artifact. I read the study's code but did not run it.
    IMPL: The seed junction is the one place a MegaHAL-style reply joins two independently grown halves, so a successor should make that join an explicit, recorded and scored operation rather than an accident of how the backward context is initialised.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:96 ; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:325
- [likely] The study's port applies the short-line rule after adding two END sentinels, so it learns lines the declared rule D4 says to skip. Read from the code, not executed.
    IMPL: On a conversational corpus of short turns the short-line rule decides how much is learned at all, so the successor needs an explicit, tested policy for short lines.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/model.py:80 ; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PREREG_CORE_20261115.md:46
- [verified] The headline numbers are robust to the probe's own choices: preserving case, applying C's terminal-punctuation rule, and seeding uniformly instead of by keyword each move the order-4 copy share by a few points only.
    IMPL: Replay at small corpus size is a property of the order-4 deepest-context walk itself, not of segmentation or seeding details, so those details are free to be chosen for other reasons.
    SRC: C:/Users/roypo/AppData/Local/Temp/claude/7781c27d8059ffa3/c14a4036-0e92-435e-a738-995438b52a45/scratchpad/megahal_probe/res_cloud_case.json, res_cloud_cterm.json, res_cloud_uniform.json, res_para_unif

OPEN
What does the C backward re-seed actually do? I implemented it from memory (context = reply[min(size-1, order)] down to reply[0]); the C source is not on disk, so this needs checking against megahal.c before the study's generate.py is called a deviation.
Does the study's own port reach exactly 1.0 at 4- and 5-grams once its backward walk is re-seeded from the forward part? I did not run the study's code; the junction explanation rests on reading generate.py and on my stand-in corpora.
How do these numbers look on real human conversation and on the 349-line personality itself? Both stand-ins are LLM-written (one templated paraphrases, one persona lines); the personality was deliberately not used because of the frozen prereg.
Is replaying a stored line a defect or acceptable for this project? At 350 lines and order 4, 27-47% of replies are whole training lines, which is retrieval by another route; the proposal has to say which it wants.
Does C's keyword preference inside the walk (omitted here) change switch points or copy rate? It cannot change attestation, since it still picks among attested continuations.
Would back-off steered to chosen positions (for example only at word-choice steps, or only where the alternative continuation is supported by the input) keep coherence better than the random PPM escape measured here? Only the random version was run.
The K=10 surprise scorer was written from memory of evaluate_reply; the on-disk Ruby scorer differs (single context, length normalised on utterance length). Which one should a successor be compared against?