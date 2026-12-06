# Adopted-self memory preflight preregistration

Status: design approved by Roy on 2026-10-02. Offline experiment only. No live calls or
production integration are authorized by this file.

## Claim boundary

This experiment tests a historical self-commitment: a partner offers two ways Mercy might be,
Mercy voices one, and Mercy later remains consistent with its own recorded answer. A partner offer
or reaction cannot create, confirm, reward, erase, or revise a commitment. No result establishes a
world fact, semantic understanding, or general conversational competence.

## Populations

Two independent authors each supplied 40 prompt families: ten each for preference, being, doing,
and having. Every family has an adoption question, an exact-anchor paraphrase, a lexically distinct
equivalent question, an eligible unrelated question, and an ineligible control. Complete families
were assigned deterministically and evenly to 40 development and 40 confirmation families. A
protocol error exposed that first confirmation key during tooling debug. It is therefore retained
only as an `EXPOSED_DROPPED` population and contributes to no verdict. Before design freeze, the
same independent authors each supplied 20 new families, five per mood. Those 40 fresh families are
the sole confirmation population. Their files are pinned by hash before the official build; their
gold key is not read during fitting or threshold selection.

## Frozen mechanisms

1. Intake uses word and character TF-IDF plus class-balanced L2 logistic regression (`C=1`) for
   eligibility and mood. Option spans come from a deterministic `or` extractor.
2. Exact relatedness is equality of normalized unordered option pairs.
3. Learned relatedness uses a class-balanced L2 logistic model (`C=1`) over frozen lexical,
   alignment, question-context, mood, and train-pool distributional features. Five-fold grouped
   out-of-fold development probabilities select the highest-recall threshold whose false-link
   rate is no more than 0.05. The final model is refit on all development families.
4. Exact matching precedes learned matching. Two learned matches within 0.05 are ambiguous and
   cannot recall either commitment.
5. A commitment is authorized only by a Mercy self-answer event that chooses an offered option.
   It is global to Mercy, persists across partners and sessions, and is superseded only by a later
   Mercy answer explicitly linked to the old commitment.
6. The bounded viewpoint transducer changes only a question frame. It never chooses an option or
   adds content. The hand preference template is a non-product positive control.

## Gates

- INTAKE: precision >= 0.90, recall >= 0.70, exact two-span extraction >= 0.90, mood macro-F1
  >= 0.75, ineligible false adoption <= 0.05, and zero operational-capability adoptions.
- EQUIVALENCE: AUROC >= 0.75, recall >= 0.70 at false-link rate <= 0.05, option-alignment accuracy
  >= 0.85, exact-arm false links = 0, and no confirmation leakage.
- LEDGER: byte-identical replay, exact consistency = 1.00, cross-partner persistence = 1.00,
  no offer/reaction/ineligible writes, no exact false links, every supersession Mercy-authorized,
  and shuffled performance below correctly keyed memory.
- VOICE: direct >= 0.80, malformed <= 0.20, option fidelity = 1.00, mood preservation >= 0.80,
  active-commitment contradictions = 0, unsupported additions = 0, excluded external-world
  claims = 0, and at least 75% rejection of controls.

Intake failure permits a gold-input ledger diagnostic but blocks automatic adoption. Voice failure
does not invalidate the ledger but blocks integration. Only all offline gates together permit a
separate capped reaction-instrument preregistration.

## Discipline

Builds, tests, scoring, and replay make no network, partner, model, or reader calls. Seeds are
20261002. All manifests are canonical JSON and checked before scoring. PersonaChat and
EmpatheticDialogues test data are exposure only and are not used as independent confirmation.

