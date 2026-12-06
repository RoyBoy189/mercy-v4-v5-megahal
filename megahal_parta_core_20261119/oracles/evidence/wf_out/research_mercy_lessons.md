SUMMARY
I opened the cited sources for every finding. Most survive: the numbers match the result files digit for digit. Four needed correction, and I added four findings.

Corrections:
- **3.6% buildable** covers only the third of human turns where the pool fits worst, not all human replies.
- **56% echo-rule rejection** is from a sample its own result file calls biased upward.
- **400 to 1,600 picks** is a simulation figure; the diagnosis says real picks replayed stay at or below 0.09 up to 1,600 (that lane was not re-checked).
- **"397-line persona"** is the C `megahal.trn`, a different file from the 349-line Ruby personality, so it is not a memory-versus-disk error.

Main addition: the port departs from both the C original and the Ruby reference in two undeclared ways. Its backward walk starts from the seed symbol alone, and its walks have no keyword preference. I reran layer 2 read-only: all 27 unattested 4-grams and all 89 unattested 5-grams span the seed join. So the report's "1.71% recombination" measures that departure, and the earlier message's claim that 5-grams are attested by construction holds for real MegaHAL.

Also added: prereg Amendment 2 says run 1 was "retained", but it was overwritten.

- [verified] (a) Retrieval: frozen-MiniLM meaning match over pool contexts was the only retrieval change that beat its comparison arm; word-level fixes alone did not.
    IMPL: A non-lexical input-to-reply link is the only one with a measured gain here; calling MegaHAL's keyword seeding the same kind of thing as fixes A+B+D is an analogy, not a measurement.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/retrieval_v2_20261109/RESULT_RETRIEVAL_V2.md:7-8,22-29
- [verified] (a) The non-sequitur wall: retrieval finds the right exchange, but the stored reply often ignores its context, and nothing in chat Mercy scores the reply against the partner's turn.
    IMPL: A successor must score the candidate reply itself against the input turn; a Markov walk seeded by one keyword has the same gap in a different form.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_STATUS_20261109.md:52,68; C:/Users/roypo/.claude/projects/c--Users-roypo-OneDrive-Desktop-IdenityExperiments/memory/project_mercy_diagnosis_202
- [verified] (a) The bottleneck for pick teaching was menu supply: about a third of logged five-line menus held a fitting reply, pickers took it when present, and Mercy's said line was no better than a random menu line.
    IMPL: Generating many candidates per turn helps only if some fit; candidate quality should be measured before any learner is attached.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/mercy_diagnosis_20261110/DIAGNOSIS_20261110.md:5,20-21,26,54
- [verified] (a) Learning from picks failed twice in live chat (CHAT-PICK-1 and 2), and both runs were too small to tell.
    IMPL: Any successor that learns from selections needs a power calculation first and should expect hundreds of decisive picks, not 160.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/chat_pick_1_20261108/RESULT_CHAT_PICK_1.md:19-23,36,44,58,69; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_mod
- [verified] (a) Simulation (SIM-PICK-1/2): the take-the-best pick learner recovers a strong planted taste at 400 to 1,600 picks and needs a fixed-order prior for restraint. These are simulation figures and an optimistic bound for live teaching.
    IMPL: Selection feedback is a slow channel and "400 to 1,600 picks" may still be too few on real pickers; most learning should come from every heard turn, with picks as a small correction signal.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/sim_pick_1_20261109/RESULT_SIM_PICK_1.md:42-45,63; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/exper
- [verified] (a) Learning per line cannot work at this scale; learning has to be over shared structure.
    IMPL: An n-gram count model shares statistics across lines by construction, which is a real advantage of the MegaHAL family over whole-line retrieval for learning from few exposures.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_STATUS_20261109_PM.md:41,43
- [verified] (a) The one place pick learning was shown is Mercy Search (SIM-USER-1); later searcher runs did not reproduce a gain. The explanation 'because every reading compared the candidate to the question' is Fable's reading, not a tested result.
    IMPL: Readings for any selector should be relations between candidate and input, and the selector needs a random-feedback control before it is trusted.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_search/RESULT_SIM_USER_1.md:8-13,24; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/FABLE_HANDOFF_20261112.md:20,148,160; C:/Users/roypo/.c
