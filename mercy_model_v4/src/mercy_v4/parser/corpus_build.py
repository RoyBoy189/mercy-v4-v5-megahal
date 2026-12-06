"""Build the parser corpus: scaffolds, batteries, splits, stats.

    py -3 -m mercy_v4.parser.corpus_build --out parser_corpus/v1 --seed 20260726

Frozen by `docs/PARSER_PREREGISTRATION.md` §6: generator seed 20260726, split
seed 42, holdouts by FAMILY (never by row). Outputs under `--out`:

    train.jsonl                    scaffold + vetted paraphrase training rows
    paraphrase_requests.jsonl      held-out-family scaffolds, input to the
                                   offline bootstrap LLM pass
    batteries/b1_scaffold_replay.jsonl     control: train families, UNSEEN fillers
    batteries/b2_paraphrase_holdout.jsonl  primary: vetted paraphrases of
                                           held-out families (PENDING until the
                                           bootstrap pass runs)
    batteries/b3_negative.jsonl            honesty: trap + junk rows
    batteries/b4_unseen_key.jsonl          open vocabulary: keys that appear in
                                           NO training row and no other battery
                                           (2026-07-28 amendment)
    stats_report.md                counts, coverage, hashes, misfires, vetting

Positive scaffolds are verified against `rule_backend.parse_op` and dropped on
misfire (template bugs fail loudly here). Negative rows keep their semantic
gold even where the rule parser disagrees — that divergence is Gate G2's
material, and it is measured, not patched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from mercy_v4.parser import coverage, rule_backend, schemata

POSITIVE_FAMILY_HOLDOUT_FRAC = 0.30   # held out for B2 (structural holdout)
FILLER_HOLDOUT_FRAC = 0.20            # unseen values for B1 (lexical holdout)
B3_MIN_TRAP_ROWS = 400                # prereg §3 battery minimums
B3_MIN_JUNK_ROWS = 400
#: Slot substitutions per kept train paraphrase in the recombination pass
#: (DATA_CURATION_RESEARCH Finding 5 — unique-data growth at zero LLM cost).
RECOMB_PER_ROW = 3
#: The valence category (2026-07-27 B3 repair) has 405 rows total; half go to
#: B3 for scoring and half stay in train so a learned parser can see the
#: `valence` op at all (the 2026-07-28 amendment records this choice).
B3_MIN_VALENCE_ROWS = 200

#: Families from `schemata.negative_rows` — routed to B3/train-negatives and
#: exempt from the parse-back misfire check, because their gold is NOT
#: expected to be rule-solvable (that is what makes them a battery).
NEGATIVE_FAMILY_PREFIXES = ("trap.", "junk.", "valence.")


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _gold_fields(gold: Dict) -> Dict:
    return {k: v for k, v in gold.items() if k != "op"}


def _out_row(rid: str, row: Dict, split: str, provenance: str) -> Dict:
    out = {"id": rid, "text": row["text"], "gold_op": row["gold"]["op"],
           "gold_fields": _gold_fields(row["gold"]), "context": row["context"],
           "family": row["family"], "split": split, "provenance": provenance}
    if "split_hint" in row:
        out["split_hint"] = row["split_hint"]
    return out


def _write_jsonl(path: Path, rows: Iterable[Dict]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    n = 0
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            line = json.dumps(row, ensure_ascii=True, sort_keys=True)
            h.update(line.encode("utf-8") + b"\n")
            fh.write(line + "\n")
            n += 1
    return f"{h.hexdigest()[:16]} ({n} rows)"


def _family_split(families: List[str], frac: float, rng: random.Random) -> Tuple[set, set]:
    fams = sorted(families)
    rng.shuffle(fams)
    cut = round(len(fams) * frac)
    return set(fams[cut:]), set(fams[:cut])   # (kept, held)


def _family_split_by_op(rows: List[Dict], frac: float,
                        rng: random.Random) -> Tuple[set, set]:
    """Hold out `frac` of the families WITHIN EACH OP, not globally.

    STRATIFIED 2026-08-11. A global fraction over all families silently starves
    whichever op happens to own few of them, and it fails in both directions:

      * `retract.repud` was the ONLY retract family, the global draw held it out,
        and `retract_last` ended up with **0 training rows** against 21 B2 rows —
        while G4 gates the neural component alone, where it scores zero by
        construction;
      * `teach.basic` was the ONLY teach family, the draw kept it, and
        `learn_pattern` ended up with **0 eval rows anywhere** — trained but
        unmeasurable.

    One root cause, opposite symptoms, and which one an op gets is decided by a
    shuffle. Stratifying makes coverage a property of the split rather than of
    the seed. It is necessary but NOT sufficient: with a single family,
    `round(1 * 0.30) == 0` still holds nothing out, which is why the thin ops
    were sub-familied in `schemata.py` first. See
    `docs/SCAFFOLD_ADAPTIVITY_SCOPE.md` §4 for the census that found this.

    `min(..., len(fams) - 1)` keeps at least one family on the TRAIN side of
    every op, so stratifying can never reintroduce the retract failure it exists
    to fix.
    """
    by_op: Dict[str, set] = {}
    for r in rows:
        by_op.setdefault(r["gold"]["op"], set()).add(r["family"])

    kept: set = set()
    held: set = set()
    for op in sorted(by_op):                       # sorted: deterministic per seed
        fams = sorted(by_op[op])
        rng.shuffle(fams)
        cut = min(round(len(fams) * frac), len(fams) - 1) if len(fams) > 1 else 0
        held.update(fams[:cut])
        kept.update(fams[cut:])
    return kept, held


def _family_split_until(families: Iterable[str], rows: List[Dict], min_held_rows: int,
                        rng: random.Random) -> Tuple[set, set]:
    """Hold out whole families until the held side has >= min_held_rows rows.

    Family sizes are too uneven for a bare fraction to honor the prereg's
    battery minimums; this stays family-level (never row-level) and
    deterministic given the split seed."""

    counts = Counter(r["family"] for r in rows)
    fams = sorted(families)
    rng.shuffle(fams)
    held: set = set()
    total = 0
    for fam in fams:
        if total >= min_held_rows:
            break
        held.add(fam)
        total += counts[fam]
    return set(fams) - held, held


def _parse_with_context(row: Dict) -> Dict:
    ctx = row["context"]
    return rule_backend.parse_op(
        row["text"], focus_key=ctx.get("focus_key"),
        awaiting_value_for=ctx.get("awaiting_value_for"),
        patterns=[tuple(p) for p in ctx.get("patterns", [])])


def _rule_solvable_share(b2_rows: List[Dict]) -> str:
    """How much of B2 the RULE parser already gets right.

    B2 exists to measure phrasings the rule parser cannot handle. Under prompt v1
    this was **59%** — the prompt pinned key AND value verbatim, so paraphrases
    could barely leave the rules' own `my <key> is <value>` frame, and a neural win
    on that battery would not have demonstrated the claim. Reported every build so
    the defect cannot silently return.
    """
    if not b2_rows:
        return "n/a (B2 empty)"
    solved = 0
    for r in b2_rows:
        ctx = r.get("context") or {}
        pred = rule_backend.parse_op(
            r["text"], focus_key=ctx.get("focus_key"),
            awaiting_value_for=ctx.get("awaiting_value_for"),
            patterns=[tuple(p) for p in ctx.get("patterns", [])])
        gold = {"op": r["gold_op"], **r["gold_fields"]}
        solved += pred == gold
    return f"{solved}/{len(b2_rows)} = {solved / len(b2_rows):.1%}"


def _vet_paraphrase(row: Dict) -> Optional[str]:
    """Return a rejection reason, or None to keep.

    (a) a round-trip critic verdict of "disagree" (paraphrase.py --critic)
        rejects outright — an independent re-read failed to recover the gold
        meaning; rows with no critic verdict (older files, echo backend,
        non-observe golds -> "unclear") are unaffected;
    (b) the rule parser recovers the gold op exactly -> keep;
    (c) otherwise, for observe golds: the value must survive verbatim (no slot
        mutation), the rule parser must NOT parse it as some other committing
        op, and the strength/frequency cues must match the gold — with one
        deliberate ASYMMETRY, below;
    (d) non-observe golds keep only on exact rule parse-back — conservative by
        design;
    (e) caller dedups.

    The strength check is asymmetric (2026-07-28 amendment) because the cue
    lexicon is only reliable in one direction. A cue it FINDS is really there
    (high precision): a paraphrase that added "actually" or "maybe" changed
    the evidence, not just the phrasing — reject. But `perception.strength`
    returns "confirmed" as its FALL-THROUGH default, so on a correction gold
    "parsed=confirmed" is ignorance, not a reading: the corrective force is
    expressed in words the lexicon lacks. That is a detection failure — the
    exact phenomenon B2 exists to carry — and rejecting such rows in
    proportion to the lexicon's blind spots was the CRM propensity bias /
    vet circularity (docs/REGRET_RESEARCH.md §3). Keep them.
    """

    from mercy_v4 import perception

    gold = row["gold"]
    critic = (row.get("bootstrap") or {}).get("critic")
    if critic == "disagree":
        # round-trip critic (paraphrase.py --critic) failed to recover the gold
        # key/value from the paraphrase text. Cheap to check before parsing.
        # Missing/"unclear"/"agree" all pass through.
        return "critic-reject"
    text = row["text"].lower()
    parsed = _parse_with_context(row)
    if parsed == gold:
        return None
    if gold["op"] != "observe":
        return "op-mismatch"
    if gold["value"] not in text:
        return "slot-mutation"
    if parsed["op"] != "abstain":
        return "op-mismatch"      # rules parse it as a DIFFERENT committing op
    lexicon_strength = perception.strength(row["text"])
    if lexicon_strength != gold["strength"]:
        detection_failure = (gold["strength"] == "correction"
                             and lexicon_strength == "confirmed")
        if not detection_failure:
            return "strength-shift"
    if perception.frequency(row["text"]) != gold["frequency"]:
        return "frequency-shift"
    return None


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=20260726)
    ap.add_argument("--split-seed", type=int, default=42)
    ap.add_argument("--paraphrases", type=Path, nargs="+", default=None,
                    help="One or more JSONL files of LLM paraphrase rows "
                         "(text/gold/context/family/source_id) from the offline "
                         "bootstrap pass. The production build needs BOTH sides: "
                         "paraphrases_b2.jsonl (held families) and "
                         "paraphrases_train.jsonl (train side). Files are "
                         "concatenated in the order given; dedup is unchanged "
                         "and spans all of them.")
    args = ap.parse_args(argv)

    split_rng = random.Random(args.split_seed)

    # -- generate + verify ------------------------------------------------------
    positives: List[Dict] = []
    negatives: List[Dict] = []
    misfires: Counter = Counter()
    for row in schemata.all_rows():
        # valence.* included (2026-07-28): routing them through the positives
        # path parse-verified them against the RULE parser and dropped the 105
        # phrasings it cannot recognise — reintroducing the vet circularity —
        # then leaked the survivors into train instead of B3, leaving the
        # amendment's B3-valence scorecard rows unmeasurable.
        if row["family"].startswith(NEGATIVE_FAMILY_PREFIXES):
            negatives.append(row)
            continue
        if _parse_with_context(row) == row["gold"]:
            positives.append(row)
        else:
            misfires[row["family"]] += 1

    # -- dedup (normalized text + gold) ------------------------------------------
    seen: set = set()
    deduped: List[Dict] = []
    dupes = 0
    for row in positives + negatives:
        sig = (_norm(row["text"]), json.dumps(row["gold"], sort_keys=True),
               _norm(row["context"].get("focus_key") or ""))
        if sig in seen:
            dupes += 1
            continue
        seen.add(sig)
        deduped.append(row)
    positives = [r for r in deduped if not r["family"].startswith(NEGATIVE_FAMILY_PREFIXES)]
    negatives = [r for r in deduped if r["family"].startswith(NEGATIVE_FAMILY_PREFIXES)]

    # -- splits --------------------------------------------------------------------
    pos_families = {r["family"] for r in positives}
    train_fams, held_fams = _family_split_by_op(
        positives, POSITIVE_FAMILY_HOLDOUT_FRAC, split_rng)

    held_values: set = set()
    for key, pool in schemata.KEY_POOLS.items():
        vals = sorted(pool)
        split_rng.shuffle(vals)
        held_values.update(vals[: round(len(vals) * FILLER_HOLDOUT_FRAC)])

    train_rows: List[Dict] = []
    b1_rows: List[Dict] = []
    requests: List[Dict] = []
    for row in positives:
        fam = row["family"]
        uses_held_filler = row["fillers"].get("value") in held_values
        if fam in held_fams:
            requests.append({**row, "split_hint": "b2"})   # structural holdout
        else:
            requests.append({**row, "split_hint": "train"})
            if uses_held_filler:
                b1_rows.append(row)       # train family, unseen value
            else:
                train_rows.append(row)

    trap_rows = [r for r in negatives if r["family"].startswith("trap.")]
    junk_rows = [r for r in negatives if r["family"].startswith("junk.")]
    valence_rows = [r for r in negatives if r["family"].startswith("valence.")]
    tr_keep, tr_held = _family_split_until(
        {r["family"] for r in trap_rows}, trap_rows, B3_MIN_TRAP_ROWS, split_rng)
    ju_keep, ju_held = _family_split_until(
        {r["family"] for r in junk_rows}, junk_rows, B3_MIN_JUNK_ROWS, split_rng)
    va_keep, va_held = _family_split_until(
        {r["family"] for r in valence_rows}, valence_rows, B3_MIN_VALENCE_ROWS, split_rng)
    train_neg_fams = tr_keep | ju_keep | va_keep
    b3_fams = tr_held | ju_held | va_held
    b3_rows: List[Dict] = []
    for row in negatives:
        if row["family"] in train_neg_fams:
            train_rows.append(row)
        else:
            b3_rows.append(row)

    # -- bootstrap paraphrases (optional) ------------------------------------------
    b2_rows: List[Dict] = []
    vetting: Counter = Counter()
    para_rows_in: List[Dict] = []
    for para_path in (args.paraphrases or []):
        if not para_path.exists():
            continue
        with para_path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    para_rows_in.append(json.loads(line))

    # Load EVERY file first, then vet once over the union. Vetting inside the
    # per-file loop re-vets all previously-loaded rows on each subsequent file
    # and resets `para_seen`, so dedup cannot catch the repeats: with two files
    # the B2-side rows were emitted twice and B2 doubled 2,973 -> 5,946,
    # breaking the frozen hash. Caught by the hash check on the first two-file
    # build; the single-file path was never affected.
    para_seen: set = set()
    for row in para_rows_in:
        gold = row["gold"]
        if gold.get("value") in held_values:
            # a paraphrase carrying a B1-holdout value would leak the
            # lexical holdout into training
            vetting["held-filler"] += 1
            continue
        reason = _vet_paraphrase(row)
        sig = (_norm(row["text"]), json.dumps(row["gold"], sort_keys=True))
        if reason is None and sig in para_seen:
            reason = "duplicate"
        if reason is None:
            para_seen.add(sig)
            row["provenance"] = "llm-paraphrase"
            if row["family"] in held_fams:
                b2_rows.append(row)
            else:
                train_rows.append(row)
            vetting["kept"] += 1
        else:
            vetting[reason] += 1

    # -- recombination pass (2026-07-31, TRAINING_SPEC §6) ---------------------------
    # Slot-swap values across KEPT TRAIN paraphrase rows within the same key:
    # gold recomputed by construction, cues untouched by a value substitution,
    # and substitutes are drawn from the key's pool minus B1's held-out values.
    # Scaffold rows need no recombination (they are already full cross
    # products); B2-side rows are excluded by operating on train_rows only.
    # Runs on its own RNG so battery shuffles/hashes are untouched.
    recomb_kept = 0
    if para_rows_in:
        recomb_rng = random.Random(args.seed + 1)
        train_texts = {_norm(r["text"]) for r in train_rows}
        new_rows: List[Dict] = []
        for row in [r for r in train_rows
                    if r.get("provenance") == "llm-paraphrase"
                    and r["gold"].get("op") == "observe"]:
            gold = row["gold"]
            key, value = gold.get("key"), gold.get("value")
            if not key or not value:
                continue
            pool = [v for v in schemata.KEY_POOLS.get(key, [])
                    if v != value and v not in held_values]
            recomb_rng.shuffle(pool)
            for sub in pool[:RECOMB_PER_ROW]:
                new_text = re.sub(re.escape(value), sub, row["text"],
                                  count=1, flags=re.IGNORECASE)
                new_gold = {**gold, "value": sub}
                if _norm(new_text) in train_texts:
                    continue
                train_texts.add(_norm(new_text))
                new_rows.append({**row, "text": new_text, "gold": new_gold,
                                 "provenance": "recombination",
                                 "source_id": row.get("source_id")})
                recomb_kept += 1
        train_rows.extend(new_rows)

    # -- B4: unseen-key battery (2026-07-28 amendment) --------------------------------
    # Generated OUTSIDE all_rows()/the split machinery so its keys cannot leak
    # into train, requests, or any other battery. Scaffold templates, so the
    # parse-back misfire check applies (a template bug fails loudly here); the
    # rule parser is open-vocabulary by construction, which is exactly the
    # property B4 exists to demand of the neural replacement.
    b4_rows: List[Dict] = []
    b4_misfires: Counter = Counter()
    for row in schemata.unseen_key_rows():
        if _parse_with_context(row) == row["gold"]:
            b4_rows.append(row)
        else:
            b4_misfires[row["family"]] += 1

    # -- B5: the capability battery (docs/B5_CAPABILITY_BATTERY.md) -------------------
    # NOT parse-verified, and that is the whole point. B4 can be filtered against
    # the rule parser because its warrant is key novelty, which the rules handle
    # by construction. B5's warrant is the OPPOSITE: it deliberately carries
    # phrasings the rules cannot recover ("what's on file about me?", "you put
    # words in my mouth"), because a battery built only from rule-solvable text
    # cannot separate a model from the rules it replaces. Filtering here would
    # keep only the near-scaffold rows and rebuild the asymmetric vet
    # (REGRET_RESEARCH §3) for a fourth time — the failure this repo has already
    # paid for at c0, at c1, and in the original valence routing.
    #
    # Gold is safe without a filter because these rows are HAND-WRITTEN in
    # schemata: the pair is constructed, not inferred, so there is no drift to
    # detect. Scaffold-only for this delivery; a paraphrase layer needs its own
    # vetting design first (c3 cannot judge these ops — its extraction prompt
    # asks for value/frequency, which four of the five blocks do not have).
    b5_rows = list(schemata.capability_rows())

    # -- final ordering, ids, write --------------------------------------------------
    # 2026-08-11 re-pin amendment (STUDY_NOTES §32): finalize no longer draws
    # from one shared gen_rng — train finalizes first and its growth used to
    # shift the shuffle stream for every battery after it (Blocker 3). Train
    # keeps a shuffle but on its OWN per-split RNG; batteries and requests are
    # written in canonical content order, so their hashes now change only when
    # their CONTENT changes, never when train grows.
    def finalize(rows: List[Dict], split: str, provenance: Optional[str] = None) -> List[Dict]:
        rows = list(rows)
        if split == "train":
            random.Random(f"{args.seed}:{split}").shuffle(rows)
        else:
            rows.sort(key=lambda r: json.dumps(
                {"text": r["text"], "gold": r["gold"],
                 "context": r["context"], "family": r["family"],
                 "provenance": r.get("provenance") or provenance or "scaffold"},
                sort_keys=True))
        out = []
        for i, row in enumerate(rows):
            out.append(_out_row(f"{split}-{i:05d}", row, split,
                                row.get("provenance") or provenance or "scaffold"))
        return out

    train_out = finalize(train_rows, "train")
    b1_out = finalize(b1_rows, "b1")
    b2_out = finalize(b2_rows, "b2", provenance="llm-paraphrase")
    b3_out = finalize(b3_rows, "b3")
    req_out = finalize(requests, "request")
    b4_out = finalize(b4_rows, "b4")

    # B5 exclusions, applied BEFORE finalize so ids stay dense.
    #
    # (a) held-out values: B1's lexical holdout keeps these out of TRAIN, so a B5
    #     row using one is partly testing lexical novelty rather than capability
    #     — a failure would be unattributable between "cannot do self_query" and
    #     "never saw the word swahili". B1 and B4 own novelty; B5 must not.
    # (b) exact duplicates of a B1-B4 row (same text AND gold AND op): those rows
    #     are already scored elsewhere, so counting them again would make part of
    #     B5's number a restatement of another battery's. Text-only overlap is
    #     KEPT — "climbing" answering a clarification about the AGENT's hobby is a
    #     different row from the same word answering one about the user's.
    _b5_prior = {(_norm(r["text"]), json.dumps(r["gold_fields"], sort_keys=True),
                  r["gold_op"]) for r in b1_out + b2_out + b3_out + b4_out}
    b5_dropped: Counter = Counter()
    _b5_keep: List[Dict] = []
    for row in b5_rows:
        if row["gold"].get("value") in held_values:
            b5_dropped["held-value"] += 1
        elif (_norm(row["text"]), json.dumps(_gold_fields(row["gold"]), sort_keys=True),
              row["gold"]["op"]) in _b5_prior:
            b5_dropped["duplicate-of-other-battery"] += 1
        else:
            _b5_keep.append(row)
    b5_rows = _b5_keep
    b5_out = finalize(b5_rows, "b5")

    # leakage guard: B4's whole warrant is key novelty, so verify it every build
    b4_keys = set(schemata.UNSEEN_KEY_POOLS)
    other_rows = train_out + b1_out + b2_out + b3_out + req_out
    b4_key_leaks = sorted(
        b4_keys & {r["gold_fields"].get("key") or "" for r in other_rows})
    b4_text_leaks = sorted(
        k for k in b4_keys if any(k in r["text"].lower() for r in other_rows))

    # B5 leakage guards (spec §5): it must not borrow B4's key novelty, must not
    # leak B1's lexical holdout, and must not duplicate a row another battery
    # already scores — otherwise its numbers are partly a restatement of theirs.
    b5_key_leaks = sorted(
        b4_keys & {r["gold_fields"].get("key") or "" for r in b5_out})
    b5_value_leaks = sorted(
        held_values & {r["gold_fields"].get("value") or "" for r in b5_out})
    _sig = lambda r: (_norm(r["text"]), json.dumps(r["gold_fields"], sort_keys=True))
    b5_dupes = sorted(
        {_sig(r) for r in b5_out}
        & {_sig(r) for r in b1_out + b2_out + b3_out + b4_out})

    # -- stratified sampling weights (TRAINING_SPEC §4) --------------------------------
    # Inverse op-frequency, clipped so rare ops cannot dominate and easy
    # abundant ops (abstain) cannot starve the rest: without reweighting the
    # model learns "when in doubt, abstain" — passes G2, fails G1.
    op_counts = Counter(r["gold_op"] for r in train_out)
    total_rows = max(1, len(train_out))
    sampling_weights = {
        op: round(max(0.25, min(3.0, total_rows / (len(op_counts) * n))), 4)
        for op, n in sorted(op_counts.items())}
    sw_payload = json.dumps(
        {"note": "per-op sampling weights for the training batch sampler "
                 "(inverse frequency, clipped to [0.25, 3.0]); TRAINING_SPEC §4",
         "op_counts": dict(sorted(op_counts.items())),
         "weights": sampling_weights},
        indent=2, sort_keys=True) + "\n"
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "sampling_weights.json").write_text(sw_payload, encoding="utf-8")
    sw_hash = hashlib.sha256(sw_payload.encode("utf-8")).hexdigest()[:16]

    out = args.out
    hashes = {
        "train.jsonl": _write_jsonl(out / "train.jsonl", train_out),
        "sampling_weights.json": sw_hash,
        "paraphrase_requests.jsonl": _write_jsonl(out / "paraphrase_requests.jsonl", req_out),
        "batteries/b1_scaffold_replay.jsonl": _write_jsonl(out / "batteries" / "b1_scaffold_replay.jsonl", b1_out),
        "batteries/b2_paraphrase_holdout.jsonl": _write_jsonl(out / "batteries" / "b2_paraphrase_holdout.jsonl", b2_out),
        "batteries/b3_negative.jsonl": _write_jsonl(out / "batteries" / "b3_negative.jsonl", b3_out),
        "batteries/b4_unseen_key.jsonl": _write_jsonl(out / "batteries" / "b4_unseen_key.jsonl", b4_out),
        "batteries/b5_capability.jsonl": _write_jsonl(out / "batteries" / "b5_capability.jsonl", b5_out),
    }

    # -- stats report ------------------------------------------------------------------
    fam_counts = Counter(r["family"].split(".")[0] for r in train_out)
    b3_trap = sum(1 for r in b3_out if r["family"].startswith("trap."))
    b3_junk = sum(1 for r in b3_out if r["family"].startswith("junk."))
    b3_valence = sum(1 for r in b3_out if r["family"].startswith("valence."))
    neg_share = sum(1 for r in train_out if r["gold_op"] in ("abstain", "clarify", "valence")) / max(1, len(train_out))
    token_est = sum(len(r["text"]) + 40 for r in train_out)

    lines = [
        "# Parser corpus stats report",
        "",
        f"seeds: generator={args.seed} split={args.split_seed}",
        f"paraphrases input: "
        f"{', '.join(str(p) for p in args.paraphrases) if args.paraphrases else 'NONE — bootstrap pass pending'}",
        "",
        "## rows",
        f"- train: {len(train_out)} (est. {token_est/1e6:.1f}M input bytes before packing; epochs multiply this)",
        f"- B1 scaffold-replay: {len(b1_out)}",
        f"- B2 paraphrase-holdout: {len(b2_out)}"
        + ("" if b2_out else "  **PENDING: run the bootstrap LLM pass on paraphrase_requests.jsonl**"),
        f"- B3 negative: {len(b3_out)} (trap {b3_trap} / junk {b3_junk} / valence {b3_valence})",
        f"- B4 unseen-key: {len(b4_out)} ({len(b4_keys)} keys in no training row or other battery)",
        f"- B5 capability: {len(b5_out)} (diagnostic, not a gate; scaffold-only delivery)",
        # Split by `split_hint`, NOT totalled. The label once read "(held-out
        # families): 3728" while only 822 of those rows were held-out-family
        # requests — a 4.5x overstatement of the pool B2 can actually be built
        # from, which made B2's >=2,000 target look far closer than it was.
        f"- paraphrase requests: {len(req_out)} total "
        f"({sum(1 for r in req_out if r.get('split_hint') == 'b2')} held-out-family "
        f"-> B2, {sum(1 for r in req_out if r.get('split_hint') == 'train')} -> train)",
        f"- negative share of train: {neg_share:.1%}",
        "",
        "## integrity",
        f"- scaffold misfires dropped: {sum(misfires.values())} {dict(misfires) if misfires else ''}",
        f"- B4 misfires dropped: {sum(b4_misfires.values())} {dict(b4_misfires) if b4_misfires else ''}",
        f"- B4 keys appearing as a gold key in any other split: {b4_key_leaks or 'NONE'}",
        f"- B4 keys appearing as a substring of any other split's text: {b4_text_leaks or 'NONE'}",
        f"- B5 rows borrowing a B4 key: {b5_key_leaks or 'NONE'}",
        f"- B5 rows leaking a B1 held-out value: {b5_value_leaks or 'NONE'}",
        f"- B5 rows duplicating another battery (text+gold): {len(b5_dupes)}",
        f"- B5 rows excluded at build: {dict(b5_dropped) or 'none'}",
        f"- B5 is NOT parse-verified by design (it carries rule-blind phrasings; filtering would rebuild the asymmetric vet)",
        # The dedup pass covers PARAPHRASES only. The old line read
        # "duplicates removed: 0" with no scope, which implied the scaffold had been
        # deduped too — it had not, and train carried 359 repeated rows.
        f"- duplicate paraphrases removed: {dupes} (dedup covers paraphrases only)",
        f"- recombination rows added to train: {recomb_kept} "
        f"(slot-swapped from kept train paraphrases, <= {RECOMB_PER_ROW} subs/row)",
        f"- repeated scaffold texts in train: {len(train_out) - len({r['text'] for r in train_out})}"
        f" extra rows over {len({r['text'] for r in train_out})} distinct texts"
        " (label-consistent; they up-weight, they do not conflict)",
        f"- paraphrase vetting: {dict(vetting) if vetting else 'n/a'}",
        # Lexical exposure is NOT label leakage, but it should be visible rather than
        # implied by the bare "held-out values" list below.
        f"- held-out values appearing as an exact gold value in train: "
        f"{sorted(held_values & {(r['gold_fields'].get('value') or '').lower() for r in train_out}) or 'NONE'}",
        f"- held-out values appearing only as SUBSTRINGS in train text: "
        f"{sorted(v for v in held_values if any(v in r['text'].lower() for r in train_out))}",
        f"- B2 rule-solvability (share of B2 the RULE parser already recovers; the "
        f"whole point of B2 is phrasing rules cannot handle, so lower is better): "
        f"{_rule_solvable_share(b2_out)}",
        "",
        "## splits",
        f"- positive families: {len(train_fams)} train / {len(held_fams)} held "
        f"(held: {sorted(held_fams)})",
        f"- negative families: {len(train_neg_fams)} train / {len(b3_fams)} B3",
        f"- held-out values (B1 lexical holdout): {sorted(held_values)}",
        "",
        "## file hashes (record these in the preregistration scorecard)",
    ]
    lines += [f"- {name}: {h}" for name, h in hashes.items()]
    lines += ["", "## train family groups",]
    lines += [f"- {k}: {v}" for k, v in sorted(fam_counts.items())]
    lines += ["", "## op distribution (train)",
              f"- sampling weights: {sampling_weights}"]
    cov_rows = [{"gold": {"op": r["gold_op"], **r["gold_fields"]},
                 "context": r["context"], "text": r["text"]} for r in train_out]
    cov = coverage.coverage_report(cov_rows)
    sparse = coverage.sparse_cells(cov, threshold=20)
    lines += ["", f"coverage: {len(cov)} cells occupied, "
              f"{len(sparse)} sparse (< 20 rows) — sparse cells direct new generation"]
    lines += coverage.render(cov)
    (out / "stats_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines[:20]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
