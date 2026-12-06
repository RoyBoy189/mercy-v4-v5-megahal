SUMMARY
I checked every finding against its source. Most quotes hold; six findings had errors and are corrected below. Nothing was run on the repo.

Corrections that change the design reading:
- **Goodman:** the losing 5-grams were Katz-smoothed, not unsmoothed. With Kneser-Ney at 100,000 words the gain plateaus at trigrams, which is MegaHAL's two-word context. The "harmful regime" implication is dropped.
- **Frames:** the corpora are 28,979 to 106,931 tokens, not 60,000 to 95,000. One-sided frames cover more but accuracy falls from .93 to .50.
- **Outcome learning:** the 52% to 64% gain had p = 0.059 across different subject pools.
- **Sequence memoizer:** a deterministic variant scores 1.91 against 1.89, so sampling is not required.
- **Order vectors:** the 6-million-token run was above chance on one synonym test.
- **Voice:** per-author training went as low as 35,886 characters, and that author was the worst classified.

New: a public copy of the C source (2004 revision) is readable. It shows default order 5, learning the input before replying, keyword bias throughout the walk, and a length penalty on keyword hits. The Go rewrite of cobe exists.

Four PDFs were re-downloaded and matched byte for byte; the rest were checked from the first agent's saved copies.

- [verified] MegaHAL's authors state that it mostly produces gibberish, that appropriate replies are coincidence, and that only the keywords' surprise is scored when choosing a reply. Order 4 was chosen so prediction rests on two words.
    IMPL: Selection rewards rarity of keywords, not fit to the conversation, so a successor needs a selection score that conditions on context.
    SRC: https://aclanthology.org/W98-1233.pdf (re-downloaded, byte-identical to the first agent's copy); https://megahal.sourceforge.net/How.html (fetched raw)
- [verified] A public copy of the MegaHAL C source (revision 1.10, 2004) differs from the 1998 paper and from the port's declared choices in four ways: default order is 5, the input is learned before the reply is generated, generation favours keywords at every step of the walk, and the length penalty divides by the number of scored keyword hits, not reply length.
    IMPL: The prereg's statement that the C default order is "not resolvable here" can now be resolved against a readable source, and learn-before-reply means stock MegaHAL can speak from the partner's line in the same turn.
    SRC: https://raw.githubusercontent.com/pteichman/megahal/master/megahal.c (sha256 38fc2bebee53c498f119fb8d32bd73716a3ac912efe84b47d7b3be3c0a80fb89), saved at C:/Users/roypo/AppData/Local/Temp/claude/7781c2
- [verified] The four implementations disagree on the length penalty, and two descendants carry an unreachable branch. C applies both divisions and counts keyword hits. Ruby applies both and counts reply length. Hailo and cobe use if/else-if, so the second division never runs.
    IMPL: There is no single canonical MegaHAL selection rule to be faithful to, so a successor should define its length handling explicitly and test it, not inherit it.
    SRC: megahal.c as above; c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb lines 411-417; https://raw.githubusercontent.com/hailo/hailo/master/lib/Hailo/Engi
- [verified] Hutchens's Ruby rewrite drops the interleaved word/non-word order-4 design. It uses five separate predictors: a second-order model over upper-cased words in each direction, a keyword seed model, a case model and a separator model. It generates 9 keyword candidates plus 1 unseeded one, deletes any candidate equal to the input, and divides the score for long replies.
    IMPL: The author's own revision factors content, case and punctuation into separate channels, which is precedent for a factored successor over a single interleaved symbol stream.
    SRC: c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/fixtures/raw/megahal.rb lines 13-17, 89-91, 194-262, 386-420
- [verified] Hutchens & Alder also published a structure-finding method: chunk a character sequence wherever a model's instantaneous entropy exceeds a threshold, add the most common chunk to the alphabet, and perplexity falls. CORRECTED: the compression test used three parts of roughly one megabyte each with a PPMC model; 3.5 MB was the corpus for the illustration figure.
    IMPL: The model's own surprise signal can grow its symbol inventory without an outside tokenizer, but the evidence is character-level on megabytes of text and mostly rediscovers words, not multi-word units.
    SRC: https://aclanthology.org/W98-1210.pdf (checked from the first agent's saved PDF extract)
