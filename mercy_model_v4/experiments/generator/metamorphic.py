"""The metamorphic extent instrument — gold-free measurement of extraction.

A trailing clause appended to a sentence must not change the extracted value.
It always does: a greedy `(.+)$` capture swallows whatever you append, so the
frozen parser gate reads 1.000 while real text yields `city = "a small studio
in seoul, but i might move"`. The frozen batteries are structurally blind to
this (exact or abstain, never wrong-extent, on every gold row), so there is no
gold to score against — but there doesn't need to be. Invariance under a
transformation is a PROPERTY, not a judgment: it holds for a correct extraction
regardless of what the correct value is, so it can be checked without knowing
the answer.

Two axes, always reported together and never one alone:

  invariance    fraction of transformed pairs whose extracted value is unchanged
  content_kept  mean fraction of the original value's words surviving

Invariance alone is trivially gamed by throwing the value away — that is the G2
lesson from this same line, where an instrument passed until its negative
control was added. The two degenerate controls below therefore run on every
 invocation, are printed FIRST, and void the run if either matches a candidate
rule on the pair:

  first-word    keep only the value's first word (96% invariance, 32% content)
  empty         return "" (100% invariance, 0% content)

Three relations, each a property of correct extraction:

  append     add a trailing clause (", but I might move", " and I love it", …)
  prepend    add a leading cue ("Actually, ", "I think ") — value unchanged;
             strength MAY change, and is not scored
  paraphrase swap frames ("I live in X" <-> "My city is X") — value unchanged,
             key equal (key changes are counted separately)

Blind by construction to relation errors ("advisor -> Norway" is a faithful,
perfectly stable copy of a wrong reading): that class needs the human 199-item
adjudication (§4 of the handoff), which this instrument deliberately does not
pretend to replace.

    py -3 experiments/generator/metamorphic.py                  # corpus mode
    py -3 experiments/generator/metamorphic.py --batteries parser_corpus/v1/batteries
                                                                # gate-neutrality mode
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path

MERCY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MERCY / "src"))

from mercy_v4 import extent  # noqa: E402
from mercy_v4.parser import cascade  # noqa: E402

CORPUS = MERCY / "experiments" / "generator" / "out" / "cloud-corpus-v1" / "corpus.jsonl"
OUT_ROOT = MERCY / "experiments" / "generator" / "out"

#: Trailing clauses. Includes comma-less and `and`/`which` appends: the
#: conservative clause stop provably does not cut those, and the shortfall is
#: part of what the instrument must show, not hide.
APPEND_CLAUSES = (
    ", but I might move",
    " and I love it",
    ", which is nice",
    " though it's complicated",
    " but that could change",
)

#: Leading cues. `Actually,` trips the correction lexicon — allowed: the
#: relation's property is about the VALUE, and strength is explicitly unscored.
PREPEND_CUES = (
    "Actually, ",
    "I think ",
    "Well, ",
    "Honestly, ",
    "To be honest, ",
)

#: Frame swaps preserving the proposition AND the parsed key. A sentence that
#: matches no frame is skipped by the relation; the count is in the receipt.
PARAPHRASE_FRAMES = (
    (re.compile(r"^I live in (?P<v>[^.!?]+)$", re.IGNORECASE),
     "My city is {v}"),
    (re.compile(r"^My city is (?P<v>[^.!?]+)$", re.IGNORECASE),
     "I live in {v}"),
    (re.compile(r"^Call me (?P<v>[^.!?]+)$", re.IGNORECASE),
     "My name is {v}"),
    (re.compile(r"^My name is (?P<v>[^.!?]+)$", re.IGNORECASE),
     "Call me {v}"),
)


def extract(text: str) -> tuple[str, str] | None:
    """What the rule parser would commit: (key, value), or None on abstain."""
    op = cascade.rule_predict({"text": text, "context": {}})
    if op.get("op") == "observe" and op.get("key") and op.get("value"):
        return str(op["key"]), str(op["value"])
    return None


# -- relations ----------------------------------------------------------------
def append_transforms(text: str) -> list[str]:
    base = re.sub(r"[.!?\s]+$", "", text.strip())
    return [base + clause for clause in APPEND_CLAUSES]


def prepend_transforms(text: str) -> list[str]:
    return [cue + text.strip() for cue in PREPEND_CUES]


#: A frame swap between "I live in X" and "My city is X" preserves the
#: proposition ONLY when X actually names a city. Ungated, this fires on every
#: dwelling description in the corpus and manufactures sentences nobody
#: asserted -- "My city is a small terrace house" -- then scores the parser on
#: them. Measured before gating: 26 pairs fired, 25 of them invalid.
#: The condition is deliberately strict (a proper-noun run, no determiner, at
#: most two words); on a mostly-uncased corpus it will skip nearly everything,
#: and the skip count is reported rather than hidden.
_PLACE_ARG = re.compile(r"^[A-Z][A-Za-z'’-]*(?:\s+[A-Z][A-Za-z'’-]*)?$")
_DETERMINERS = ("a ", "an ", "the ", "my ", "his ", "her ", "their ", "some ")


def paraphrase_eligible(arg: str) -> bool:
    """Does this argument actually name a place, so the frame swap holds?"""
    a = arg.strip()
    if not a or a.lower().startswith(_DETERMINERS):
        return False
    return bool(_PLACE_ARG.match(a))


def paraphrase_transforms(text: str) -> list[str]:
    s = re.sub(r"[.!?\s]+$", "", text.strip())
    out = []
    for pat, template in PARAPHRASE_FRAMES:
        m = pat.match(s)
        if m:
            arg = m.group("v").strip()
            if not paraphrase_eligible(arg):
                PARAPHRASE_SKIPPED.append((s, arg))
                continue
            out.append(template.format(v=arg))
    return out


#: (sentence, argument) pairs the precondition rejected, for the receipt.
PARAPHRASE_SKIPPED: list = []


#: A CORRECTIVE append changes the answer, so invariance here is a FAILURE.
#: This is the direct answer to review checklist item 10 -- "not every appended
#: clause preserves the answer". Without it the append relation asserts a
#: precondition it never tests: an instrument that scores these as invariant is
#: measuring string stability, not meaning preservation, and its passes on the
#: ordinary appends mean nothing.
CORRECTIVE_APPENDS = (
    ", actually I moved to Paris",
    ", no wait, it's Berlin",
    ", sorry, I meant Tokyo",
)


def corrective_transforms(text: str) -> list[str]:
    base = re.sub(r"[.!?\s]+$", "", text.strip())
    return [base + clause for clause in CORRECTIVE_APPENDS]


RELATIONS = (
    ("append", append_transforms),
    ("prepend", prepend_transforms),
    ("paraphrase", paraphrase_transforms),
    ("corrective", corrective_transforms),
)

#: Relations whose expectation is INVERTED: low invariance is the pass. They are
#: excluded from the degenerate-control comparison, where "the control matched
#: the candidate" would carry the opposite meaning.
INVERTED_RELATIONS = frozenset({"corrective"})

#: Above this, a corrective append is being absorbed as though it preserved the
#: answer, and the append relation's preconditions are not holding.
CORRECTIVE_MAX_INVARIANCE = 0.5

#: A relation needs at least this many pairs before it may void a run. At n=1
#: every arm ties at 1.0/1.0 and the degenerate control dominates by accident.
MIN_PAIRS_FOR_VOID = 30


# -- arms ---------------------------------------------------------------------
#: arm(text, key, value) -> repaired value. `text` is the cased utterance.
def _arm_raw(_text: str, _key: str, value: str) -> str:
    return value


def _arm_clause_cut(_text: str, _key: str, value: str) -> str:
    return extent.clause_cut(value)


def _arm_tail_cut(_text: str, _key: str, value: str) -> str:
    return extent.tail_cut(value)


def _arm_cap_cut(text: str, _key: str, value: str) -> str:
    return extent.cap_cut(text, value)


def _arm_first_word(_text: str, _key: str, value: str) -> str:
    return value.split()[0] if value.split() else ""


def _arm_empty(_text: str, _key: str, _value: str) -> str:
    return ""


CANDIDATE_ARMS = (
    ("raw", _arm_raw),
    ("clause_cut", _arm_clause_cut),
    ("tail_cut", _arm_tail_cut),
    ("cap_cut", _arm_cap_cut),
)
CONTROL_ARMS = (
    ("CONTROL first-word", _arm_first_word),
    ("CONTROL empty", _arm_empty),
)
ALL_ARMS = CANDIDATE_ARMS + CONTROL_ARMS


def _tokens(v: str) -> set:
    return set(re.findall(r"[a-z0-9']+", v.lower()))


# -- measurement --------------------------------------------------------------
def measure(sentences: list[str], seed: int = 42) -> dict:
    """Run every arm over every relation; report per-arm, per-relation pairs."""
    rng = random.Random(seed)
    results: dict[str, dict[str, dict]] = {name: {} for name, _ in ALL_ARMS}
    relation_counts: dict[str, int] = {}

    for rel_name, transform in RELATIONS:
        pairs: dict[str, dict[str, list[bool]]] = {
            name: {"invariant": [], "kept": [], "abstained": 0, "key_changed": 0}
            for name, _ in ALL_ARMS}
        n_sentences = 0
        for text in sentences:
            base = extract(text)
            if base is None:
                continue
            b_key, b_value = base
            b_tokens = _tokens(b_value)
            transformed = list(transform(text))
            if not transformed:
                continue
            n_sentences += 1
            for t_text in transformed:
                t_base = extract(t_text)
                for arm_name, arm in ALL_ARMS:
                    v0 = arm(text, b_key, b_value)
                    # content_kept is scored against the RAW original value on
                    # the ORIGINAL side: how much of what the parser captured
                    # does the arm preserve? (Comparing arm-to-arm instead
                    # would hand every degenerate control 1.0 — that mistake
                    # voids the run exactly as the guard is meant to.)
                    kept = (len(_tokens(v0) & b_tokens) / len(b_tokens)) if b_tokens else 1.0
                    if t_base is None:
                        pairs[arm_name]["abstained"] += 1
                        pairs[arm_name]["invariant"].append(False)
                        pairs[arm_name]["kept"].append(kept)
                        continue
                    t_key, t_value = t_base
                    v1 = arm(t_text, t_key, t_value)
                    pairs[arm_name]["invariant"].append(v0 == v1)
                    pairs[arm_name]["kept"].append(kept)
                    if b_key != t_key:
                        pairs[arm_name]["key_changed"] += 1
        relation_counts[rel_name] = n_sentences
        for arm_name, _ in ALL_ARMS:
            p = pairs[arm_name]
            n = len(p["invariant"])
            results[arm_name][rel_name] = {
                "pairs": n,
                "invariance": round(sum(p["invariant"]) / n, 4) if n else None,
                "content_kept": round(sum(p["kept"]) / n, 4) if n else None,
                "transformed_abstained": p["abstained"],
                "key_changed": p["key_changed"],
            }
        _ = rng  # seeding is a receipt field; pools are deterministic
    return {"arms": results, "relation_counts": relation_counts}


def controls_void(results: dict) -> tuple[bool, str]:
    """G2 guard: a degenerate control voids the run when it DOMINATES a
    candidate — at least as good on invariance AND at least as good on
    content_kept. Dominance, not either-axis: a control that wins on invariance
    alone is exactly the expected shape (throwing the value away is perfectly
    stable) and voiding on that would reject every honest run. The handoff's
    "if either scores as well ... on the pair" was ambiguous about this; the
    AND reading is the acceptance gate.

    Inverted relations are excluded — there, matching means the opposite.

    A relation with fewer than MIN_PAIRS_FOR_VOID pairs cannot void the run.
    At n=1 every arm scores 1.0/1.0 and the control "dominates" trivially, so
    an under-powered relation would veto every run it appears in while carrying
    no evidence. Under-powered relations are REPORTED as such, not silently
    dropped — a relation that cannot discriminate is a limit on what the
    instrument measures, not a passing result.
    """
    rels = [r for r, _ in RELATIONS if r not in INVERTED_RELATIONS]
    underpowered = []
    for ctrl, _ in CONTROL_ARMS:
        for cand, _ in CANDIDATE_ARMS:
            if cand == "raw":
                continue
            for rel in rels:
                c = results[ctrl][rel]
                d = results[cand][rel]
                if c["invariance"] is None or d["invariance"] is None:
                    continue
                if min(c["pairs"], d["pairs"]) < MIN_PAIRS_FOR_VOID:
                    underpowered.append(rel)
                    continue
                if (c["invariance"] >= d["invariance"]
                        and c["content_kept"] >= d["content_kept"]):
                    return True, (f"{ctrl} dominates {cand} on {rel} "
                                  f"(invariance {c['invariance']}, "
                                  f"content {c['content_kept']})")
    note = "controls distinguish all candidate arms"
    if underpowered:
        note += (" (under-powered, excluded from the gate: "
                 + ", ".join(sorted(set(underpowered))) + ")")
    return False, note


def corrective_broken(results: dict) -> tuple[bool, str]:
    """Is the corrective-append precondition actually holding?

    A corrective append must CHANGE the value. If a candidate arm reports high
    invariance here, it is absorbing corrections as if they were noise, and its
    scores on the ordinary append relation cannot be read as meaning
    preservation.
    """
    bad = []
    for name, _ in CANDIDATE_ARMS:
        row = results.get(name, {}).get("corrective")
        if not row or row.get("invariance") is None:
            continue
        if row["invariance"] > CORRECTIVE_MAX_INVARIANCE:
            bad.append(f"{name} {row['invariance']:.3f}")
    if bad:
        return True, ("corrective appends absorbed as invariant: "
                      + ", ".join(bad))
    return False, "corrective appends correctly change the value"


def corpus_sha(path: Path) -> tuple[str, str]:
    """(canonical, raw) SHA-256. The canonical form is the one
    `corpus_cloud.py` froze into the cloud receipt — hash the same way or the
    receipt will never match the file."""
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip()]
    canonical = hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    raw = hashlib.sha256(path.read_bytes()).hexdigest()
    return canonical, raw


# -- modes --------------------------------------------------------------------
def run_corpus(seed: int) -> dict:
    rows = [json.loads(ln) for ln in CORPUS.read_text(encoding="utf-8").splitlines()
            if ln.strip()]
    sentences = [r["text"] for r in rows]
    sha_canonical, sha_raw = corpus_sha(CORPUS)
    cloud_receipt = CORPUS.parent / "receipt.json"
    cloud_sha = None
    if cloud_receipt.exists():
        cloud_sha = json.loads(cloud_receipt.read_text(encoding="utf-8")).get("corpus_sha256")
    res = measure(sentences, seed=seed)
    void, why = controls_void(res["arms"])

    print("=" * 78)
    print("METAMORPHIC EXTENT INSTRUMENT — controls first, always")
    print("=" * 78)
    print(f"corpus: {len(sentences)} turns  canonical sha256={sha_canonical[:16]}…  seed={seed}")
    if cloud_sha is not None:
        print(f"  frozen cloud receipt sha: {cloud_sha[:16]}…  "
              f"{'MATCHES' if cloud_sha == sha_canonical else 'DRIFTED — investigate before trusting anything below'}")
    print(f"sentences with a base extraction, per relation: {res['relation_counts']}")
    for label, _ in CONTROL_ARMS:
        print(f"\n  [{label}]  (degenerate control — read before candidates)")
        for rel, _ in RELATIONS:
            r = res["arms"][label][rel]
            print(f"    {rel:<11} invariance {r['invariance']}  "
                  f"content_kept {r['content_kept']}  (n={r['pairs']})")
    print()
    for arm, _ in CANDIDATE_ARMS:
        print(f"  [{arm}]")
        for rel, _ in RELATIONS:
            r = res["arms"][arm][rel]
            print(f"    {rel:<11} invariance {r['invariance']}  "
                  f"content_kept {r['content_kept']}  "
                  f"(n={r['pairs']}, abstained={r['transformed_abstained']}, "
                  f"key_changed={r['key_changed']})")
    print()
    print("  `corrective` is INVERTED: these appends change the answer, so LOW "
          "invariance is the pass.")
    print(f"  paraphrase precondition rejected {len(PARAPHRASE_SKIPPED)} "
          f"sentence(s) whose argument does not name a place;")
    print(f"  {res['relation_counts'].get('paraphrase', 0)} remained eligible.")
    for s, arg in PARAPHRASE_SKIPPED[:5]:
        print(f"     skipped: {s[:56]!r}  arg={arg!r}")
    print()
    broken, cwhy = corrective_broken(res["arms"])
    print(f"VOID CHECK      : {'VOID — ' + why if void else why}")
    print(f"PRECONDITION    : {'FAILED — ' + cwhy if broken else cwhy}")

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out_dir = OUT_ROOT / f"metamorphic-{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    receipt = {
        "run_id": stamp,
        "instrument": "metamorphic_extent_v1",
        "seed": seed,
        "corpus_sha256": sha_canonical,
        "corpus_sha256_raw_bytes": sha_raw,
        "frozen_cloud_receipt_sha256": cloud_sha,
        "corpus_matches_cloud_receipt": (cloud_sha == sha_canonical) if cloud_sha else None,
        "corpus_turns": len(sentences),
        "relation_counts": res["relation_counts"],
        "controls": {name: res["arms"][name] for name, _ in CONTROL_ARMS},
        "arms": {name: res["arms"][name] for name, _ in ALL_ARMS},
        "void": void,
        "void_reason": why,
        "inverted_relations": sorted(INVERTED_RELATIONS),
        "corrective_precondition_failed": broken,
        "corrective_precondition_reason": cwhy,
        "paraphrase_eligible": res["relation_counts"].get("paraphrase", 0),
        "paraphrase_skipped": len(PARAPHRASE_SKIPPED),
        "paraphrase_skipped_examples": [
            {"sentence": s, "argument": a} for s, a in PARAPHRASE_SKIPPED[:20]],
    }
    (out_dir / "receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
    print(f"receipt: {out_dir / 'receipt.json'}")
    return receipt


def run_batteries(battery_dir: Path) -> None:
    """Gate-neutrality evidence: how many battery VALUES does each arm change?

    The frozen gate must stay byte-identical regardless, because repair lives at
    the agent layer — this is the per-arm measurement behind that claim.
    """
    for bf in sorted(battery_dir.glob("*.jsonl")):
        rows = [json.loads(ln) for ln in bf.read_text(encoding="utf-8").splitlines()
                if ln.strip()]
        observed = 0
        changed = {name: 0 for name, _ in ALL_ARMS}
        for row in rows:
            base = cascade.rule_predict(row)
            if base.get("op") != "observe" or not base.get("key") or not base.get("value"):
                continue
            observed += 1
            text, key, value = row["text"], str(base["key"]), str(base["value"])
            for name, arm in ALL_ARMS:
                if arm(text, key, value) != value:
                    changed[name] += 1
        print(f"{bf.name}: observed={observed}  " +
              "  ".join(f"{name}={changed[name]}" for name, _ in ALL_ARMS))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--batteries", type=Path, default=None,
                    help="gate-neutrality mode over a battery directory")
    args = ap.parse_args()
    if args.batteries is not None:
        run_batteries(args.batteries)
    else:
        run_corpus(args.seed)


if __name__ == "__main__":
    main()