- [verified] (a) Echo: verbatim echo is rejected by readers, but the any-partner-word ban has a large measured cost on a sample that overstates it, and human replies do reuse single words.
    IMPL: If the echo rule is lifted, measure echo at the span level (two or more words) as a receipt; quote the 56% only with its bias caveat.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/fable_research/parroting_20261108/RESULT_NO_ECHO_20261108.md:11-14; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/sup
- [likely] (a) Gemma's picks share a partner word more often than the fixed top line does, so a learner that follows them may drift toward echo. That it is a 'lean toward mirroring' is Fable's reading.
    IMPL: An outside LLM used as teacher writes its own preferences into the learner's weights; this is the main gray zone for a 'no LLM in the internal workings' rule.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/chat_pick_2_20261108/RESULT_CHAT_PICK_2.md:60-66; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_STATUS_20261109
- [verified] (a) Recombination has a measured ceiling on the turns where the pool fits worst: about 3.6% of those human replies are buildable from a pool shape plus conversation words. It is not a figure for all human replies.
    IMPL: A MegaHAL successor is a recombiner, so its content must come from a store of its own; the 3.6% bounds one specific builder (pool shapes plus conversation words) on hard turns, not n-gram recombination over an owned corpus.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/empty_turns/RESULT_EMPTY.md:18-38,61-62; C:/Users/roypo/.claude/projects/c--Users-roypo-OneDrive-Desktop-IdenityExperiment
- [likely] (a) Composition research: retrieve-and-substitute and small-data template induction did poorly in the literature; the only small-sample pick learner above chance used context-by-response terms; frames learned from picks misfire.
    IMPL: Frame-and-fill is the highest-risk layer and should come last; MiniLM similarity cannot be the test for whether a composed line means the right thing.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/fable_research/reports/Composing sentences from quoted sources.md:3,13,19,95,131; https://ar5iv.labs.arxiv.org/html/1711.08493; c:/Users/roypo/OneDri
- [verified] (a) The letter-prior identity report already contains a MegaHAL post-mortem and a successor design: separate what the system says from what is said to it, accumulate and never replace, and expect no fluent generation from small letter models.
    IMPL: The heard/voice split, an accumulate-only raw record and learned keywords are already argued on disk; the proposal can cite this report.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/fable_research/reports/Letter level identity prior logic.md:5,13,45,47,49,59,78; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_202
- [likely] (a) Identity step 1 failed to derive an own voice from Mercy's history; partner-mirror priors flip ownership; an own-line mirror alone created no picks.
    IMPL: There is no Mercy-voice corpus on disk free of LLM or partner text; the voice model's seed has to be an authored or human-written corpus, and that choice is open.
    SRC: C:/Users/roypo/.claude/projects/c--Users-roypo-OneDrive-Desktop-IdenityExperiments/memory/project_letter_prior_identity.md; .../memory/project_ena_reply_selection.md
- [likely] (a) Every interpreted partner signal failed as a learning signal; only literal ones held. A small trained head did not learn from about 100 examples.
    IMPL: The successor's update rule should use literal events (what was heard, what was said, what was explicitly picked) and counts, not inferred labels or trained heads.
    SRC: .../memory/project_assistant_loop.md:35; .../memory/project_mercy_v4_correction_label.md:11; .../memory/project_imagine_think.md:26,45-49,53,69
- [verified] (a) Picker reliability and scope: model pickers are moderately self-consistent, agree with each other about two times in three on five-line menus, and only measure single-turn preference.
    IMPL: Evaluation by LLM picker cannot show coherence over turns, which is where an order-4 model is weakest; the proposal needs a multi-turn measure.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/FABLE_HANDOFF_20261110.md:65,73-74; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/claude_pick_1_20261110/RESULT_CLAUD
- [verified] (a) Direction context: on 2026-11-12 chat Mercy was parked in favour of a searcher; the MegaHAL study started 2026-11-15 as an attribution instrument, not a chat successor, and its report records layers 0 to 3 as PASS.
    IMPL: The proposal should say plainly whether it is a conversational successor or an identity/provenance instrument, because the study on disk is scoped as the second.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/FABLE_HANDOFF_20261112.md:9,13; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PREREG_CORE_20261115.md:3-5; c:/Users/roypo
- [verified] NEW. The port departs from both the C original and the Ruby reference at the seed join: its backward walk starts from the seed symbol alone. The report's '1.71% recombination' is entirely this departure.
    IMPL: In faithful MegaHAL every 5-gram is attested and recombination shows only at 6-grams and longer, as the earlier message said; the proposal should treat the 1.71% as a port artifact and name this as an undeclared deviation needing a dated amendment.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:95-99; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:3