- [verified] Hailo was written to fix MegaHAL's engineering faults. Its scored engine is derived from cobe, scores only reply tokens that occur in the input, and picks rarer input tokens as pivots.
    IMPL: The Perl lineage offers no evidence about better modelling; its lessons are Unicode-safe tokenizing and on-disk storage.
    SRC: https://blogs.perl.org/users/aevar_arnfjor_bjarmason/2010/01/hailo-a-perl-rewrite-of-megahal.html ; https://raw.githubusercontent.com/hailo/hailo/master/lib/Hailo/Engine/Scored.pm (both fetched raw)
- [verified] cobe keeps MegaHAL's scheme (bidirectional walk from a pivot, timed candidate loop, surprise scoring) with default order 3, a graph store, stem conflation of pivot words and pluggable weighted scorers. CORRECTED in three places: its default scorer sums information over every edge of the reply, not keywords only; the IdentityScorer named in the 2.0.1 release note is absent from the current master code; and current master picks the pivot uniformly at random.
    IMPL: The most developed descendant changed seeding and made scoring pluggable but its reply call still takes only the current input line, so conditioning on conversation history is an open gap in the whole family.
    SRC: https://raw.githubusercontent.com/pteichman/cobe/master/cobe/brain.py ; https://raw.githubusercontent.com/pteichman/cobe/master/cobe/scoring.py ; https://github.com/pteichman/cobe/wiki (all fetched ra
- [verified] The Go rewrite of cobe exists and changes storage, not the model. Its author names the model's weak points himself: undirected random-walk search and a hardcoded scoring pass that does not preserve context from the input.
    IMPL: The maintainer of the main descendant independently points at directed candidate search and context-preserving scoring as the two things to change.
    SRC: https://raw.githubusercontent.com/pteichman/go.cobe/master/README.md (fetched raw)
- [verified] JMegaHal is a minimal Java version with a 4th-order chain and a seed-word call.
    IMPL: No descendant I could open changes the core estimator, so the successor's modelling ideas have to come from outside the MegaHAL family.
    SRC: https://www.jibble.org/jmegahal/ (fetched raw)
- [verified] Smoothing decides whether a higher order helps on small data. CORRECTED: Goodman's losing 5-grams were Katz-smoothed, not unsmoothed, and with Kneser-Ney at 100,000 words the benefit of higher order stops at trigrams.
    IMPL: An interpolated, discounted estimator is the safe replacement for raw counts, but raising the order past two words of context should not be expected to pay at this data size.
    SRC: https://arxiv.org/pdf/cs/0108005 (Goodman 2001; re-downloaded, byte-identical to the first agent's copy)
- [verified] Caching recent text was the single largest gain at small and medium training sizes in Goodman's comparison. He also warns that a cache can lock in its own errors, and notes the gains are in perplexity, not word error rate.
    IMPL: A per-conversation cache is the cheapest non-neural way to carry context past the local window, and the lock-in warning applies directly to a model that learns its own output.
    SRC: https://arxiv.org/pdf/cs/0108005 (Goodman 2001, section 6 and the combination section). Kuhn & De Mori 1990 is cited there and was not opened.
- [verified] Word classes learned from 100,000 words were poor in Goodman's tests, and models that relied on them without also interpolating a plain word trigram did worse than the baseline.
    IMPL: A class-level backoff has to sit beside the exact-word estimate, never in place of it, and needs its own held-out check at this data size.
    SRC: https://arxiv.org/pdf/cs/0108005 (Goodman 2001, clustering section)
- [verified] Rosenfeld's trigger pairs carry long-distance information, and the most useful trigger for a word is usually the word itself. At 1 million words, the smallest size reported, plain caches added to a trigram cut perplexity more than the trigger model did.
    IMPL: On small data a plain cache is the stronger and cheaper long-distance component; cross-word triggers add less and cost far more to estimate.
    SRC: https://www.cs.cmu.edu/~roni/papers/me-csl-revised.pdf (Rosenfeld 1996, sections 5.2.2 and 6.3.4; checked from the first agent's saved PDF extract)
- [verified] PPM gains steeply from priming text between 10^4 and 10^6 characters, and related text primes better than unrelated text. The headline figure mixes same-book and same-author text.
    IMPL: A PPM-style blended character estimator is informative in this study's corpus range, but the paper does not separate author from topic, so it supports the instrument more than the voice claim.
    SRC: https://gwern.net/doc/cs/algorithm/information/compression/1996-teahan.pdf (Teahan & Cleary 1996; checked from the first agent's saved PDF extract)
