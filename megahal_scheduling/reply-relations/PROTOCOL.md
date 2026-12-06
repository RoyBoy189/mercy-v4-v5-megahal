# Fixed-menu test of conversational relations

This offline study asks whether a scoring model changes its reply appropriately when the conversation changes. Each pair has two histories, an identical last user message, and one menu of three replies in the same order. The useful reply differs between the two histories. A third candidate is a plausible echo, a weak continuation, or an explanation with the cause reversed. The fixture author identifies a prior turn that the final message addresses and marks the best response for each history.

## Data and scores

Freeze 24 training pairs and 24 fresh test pairs before fitting. Each split contains six cases from each family. The families are the most recent issue, a return to an older issue, an explanation of the current phenomenon, and a response shaped by a previously stated constraint. The training and test sets use separate situations and final messages. The two histories in each pair stay together. These are authored examples with one label per scenario.

A pair passes only when both picks match the reference replies. Also report scenario accuracy, how often the pick changed, exact target-turn accuracy overall and for older turns, and cases where supplying the target would have changed the outcome. Rank ties use the fixed menu order or, for target positions, the earliest eligible turn. Menus establish that a useful reply is available in every scenario.

## Comparisons

- Run fixed order and Mercy's existing B on the final user text. The two sides must make identical picks in these controls. Also run B with the full transcript and with the labelled target turn plus the final message.
- With the target supplied, train and score two logistic classifiers using the same labeled examples. One encodes the two texts independently and one passes them together through frozen MiniLM. Both use pooled segment vectors and their elementwise differences and products. The joint model also uses its contextual summary token. This tests a practical pairwise scoring approach, with the feature difference part of the comparison.
- Fit a separate probe to score each prior turn as a possible target. It uses the transcript, the final message, the candidate turn, and position and speaker features. Feed its best guess to the same joint selector used in the supplied-target arm. Compare it with choosing the latest turn and with a separately fitted joint selector that reads the whole history directly.

All classifiers use fixed L2 regularization and a frozen offline encoder. Train only on the training pairs. Score once on the frozen holdout, then perform an exact replay. The comparison is diagnostic and runs outside the chat. A useful result for reply selection is an advantage with the target supplied. A useful result for inferring the user's need is an end-to-end advantage over the latest-turn baseline, especially on older targets and constraints.
