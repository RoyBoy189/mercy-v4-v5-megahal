# Mercy reply-bias experiments

A preference for asking a focused question helped when Mercy knew the user’s intent was ambiguous. When Mercy estimated uncertainty itself, it asked many more unnecessary questions. The tests also reproduced a separate failure. Mercy could favor the right kind of reply and still pick an explanation that gave the wrong causal direction.

## Results on 48 held-out histories

Sixteen fixed menus each appeared with two clear histories and one ambiguous history, for 32 clear cases and 16 ambiguous cases. A good outcome resolves a clear request or makes useful progress by clarifying an ambiguous one. Every dynamic arm uses the same underlying evidence scores and adjustment strength. They vary the uncertainty signal.

| Approach | Clear cases resolved / 32 | Ambiguous cases clarified / 16 | Unnecessary questions in clear cases | Best possible reply / 48 | Mean simulated utility |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mercy’s earlier B scorer | 10 | 8 | 13 | 18 | 0.257 |
| Learned evidence score alone | 13 | 4 | 10 | 17 | 0.269 |
| Fixed preference by reply type | 13 | 5 | 11 | 18 | 0.293 |
| Dynamic preference with supplied uncertainty | 17 | 16 | 1 | 33 | 0.427 |
| Dynamic preference with estimated uncertainty | 9 | 14 | 19 | 23 | 0.385 |
| Dynamic preference with uncertainty on the wrong history | 9 | 0 | 16 | 9 | 0.200 |

The model learned a clarification weight of about **0.005** for clear histories and **0.424** for ambiguous ones before applying the selected strength. The weight for direct answers stayed at **0.132**. Supplying the signal got all three cases right on four menus. Each other version missed at least one case on every menu. Moving the signal to the wrong history reversed the gain while keeping the scoring weights the same.

## Where it went wrong

- **Estimated uncertainty made Mercy too cautious.** The classifier identified 11 of 16 ambiguous cases at the halfway point and also flagged 5 of 32 clear cases. The ranker used the full continuous score, so even some estimates below halfway were enough to favor a question. It resolved four fewer clear requests than the evidence model and clarified ten more ambiguous ones.
- **The preference applies equally within a reply type.** In the clear mirror histories, even with the right uncertainty supplied, Mercy picked the decoy claiming fog makes the shower air humid. Both the decoy and the genuine cause had the same answer-type preference, so the underlying evidence score decided. Fourteen clear cases chose a wrong answer with supplied uncertainty.
- **The cost of unnecessary questions changes the verdict.** In a post-hoc rescore of the same picks, setting the utility of an unnecessary question to −0.50 brought the estimated variant to **0.148**, near the evidence model at **0.144** and below the static variant at **0.155**. A fixed preference given the same strength as the dynamic variants reached **0.299** in a separate post-hoc check.

These are authored conversations with simulated next turns, supplied reply types, and two hypotheses already identified for each menu. The supplied-uncertainty experiment checks how the mechanism behaves under the simulated payoffs. It cannot measure how real users would value those outcomes. The estimated variant offers evidence of a tradeoff between avoiding wrong guesses and asking too often. The experiment ran separately from the chat runtime.