- [verified] Unbounded context on its own did not beat a fixed order on English text. PPM* scores worse than a later PPM variant and the sequence memoizer on the Calgary corpus.
    IMPL: Simply raising or unbounding the order is not the fix; the gain comes from how counts at different depths are discounted and mixed.
    SRC: https://gwern.net/doc/cs/algorithm/information/compression/1996-teahan.pdf ; https://www.cs.ubc.ca/~fwood/assets/pdf/Gasthaus-DCC-2010.pdf (Table 1 and section 6)
- [verified] In a six-algorithm comparison of variable-order Markov predictors, decomposed CTW and PPM-C were best and statistically tied on the Calgary text corpus. Sequences were 11,954 to 785,396 bytes, with the first half used for training.
    IMPL: PPM-C is the simplest well-tested variable-order baseline at this data scale, and it is count-based and incremental, so every probability stays traceable to stored counts.
    SRC: https://arxiv.org/pdf/1107.0051 (Begleiter, El-Yaniv & Yona 2004; checked from the first agent's saved PDF extract)
- [verified] The sequence memoizer is an unbounded-depth hierarchical Pitman-Yor model with memory linear in the data. It beat every fixed-order Markov model on 4 million words and beat PPM and CTW on the Calgary weighted average. CORRECTED: it does not need sampling. A deterministic count-update variant scores within 0.02 bits of the sampled one.
    IMPL: An unbounded-depth Kneser-Ney-style estimator with deterministic count updates is available as the upper-end next-symbol model and keeps hand-checkable arithmetic.
    SRC: https://www.cs.ubc.ca/~fwood/papers/Wood-CACM-2011.pdf (section 6, Tables 1-2) ; https://www.cs.ubc.ca/~fwood/assets/pdf/Gasthaus-DCC-2010.pdf (section 4, Table 1)
- [likely] Jabberwacky and Cleverbot do not generate text. By their author's account and a secondary source, they return a stored human line chosen by matching the current conversation against past conversations, and they rely on millions of stored lines.
    IMPL: Matching on conversation history is the known route to replies that fit, but every source ties it to a huge line store, so there is no evidence it works at hundreds to tens of thousands of lines.
    SRC: https://www.theregister.com/2006/09/29/artificial_intelligence_chatbot/?page=2 ; https://en.wikipedia.org/wiki/Cleverbot (both fetched raw)
- [verified] ADIOS induces hierarchical patterns and equivalence classes from raw sentences and can generate novel ones. It worked on 200 sentences from an artificial grammar of 50 terminals and 28 rules; on 13,043 natural-language sentences recall was 40% with 70% human-judged precision.
    IMPL: It is the closest prior art to a generator that recombines below the line level with learned slots, and it reports results at this corpus size, though on a narrow domain (ATIS travel queries).
    SRC: https://www.tau.ac.il/~horn/publications/pnas.pdf (Solan, Horn, Ruppin & Edelman 2005; checked from the first agent's saved PDF extract)
- [verified] Sequitur builds a hierarchy of repeated phrases incrementally in linear time, but its rules do not generalise.
    IMPL: It suits a provenance ledger or chunk inventory (which stored phrase each output span came from), not a source of new sentences.
    SRC: https://arxiv.org/pdf/cs/9709102 (Nevill-Manning & Witten 1997; checked from the first agent's saved PDF extract)
- [verified] Alignment-based learning finds interchangeable sentence parts by aligning pairs of sentences that share words. It was tested on corpora of 716 and 6,797 sentences, both travel-information domains.
    IMPL: Substitutable spans can be found from a few hundred lines by comparison alone, which gives slot-and-filler recombination with a traceable origin for each part.
    SRC: https://aclanthology.org/C00-2139.pdf (van Zaanen 2000; checked from the first agent's saved PDF extract)
- [verified] Distributional frames group words into grammatical categories on child-directed corpora. CORRECTED: the six corpora run from 28,979 to 106,931 tokens (mean 72,855), and 60,929 is Eve, not Naomi. Two-sided frames are accurate but cover 6.3% of tokens; one-sided frames cover 42.9% but accuracy drops to about half.
    IMPL: Word classes can be learned from own exposure at tens of thousands of tokens, but coverage and accuracy trade against each other, so a class backoff will be either sparse or noisy.
    SRC: https://bpb-us-e1.wpmucdn.com/blogs.cornell.edu/dist/4/7432/files/2021/01/2010-smc-Cognition.pdf (St. Clair, Monaghan & Christiansen 2010; re-downloaded, byte-identical). Mintz 2003 was not opened.
