SUMMARY
I re-downloaded the C source (VERSION file says 9.1.1), its lists, training file and paper, re-read the Ruby files, prereg, report and port, and re-ran the port from a scratch copy with my own script. All 39 findings survive; five needed wording corrections and one stays "likely" (R6, read but not executed). No finding was dropped whole; three sub-claims were.

- **Claim (a):** holds for C 9.1.1, not for the port. My run reproduces 4-gram 5373/5400 and 5-gram 5111/5200, with all 27 and 89 misses straddling the seed. With a C-style junction, 4- and 5-grams are 5304/5304 and 5104/5104, and 6-grams 4788/4904.
- **Claim (b):** confirmed. Prereg says 351/351, manifest and report say 349, no amendment covers it.
- **Corrections:**
  - A20: "favoured" is unsupported.
  - A21: the final-separator overwrite is conditional.
  - P2: the junction deviates from the C code; the paper is silent on it.
  - P2: the report's trigram sentence is hedged, not contradicted.
  - P3: threshold gap stated exactly.
- **Added:** N1, all-caps input loses nearly all keywords in the port (136 of 200 inputs with none); N2, C's no-keyword seed is uniform over symbol types.

My scripts are in C:\Users\roypo\AppData\Local\Temp\claude\7781c27d8059ffa3\c14a4036-0e92-435e-a738-995438b52a45\scratchpad\verify_mistakes\scripts. Nothing in the repo was changed.

- [verified] A1. In C 9.1.1 the partner's line is learned into the one model MegaHAL speaks from BEFORE the reply is generated. The paper lists learning as the last step, so paper and code disagree.
    IMPL: A successor needs separate stores for what was heard and what it speaks from, with an explicit, logged rule for when anything crosses between them.
    SRC: https://raw.githubusercontent.com/pteichman/megahal/master/megahal.c lines 474-477; https://raw.githubusercontent.com/pteichman/megahal/master/docs/paper.txt lines 189-200
- [verified] A2. MegaHAL never learns its own output. The only write path is learn(), called on the training file and on user input only.
    IMPL: Its voice is entirely other people's text; a successor that wants an own voice must decide deliberately whether and how its own utterances are recorded.
    SRC: megahal.c:476, 498, 1846 and main.c:177-191 in https://github.com/pteichman/megahal
- [verified] A3. There is no forgetting, decay or pruning. Counts only rise, and they silently stop at 65,535.
    IMPL: One early or abusive partner permanently shapes the model; a successor needs per-source, time-stamped counts so influence can be weighed, aged or retracted.
    SRC: megahal.c:1569-1572 (same mirror)
- [verified] A4. Short-line drop: any input with no more symbols than the order is discarded whole. At order 4 or 5 that is every utterance of two words or fewer.
    IMPL: The most common conversational turns (yes, no, thanks, hello there) teach nothing, so the learning unit should not be gated by n-gram order.
    SRC: megahal.c:1765, 2041-2115, 2124-2163 (same mirror); script C:\Users\roypo\AppData\Local\Temp\claude\7781c27d8059ffa3\c14a4036-0e92-435e-a738-995438b52a45\scratchpad\verify_mistakes\scripts\ctok.py
- [verified] A5. The order is a compiled-in constant with no run-time option, and the sources disagree on it: paper 4, C 9.1.1 default 5, C header comment 'third-order', Ruby 2 over words only.
    IMPL: Order was a hand-tuned constant the author kept changing; a successor should use variable-length context with a principled mixing rule instead of one fixed n.
    SRC: docs/paper.txt:145; megahal.c:33, 219, 2022; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:210-214
