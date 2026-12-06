# Testing the value of asking one more question

This follow-up reuses all 48 test histories and the exact menus, order, answer labels, and archived picks from the learned-bias experiment. Each menu permits two plausible user intents. This benchmark was used in the preceding study and provides a controlled comparison. Train on the original 16 training sets, use the four development sets for calibration and threshold selection, and freeze the scoring code before running the comparison.

## Decision model

- Use frozen MiniLM and three small logistic probes to estimate the more likely issue, whether a direct reply resolves each issue, and whether a question will elicit useful clarification. Fit temperature scaling from the development examples by log loss over the fixed grid 0.25, 0.5, 1, 2, and 4. The two issue descriptions and the reply types are supplied to every new arm. Some menu candidates are plausible but wrong explanations.
- Give a resolved terminal reply utility 1, a wrong answer −0.5, and a stalled reply −0.3. A question reveals the issue with its estimated chance of success. A failed question retains the current beliefs. Compare the best expected direct payoff with the expected payoff after a question, subtracting the cost of asking. Use fixed menu order for ties and answer when the estimated net improvement is zero.
- Compare the value-of-information policy with always choosing the best direct reply from its same models, a confidence threshold tuned for each cost on development, and the archived evidence, fixed-bias, and estimated-bias picks. A supplied-intent arm gives the same model the labelled probability of each issue as a diagnostic. Keep its reply resolution and question estimates learned.

## Scoring

Replay one question at most. Treat simulated focused-clarification and redundant-clarification feedback as revealing the true issue. Stalled feedback leaves the issue unresolved. Give every policy that asks the same learned follow-up chooser. Score the terminal choice against the original fixture outcomes and charge the cost of asking. An ambiguous history averages its two possible goals equally, as in the preceding experiment.

Sweep a question cost of 0, 0.05, 0.10, 0.20, 0.25, 0.35, and 0.50 in units where a resolved answer earns 1. Use 0.25 as the prespecified illustrative operating point. Report initial wrong guesses, unnecessary questions in clear histories, focused clarifications, resolutions after up to one question, and expected payoff. Retain the original one-turn correctness measure as a separate diagnostic. A cost sweep exposes the tradeoff and leaves the choice of real user cost open.

This is a simulated, fixed-menu experiment using preidentified hypotheses and scripted follow-up feedback. Its scores measure this procedure under the stated assumptions. The existing chat runs separately.