- [verified] Memory-based learning keeps every training instance and predicts from the nearest ones. Zavrel & Daelemans show it behaves like back-off smoothing and matched a back-off model on a task with 20,801 training cases. Daelemans et al. show that discarding exceptional instances hurts.
    IMPL: A store-everything, similarity-weighted lookup is a legitimate alternative to a fixed backoff order, and its results argue against pruning rare lines. These are classification results, not reply generation.
    SRC: https://aclanthology.org/P97-1056.pdf ; https://arxiv.org/pdf/cs/9812021 (checked from the first agent's saved PDF extracts)
- [verified] Skousen's analogical modelling predicts directly from stored exemplars with no training stage, using only contexts whose exemplars behave consistently. Its cost doubles with each added feature.
    IMPL: The homogeneity test is a usable rule for deciding how much context to trust, but only over a handful of context features because of the exponential cost.
    SRC: https://www.arxiv.org/pdf/quant-ph/0510146 (Skousen 2005; checked from the first agent's saved PDF extract)
- [verified] Random indexing builds word vectors incrementally by adding sparse random index vectors of co-occurring contexts, with no matrix factorisation and no pretrained model.
    IMPL: The mechanism fits the constraint (learned only from own exposure, one pass, updatable per line), so the open issue is data size, not legality.
    SRC: https://ercim.eu/publication/Ercim_News/enw50/sahlgren.html (fetched raw) ; https://cs.uwaterloo.ca/~jhoey/teaching/cogsci600/papers/Kanerva09.pdf (Kanerva 2009)
- [verified] Self-learned semantic vectors are weak at small scale. With 1 million words, the smallest size tested, the best scores were called substandard, and no model beat chance on one of the two synonym tests.
    IMPL: At tens of thousands of lines, well under a million words, own-exposure semantic vectors should be treated as a measured experiment with a chance baseline, not as a load-bearing part.
    SRC: https://aclanthology.org/D16-1099.pdf (Sahlgren & Lenci 2016, section 4; checked from the first agent's saved PDF extract)
- [verified] BEAGLE-style order encoding gave a weak semantic signal on a 6-million-token corpus and large gains only at 418 million tokens. CORRECTED: the small-corpus result was not null. Both bindings scored .46 on one four-choice synonym test and had small significant correlations on one relatedness set.
    IMPL: Order vectors are data-hungry; 6 million tokens is already hundreds of times this study's scale and gave only a partial signal, so they are not a candidate component here.
    SRC: https://escholarship.org/content/qt7wc694rn/qt7wc694rn.pdf (Recchia, Jones, Sahlgren & Kanerva 2010, Table 3). Jones & Mewhort 2007 was not opened.
- [verified] Kanerva's own summary of hyperdimensional computing says the vectors built by addition alone are linguistically crude, and that richer encodings are possible but mostly unexplored.
    IMPL: Vector-symbolic methods offer a representation format, not a tested recipe for dialogue, so building on them would be original research and not reuse of a proven part.
    SRC: https://cs.uwaterloo.ca/~jhoey/teaching/cogsci600/papers/Kanerva09.pdf (Kanerva 2009; checked from the first agent's saved PDF extract)
- [verified] Character-level models separate authors when the same estimator is trained per author. CORRECTED: the smallest per-author training text reported is 35,886 characters (Greek newspaper set), not about 336 thousand, and that author was the worst classified.
    IMPL: Cross-entropy between per-speaker models is a defensible voice measure down to tens of thousands of characters, with a low model order (3) at that size and a control that separates voice from topic or genre.
    SRC: https://aclanthology.org/E03-1053.pdf ; https://cse.engineering.nyu.edu/~hstein/pubs/ecir.pdf ; https://arxiv.org/pdf/cond-mat/0108530 . Teahan & Harper 2003 was not opened.
- [verified] The same idea done with off-the-shelf zip tools performs badly. Goodman found gzip-based classification made over three times the errors of naive Bayes on topic classification, and Marton et al. trace gzip's failure to its 32 KB window.
    IMPL: The bits-per-character measure is only as good as the estimator behind it, and it should be reported beside a plain bag-of-words baseline so a voice claim is not just word frequency.
    SRC: https://arxiv.org/pdf/cond-mat/0202383 (Goodman 2002) ; https://cse.engineering.nyu.edu/~hstein/pubs/ecir.pdf (Marton, Wu & Hellerstein 2005, section 6.1)
