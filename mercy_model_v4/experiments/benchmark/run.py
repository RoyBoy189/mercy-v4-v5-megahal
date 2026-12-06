"""Evaluate v4 BeliefStore vs last-write-wins on cached extractions.

    py -3 -m experiments.benchmark.run \\
        --subset experiments/benchmark/data/knowledge_update.jsonl \\
        --cache experiments/benchmark/cache/extractions.jsonl \\
        --out experiments/benchmark/results.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from util import STRENGTH_WEIGHT, exact_match, load_jsonl, token_f1  # noqa: E402

from mercy_v4 import BeliefStore  # noqa: E402
from mercy_v4.subject import SELF, user  # noqa: E402

RESULT_VERSION = "staged-recency-v1-surface-preserving"
RATIO_MIN = 1.25


class LastWriteWins:
    """Minimal overwrite store: (subject, key) -> value. No ranking, no TMS."""

    def __init__(self) -> None:
        self._vals: dict[tuple[str, str], str] = {}

    def observe(self, key: str, value: str, weight: float = 1.0,
                provenance: str = "input", subject: str = SELF,
                frequency: float = 1.0) -> None:
        self._vals[(subject, key)] = value

    def active_value(self, key: str, subject: str = SELF) -> str | None:
        return self._vals.get((subject, key))


@dataclass(frozen=True)
class _Contribution:
    mass: float
    order: int
    surface: str


class StagedRecency:
    """Third arm (LONGMEMEVAL_THREEARM_PREDICTIONS.md): dream-state ratified
    staging semantics — masses accumulate per (subject,key,value); at
    session end resolve top1 vs top2 with RATIO_MIN=1.25; exact ties break
    by most recent arrival; below-margin -> hold (answers None)."""

    name = "staged_recency"

    def __init__(self) -> None:
        self.slots: dict[tuple[str, str], dict[str, list[_Contribution]]] = {}
        self.order = 0

    def observe(self, key: str, value: str, weight: float = 1.0,
                provenance: str = "input", subject: str = SELF,
                frequency: float = 1.0) -> None:
        from mercy_v4 import perception as _P

        vc = _P.canonical_key(value)
        mass = weight * {"taught": 0.5}.get(provenance, 1.0) * \
            (frequency if frequency is not None else 1.0)
        self.order += 1
        slot = self.slots.setdefault((subject, key), {})
        slot.setdefault(vc, []).append(_Contribution(mass, self.order, value))

    def active_value(self, key: str, subject: str = SELF) -> str | None:
        slot = self.slots.get((subject, key))
        if not slot:
            return None
        masses = {
            value_id: sum(contribution.mass for contribution in contributions)
            for value_id, contributions in slot.items()
        }
        live = {v: m for v, m in masses.items() if m > 0}
        if not live:
            return None
        ordered = sorted(
            live.items(),
            key=lambda item: (
                -item[1],
                -max(contribution.order for contribution in slot[item[0]]),
            ),
        )
        winner_id, winner_mass = ordered[0]
        if len(ordered) > 1:
            _, runner_up_mass = ordered[1]
            if winner_mass != runner_up_mass and winner_mass / runner_up_mass < RATIO_MIN:
                return None
        # Identity decides the winner; the latest literal spelling within that
        # identity is the reader-facing value.
        return max(slot[winner_id], key=lambda item: item.order).surface


def _subject_token(s: str) -> str:
    return user("speaker") if s == "user" else SELF


def ingest_ops(store: object, history_ops: list[dict]) -> int:
    n = 0
    for op in history_ops:
        if op.get("op") != "observe":
            continue
        subj = _subject_token(op.get("subject") or "user")
        strength = op.get("strength") or "confirmed"
        weight = STRENGTH_WEIGHT.get(strength, 3.0)
        freq = op.get("frequency")
        frequency = float(freq) if freq is not None else 1.0
        store.observe(  # type: ignore[attr-defined]
            op["key"],
            op["value"],
            weight,
            provenance="input",
            subject=subj,
            frequency=frequency,
        )
        n += 1
    return n


def answer_from_store(store: object, query: dict) -> str | None:
    key = (query or {}).get("key")
    if not key:
        return None
    subj = _subject_token((query or {}).get("subject") or "user")
    if hasattr(store, "active_value"):
        return store.active_value(key, subj)
    b = store.active_for(key, subj)
    return None if b is None else b.value


def evaluate(subset: list[dict], cache: dict[str, dict]) -> dict:
    per: list[dict] = []
    sums = {
        "v4_f1": 0.0, "lww_f1": 0.0, "stg_f1": 0.0,
        "v4_em": 0, "lww_em": 0, "stg_em": 0,
        "v4_abs": 0, "lww_abs": 0, "stg_abs": 0,
        "missing_cache": 0, "n_obs_total": 0,
    }
    for row in subset:
        qid = row["question_id"]
        gold = row["answer"]
        rec = cache.get(qid)
        if rec is None:
            sums["missing_cache"] += 1
            per.append({"question_id": qid, "missing_cache": True})
            continue
        v4 = BeliefStore(capacity=2048)
        lww = LastWriteWins()
        stg = StagedRecency()
        n_obs = ingest_ops(v4, rec["history_ops"])
        ingest_ops(lww, rec["history_ops"])
        ingest_ops(stg, rec["history_ops"])
        sums["n_obs_total"] += n_obs
        pred_v4 = answer_from_store(v4, rec.get("query") or {})
        pred_lww = answer_from_store(lww, rec.get("query") or {})
        pred_stg = answer_from_store(stg, rec.get("query") or {})
        f1_v4 = token_f1(pred_v4, gold)
        f1_lww = token_f1(pred_lww, gold)
        f1_stg = token_f1(pred_stg, gold)
        em_v4 = exact_match(pred_v4, gold)
        em_lww = exact_match(pred_lww, gold)
        em_stg = exact_match(pred_stg, gold)
        if pred_v4 is None:
            sums["v4_abs"] += 1
        if pred_lww is None:
            sums["lww_abs"] += 1
        if pred_stg is None:
            sums["stg_abs"] += 1
        sums["v4_f1"] += f1_v4
        sums["lww_f1"] += f1_lww
        sums["stg_f1"] += f1_stg
        sums["v4_em"] += int(em_v4)
        sums["lww_em"] += int(em_lww)
        sums["stg_em"] += int(em_stg)
        per.append({
            "question_id": qid,
            "gold": gold,
            "query_key": (rec.get("query") or {}).get("key"),
            "n_obs": n_obs,
            "v4_pred": pred_v4,
            "lww_pred": pred_lww,
            "staged_pred": pred_stg,
            "v4_f1": round(f1_v4, 4),
            "lww_f1": round(f1_lww, 4),
            "staged_f1": round(f1_stg, 4),
            "v4_em": em_v4,
            "lww_em": em_lww,
            "staged_em": em_stg,
        })

    n = len(subset)
    scored = n - sums["missing_cache"]
    def avg(x: float) -> float | None:
        return None if scored == 0 else round(x / scored, 4)

    summary = {
        "n": n,
        "scored": scored,
        "missing_cache": sums["missing_cache"],
        "mean_observes_per_question": (
            None if scored == 0 else round(sums["n_obs_total"] / scored, 2)),
        "v4": {
            "token_f1": avg(sums["v4_f1"]),
            "exact_match": avg(float(sums["v4_em"])),
            "abstention_rate": avg(float(sums["v4_abs"])),
        },
        "lww": {
            "token_f1": avg(sums["lww_f1"]),
            "exact_match": avg(float(sums["lww_em"])),
            "abstention_rate": avg(float(sums["lww_abs"])),
        },
        "staged_recency": {
            "token_f1": avg(sums["stg_f1"]),
            "exact_match": avg(float(sums["stg_em"])),
            "abstention_rate": avg(float(sums["stg_abs"])),
        },
        "delta_v4_minus_lww": {
            "token_f1": None if scored == 0 else round(
                sums["v4_f1"] / scored - sums["lww_f1"] / scored, 4),
            "exact_match": None if scored == 0 else round(
                sums["v4_em"] / scored - sums["lww_em"] / scored, 4),
        },
        "delta_staged_minus_v4": {
            "token_f1": None if scored == 0 else round(
                sums["stg_f1"] / scored - sums["v4_f1"] / scored, 4),
            "exact_match": None if scored == 0 else round(
                sums["stg_em"] / scored - sums["v4_em"] / scored, 4),
        },
    }
    return {
        "result_version": RESULT_VERSION,
        "summary": summary,
        "per_question": per,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--subset", type=Path, required=True)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    subset = load_jsonl(args.subset)
    cache_rows = load_jsonl(args.cache)
    cache = {r["question_id"]: r for r in cache_rows}
    result = evaluate(subset, cache)
    result["manifest"] = {
        "cache_sha256": hashlib.sha256(args.cache.read_bytes()).hexdigest(),
        "result_version": RESULT_VERSION,
        "subset_sha256": hashlib.sha256(args.subset.read_bytes()).hexdigest(),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    s = result["summary"]
    print("CAVEAT: offline LLM extractor — isolates the store, not perception.")
    print("CAVEAT: deterministic token-F1, not the official LongMemEval LLM judge.")
    print("CAVEAT: oracle haystack (evidence sessions only) — not retrieval.")
    print()
    print(f"n={s['n']} scored={s['scored']} missing_cache={s['missing_cache']}")
    print(f"v4  token-F1={s['v4']['token_f1']}  EM={s['v4']['exact_match']}  "
          f"abstain={s['v4']['abstention_rate']}")
    print(f"lww token-F1={s['lww']['token_f1']}  EM={s['lww']['exact_match']}  "
          f"abstain={s['lww']['abstention_rate']}")
    print(
        f"stg token-F1={s['staged_recency']['token_f1']}  "
        f"EM={s['staged_recency']['exact_match']}  "
        f"abstain={s['staged_recency']['abstention_rate']}"
    )
    print(f"delta (v4 - lww) token-F1={s['delta_v4_minus_lww']['token_f1']}  "
          f"EM={s['delta_v4_minus_lww']['exact_match']}")
    print(
        "delta (staged - v4) "
        f"token-F1={s['delta_staged_minus_v4']['token_f1']}  "
        f"EM={s['delta_staged_minus_v4']['exact_match']}"
    )
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
