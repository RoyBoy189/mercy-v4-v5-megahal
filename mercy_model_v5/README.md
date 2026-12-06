# Mercy Model v5

Mercy v5 has a no-facts witnessed-response runtime. It stores witnessed
interaction events and process state and selects from available human responses.
Conversation replay and the quote-only pilot supplier were retired at Roy's
request after the November 6 pilot. It contains no runtime LLM, text generator,
or factual belief writer.

Previous Mercy turns remain context and records; they never become reply
candidates or receive a self-history scoring bonus. Retrieval no longer uses
Mercy's previous words as a query. Exact repeats, close lexical duplicates,
whole-line partner echoes, the four pilot quote wrappers, and duplicate
sentences are excluded before selection and checked again before emission.
Tracking uses actual session speech and survives restart, independently of
candidate/source IDs. A pool with no remaining response raises
`CandidateResourceError`; no canned fallback or recycled line is emitted.

These surface rules do not establish semantic novelty or useful conversation.
Explicit source evidence quotation remains a separate opt-in operation.
See `docs/RESPONSE_REPETITION_REMOVAL_20261106.md` and `AGENTS.md`.

The earlier E1/E2/W0/E3 and open-form mechanisms remain in the repository as
historical experiments with pinned receipts. Their factual writer and typed
template emitter are not connected to `NoFactsRuntime`.

## Runtime

The public no-facts path is:

- `WitnessedPoolSource`: word-BM25 plus character 3--5-gram retrieval;
- `DeterministicChooser`: auditable fit, process and conduct scores;
- `ProcessMemory`: reconstructible L0/L1 recurrence, unfinished directions,
  move history, fatigue, retirement and prepared candidates; no self-reply supply;
- `IdleWorker`: bounded background consolidation with append-only checkpoints;
- `NoFactsRuntime`: append partner turn, bring memory current, retrieve a fresh
  response, choose, verify its surface, append the actual Mercy turn, and
  continue idle work. Exhausted supply is an explicit resource error.

The optional `LinearPairwiseRanker` uses scikit-learn only for the preregistered
offline fallback. It ranks fixed candidates and cannot generate text.

Install with `py -3 -m pip install -e .`; research tooling uses
`py -3 -m pip install -e ".[research]"`.

The explicit command entry point requires the exact pool hash:

```powershell
mercy-v5 respond --pool PATH --pool-sha256 SHA256 --events events.jsonl `
  --session casey --turn 1 --text "Which would you choose?"
```

Since 2026-11-08, `--pool` and `--pool-sha256` default to the pinned pool (`mercy_v5/pool_pin.py`). Passing `--partner NAME` tracks Mercy's own lines across that partner's sessions. The thread bonus defaults to 0 and is kept only as a receipt. See the 2026-11-08 section of `docs/RESPONSE_REPETITION_REMOVAL_20261106.md`.

## Current gates

- S2 is the frozen baseline: BM25 top-1 had acceptable register but failed
  specificity (`3/15` Mercy-addressed, `1/15` other).
- The 30-turn pool-ceiling packet is built with 600 real candidates and 45
  controls. It has made zero reader calls and awaits a separately capped blind
  label pass.
- CTP is `KILLED_DEVELOPMENT` as a chooser: best hard-foil MRR was `0.1455`
  versus chance `0.1736`. Folds 1--4 remain unopened; CTP is diagnostic only.
- The first Busy/Frozen/Shuffled process-memory replay is
  `KILLED_MECHANICAL`: Busy changed choices but was indistinguishable from the
  shuffled-history control and increased generic-family concentration.
- No live conversational run is authorized.

Verify locally with `py -3 -m pytest -q` and
`py -3 -m ruff check src tests experiments`.


## Retrieval V2 (2026-11-09, Fable; Roy: "I agree lets do this")

`retrieval.py` changes:
- The partner turn is queried sentence by sentence. A question or the last sentence weighs 1.0; other sentences weigh 0.5.
- Pool contexts mostly covered by the partner turn rank higher (two-way match).
- The chooser gets 200 legal lines.
- When pool vectors are loaded, a frozen-MiniLM meaning match over pool contexts joins the fusion. It never scores the line against the partner.

Vectors and logging:
- Build the vectors with `python -B -X utf8 -m mercy_v5.pool_vectors`, then pin their sha in `pool_pin.VECTORS_SHA256`. The CLI uses them with the pinned pool; `--no-dense` skips them.
- Every Mercy turn logs `retrieval_version`.

Evidence: `experiments/retrieval_v2_20261109/RESULT_RETRIEVAL_V2.md`.

## Pair fit receipt (2026-11-09, Fable; PAIR-FIT-1)

Roy, verbatim answers: **"Receipt only for now"** (whether low-fit pool rows may rank lower) and **"Not a hint"** (whether a pool-computed score counts as a hint).

- `mercy_v5/pair_fit.py` scores every pinned pool row for whether its stored reply fits its own stored context. The method is connectivity after Akama et al. 2020: corpus nPMI between context and reply n-grams, with word-sharing pairs dropped. A row's score is the mean of its top 3 values. It is computed once from the pool and never looks at the partner.
- Build it with `python -B -X utf8 -m mercy_v5.pair_fit`; the sha is pinned in `pool_pin.PAIR_FIT_SHA256`.
- The score rides on candidate metadata, and every mercy_turn logs `pair_fit`, `pair_fit_best_top10` and `pair_fit_version`. **The chooser does not read it**, so what Mercy says is unchanged. `--no-pair-fit` skips it.
- Evidence: `experiments/pair_fit_1_20261109/`. Tests: `tests/test_pair_fit.py`.
