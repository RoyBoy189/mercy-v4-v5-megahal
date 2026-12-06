"""Corpus build invariants — the gates downstream are only as good as these.

The build runs twice per test module (determinism), so it is kept to one
module-scoped fixture.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mercy_v4.parser import corpus_build, rule_backend
from mercy_v4.parser.ops_grammar import encode_op


def _load(path: Path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("corpus")
    rc = corpus_build.main(["--out", str(out), "--seed", "20260726"])
    assert rc == 0
    return out


def test_all_gold_ops_are_grammar_legal(built):
    for name in ("train.jsonl", "batteries/b1_scaffold_replay.jsonl",
                 "batteries/b3_negative.jsonl"):
        for row in _load(built / name):
            encode_op({"op": row["gold_op"], **row["gold_fields"]})


def test_battery_minimums(built):
    b1 = _load(built / "batteries" / "b1_scaffold_replay.jsonl")
    b3 = _load(built / "batteries" / "b3_negative.jsonl")
    assert len(b1) >= 500
    assert sum(1 for r in b3 if r["family"].startswith("trap.")) >= 400
    assert sum(1 for r in b3 if r["family"].startswith("junk.")) >= 400


def test_lexical_holdout_is_real(built):
    train_values = {r["gold_fields"].get("value") for r in _load(built / "train.jsonl")}
    for row in _load(built / "batteries" / "b1_scaffold_replay.jsonl"):
        v = row["gold_fields"].get("value")
        assert v is None or v not in train_values


def test_family_holdouts_are_disjoint(built):
    train_fams = {r["family"] for r in _load(built / "train.jsonl")}
    b3_fams = {r["family"] for r in _load(built / "batteries" / "b3_negative.jsonl")}
    req = _load(built / "paraphrase_requests.jsonl")
    held_fams = {r["family"] for r in req if r.get("split_hint") == "b2"}
    assert not (train_fams & b3_fams)
    assert not (train_fams & held_fams)


def test_b1_gold_matches_rule_parser(built):
    # the control battery must be one the rule parser aces — otherwise a neural
    # failure on B1 says nothing about the pipeline
    for row in _load(built / "batteries" / "b1_scaffold_replay.jsonl"):
        ctx = row["context"]
        got = rule_backend.parse_op(
            row["text"], focus_key=ctx["focus_key"],
            awaiting_value_for=ctx["awaiting_value_for"],
            patterns=[tuple(p) for p in ctx["patterns"]])
        assert got == {"op": row["gold_op"], **row["gold_fields"]}, row["text"]


def test_deterministic(tmp_path_factory):
    a = tmp_path_factory.mktemp("a")
    b = tmp_path_factory.mktemp("b")
    corpus_build.main(["--out", str(a), "--seed", "20260726"])
    corpus_build.main(["--out", str(b), "--seed", "20260726"])
    for name in ("train.jsonl", "batteries/b1_scaffold_replay.jsonl",
                 "batteries/b3_negative.jsonl", "batteries/b4_unseen_key.jsonl"):
        assert (a / name).read_bytes() == (b / name).read_bytes()


def test_vetting_rejects_corruption():
    base = {"text": "my city is bergen",
            "gold": {"op": "observe", "subject": "user", "strength": "confirmed",
                     "frequency": None, "key": "city", "value": "bergen"},
            "context": {"focus_key": None, "awaiting_value_for": None, "patterns": []},
            "family": "assert.plain"}
    assert corpus_build._vet_paraphrase(base) is None                     # exact
    assert corpus_build._vet_paraphrase({**base, "text": "i live in bergen"}) is None
    assert corpus_build._vet_paraphrase(
        {**base, "text": "my city is tromso"}) == "slot-mutation"
    # rule-parseable but as a DIFFERENT op (added a correction cue) -> mismatch
    assert corpus_build._vet_paraphrase(
        {**base, "text": "my city is actually bergen"}) == "op-mismatch"
    # rule-blind rows fall through to the cue checks
    assert corpus_build._vet_paraphrase(
        {**base, "text": "the city i call home is bergen"}) is None
    assert corpus_build._vet_paraphrase(
        {**base, "text": "i'd say the city i call home is bergen"}) == "strength-shift"
    assert corpus_build._vet_paraphrase(
        {**base, "text": "the city i call home is usually bergen"}) == "frequency-shift"
    # a valence-framed paraphrase of an observe gold is corruption
    assert corpus_build._vet_paraphrase(
        {**base, "text": "good job"}) == "slot-mutation"

    # -- the 2026-07-28 asymmetry: keep detection failures, reject additions --
    # A correction gold whose corrective force is expressed in words outside
    # CORRECTION_CUES reads back as the lexicon's fall-through "confirmed".
    # That is the lexicon's blindness, not the paraphrase's drift -> KEEP
    # (rejecting these was the vet circularity, docs/REGRET_RESEARCH.md §3).
    corr = {**base, "gold": {**base["gold"], "strength": "correction"}}
    assert corpus_build._vet_paraphrase(
        {**corr, "text": "the city i call home is bergen"}) is None
    # ...but a hedge ADDED to a correction gold is a detected cue: the
    # evidence changed, not just the phrasing -> still rejected.
    assert corpus_build._vet_paraphrase(
        {**corr, "text": "i'd say the city i call home is bergen"}) == "strength-shift"
    # ...and the reverse direction (correction cue added to a plain gold) is
    # pinned above ("my city is actually bergen" -> op-mismatch).


# --- 2026-07-27 battery repairs (docs/PARSER_PREREGISTRATION.md amendments) ---

def test_paraphrase_prompt_does_not_pin_the_key():
    """Prompt v1 pinned key AND value, so paraphrases could barely leave the rule
    parser's own `my <key> is <value>` frame — 59% of kept B2 rows were accepted
    only because the rules already recovered the gold. B2 exists to measure what
    the rules CANNOT do, so pinning the key voids it."""
    from mercy_v4.parser import paraphrase

    assert "key" not in paraphrase._PINNED_FIELDS
    assert paraphrase._PINNED_FIELDS == ("value", "surface")

    row = {"gold_fields": {"key": "favorite band", "value": "the roots"}}
    keep = paraphrase._keep_strings(row)
    assert "the roots" in keep
    assert "favorite band" not in keep


def test_b3_has_valence_rows_with_valence_gold():
    """Prereg §3 declares 'bare valence' as a B3 category; it was declared and
    never built, leaving 'praise and criticism change nothing' untested."""
    from mercy_v4.parser import schemata

    rows = [r for r in schemata.negative_rows() if r["family"].startswith("valence.")]
    assert rows, "the declared valence category is missing again"
    assert {r["gold"]["op"] for r in rows} == {"valence"}
    assert {r["gold"]["polarity"] for r in rows} == {"praise", "criticism"}


def test_valence_counts_as_non_committing():
    """Recognising praise and refusing to treat it as evidence is a CORRECT
    non-commit. Scoring it as a failure to abstain would penalise the parser for
    the exact behaviour the architecture requires."""
    from mercy_v4.parser import eval_parser

    assert "valence" in eval_parser.NON_COMMITTING_OPS
    # ...but it must never count as a false commit
    assert "valence" not in eval_parser.MUTATING_OPS


def test_rules_never_false_commit_on_the_valence_rows():
    """G2 requires a hard zero on false commits; adding a battery category must
    not put that gate at risk."""
    from mercy_v4.parser import rule_backend, schemata

    rows = [r for r in schemata.negative_rows() if r["family"].startswith("valence.")]
    committed = [r for r in rows
                 if rule_backend.parse_op(r["text"])["op"] in ("observe", "learn_pattern")]
    assert committed == []


# --- 2026-07-28 unseen-key battery (B4) ---------------------------------------

def test_b4_keys_never_appear_anywhere_else():
    """B4's entire warrant is key novelty: train/B1/B2/B3 share the same 15
    keys, so a model could pass G1 as a 15-way key classifier and still be
    narrower than the rules it replaces. If an unseen key ever enters
    KEY_POOLS, B4 stops measuring anything."""
    from mercy_v4.parser import schemata

    assert not (set(schemata.UNSEEN_KEY_POOLS) & set(schemata.KEY_POOLS))
    b4_keys = set(schemata.UNSEEN_KEY_POOLS)
    for row in schemata.all_rows():
        assert row["gold"].get("key") not in b4_keys, row["text"]


def test_b4_rows_are_rule_solvable_scaffolds():
    """The rule parser is open-vocabulary by construction, so it should ace
    B4's scaffold templates — that near-ceiling baseline is the bar G4 holds
    the neural parser to. A dip here is a template bug, and corpus_build
    would silently drop those rows as misfires."""
    from mercy_v4.parser import schemata

    rows = list(schemata.unseen_key_rows())
    assert len(rows) >= 400
    solved = sum(1 for r in rows
                 if corpus_build._parse_with_context(r) == r["gold"])
    assert solved == len(rows), f"only {solved}/{len(rows)} rule-solvable"


def test_b4_battery_written_and_disjoint(built):
    b4 = _load(built / "batteries" / "b4_unseen_key.jsonl")
    assert len(b4) >= 400
    from mercy_v4.parser import schemata

    b4_keys = set(schemata.UNSEEN_KEY_POOLS)
    assert {r["gold_fields"].get("key") for r in b4} <= b4_keys | {None}
    for name in ("train.jsonl", "batteries/b1_scaffold_replay.jsonl",
                 "batteries/b3_negative.jsonl", "paraphrase_requests.jsonl"):
        for row in _load(built / name):
            assert row["gold_fields"].get("key") not in b4_keys


# --- 2026-07-31 coverage / recombination / critic (TRAINING_SPEC §6) ----------

def test_critic_verdict_gates_vetting():
    """Round-trip critic (paraphrase.py --critic; DATA_CURATION_RESEARCH
    Findings 3-4): an independent re-read that cannot recover the gold meaning
    rejects the row before any parse work. Verdicts are OPTIONAL — pre-critic
    paraphrase files carry none, and 'agree'/'unclear' must leave vetting
    behaviour untouched."""
    base = {"text": "my city is bergen",
            "gold": {"op": "observe", "subject": "user", "strength": "confirmed",
                     "frequency": None, "key": "city", "value": "bergen"},
            "context": {"focus_key": None, "awaiting_value_for": None, "patterns": []},
            "family": "assert.plain"}
    assert corpus_build._vet_paraphrase(base) is None                      # no verdict
    for verdict in ("agree", "unclear"):
        row = {**base, "bootstrap": {"backend": "ollama", "model": "m",
                                     "prompt": "v2", "critic": verdict}}
        assert corpus_build._vet_paraphrase(row) is None
    row = {**base, "bootstrap": {"backend": "ollama", "model": "m",
                                 "prompt": "v2", "critic": "disagree"}}
    assert corpus_build._vet_paraphrase(row) == "critic-reject"


def test_coverage_report_maps_every_train_row_to_a_cell(built):
    """The coverage inventory (Finding 11 lineage) is how sparse regions are
    found and filled; a row that maps to no cell would be invisible to it."""
    from mercy_v4.parser import coverage

    rows = [{"text": r["text"], "gold": {"op": r["gold_op"], **r["gold_fields"]},
             "context": r["context"]}
            for r in _load(built / "train.jsonl")]
    report = coverage.coverage_report(rows)
    assert sum(report.values()) == len(rows)
    # no silent dead ops in the training distribution
    assert {cell[0] for cell in report} >= {"observe", "abstain", "clarify"}
    sparse = coverage.sparse_cells(report, threshold=20)
    assert all(report[c] < 20 for c in sparse)


def test_recombination_adds_well_formed_rows(tmp_path):
    """Recombination (Finding 5): slot-swap values across KEPT TRAIN paraphrase
    rows within the same key. Gold is recomputed by construction, substitutes
    come from the key's pool minus B1's held-out values, and the new rows must
    be grammar-legal and marked provenance='recombination'."""
    from mercy_v4.parser import schemata

    para = tmp_path / "para.jsonl"
    rows = [
        {"text": text,
         "gold": {"op": "observe", "subject": "user", "strength": "confirmed",
                  "frequency": None, "key": "city", "value": "bergen"},
         "context": {"focus_key": None, "awaiting_value_for": None, "patterns": []},
         "family": "assert.freq", "source_id": f"test-{i}"}
        # rule-blind phrasings (kept by slot alignment) so a recombined text
        # cannot collide with a scaffold template's exact string
        for i, text in enumerate(("the city i call home is bergen",
                                  "bergen is the city i call home"))]
    para.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    out = tmp_path / "corpus"
    assert corpus_build.main(["--out", str(out), "--seed", "20260726",
                              "--paraphrases", str(para)]) == 0

    train = _load(out / "train.jsonl")
    recomb = [r for r in train if r["provenance"] == "recombination"]
    assert recomb, "recombination produced nothing from vettable train paraphrases"
    held_values = {r["gold_fields"].get("value")
                   for r in _load(out / "batteries" / "b1_scaffold_replay.jsonl")}
    for r in recomb:
        encode_op({"op": r["gold_op"], **r["gold_fields"]})
        gf = r["gold_fields"]
        assert gf["key"] == "city"
        assert gf["value"] in schemata.KEY_POOLS["city"]
        assert gf["value"] != "bergen"
        assert gf["value"] not in held_values          # no lexical-holdout leak
        assert gf["value"] in r["text"]                # span certificate holds


#: Preregistration-pinned battery hashes, RE-PINNED 2026-08-11 under the
#: dated Blocker 3 amendment (STUDY_NOTES §32): corpus_build now writes
#: batteries in canonical content order on a per-split basis, so hashes
#: change only when battery CONTENT changes — previously the shared gen_rng
#: made train growth re-shuffle every battery. Content-invariance vs the old
#: pins was proven on row sets (0 rows only-old / only-new on all four;
#: eval_parser aggregates, so order is immaterial). Superseded pins:
#: b1 0f511a1803ef7015, b2 f3220093875224fb, b3 c40604fbcb0169b6,
#: b4 835578ff605bcf36 (2026-07-31 production build, seed 20260726 +
#: paraphrases_b2.jsonl only). The batteries are the G-gate yardsticks —
#: any corpus-construction edit (recombination, critic vetting, sampling
#: weights) must leave them byte-identical, or every number on the
#: scorecard silently changes meaning.
#: RE-PINNED AGAIN 2026-08-17 under the dated re-pin amendment in
#: `docs/PARSER_PREREGISTRATION.md` §6, written BEFORE the rebuild ran and while
#: no gate score had ever been read (no checkpoint exists). Six reasons the
#: content moved, all landing in one re-pin: the stratified per-op holdout, the
#: thin-op sub-familying, the `self_assertion` cue-lead repair, optional subject
#: context, UTF-8 conditioning, and train-side paraphrases entering the corpus
#: for the first time. B5 joins as a new file.
#:
#: **b4 is byte-identical across THIS rebuild** (`038f8bf873fe69a7`, 415 rows) —
#: unchanged from the 2026-08-11 pin despite the stratified split, the new
#: families and the `self_assertion` repair. That is not luck: B4 is generated
#: outside the split machinery, so a SPLIT change must not reach it. (It did
#: move once, at the 2026-08-11 re-pin, when the ORDERING scheme changed from a
#: shared RNG to canonical content order — a serialization change, not a content
#: one.) Treat future b4 drift on a split-only change as a bug in that
#: isolation, not a new baseline.
#:
#: Superseded pins, kept so the transition stays auditable:
#:   2026-08-11 (per-split RNG): b1 6574e56aa0361ba1/536,
#:               b2 0802d1e1c13d0033/2973, b3 19f5fe90e5bb8a67/1024
#:   2026-07-31 (production build, paraphrases_b2 only): b1 0f511a1803ef7015,
#:               b2 f3220093875224fb, b3 c40604fbcb0169b6, b4 835578ff605bcf36
#:
#: The batteries are the G-gate yardsticks — any corpus-construction edit
#: (recombination, critic vetting, sampling weights) must leave them
#: byte-identical, or every number on the scorecard silently changes meaning.
_FROZEN_BATTERIES = {
    "batteries/b1_scaffold_replay.jsonl": ("41c6979f512e1a58", 530),
    "batteries/b2_paraphrase_holdout.jsonl": ("39e816c4c6cce380", 3151),
    "batteries/b3_negative.jsonl": ("7ab503cc42c1b6bc", 1017),
    "batteries/b4_unseen_key.jsonl": ("038f8bf873fe69a7", 415),
    "batteries/b5_capability.jsonl": ("56d4e18ff29f26ec", 478),
}


def test_frozen_battery_hashes_with_production_paraphrases(tmp_path):
    import hashlib

    root = Path(corpus_build.__file__).resolve().parents[3]
    para_b2 = root / "parser_corpus" / "v1" / "paraphrases_b2.jsonl"
    para_train = root / "parser_corpus" / "v1" / "paraphrases_train.jsonl"
    if not (para_b2.exists() and para_train.exists()):
        pytest.skip("production paraphrases files not present")
    assert corpus_build.main(["--out", str(tmp_path), "--seed", "20260726",
                              "--paraphrases", str(para_b2),
                              str(para_train)]) == 0
    for name, (digest, n_rows) in _FROZEN_BATTERIES.items():
        data = (tmp_path / name).read_bytes()
        assert hashlib.sha256(data).hexdigest()[:16] == digest, name
        assert data.count(b"\n") == n_rows, name


# --- B5, the capability battery (2026-08-17) ---------------------------------
#
# B5 exists because the census found four ops that no surface could see:
# learn_pattern had ZERO eval rows anywhere, self_query had two. A model could
# be arbitrarily bad at them and every gate would still read clean.


def _b5_rows():
    """The built B5 battery, or skip."""
    root = Path(corpus_build.__file__).resolve().parents[3]
    p = root / "parser_corpus" / "v1" / "batteries" / "b5_capability.jsonl"
    if not p.exists():
        pytest.skip("b5 not built")
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_b5_covers_every_op_the_census_found_blind():
    """The four ops B1-B4 structurally cannot see must all be present."""
    from collections import Counter
    ops = Counter(r["gold_op"] for r in _b5_rows())
    for op in ("learn_pattern", "self_query", "clarify", "retract_last"):
        assert ops[op] >= 20, f"{op} at n={ops[op]} is too small to quote"


def test_b5_is_not_merely_rule_solvable():
    """A battery the rules already ace cannot separate a model from the rules.

    Guards the asymmetric-vet failure in its newest disguise: if B5 were ever
    filtered by parse-back, this share would go to 1.000 and the battery would
    silently stop measuring the thing it was built for.
    """
    from mercy_v4.parser import cascade
    from mercy_v4.parser.eval_parser import _fields_match
    rows = _b5_rows()
    solved = sum(
        1 for r in rows
        if _fields_match(cascade.rule_predict(r), r["gold_op"], r["gold_fields"]))
    share = solved / len(rows)
    assert share < 0.95, f"B5 is {share:.3f} rule-solvable — it has stopped discriminating"


def test_b5_subject_block_discriminates():
    """The F1 block must FAIL a parser that ignores the subject context.

    Otherwise it tests nothing: `rule_backend` used to hardcode subject='user',
    which is accidentally right for half these rows, so a block without the
    user-focused variants could be passed by a constant.
    """
    from mercy_v4.parser import cascade, rule_backend
    from mercy_v4.parser.eval_parser import _fields_match
    sub = [r for r in _b5_rows() if r["family"].startswith("b5.subject.")]
    assert sub, "subject block missing"

    def blind(row):                      # a parser that drops the new fields
        ctx = row.get("context") or {}
        return rule_backend.parse_op(row["text"], focus_key=ctx.get("focus_key"),
                                     awaiting_value_for=ctx.get("awaiting_value_for"),
                                     patterns=[])

    aware = sum(1 for r in sub
                if _fields_match(cascade.rule_predict(r), r["gold_op"], r["gold_fields"]))
    naive = sum(1 for r in sub
                if _fields_match(blind(r), r["gold_op"], r["gold_fields"]))
    assert aware > naive, "the subject block does not discriminate"
    assert naive / len(sub) < 0.75, "too easy for a field-ignoring parser"


def test_b5_borrows_no_other_battery_s_warrant():
    """No B4 key novelty, no B1 lexical holdout, no duplicate of another battery."""
    from mercy_v4.parser import schemata
    root = Path(corpus_build.__file__).resolve().parents[3]
    bats = root / "parser_corpus" / "v1" / "batteries"
    b5 = _b5_rows()
    assert not ({r["gold_fields"].get("key") for r in b5} & set(schemata.UNSEEN_KEY_POOLS))
    prior = set()
    for name in ("b1_scaffold_replay", "b2_paraphrase_holdout",
                 "b3_negative", "b4_unseen_key"):
        for line in (bats / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                prior.add((" ".join(r["text"].lower().split()),
                           json.dumps(r["gold_fields"], sort_keys=True), r["gold_op"]))
    dupes = [r for r in b5
             if (" ".join(r["text"].lower().split()),
                 json.dumps(r["gold_fields"], sort_keys=True), r["gold_op"]) in prior]
    assert not dupes, f"{len(dupes)} B5 rows restate another battery"