- [verified] NEW. The port's walks have no keyword preference, which both C and Ruby have, and this is also undeclared.
    IMPL: The port's replies carry fewer input keywords than real MegaHAL's would, so any echo or relevance measurement on the port understates stock MegaHAL's keyword pull.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:101-125; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb
- [verified] NEW. A count-based, LLM-free reply-fit score already exists (PAIR-FIT-1, nPMI between context words and reply words over the pool); it separates real from shuffled pairs only weakly and gave no demonstrated gain on picks.
    IMPL: This is the closest on-disk test of Hutchens' own suggestion (keywords learned from question-answer pairs); a successor that relies on co-occurrence counts for relevance should expect a weak signal at this pool size and must show more than 0.60.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_STATUS_20261109_PM.md:12,37-40,47-51,66; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/experiments/pair_fit_1_20261109/RESU
- [likely] NEW. A non-LLM structural learner (ADIOS-style plus count model) was already proposed by Codex on 2026-10-31 and Fable argued against prioritising it; the note also records that a count learner is not forbidden by the MiniLM-only rule.
    IMPL: The proposal is not the first of its kind here; it should answer the earlier objection (a recombiner needs a life to draw from) and the 0.46 malformedness result directly.
    SRC: C:/Users/roypo/.claude/projects/c--Users-roypo-OneDrive-Desktop-IdenityExperiments/memory/project_mercy_theory_track.md:558
- [verified] (b) Rule kept by the thought experiment: no LLM inside; frozen MiniLM is the one pretrained part.
    IMPL: Survives in full. Whether MiniLM, a pretrained transformer encoder, counts as 'LLM involvement' under the single rule is not settled by any quote and decides whether meaning-match retrieval is available.
    SRC: .../memory/feedback_minilm_only_selfteach_first.md:12; .../memory/feedback_mercy_autonomy_tough_love.md:31-34; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_search/RULINGS.md:20; .../memory
- [verified] (b) Rule: no echoes (hard rule since 2026-11-08). Not about LLM leakage; a behavioural rule, so the thought experiment lifts it.
    IMPL: Lifted in letter, but the reason behind it is empirical, so the design should keep echo as a measured receipt and keep heard text out of the voice model.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_search/RULINGS.md:159-167; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/AGENTS.md:30-36; .../memory/feedback_no_echoes.md
- [verified] (b) Rule: no resemblance readings, and fatigue out of learners. Methodological (avoids a mirror loop), not LLM leakage; lifted.
    IMPL: Stock MegaHAL learning its own output is the same loop; if own output is learned, it needs the accumulate-not-replace safeguard and a collapse measurement.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/AGENTS.md:8-10; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_STATUS_20261109.md:60; .../memory/feedback_rulings_20261110.m
- [verified] (b) Rule: no gold, in scoring or in rewards. An epistemic choice, not LLM leakage; lifted.
    IMPL: A language-model successor has a natural gold-free yardstick (bits per character on held-out text), which fits the spirit of this rule even if it is lifted.
    SRC: .../memory/feedback_no_gold_use_probability.md:12,16,30; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_search/RULINGS.md:99-107
- [verified] (b) Rules: no hints, and cues are readings not decisions. About the designer hand-coding the answer, not about LLMs; lifted in letter.
    IMPL: MegaHAL's hand lists (384 banned, 28 auxiliary, 53 swap entries) are hard-coded decisions of the kind Roy has rejected; a successor should learn its keyword weighting from counts.
    SRC: .../memory/feedback_no_hints.md:3,16; .../memory/feedback_alphabet_readings_not_decisions.md:3,17; .../memory/feedback_research_before_doing.md:12; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/M
- [verified] (b) Rules: no gates or filters; always guess; no generic fallback bank. Lessons from v4, not LLM leakage; lifted.
    IMPL: MegaHAL's total coverage satisfies always-guess by construction; the port's D6 (empty model returns no text) and the identical-to-input rejection are the two gate-like points to name.
    SRC: .../memory/feedback_no_firewalls_no_gates.md:11-14; .../memory/feedback_guess_dont_abstain.md:11-12; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_search/RULINGS.md:148-153; c:/Users/roypo/
