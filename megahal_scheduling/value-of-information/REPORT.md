# Mercy's value-of-information test

The new rule avoided needless questions by answering almost every time at positive costs. At the example cost of **0.25**, it asked zero questions and its first reply could be wrong in **28 of 48** histories. The confidence threshold was more balanced on this benchmark. The previous learned bias still recovered more conversations, at the expense of asking many more questions.

## Comparison at a question cost of 0.25

All policies used the same 48 histories and candidate menus. They had up to one question before selecting a terminal reply. Resolution counts can be fractional because ambiguous histories average two possible intents. A wrong first answer counts any case where a direct answer would be wrong for at least one fixture-supported intent.

| Policy | Questions | Unnecessary in 32 clear cases | First answers that could be wrong | Expected resolutions / 48 | Mean utility |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous learned bias | 33 | 19 | 6 | 34.5 | 0.406 |
| Development-tuned confidence threshold | 8 | 3 | 21 | 30.5 | 0.411 |
| Value of information, learned estimates | 0 | 0 | 28 | 27.5 | 0.359 |
| Value of information, supplied intent | 0 | 0 | 25 | 30.5 | 0.453 |

With the question cost at zero, the value-of-information policy asked 33 questions and reached the same 34.5 expected resolutions as the previous bias. At a cost of 0.05, it asked five questions and reached 29 resolutions. It asked zero at every tested cost from 0.10 upward. Its highest predicted benefit before charging for a question was **0.078**.

## What drove the result

The learned answer scorer gave a median utility of about **0.302** to replies that would resolve an issue and **0.182** to replies judged wrong. The actual scoring difference between those outcomes was **1.5**. On **5 of 16 menus**, the model preferred the same reply after either issue was revealed. In those cases the calculation correctly predicted zero value for asking, based on the choices its own answer scorer would make.

A post-hoc diagnostic supplied the fixture's true reply payoffs while retaining the learned intent and question estimates. At cost 0.25 the rule then asked 21 times, including 10 useful clarifications, and reached **43 expected resolutions**. That is a hindsight diagnostic using the answers from the fixtures. It shows how strongly these decisions depend on whether the model can tell which answer will help under each interpretation.

The practical result is that choosing when to ask and choosing a correct answer after asking depend on each other. Improving the probability that Mercy's answer resolves each possible intent would give the decision rule a better estimate of the benefit of clarification. A simple confidence threshold provides a useful baseline with the current models.

This reused the preceding study's authored scenarios. It supplied the two possible issues and reply types and simulated the next turn. The cost of 0.25 was illustrative, and the 0.005 utility gap between the threshold and the previous bias is small. The experiment ran separately from the chat.

The packaged runner and four decision tests passed. A second run reproduced the evaluation and weights byte for byte. [Learning to Ask Good Questions](https://aclanthology.org/P18-1255/)