- [verified] A6. Learning stores raw counts at every depth from 1 to order+1, and generation uses no smoothing, discounting or interpolation. Nothing unseen ever gets probability mass in generation. (The only place orders are mixed is the scorer's mean over depths, A10.)
    IMPL: Generalisation beyond verbatim spans needs an added mechanism (classes, skip contexts or interpolated back-off); the stock model has none.
    SRC: megahal.c:1517-1530, 2614-2658 (same mirror)
- [verified] A7. babble always samples from the single deepest context that exists (up to `order` symbols). Lower orders are used only for the first few symbols after the seed.
    IMPL: Because the deepest context always exists once the walk is under way, back-off never fires and the generator can only stitch overlapping verbatim spans.
    SRC: megahal.c:2606-2628 (same mirror)
- [verified] A8 and CLAIM (a). In the C algorithm every n-gram of a reply with n <= order+1 is attested in training by construction, including across the forward/backward junction (so 6-grams at the 9.1.1 default order 5, 5-grams at the paper's order 4). With order 4, 3-, 4- and 5-gram attestation is 1.0 and recombination first appears at 6-grams. This is NOT true of the port as built.
    IMPL: A faithful MegaHAL recombines only at order+2 and above, so any recombination measure must sit at 6-grams for order 4, and the port's junction must be either fixed or declared as a deviation.
    SRC: megahal.c:2424-2431 (same mirror); c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:95-99; script C:\Users\roypo\AppData\Local\Temp\claude\7781c27d8059ffa3
- [verified] A9. evaluate_reply dereferences a trie lookup with no NULL check, although find_symbol can return NULL. It is safe only because of the attestation invariant in A8. That the author relied on the invariant is my inference, not something the source states.
    IMPL: The scorer cannot evaluate any text the generator did not itself produce, so it cannot be reused to score partner lines or outside candidates without rewriting.
    SRC: megahal.c:1585-1598, 2506-2511 (same mirror)
- [verified] A10. The exact surprise formula: for each reply symbol that is a keyword, take the arithmetic mean of count/usage over context depths 0 to order-1 (unigram included, the full-order context excluded), add -ln of that mean, do the same against the backward tree, then normalise by keyword-hit count in two hard steps.
    IMPL: The score is an unnormalised ranking heuristic with discontinuities at 4 and 8 keyword tokens; a successor should use one proper per-symbol probability and a continuous length term.
    SRC: megahal.c:2484-2549 (same mirror)
- [verified] A11. Selection maximises improbability of the keywords and scores nothing else. No term measures coherence, relevance to the input, or fit to the previous turn, and the paper itself says the output is mostly gibberish.
    IMPL: The selector is the weakest organ: a successor should choose candidates by a measure tied to the exchange, not by rarity of keyword placement.
    SRC: docs/paper.txt:182-187, 259-263 (same mirror); https://aclanthology.org/W98-1233/
- [verified] A12. When the input yields no keyword, selection is vacuous: every candidate scores 0.0, the first dissimilar one beats the initial -1.0 and is never replaced.
    IMPL: For unknown or short inputs the reply is one unconditioned random walk, so a successor needs a non-keyword route from input to reply.
    SRC: megahal.c:2224-2235, 2502, 2526 (same mirror)
- [verified] A13. The candidate loop is bounded by the wall clock at one-second resolution, so the number of candidates depends on CPU speed, machine load and where in the second the call began. The dependence is read from the code, not measured.
    IMPL: Behaviour is not reproducible and changes with hardware; candidate count must be a recorded parameter (the prereg's D2 already does this).
    SRC: megahal.c:134, 2226-2237 (same mirror)
- [verified] A14. The only link from input to reply is a bag of keywords. Word order, question versus statement, and everything that is not a keyword are discarded.
    IMPL: A successor needs a representation of the incoming line as a whole (or of the pair of lines), not a word set.
    SRC: megahal.c:2205-2237, 2273-2312 (same mirror)
- [verified] A15. Keyword choice rests on three hand-made English lists: 384 banned words, 28 auxiliary words and a swap table of 25 pairs. The author says in the Ruby source that this should have been learned.
    IMPL: Which input words matter should be estimated from statistics the system already holds (for example how strongly a word in one line predicts words in the next), not from a fixed stop list.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/keyword.rb:2-5; megahal.ban, megahal.aux, megahal.swp in https://github.com/pteichman/megahal
- [verified] A16. The swap table flips I/YOU, MY/YOUR and so on at keyword time. Reading it as a hand-coded substitute for a speaker model is an interpretation; the facts are the table and the absence of any speaker field (A17).
    IMPL: Storing speaker with every observation would make perspective reversal fall out of the data and remove the English-only table.
    SRC: megahal.swp in https://github.com/pteichman/megahal; docs/paper.txt:167-171
- [verified] A17. No notion of speaker or self exists in the data structures. The training file and every partner's lines go through the same learn() into the same two tries, and nodes carry no provenance.
    IMPL: A ledger of who contributed each count is impossible in the stock design and has to be built into the store from the start.
    SRC: megahal.c:192-206 (same mirror)
- [verified] A18. Context is single-turn. The generation context is wiped at the start of every reply and keywords come from the current input only; nothing but the raw counts carries from one turn to the next.
    IMPL: It cannot answer its own question or follow a thread; a successor needs at least its own previous line and the partner's previous line as conditioning.
    SRC: megahal.c:2374-2378, 2280-2282 (same mirror)
- [verified] A19. There is no learning from outcome. Nothing the partner does after a reply changes anything except by being learned as more text.
    IMPL: A successor needs a write path from 'what happened next' back to the choice that was made, which the stock design lacks entirely.
    SRC: megahal.c:1517-1575, 1756-1806, 2189-2715 (same mirror)
- [verified] A20. Echo is blocked only when the reply is identical to the input symbol for symbol. Since C learns the input first and seeds from its keywords, near-verbatim replay of the partner's own sentence is possible and not blocked. CORRECTED: the first agent wrote 'allowed and favoured'; I found no evidence that it is favoured (a just-learned sentence has high probability in its own deep contexts, which lowers surprise).
    IMPL: Echo control has to be structural (what the voice store may contain), not an exact-match filter on the output.
    SRC: megahal.c:2254-2262, 474-477 (same mirror)
- [verified] A21. Input is altered on the way in: everything is uppercased; a final separator that does not end in '!', '.' or '?' is overwritten with '.', and a '.' is appended when the line ends in a word; output is re-cased by rule so mid-sentence 'I' and proper names come out lower case. babble also takes any eligible keyword it passes during its scan, regardless of that keyword's count. CORRECTED: the first agent said the final separator is always overwritten; it is conditional.
    IMPL: Lossless intake (which the port already has) is a precondition for attribution, and keyword steering should be a weighted preference, not a forced grab.
    SRC: megahal.c:472, 2091-2112, 942-956, 2637-2655 (same mirror)
- [verified] A22. Memory grows without bound and has silent limits. Each learned symbol can add a node at every depth up to order+1 in each of two tries, with a realloc per new node; symbol ids are 16-bit with no overflow check; word length is stored in one byte; the brain is written to disk only on QUIT, SAVE or cleanup. Three canned English strings are the fallback. The overflow behaviour is read from the types, not triggered.
    IMPL: A successor needs a bounded store with an explicit eviction or consolidation rule, and a status flag in place of canned text (the prereg's D6 already does the latter).
    SRC: megahal.c:141, 175-184, 1057-1132, 1640-1671, 567-573, 613-615, 2213, 2578, 2589 (same mirror)
- [verified] R1 (Ruby change). The single alternating word/non-word model was split into five Sooth predictors: seed, fore and back over upper-cased words only, plus separate case and punctuation models.
    IMPL: The author judged that mixing separators and case into the content model wasted context; a successor should model content, casing and punctuation as separate channels.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:13-17, 239-242
- [verified] R2 (Ruby change). Order dropped to 2 over words, and the short-line drop was removed: any non-empty line is learned. Lines over 1,024 characters are dropped instead.
    IMPL: The author himself removed the order-gated drop, which supports treating A4 as a mistake and not as a feature to replicate.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:184, 214, 266-268
- [verified] R3 (Ruby change). Learning moved to after the reply and gained an off switch.
    IMPL: The author treated learn-before-reply and always-on learning as defects; a successor should make the learning moment and its switch explicit.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:102-103; https://raw.githubusercontent.com/kranzky/megahal/master/README.md line 72
- [verified] R4 (Ruby change). The wall-clock loop became a fixed ten candidates: nine keyword-seeded and one with no keywords.
    IMPL: A fixed, small candidate count is the author's own correction and supports the prereg's D2.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:89-90
- [verified] R5 (Ruby change). Scoring became single-order surprise in bits from each directional model at keyword positions, normalised by utterance length instead of keyword-hit count. The mean over orders is gone.
    IMPL: Even the author dropped the mean-over-orders estimator, so nothing obliges a successor to keep C's formula; the two step thresholds survived and remain arbitrary.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:386-420; https://raw.githubusercontent.com/kranzky/sooth/master/ext/sooth_native/sooth_predictor.c lin
- [likely] R6 (Ruby change). A new seed model picks a word seen next to the keyword, so both walks start from a full two-word context. The neighbour choice passes the full count as the limit with no rand; in the Sooth master source that returns the last statistic in event-id order, so it looks deterministic. Read from both sources, not executed, and I did not confirm that the gem version MegaHAL depends on matches Sooth master.
    IMPL: The Ruby rewrite is not a clean reference for seeding; any port of that part should test this path before trusting it.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:306-319, 353; https://raw.githubusercontent.com/kranzky/sooth/master/ext/sooth_native/sooth_predictor.
- [verified] R7 (Ruby change). Keyword steering during the walk became ten re-rolls that stop on a keyword, and the auxiliary rule survives only in seed choice. The swap table grew from 25 one-way pairs to 39 pairs applied in both directions (53 keys).
    IMPL: The author kept patching the hand lists and never replaced them, which marks keyword selection as the part most in need of a learned replacement.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:336, 343-367; fixtures/raw/keyword.rb:26-67; megahal.swp (C mirror); fixtures/MANIFEST.json:5-6
- [verified] R8 (Ruby change). The canned sentences were replaced by a caller-supplied error string, and segmentation gained apostrophe/hyphen joining and character-level splitting for languages without spaces. What did NOT change: one shared store, no speaker, no turn memory, no own-output learning, no forgetting, no outcome learning.
    IMPL: Twenty years on the author fixed plumbing but left every structural limit in A17-A19 in place, so those are the open ground for a successor.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb:77, 103, 174, 288-295, 506-509
- [verified] CLAIM (b) and P1. Confirmed. The prereg requires 351/351 personality lines; the manifest records 349; the report passes layer 0 on 349/349; neither amendment mentions the count. 351 is the raw .rb file's line count including the header and EOP lines. The C training file also has exactly 349 usable lines, identical to the Ruby personality.
    IMPL: Layer 0's PASS does not meet the frozen criterion as written and needs a dated amendment stating 349.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PREREG_CORE_20261115.md:82-84, 168-194; fixtures/MANIFEST.json:13; REPORT_LAYERS_0_3.md:9; megahal.trn in https://github.com/p
- [verified] P2. The port's backward walk starts from the seed alone, while C 9.1.1 rebuilds the backward context from the forward part. This deviation from the C original is not in the D1-D7 list, it is the sole source of the reported recombination figure, and Amendment 2 puts the visible level one too low. CORRECTED in two places: (1) the prereg's sentence is about the paper, and the paper does not describe the junction, so this is an undeclared deviation from the C code, not a contradiction of the paper; (2) the report's trigram sentence is hedged ('only single-symbol contexts could ever fail it'), so the OOV result shows the 1.000 is not guaranteed by structure in the port; it does not flatly contradict the report.
    IMPL: The report's headline number measures a port choice at the junction, not MegaHAL; it should be withdrawn or relabelled before any later layer builds on it.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:95-99; PREREG_CORE_20261115.md:32-34, 62-64, 187-189; REPORT_LAYERS_0_3.md:51, 62-65; megahal.c:2424-2431;
- [verified] P3. D4 says it replicates C's short-line rule, but the port counts its two END sentinels in the length and does not append a full stop, so it skips a line only when it has order-2 or fewer pieces, where C skips at `order` or fewer symbols. The report also says symbols are interned before the check 'as in C'; in C 9.1.1 the model dictionary is written only after the check. CORRECTED wording: the first agent's 'two symbols lower' is exact for lines ending in punctuation; for unpunctuated lines C's appended '.' widens the gap to three.
    IMPL: The port learns lines C would drop and carries dead vocabulary C would not; D4 needs correcting or the code does.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/model.py:80-83; megahal/layers.py:101, 116; REPORT_LAYERS_0_3.md:69-74; megahal.c:1765, 1778
- [verified] P4. The port's scorer departs from C in three undeclared ways: it averages depths 1..order where C uses 0..order-1; it normalises by positions that produced a probability where C counts every keyword hit; and its reverse pass looks reversed contexts up in the FORWARD table.
    IMPL: Candidate selection in the port is not C's and not well defined in the backward half; fix before any result depends on which candidate won.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:127-149; megahal/model.py:123-131; megahal.c:2505-2506, 2522
- [verified] P5. D7 states auxiliary words are usable only if a non-auxiliary keyword already exists. The port does the opposite: auxiliaries are used (as seeds and as scoring keywords) only when NO ordinary keyword exists, and are dropped otherwise. C never seeds from an auxiliary.
    IMPL: The code contradicts its own prereg on D7; one of them must change by dated amendment.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:59-60, 71; megahal/keywords.py:5-6; PREREG_CORE_20261115.md:57-60; megahal.c:2300, 2701-2704
- [verified] P6. The port's walk has no keyword preference at all, although C's babble favours keywords and the Ruby walk re-rolls for them. The prereg lists only 'keyword seeding'.
    IMPL: Replies in the port contain fewer input keywords than either source would produce, which changes what the surprise score sees.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:101-125; megahal.c:2608-2612, 2644-2652; fixtures/raw/megahal.rb:351-357
- [verified] P7. The port's segmenter splits at apostrophes; C keeps an apostrophe between letters inside the word and the Ruby rewrite joins both ' and -. As a result 15 banned, 8 auxiliary and 8 swap keys (DON'T, I'M, YOU'RE and so on) can never match in the port. C also splits letters from digits; the port does not.
    IMPL: Part of the keyword machinery is dead in the port, and 'I' from "I'm" becomes a free-standing symbol; this is an undeclared deviation.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/segment.py:16-29; megahal.c:2124-2163; fixtures/raw/megahal.rb:288-295
- [verified] P8. The prereg says the C lists could not be retrieved and that the order question is not resolvable. Both are resolvable from the public mirror the Ruby README links to: the C ban and aux lists are the same sets as the Ruby ones, the swap list is not, and the 9.1.1 source sets order 5. The order of the 1998 contest binary is still not shown.
    IMPL: The prereg's source note can be tightened: the ban list IS the C list, and only the swap table and the order differ.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PREREG_CORE_20261115.md:26-30, 66-68; megahal.ban, megahal.aux, megahal.swp, VERSION and megahal.c:25, 219 in https://github.c
- [verified] P9. D1 cites the Ruby case model as precedent for keeping case in the symbols, but neither source does that: C uppercases everything and the Ruby Markov models run over upper-cased norms with case restored by a separate model afterwards.
    IMPL: D1 is a declared choice and stands, but it splits counts between Hello and hello in a way the lineage avoided, which matters for a 349-line corpus.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/PREREG_CORE_20261115.md:36-39; fixtures/raw/megahal.rb:239-249, 271; megahal.c:472
- [verified] N1 (added). In the port, the input-to-model lookup is case-sensitive, so the case of the partner's typing decides whether any keyword is found. Only the list lookups are case-insensitive, as D7 says. An all-caps input loses nearly all keywords.
    IMPL: If case is kept as a channel, matching input to memory has to be done on a case-folded key, with case carried separately as the Ruby rewrite does.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:50-55; megahal/model.py:56-57; script C:\Users\roypo\AppData\Local\Temp\claude\7781c27d8059ffa3\c14a4036-0
- [verified] N2 (added). In C, when no keyword is usable the seed is drawn uniformly over distinct symbol types at the root, not by frequency, so separators, rare words and the end marker are as likely to start a reply as common words. The port's free seed copies this (uniform over the vocabulary).
    IMPL: The fallback path starts replies from arbitrary mid-sentence symbols; a successor's no-keyword route should start from something tied to the exchange or at least from a sentence opening.
    SRC: megahal.c:2685-2715 (same mirror); c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/megahal/generate.py:90-93

OPEN
DROPPED: sub-claim in A20 that near-verbatim replay of the partner's sentence is 'favoured' by the selector. Not supported: a just-learned sentence has high probability in its own deep contexts, which lowers its surprise score. Only 'possible and not blocked' is verified.
DROPPED: sub-claim in A21 that the final separator is always overwritten with '.'. megahal.c:2109-2111 overwrites it only when it does not end in '!', '.' or '?'; when the line ends in a word a '.' is appended instead.
DROPPED: sub-claim in P2 that the OOV trigram result 'contradicts' the report. The report's sentence is hedged ("only single-symbol contexts could ever fail it"), and its 1.000 was the observed value on the 200-reply run. What stands: trigram attestation is not guaranteed by structure in the port (2 of 4,948 unattested with free seeds).
The prereg says "Nothing else differs from the paper's description", and the paper does not describe the forward/backward junction. Should the port be held to the paper (junction unspecified, port's choice allowed but must be declared) or to C 9.1.1 (junction conditioned on the forward part)? Either way the 1.71% figure is a product of the port's junction and the recombination diagnostic belongs at 6-grams if the C junction is adopted (4788/4904 on the same inputs).
Which order did the 1998 contest binary use? The paper says 4; the only C source opened is 9.1.1 (megahal.c CVS revision 1.10, 2004) with `static int order=5;` and a header comment saying third-order. Unverified.
Did the 1998 code learn before or after replying? The paper lists learning last; 9.1.1 learns first; the Ruby rewrite learns after. Only the 9.1.1 and Ruby behaviours are verified.
R6: is the Ruby seed-neighbour choice (`limit = @seed.count(id)` with no rand) a bug or intended? Read from megahal.rb and Sooth master only; the gem was not executed and the gem version MegaHAL depends on was not checked against Sooth master.
Layer 0's criterion (351/351) and D7's auxiliary rule are both contradicted by the code and report as they stand. Does Roy want dated amendments, or the code brought back to the prereg text?
The port never learns at reply time (Generator.reply in megahal/generate.py:50-87 has no learn call), so the heard/voice question is not exercised by any code on disk; it is a design decision still to be made.
A4's two-word examples and the 'no training line is dropped' count come from my Python re-implementation of C's boundary() and make_words(), not from compiled C. The C was read line by line but not built or run.
A22's 16-bit symbol-id wrap and one-byte word-length limit are read from the type definitions; neither overflow was triggered in a run.