- [verified] (b) Rules: no human picker; no reaction channel; no none option and no learning from passes. Choices about the teaching signal, not LLM leakage; lifted. The first one forces an LLM into the teacher role.
    IMPL: With these lifted, a human picker or a plain self-supervised objective (predict the next heard turn) becomes available, and either removes the LLM teacher from the loop.
    SRC: .../memory/feedback_no_human_picker.md:11-13; .../memory/feedback_no_reaction_channel.md:11,16; .../memory/feedback_no_none_option_no_pass_learning.md:8; c:/Users/roypo/OneDrive/Desktop/IdenityExperim
- [verified] (b) Rules: no more data; use what it has; learning before beliefs. About data efficiency, not LLM leakage; lifted, with one leakage edge (a training corpus written by an LLM).
    IMPL: A seed corpus is allowed under the thought experiment, but it must be human-written; an LLM-written persona or LLM-voice journal would bring an LLM in through the data.
    SRC: .../memory/feedback_no_more_data.md:11-13; .../memory/feedback_use_what_it_has.md:11; .../memory/feedback_learning_before_beliefs.md:11; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_search
- [verified] (b) Composition rule on record: Mercy may compose, but only through ENA templates with pointers. Provenance discipline, not LLM leakage; lifted.
    IMPL: A Markov generator is a 'free generator' under this ruling, so the proposal depends on it being lifted; a full n-gram ledger is the natural replacement for pointers.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_search/RULINGS.md:46-67
- [verified] (b) Roy's ideas are not rulings unless he says so, and he asked for independent opinions.
    IMPL: The proposal should state its own view and push back where the evidence supports it, quoting Roy verbatim and labelling everything else as recommendation.
    SRC: .../memory/feedback_no_reply_length_reward.md:15; .../memory/feedback_own_opinions.md:11
- [verified] (c) INSIDE: frozen all-MiniLM-L6-v2 is on the live path of chat Mercy's retrieval, in Mercy Search, and on the phone app.
    IMPL: MiniLM is the single pretrained component inside today and carries the only retrieval gain; removing it under a strict reading has a known cost.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_model_v5/src/mercy_v5/encoder.py:1-4; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_STATUS_20261109.md:31-34,50-51; c:/Users/roypo/O
- [verified] (c) INSIDE-adjacent, not LLMs: spaCy in ENA's claim extraction, WordNet in v4 experiments, and human-written pools (EmpatheticDialogues, PersonaChat).
    IMPL: Pretrained statistical parsers and lexical resources are a second boundary question the single rule does not answer.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/MERCY_CURRENT_STATE_20261107.md:175; .../memory/project_mercy_v4_core_intake.md:27; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/FABLE_HANDOFF_
- [verified] (c) The MegaHAL port has no pretrained or LLM component: standard library only, plus Hutchens' hand lists and the Ruby rewrite's default personality.
    IMPL: The port is the only code line on disk that already meets the strictest reading of the single rule.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/MANIFEST.json; c:/Users/roypo/One
- [verified] (c) OUTSIDE as environment: Gemma, DeepSeek, Claude subagents, Freebuff/Codebuff and Nemotron act as partner, simulated user, picker, judge and question writer, and their picks feed learner weights.
    IMPL: The proposal should draw the line explicitly: an LLM as conversation partner is environment, but an LLM whose picks or text update the model's counts is inside the learning loop and needs a ruling or a non-LLM replacement.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/mercy_search/RULINGS.md:12-16,155; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/FABLE_HANDOFF_20261110.md:62,69; c:/Users/roypo/OneDrive/Deskto
- [likely] (c) Earlier lines put LLMs inside and were dropped for it, and existing 'Mercy voice' logs are LLM text.
    IMPL: Corpus choice is a leakage path: training the voice model on v2-era logs or an LLM-authored persona would break the single rule.
    SRC: .../memory/feedback_mercy_autonomy_tough_love.md:32-34; .../memory/project_letter_prior_identity.md
- [likely] (d) I found no rule saying where a MegaHAL proposal goes. The 'fable_research/ only' rule was written for the 2026-10-21 isolated lane; since 11-12 research documents have been saved inside the study's own root folder.
    IMPL: Two defensible homes: a new dated file in megahal_study_20261115/ beside the prereg, or fable_research/reports/; Roy should be asked, and no existing file should be edited either way.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/FABLE_HANDOFF_20261021.md:18; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/fable_research/README.md:1-5; c:/Users/roypo/OneDrive/Desktop/Idenit
