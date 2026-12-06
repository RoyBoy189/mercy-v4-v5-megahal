# Mercy reply relation test

Mercy picked the right reply on both sides of **8 of 24** fresh pairs when it inferred which turn the user was addressing. Always using the latest turn passed **6 of 24**. Supplying the annotated target to the same model raised the score to **9 of 24**. The gap between 8 and 9 was small on these examples. The larger gap was choosing a reply that addressed the target after it had been identified.

Every pair reused the same user message, three candidate replies, and candidate order. Both histories had an acceptable reply and required different picks. Each pair counted as a pass only when both replies were correct. All test situations were withheld from the 24 training pairs.

## Held-out results

| Scorer and input | Pairs passed / 24 | Individual replies correct / 48 |
| --- | ---: | ---: |
| Fixed order | 0 | 15 |
| B with the final user message | 0 | 10 |
| B with the full history | 2 | 10 |
| B with the supplied target | 4 | 20 |
| Learned scorer with independent encodings and supplied target | 11 | 32 |
| Learned scorer with joint encoding and supplied target | 9 | 32 |
| Learned scorer with joint encoding and latest turn | 6 | 28 |
| Learned scorer with joint encoding and inferred target | 8 | 31 |
| Learned scorer with joint encoding and full history | 1 | 24 |

The inferred-target model identified the annotated turn in **35 of 48** replies, including **11 of 24** cases where the target was older than the latest turn. When the model found the annotated turn, its selector still missed **11 of those 35** replies. Supplying the target fixed two individual misses. In one case the inferred turn worked better because it found the user's restatement of the issue, which was a reasonable alternative to the single annotated target.

| Family | Joint scorer with supplied target / 6 | Joint scorer with inferred target / 6 | Joint scorer with latest turn / 6 |
| --- | ---: | ---: | ---: |
| Most recent issue | 5 | 5 | 5 |
| Return to an older issue | 0 | 1 | 0 |
| Explanations | 1 | 1 | 1 |
| Earlier user constraint | 3 | 1 | 0 |

## What the misses tell us

- **The original example worked.** Given “That won't work,” the inferred pipeline chose to ask about a better time after the 8 a.m. appointment. It proposed a step-free room after the stairs were mentioned. Both cases had the same final text and available replies.
- **Matching the issue is only one step.** In the mirror case, the model found the right prior turn about fog forming after a shower. It still picked the answer about the fan clearing the mirror. The useful distinction was whether the reply explained fog forming or fog clearing.
- **The simpler learned scorer held up.** With the supplied target, both learned scorers got 32 individual replies right. The scorer using independent embeddings got both sides right on two more pairs. The experiment supports learning from labeled reply pairs and leaves the advantage of joint encoding unresolved. The independent scorer was evaluated with supplied targets, so its end-to-end performance remains unknown.

These are small authored tests with one annotated reply and target per situation. Half the targets were the latest turn, so aggregate target accuracy includes an easier subset. The full-history comparison used one small frozen-encoder classifier. The results support this diagnostic on the fixed menus. Broader evidence would require independently authored or natural dialogue and multiple valid replies. The experiment was kept separate from the existing chat runtime.

The bundle contains the frozen inputs, learned weights, score traces, and replay instructions. [Discourse-based why-question answering](https://aclanthology.org/2006.tal-2.2/) · [Learned answer sentence selection](https://arxiv.org/abs/1911.04118)
