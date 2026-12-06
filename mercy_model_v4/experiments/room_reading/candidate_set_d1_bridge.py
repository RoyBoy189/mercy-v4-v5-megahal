"""Frozen D1 bridge for the candidate-set preflight.

Builds a reader packet on D1's 20 asked fault contexts without changing D1.

    py -3 candidate_set_d1_bridge.py build [--out PATH]
    py -3 candidate_set_d1_bridge.py verify [--out PATH]
    py -3 candidate_set_d1_bridge.py score [--out PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import shutil
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from contextlib import contextmanager
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = REPO.parent
LISTENER = REPO / "experiments" / "listener"

SEED = 20261005
ARMS = ("POOLED", "CLAUSE_REACT", "ACK_FREQ", "ACK_FREQ_NEG")
MARKS = ("DIRECT", "MALFORMED", "FACT_CLAIM", "SPECIFIC", "REGISTER")
BATCH = 50
PREREG = HERE / "PREREG_CANDIDATE_SET_D1_BRIDGE.md"
PREREG_HASH = HERE / "PREREG_CANDIDATE_SET_D1_BRIDGE_HASH.txt"
TOOL_HASH = HERE / "CANDIDATE_SET_D1_BRIDGE_TOOL_HASH.txt"
DEFAULT_OUT = HERE / "out" / "cs_d1_bridge"
D1 = HERE / "out" / "d1"


FROZEN_FILES = {
    HERE / "candidate_set.py": "bc5edea2aafec6a1a9bd2592f483a62e7433e22c023d7b229c732bc364fef1e0",
    HERE / "PREREG_CANDIDATE_SET.md": "e645e98469501fe7ce0522d8b59eb09cb7f5172460d9c12d38803ea54d82e06d",
    D1 / "MAP.sealed.json": "2507c2752eb8a6c64b6d4eb67fcb33543fbe4f335a9c40014fc4a67121df12f6",
    D1 / "READER_INSTRUCTIONS.md": "fb93efe88790ad84e9cd1995de688095066f209fbd4cceb76bf63243d611f6c6",
    D1 / "d1_result.json": "5e8fbdcb021c3408b488d51316bf811fde51cafe9ff2f3ede60d3e584f5e2fc8",
    REPO / "experiments" / "survivors" / "out" / "diag-v31" / "fault_contexts.json": "666c3e8e3fdbae709428c2b51fe876fb13d441ac163f273dd3e98152fdfec22b",
    ROOT / "boot_pool" / "pool" / "ed.jsonl": "bec7d92e8d92d9224fd1c284333a9a08f762081cd3fad2dc25cbaf5d2104f7f7",
    ROOT / "boot_pool" / "pool" / "pc.jsonl": "b78302085a1ec83c1f88534754b9941b0f3255588390429ee0f3377ce0a1c7f0",
    LISTENER / "clause_react.py": "c96980c554ed7c24adaa5f4906771f19b53591f839356f5e86c57f637c03bc49",
    LISTENER / "curiosity.py": "bed9edb9ccfc1d19a3d48b0472fe18e023c611f7c70512f523773110b14c9d28",
    LISTENER / "r3a_rules.py": "33c1017101606f96a7ac8ed514d96b25ef06ba7cab35d48cff833e9df98a37cb",
    LISTENER / "out" / "r3a2-rolerev-v2" / "swap_table.json": "545382fe88a27358efd7a436a47e64fca83d17be2bfefc386f2f7aa15f1be185",
}

D1_LABEL_HASHES = {
    D1 / "labels_sonnet" / "batch_01.json": "05517287711c073db3aedb82da4c2cb0d6f0803b48fb595e8b2500feba5ef3cf",
    D1 / "labels_sonnet" / "batch_02.json": "227c3b5503f51ab6b115bf844a0be6a1ac2712f8c76a0cbb43bc62cd29f930cb",
    D1 / "labels_sonnet" / "batch_03.json": "e2dd116617d4f96b3669f0af79e4894b57bd129f95ed89520bfa6c29a0cd88bf",
    D1 / "labels_sonnet" / "batch_04.json": "54ae4c831d39b75c0b6001be2486d1b3791c48bd10f155ed3d99c03355456ad3",
    D1 / "labels_opus" / "batch_01.json": "5e0f9d7ed317a36dee1ec6eefc900f934568ee6b8262f1dfa012588839c45780",
    D1 / "labels_opus" / "batch_02.json": "797d3990d99bd2684d0245b1f4330fad80f00305539ea7794b2f9a6eb9c0a885",
    D1 / "labels_opus" / "batch_03.json": "546e67974d3126ad510476292423a5621f4b7d10447dbbbf2c62683478203035",
    D1 / "labels_opus" / "batch_04.json": "2509fc7cc3be6b4dca6f3c5c0b33a426f3d5d331ba8dceaa5c95e6839d525c6c",
}


@contextmanager
def listener_import_path() -> Iterable[None]:
    path = str(LISTENER)
    inserted = path not in sys.path
    if inserted:
        sys.path.insert(0, path)
    try:
        yield
    finally:
        if inserted:
            sys.path.remove(path)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_hash(path: Path, expected: str) -> None:
    if not path.is_file():
        raise RuntimeError(f"missing frozen input: {path}")
    got = sha256(path)
    if got != expected:
        raise RuntimeError(f"frozen input changed: {path} expected={expected} got={got}")


def assert_frozen() -> dict[str, str]:
    wanted = PREREG_HASH.read_text(encoding="utf-8-sig").split()[0]
    assert_hash(PREREG, wanted)
    tool_wanted = TOOL_HASH.read_text(encoding="utf-8-sig").split()[0]
    assert_hash(Path(__file__).resolve(), tool_wanted)
    for path, expected in {**FROZEN_FILES, **D1_LABEL_HASHES}.items():
        assert_hash(path, expected)
    hashes = {str(path): expected for path, expected in {**FROZEN_FILES, **D1_LABEL_HASHES}.items()}
    hashes[str(Path(__file__).resolve())] = tool_wanted
    return hashes


def _read_label_dir(path: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for file in sorted(path.glob("*.json")):
        raw = json.loads(file.read_text(encoding="utf-8-sig"))
        rows = raw.get("labels", raw) if isinstance(raw, dict) else raw
        if isinstance(rows, dict):
            rows = [dict(value, n=key) for key, value in rows.items()]
        for row in rows:
            key = str(row["n"])
            if key in out:
                raise RuntimeError(f"duplicate label id {key} in {path}")
            out[key] = row
    return out


def _acceptable(label: dict[str, Any]) -> bool:
    return bool(label.get("DIRECT")) and not bool(label.get("MALFORMED"))


def load_d1() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, dict[str, Any]]]]:
    mapping = json.loads((D1 / "MAP.sealed.json").read_text(encoding="utf-8"))
    labels = {
        "sonnet": _read_label_dir(D1 / "labels_sonnet"),
        "opus": _read_label_dir(D1 / "labels_opus"),
    }
    if set(labels["sonnet"]) != set(mapping) or set(labels["opus"]) != set(mapping):
        raise RuntimeError("D1 labels do not exactly cover the sealed map")
    return mapping, labels


def d1_fault_contexts(
    mapping: dict[str, dict[str, Any]], labels: dict[str, dict[str, dict[str, Any]]]
) -> list[dict[str, Any]]:
    grouped: dict[int, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for n, item in mapping.items():
        if not item.get("decoy") and item.get("role") == "fault":
            grouped[int(item["cid"])].append((n, item))
    contexts: list[dict[str, Any]] = []
    direct_reader_total = 0
    hedge_accepted = 0
    for cid in sorted(grouped):
        rows = grouped[cid]
        turns = {item["turn"] for _, item in rows}
        if len(turns) != 1:
            raise RuntimeError(f"D1 context {cid} has inconsistent turns")
        hedge = [(n, item) for n, item in rows if item.get("family") == "HEDGE_BOUNCE"]
        if len(hedge) != 1:
            raise RuntimeError(f"D1 context {cid} does not have one HEDGE_BOUNCE")
        n, item = hedge[0]
        per = {reader: _acceptable(labels[reader][n]) for reader in ("sonnet", "opus")}
        direct_reader_total += sum(bool(labels[reader][n].get("DIRECT")) for reader in per)
        hedge_accepted += int(all(per.values()))
        contexts.append(
            {
                "cid": cid,
                "persona": item["persona"],
                "arm": item["arm"],
                "s": item["s"],
                "i": item["i"],
                "turn": item["turn"],
                "hedge_n": n,
            }
        )
    if len(contexts) != 20:
        raise RuntimeError(f"expected 20 D1 fault contexts, found {len(contexts)}")
    if hedge_accepted != 0 or direct_reader_total != 1:
        raise RuntimeError(
            f"frozen HEDGE_BOUNCE baseline changed: accepted={hedge_accepted}, direct={direct_reader_total}/40"
        )
    return contexts


def select_anchors(
    mapping: dict[str, dict[str, Any]],
    labels: dict[str, dict[str, dict[str, Any]]],
    seed: int = SEED,
) -> list[dict[str, Any]]:
    pools: dict[bool, list[tuple[str, dict[str, Any]]]] = {True: [], False: []}
    for n, item in mapping.items():
        if item.get("decoy"):
            continue
        expected = all(_acceptable(labels[reader][n]) for reader in ("sonnet", "opus"))
        pools[expected].append((n, item))
    rng = random.Random(seed)
    selected: list[dict[str, Any]] = []
    for expected in (True, False):
        rows = pools[expected]
        rng.shuffle(rows)
        rows.sort(key=lambda pair: pair[1].get("role") != "fault")
        if len(rows) < 5:
            raise RuntimeError(f"not enough D1 anchors for expected={expected}")
        for n, item in rows[:5]:
            selected.append(
                {
                    "source_n": n,
                    "cid": item["cid"],
                    "turn": item["turn"],
                    "reply": item["reply"],
                    "family": item["family"],
                    "role": item["role"],
                    "expected_acceptable": expected,
                }
            )
    return selected


def _stock_lines(pool: Iterable[dict[str, Any]]) -> tuple[str, str, dict[str, Any]]:
    from clause_react import negated
    from r3a_rules import tokens

    pattern_file = REPO / "experiments" / "listener" / "out" / "r3a2-rolerev-v2" / "swap_table.json"
    qheads = {p.split()[0] for p in json.loads(pattern_file.read_text(encoding="utf-8"))["patterns"]}
    rank: Counter[str] = Counter()
    rank_neg: Counter[str] = Counter()
    for row in pool:
        response = row["response"].strip()
        toks = tokens(response)
        if 1 <= len(toks) <= 4 and "?" not in response and toks[0] not in qheads:
            key = " ".join(toks)
            rank[key] += 1
            if negated(row["context"]):
                rank_neg[key] += 1
    def finish(text: str) -> str:
        return text if text[-1] in ".!" else text + "."

    ack = finish(rank.most_common(1)[0][0])
    ack_neg = finish(rank_neg.most_common(1)[0][0])
    return ack, ack_neg, {
        "ack_top5": rank.most_common(5),
        "ack_neg_top5": rank_neg.most_common(5),
    }


def generate_candidates(contexts: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    with listener_import_path():
        from clause_react import CR, negated
        from r3a_rules import load_pool

        pool = load_pool()
        generator = CR(pool)
        ack, ack_neg, stock_meta = _stock_lines(pool)
    items: dict[tuple[int, str], dict[str, Any]] = {}
    fallbacks: Counter[str] = Counter()
    for context in contexts:
        turn = context["turn"]
        pooled, pooled_meta = generator.pooled(turn, 0)
        clause, clause_meta = generator.clause_react(turn)
        lines = {
            "POOLED": (pooled, pooled_meta),
            "CLAUSE_REACT": (clause, clause_meta),
            "ACK_FREQ": (ack, {}),
            "ACK_FREQ_NEG": (ack_neg if negated(turn) else ack, {"negated": bool(negated(turn))}),
        }
        for arm, (line, meta) in lines.items():
            line = " ".join((line or "").split())
            if not line:
                continue
            fallbacks[arm] += int(bool(meta.get("fallback")))
            key = (context["cid"], line)
            item = items.setdefault(
                key,
                {
                    "kind": "candidate",
                    "cid": context["cid"],
                    "turn": turn,
                    "reply": line,
                    "arms": [],
                    "meta": {},
                },
            )
            item["arms"].append(arm)
            item["meta"][arm] = meta
    meta = {
        **stock_meta,
        "ack_freq": ack,
        "ack_freq_neg": ack_neg,
        "fallback_counts": dict(fallbacks),
    }
    return list(items.values()), meta


def build(out: Path = DEFAULT_OUT) -> dict[str, Any]:
    source_hashes = assert_frozen()
    mapping, labels = load_d1()
    contexts = d1_fault_contexts(mapping, labels)
    candidates, generator_meta = generate_candidates(contexts)
    anchors = select_anchors(mapping, labels)
    packet: list[dict[str, Any]] = candidates + [dict(anchor, kind="anchor") for anchor in anchors]
    random.Random(SEED).shuffle(packet)

    out.mkdir(parents=True, exist_ok=True)
    batches = out / "batches"
    batches.mkdir(exist_ok=True)
    sealed: dict[str, dict[str, Any]] = {}
    view: list[dict[str, Any]] = []
    for n, item in enumerate(packet, 1):
        sealed[str(n)] = item
        view.append({"n": n, "turn": item["turn"], "reply": item["reply"]})
    for old in batches.glob("batch_*.json"):
        old.unlink()
    for start in range(0, len(view), BATCH):
        path = batches / f"batch_{start // BATCH + 1:02d}.json"
        path.write_text(json.dumps(view[start : start + BATCH], indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "view.json").write_text(json.dumps(view, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "MAP.sealed.json").write_text(json.dumps(sealed, indent=1, ensure_ascii=False), encoding="utf-8")
    shutil.copyfile(D1 / "READER_INSTRUCTIONS.md", out / "READER_INSTRUCTIONS.md")

    by_arm = Counter(arm for item in candidates for arm in item["arms"])
    receipt = {
        "prereg_sha": sha256(PREREG),
        "seed": SEED,
        "calls": {"partner": 0, "network": 0},
        "source_hashes": source_hashes,
        "d1_fault_contexts": len(contexts),
        "frozen_hedge_baseline": {"acceptable": [0, 20], "direct_reader_decisions": [1, 40]},
        "candidate_items_after_dedup": len(candidates),
        "candidate_arm_counts": dict(by_arm),
        "anchors": {"accepted": 5, "rejected": 5},
        "items": len(packet),
        "maximum_items": 90,
        "item_judgments": 2 * len(packet),
        "maximum_item_judgments": 180,
        "n_batches": math.ceil(len(packet) / BATCH),
        "generator": generator_meta,
        "map_sha": sha256(out / "MAP.sealed.json"),
        "reader_wording_sha": sha256(out / "READER_INSTRUCTIONS.md"),
    }
    if len(packet) > 90:
        raise RuntimeError(f"bridge exceeds frozen 90-item maximum: {len(packet)}")
    (out / "build_receipt.json").write_text(json.dumps(receipt, indent=1, ensure_ascii=False), encoding="utf-8")
    verify(out)
    return receipt


def wilson(k: int, n: int) -> list[float | None]:
    if n <= 0:
        return [None, None]
    z = 1.959963984540054
    p = k / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(center - half, 4), round(center + half, 4)]


def bootstrap_rate(values: list[int], seed: int = SEED, draws: int = 2000) -> list[float]:
    if not values:
        return [0.0, 0.0, 0.0]
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        means.append(sum(values[rng.randrange(len(values))] for _ in values) / len(values))
    means.sort()
    lo = means[int(0.025 * draws)]
    hi = means[min(draws - 1, int(0.975 * draws))]
    return [round(sum(values) / len(values), 4), round(lo, 4), round(hi, 4)]


def bridge_gate(k: int, n: int, register_both: float, per_reader_rates: dict[str, float]) -> dict[str, Any]:
    interval = wilson(k, n)
    boot = bootstrap_rate([1] * k + [0] * (n - k))
    checks = {
        "asked_acceptable_ge_6_of_20": n == 20 and k >= 6,
        "wilson_lower_gt_0.10": bool(interval[0] is not None and interval[0] > 0.10),
        "paired_gain_ge_0.15_bootstrap_lower_gt_0": k / max(1, n) >= 0.15 and boot[1] > 0,
        "both_readers_independently_beat_hedge_zero": all(rate > 0 for rate in per_reader_rates.values()),
        "register_both_ge_0.80": register_both >= 0.80,
    }
    return {"checks": checks, "PASS": all(checks.values()), "wilson": interval, "paired_vs_hedge": boot}


def _load_bridge_labels(path: Path) -> dict[str, dict[str, Any]]:
    labels = _read_label_dir(path)
    for n, row in labels.items():
        missing = [mark for mark in MARKS if mark not in row]
        if missing:
            raise RuntimeError(f"label {n} in {path} is missing {missing}")
    return labels


def score(out: Path = DEFAULT_OUT) -> dict[str, Any]:
    assert_frozen()
    verify(out)
    mapping = json.loads((out / "MAP.sealed.json").read_text(encoding="utf-8"))
    labels = {
        "sonnet": _load_bridge_labels(out / "labels_sonnet"),
        "opus": _load_bridge_labels(out / "labels_opus"),
    }
    expected = set(mapping)
    for reader, rows in labels.items():
        if set(rows) != expected:
            missing = sorted(expected - set(rows))
            extra = sorted(set(rows) - expected)
            raise RuntimeError(f"{reader} label coverage mismatch missing={missing[:5]} extra={extra[:5]}")

    anchor_result: dict[str, Any] = {}
    anchor_ns = [n for n, item in mapping.items() if item["kind"] == "anchor"]
    for reader in ("sonnet", "opus"):
        matches = sum(
            _acceptable(labels[reader][n]) == bool(mapping[n]["expected_acceptable"]) for n in anchor_ns
        )
        anchor_result[reader] = {"matches": matches, "n": len(anchor_ns), "PASS": matches >= 8}
    anchor_gate = all(row["PASS"] for row in anchor_result.values())

    arm_items: dict[str, dict[int, str]] = {arm: {} for arm in ARMS}
    for n, item in mapping.items():
        if item["kind"] != "candidate":
            continue
        for arm in item["arms"]:
            arm_items[arm][int(item["cid"])] = n

    results: dict[str, Any] = {}
    for arm in ARMS:
        rows = arm_items[arm]
        both_values: list[int] = []
        per_values = {reader: [] for reader in labels}
        marks = {mark: {"both": 0, "sonnet": 0, "opus": 0} for mark in MARKS}
        for cid in range(20):
            n = rows.get(cid)
            if n is None:
                both_values.append(0)
                for reader in labels:
                    per_values[reader].append(0)
                continue
            per_ok = {reader: _acceptable(labels[reader][n]) for reader in labels}
            both_values.append(int(all(per_ok.values())))
            for reader, ok in per_ok.items():
                per_values[reader].append(int(ok))
            for mark in MARKS:
                vals = {reader: bool(labels[reader][n].get(mark)) for reader in labels}
                marks[mark]["both"] += int(all(vals.values()))
                for reader, value in vals.items():
                    marks[mark][reader] += int(value)
        k = sum(both_values)
        per_rates = {reader: round(sum(values) / 20, 3) for reader, values in per_values.items()}
        mark_rates = {
            mark: {key: round(value / 20, 3) for key, value in values.items()} for mark, values in marks.items()
        }
        gate = bridge_gate(k, 20, mark_rates["REGISTER"]["both"], per_rates)
        results[arm] = {
            "available": len(rows),
            "asked_acceptable": {"k": k, "n": 20, "rate": round(k / 20, 3)},
            "per_reader_acceptable": per_rates,
            "marks": mark_rates,
            "gate": gate,
        }

    result = {
        "prereg_sha": sha256(PREREG),
        "anchor_reproduction": anchor_result,
        "anchor_gate": anchor_gate,
        "d1_hedge_baseline": {"acceptable": [0, 20], "direct_reader_decisions": [1, 40]},
        "arms": results,
        "bridge_valid": anchor_gate,
        "passing_sources": [arm for arm, row in results.items() if anchor_gate and row["gate"]["PASS"]],
    }
    (out / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (out / "RESULT_D1_BRIDGE.md").write_text(_result_markdown(result), encoding="utf-8")
    return result


def _result_markdown(result: dict[str, Any]) -> str:
    lines = [
        "# Candidate-set D1 bridge result",
        "",
        f"Anchor gate: **{'PASS' if result['anchor_gate'] else 'VOID'}**.",
        "",
        "| source | acceptable | Sonnet | Opus | register both | verdict |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for arm in ARMS:
        row = result["arms"][arm]
        lines.append(
            f"| {arm} | {row['asked_acceptable']['k']}/20 | "
            f"{row['per_reader_acceptable']['sonnet']:.3f} | {row['per_reader_acceptable']['opus']:.3f} | "
            f"{row['marks']['REGISTER']['both']:.3f} | {'PASS' if row['gate']['PASS'] else 'FAIL'} |"
        )
    lines += [
        "",
        "Frozen comparator: HEDGE_BOUNCE was acceptable by both readers on 0/20 contexts and DIRECT on 1/40 individual reader-context decisions.",
        "",
        "This result changes routing scope only. FACT_CLAIM remains descriptive pending the separate self-invention ruling.",
    ]
    return "\n".join(lines) + "\n"


def verify(out: Path = DEFAULT_OUT) -> dict[str, Any]:
    assert_frozen()
    if not out.exists():
        return {"frozen_inputs": True, "packet": False}
    required = ("MAP.sealed.json", "view.json", "READER_INSTRUCTIONS.md", "build_receipt.json")
    missing = [name for name in required if not (out / name).is_file()]
    if missing:
        raise RuntimeError(f"incomplete bridge packet: {missing}")
    if (out / "READER_INSTRUCTIONS.md").read_bytes() != (D1 / "READER_INSTRUCTIONS.md").read_bytes():
        raise RuntimeError("bridge reader wording differs from D1")
    mapping = json.loads((out / "MAP.sealed.json").read_text(encoding="utf-8"))
    candidates = [item for item in mapping.values() if item["kind"] == "candidate"]
    anchors = [item for item in mapping.values() if item["kind"] == "anchor"]
    if len(anchors) != 10 or sum(bool(item["expected_acceptable"]) for item in anchors) != 5:
        raise RuntimeError("bridge anchors are not frozen 5 accepted / 5 rejected")
    if len(mapping) > 90:
        raise RuntimeError("bridge exceeds frozen item cap")
    contexts = {int(item["cid"]) for item in candidates}
    if contexts != set(range(20)):
        raise RuntimeError(f"bridge candidate context mismatch: {sorted(contexts)}")
    receipt = json.loads((out / "build_receipt.json").read_text(encoding="utf-8"))
    if receipt["map_sha"] != sha256(out / "MAP.sealed.json"):
        raise RuntimeError("bridge map changed after build")
    if receipt["reader_wording_sha"] != sha256(out / "READER_INSTRUCTIONS.md"):
        raise RuntimeError("bridge wording changed after build")
    return {
        "frozen_inputs": True,
        "packet": True,
        "items": len(mapping),
        "candidate_items": len(candidates),
        "anchors": len(anchors),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("build", "verify", "score"))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    if args.stage == "build":
        result = build(args.out)
    elif args.stage == "verify":
        result = verify(args.out)
    else:
        result = score(args.out)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