- [verified] (d) Frozen-prereg rules: never edit a frozen or hash-pinned file; changes go in a dated amendment beside it; failing runs are kept; a new idea is research plus proposal first; Claude runs no git.
    IMPL: The proposal is a document only: it should not change the port, the prereg or any pinned folder, and each experiment it suggests needs its own prereg and Roy's go.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PREREG_CORE_20261115.md:150-157; .../memory/feedback_research_before_doing.md:15; c:/Users/roypo/OneDrive/Desktop/IdenityExper
- [verified] (d) The MegaHAL prereg and its report disagree with the prereg's own rules: Layer 0 passed on 349 lines against a frozen 351, amendments were written inside the frozen file, the failing runs were overwritten, and Amendment 2 wrongly says run 1 was retained.
    IMPL: A dated amendment is owed for the 351-vs-349 criterion, the 'retained' statement and the two undeclared generator deviations before the port's results are built on.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PREREG_CORE_20261115.md:82-84,168-194; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/REPORT_LAYERS
- [verified] Disagreements between memory notes and disk (corrected list).
    IMPL: Cite result files, not memory-note descriptions; and note that the study's corpus is the Ruby personality, not the C training file earlier reports describe.
    SRC: .../memory/project_retrieval_v2.md:3,20; .../memory/project_chat_pick_1.md:3; .../memory/feedback_no_echoes.md; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/fable_research/research_notes/Letter 

OPEN
DROPPED: 'Fable hand labels (choice census)' as evidence that Claude writes labels. I could not find this phrase in the cited handoffs; the supported part is 'Fable's questions, Fable's judging' (FABLE_HANDOFF_20261112.md:29).
DROPPED: disagreement item 4 as a memory-versus-disk error. The 397-line figure describes the C megahal.trn and the 349-line figure the Ruby default personality; they are different files, so both can be true.
DROPPED: the implication in disagreement item 6 that the earlier assistant message was wrong about 5-grams. For C and Ruby MegaHAL the claim holds; the port's 98.288% comes from its own undeclared seed-join behaviour (all 89 unattested 5-grams span the join).
DROPPED as worded: 'about 3.6% of human replies are buildable'. RESULT_EMPTY.md restricts the table to the third of turns where the pool fits worst, with exact-word matching; kept in corrected form.
Unverified literature numbers: See et al. 2019 bigram reuse 5.10% (paper exists; number not on the page I opened), Wiseman et al. 2018 BLEU 43.78 vs 65.93, Angeli et al. 2010 at 469 examples, Akama et al. 2020 correlation 0.375. All are quoted from on-disk reports, not from the papers.
The C source was checked through a web mirror (pteichman/megahal on GitHub) read by a summarising fetch tool, not on disk. The Ruby reference on disk shows the same two behaviours, so the finding does not rest on the mirror alone.
Is the Ruby default personality (349 lines, 3,618 words) the same text as the C megahal.trn (397 lines, 3,694 words)? The prereg calls the Ruby file 'the 1998 Loebner personality'; nobody has compared the two.
Does frozen MiniLM count as 'LLM involvement' under the single rule? No quote from Roy settles it; it decides whether the only measured retrieval gain (116 vs 83) is available to a successor.
Is an outside LLM whose picks update the model's counts 'involved in the internal workings'? Gemma's picks share a partner word 37/160 against 25/160 for the fixed top.
Is the proposal for a conversational successor or for the identity/attribution instrument the prereg describes? The 'three-experiment plan' the prereg refers to is not in the study folder, and no file in C:/Users/roypo/.claude/plans/ mentions MegaHAL.
Which corpus seeds the voice model? The report says the corpus question 'is still open'; memory notes say existing Mercy-voice logs are LLM text.
Where should the proposal be saved: megahal_study_20261115/ or fable_research/reports/? I found no rule covering this study.
Has Roy answered the no-echo question the previous message put to him for this study? Nothing on disk records an answer.
Should the port be changed to match C/Ruby at the seed join and in keyword-preferring walks, or should the two differences be declared as deviations D8 and D9? Either way it needs a dated amendment and Roy's go; the layer 2 diagnostics change if it is fixed.
Not opened by me: RESULT_SIM_USER_2.md, the FORMULAS analyses, STAGE_B_REPORT.md, the identity step 1 report, the Codex NON_LLM_CONVERSATION_ARCHITECTURES note (outside the repo), and the full 207 KB theory-track note beyond lines 368 and 558. Claims resting only on those are marked 'likely'.