- [verified] A count-based reinforcement learner was tried on a real dialogue system with few interactions: a tabular model estimated from 311 dialogues with 54 people. CORRECTED: the rise in task completion from 52% to 64% was not significant at 0.05 (p = 0.059) and compares different subject pools, not a randomised split. A relaxed completion measure did reach significance.
    IMPL: Learning from outcome without a neural model is plausible at hundreds of conversations only with a hand-built state space of a few dozen binary choices, and even then the headline effect was marginal.
    SRC: https://web.eecs.umich.edu/~baveja/Papers/RLDSjair.pdf (Singh, Litman, Kearns & Walker; re-downloaded, byte-identical)
- [verified] Thompson sampling over simple success/failure counts is a strong bandit baseline and degrades less than UCB when feedback arrives late. It was tested on simulations, display advertising and news recommendation, not on chatbots.
    IMPL: Beta-count sampling over a small set of selection strategies is a fully inspectable way to learn from picks, but its use for reply choice here would be untested transfer.
    SRC: https://proceedings.neurips.cc/paper_files/paper/2011/file/e53a0a2978c28872a4505bdb51db06dc-Paper.pdf (Chapelle & Li 2011; checked from the first agent's saved PDF extract)

OPEN
DROPPED: "MegaHAL's order-4 counts with no smoothing sit in the regime where high order is harmful" (design implication of the Goodman finding). Goodman's losing condition was Katz-smoothed 5-grams, not unsmoothed counts; order 4 over alternating word/separator symbols is a two-word context, which is the trigram level where Goodman's Kneser-Ney curve plateaus at 100,000 words; and his measure is held-out perplexity, not generation quality.
DROPPED: the summary line "Goodman (2001) found unsmoothed 5-grams hurt at small sizes". The paper never tests unsmoothed n-grams.
DROPPED: "MegaHAL has neither" smoothing nor caching, as a flat statement. The public C source generates from the longest available context with raw counts, but its scorer averages count/usage over context depths 0 to order-1, which is a crude uniform mix, and it learns the input line permanently before replying.
DROPPED: the sequence memoizer's "inference is sampling-based, which costs the exact, hand-checkable arithmetic". The Gasthaus paper the first agent cited gives a deterministic count-update variant (UKN) at 1.91 against 1.89 bits.
DROPPED: "showed no reliable semantic signal on a 6-million-token corpus" for BEAGLE-style vectors. Table 3 shows TOEFL .46 for both bindings and small significant correlations on one relatedness set.
DROPPED: frame corpora of "roughly 60,000 to 95,000 word tokens" and "Naomi 60,929". The table gives 28,979 (Naomi) to 106,931 (Aran); 60,929 is Eve.
DROPPED: "I could not confirm the Go rewrite cobe2". It exists as go.cobe and its README was read.
DROPPED: cobe "use[s] it to discourage identical input and reply" as a description of current code. The release note says so for 2.0.1, but master scoring.py has no IdentityScorer and Brain installs only CobeScorer.
DROPPED: "Reported cases include authors with training text as small as about 336 thousand characters". The same paper's Greek sets go down to 35,886 characters.
DROPPED: the NJFun result stated as an improvement without qualification. p = 0.059 on the optimised measure.
DROPPED: any claim about a MegaHAL descendant called JamesBot. No source was found by either agent.
Did the 1998 contest binary use order 5 like the 2004 C revision, or order 4 like the paper? The readable source is revision 1.10 (2004); an earlier revision was not found.
Hutchens's post 'MegaHAL Turns Twenty-One' is still unread: the page returned HTTP 200 but the HTML held no article text.
Does conversation-history matching work at tens of thousands of lines? Every source ties it to millions of stored lines, and the only description of the method is a press interview and Wikipedia.
Do cache gains measured on news articles carry over to short conversational turns, where the cache unit is a few lines? No opened source tests this.
Kuhn & De Mori 1990, the PPM* paper (Cleary & Teahan 1997), the original CTW paper, Jones & Mewhort 2007, Mintz 2003 and Teahan & Harper 2003 remain unopened; claims about them rest on later papers.
Only four PDFs (MegaHAL paper, Goodman 2001, NJFun, St. Clair et al.) were re-downloaded and hash-matched. The other papers were checked against text extracted from the first agent's saved PDFs, not fetched again.