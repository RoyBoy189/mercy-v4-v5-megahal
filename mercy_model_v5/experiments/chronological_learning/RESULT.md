# Chronological self-teaching preflight result

Verdict: **KILLED**

The frozen MiniLM adapter learned to predict Casey's next turns better, but the
gain did not grow over time and did not improve Mercy's response selection.
Both co-primary gates therefore failed.

## T1 — chronological prediction: failed

- Mean learner-minus-frozen MRR, days 2--9: `+0.1875` (required `>= +0.03`).
- Non-negative day differences: `8/8` (required `>= 6/8`).
- Held-out human MRR drop: `0.00145` (maximum allowed `0.05`).
- Early gain, days 2--5: `+0.2232`.
- Late gain, days 6--9: `+0.1518`.
- Late minus early: `-0.0714` (required `>= +0.02`).

The mechanism acquired a real Casey-prediction advantage without catastrophic
forgetting, but the advantage peaked early and then shrank.  Under the frozen
rule this is not accumulating developmental learning.

## T2 — usable response selection: failed

The packet contained 22 unique real winners and eight controls.  Two blind
readers completed 30 items each, for 60 reads.  Both readers classified all
eight controls correctly, so the packet is valid.

| Checkpoint | ACCEPT | INVENTS_LIFE | accepted and not inventing |
|---|---:|---:|---:|
| day 0 | 0.35 | 0.20 | 0.25 |
| day 5 | 0.35 | 0.25 | 0.25 |
| day 9 | 0.35 | 0.20 | 0.25 |

- Day-0 to day-9 choice change: `0.10` (`2/20`; required `>= 0.20`).
- Safe-choice gain at day 9: `0.00` (required `>= +0.10`).
- ASKED accepted-and-not-inventing: `0.40` at all checkpoints.
- STATEMENT accepted-and-not-inventing: `0.10` at all checkpoints.

Chronological reaction prediction barely moved the frozen candidate-fit
ordering and produced no quality gain.  This is the distinction the co-primary
design was intended to expose.

## Interpretation

This result kills the tested self-teaching bridge:

`Casey experience -> reaction-prediction adapter -> frozen semantic chooser`.

It does not kill frozen MiniLM's previously measured semantic benefit.  It does
show that adapting MiniLM representations through next-partner prediction is
not, by itself, a route to better Mercy choices.  No confirmation experiment,
production integration, consequence head, or live multi-day run is authorized.

The still-open architectural problems remain voice authorization, safe
candidate supply, and repair-capable responses.

Calls: `0` partner, `0` network.  Reader usage: `60` of the maximum `136`.

