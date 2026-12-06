"""Training the Phase 5 op-decision model — recipe frozen in
docs/MODEL_CONSTRUCTION.md §3/§4/§7 (+ 2026-07-31 amendment), data handling per
docs/TRAINING_SPEC.md.

    py -3 -m mercy_v4.parser.train ^
        --data parser_corpus/v1/train.jsonl ^
        --weights parser_corpus/v1/sampling_weights.json ^
        --out runs/cortex-51m --config 51m

Frozen defaults (MODEL_CONSTRUCTION §3): AdamW β=(0.9, 0.95), weight decay 0.1
on 2-D matrices only (none on norms/embeddings), peak LR 2e-3, cosine → 1e-4,
warmup 2%, grad clip 1.0, fused AdamW on CUDA. Precision (§4): BF16 on Ampere+,
FP16 + dynamic loss scaling on T4/P100, FP32 master weights/accumulations
always; CPU runs plain FP32. Budget (§7 as amended 2026-07-31): ~4 epochs over
the unique corpus — Muennighoff's measured ceiling on repeated data
(DATA_CURATION_RESEARCH.md Finding 1) — NOT a Chinchilla token count.

Opt-in preregistered A/B arms (amendment §A — same corpus, seed, batteries;
the gates arbitrate): --optimizer muon / schedule-free. Both need packages the
base env does not pin (`pip install muon` resp. `schedulefree`); they are
imported lazily, so the frozen AdamW path runs without them.

Data handling (TRAINING_SPEC): serialization §1 (serialize.py), loss mask §2
(op-line + EOS only), packing §3 (1,024-token sequences, no padding, greedy,
never split an example), sampling §4 (per-op weights from sampling_weights.json,
sampled with replacement each epoch — without it the model learns "when in
doubt, abstain": passes G2, fails G1).

During-training diagnostics (§5): --eval-every N with --eval-batteries PATH
runs a constrained greedy decode of B1 + a frozen B2 slice. Diagnostic only —
the gates decide success; the loss curve is diagnostic only (prereg §6).
NEVER point --data at a battery: B1/B2/B3/B4 rows are the measurement.

This script is machinery. Running it against the real corpus is Phase D and is
gated on the owner's explicit go.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from mercy_v4.parser.serialize import IGNORE_INDEX, encode_example

PACK_LEN = 1024            # TRAINING_SPEC §3
TRAIN_SEED = 0             # prereg §6


def _load_rows(path: Path) -> List[Dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _encode_corpus(rows: List[Dict]) -> Tuple[List[List[int]], List[List[int]]]:
    """Every row -> (ids, labels). Encoding errors are build bugs — the corpus
    pipeline guarantees encodability — so they raise, never skip silently."""

    out_ids, out_labels = [], []
    for row in rows:
        gold = {"op": row["gold_op"], **row["gold_fields"]}
        ids, labels = encode_example(row["text"], row.get("context"), gold)
        out_ids.append(ids)
        out_labels.append(labels)
    return out_ids, out_labels


def _op_weights(rows: List[Dict], weights_path: Optional[Path]) -> List[float]:
    """Per-row sampling weight from its gold op (§4). Uniform when no weights
    file is given (smoke tests); the real corpus always passes one."""

    if not weights_path:
        return [1.0] * len(rows)
    payload = json.loads(weights_path.read_text(encoding="utf-8"))
    weights = payload["weights"]
    return [float(weights.get(row["gold_op"], 1.0)) for row in rows]


def _sample_epoch(rows_idx: List[int], row_weights: List[float],
                  rng: random.Random) -> List[int]:
    """One epoch = a weighted sample WITH replacement, size = corpus size (§4:
    inverse-op-frequency reweighting; rare ops up-weighted, abstain capped)."""

    return rng.choices(rows_idx, weights=row_weights, k=len(rows_idx))


def _pack(example_ids: List[List[int]], example_labels: List[List[int]],
          order: List[int], pack_len: int) -> List[Tuple[List[int], List[int]]]:
    """Greedy packing, never split an example (§3). Sequences close when the
    next example would overflow, then pad to pack_len with EOS tokens under
    IGNORE labels — §3's "no padding" bans per-EXAMPLE padding (~80% waste);
    tail padding is bounded by one example length per sequence (~10%) and
    carries no loss. A final partial sequence is dropped (its examples
    re-enter the sampling pool next epoch). Examples longer than pack_len
    raise — a serialization/corpus bug, not something to truncate away."""

    from mercy_v4.parser.constrained_decode import ByteVocab
    eos = ByteVocab().eos_token_id

    seqs: List[Tuple[List[int], List[int]]] = []
    ids: List[int] = []
    labels: List[int] = []
    for i in order:
        ex_ids, ex_labels = example_ids[i], example_labels[i]
        if len(ex_ids) > pack_len:
            raise ValueError(f"example {i} is {len(ex_ids)} tokens > pack_len "
                             f"{pack_len} - a serialization/corpus bug")
        if len(ids) + len(ex_ids) > pack_len:
            ids += [eos] * (pack_len - len(ids))
            labels += [IGNORE_INDEX] * (pack_len - len(labels))
            seqs.append((ids, labels))
            ids, labels = [], []
        ids.extend(ex_ids)
        labels.extend(ex_labels)
    return seqs


def _cosine_lr(step: int, total_steps: int, peak: float, floor: float,
               warmup_frac: float) -> float:
    warmup = max(1, int(total_steps * warmup_frac))
    if step < warmup:
        return peak * (step + 1) / warmup
    t = (step - warmup) / max(1, total_steps - warmup)
    return floor + (peak - floor) * 0.5 * (1 + math.cos(math.pi * t))


def _param_groups(model):
    """§3: weight decay 0.1 on 2-D weight matrices only; zero on norms and
    embeddings (the tied embed/head is an embedding for this purpose)."""

    decay, no_decay = [], []
    for name, p in model.named_parameters():
        if p.ndim >= 2 and "embed" not in name:
            decay.append(p)
        else:
            no_decay.append(p)
    return [{"params": decay, "weight_decay": 0.1},
            {"params": no_decay, "weight_decay": 0.0}]


def _build_optimizer(name: str, model, lr: float):
    """Frozen default AdamW; muon/schedule-free are opt-in A/B arms (amendment
    §A), imported lazily so the frozen path needs neither package."""

    if name == "adamw":
        import torch
        try:
            return torch.optim.AdamW(_param_groups(model), lr=lr,
                                     betas=(0.9, 0.95), eps=1e-8, fused=True)
        except (RuntimeError, TypeError):     # fused needs CUDA
            return torch.optim.AdamW(_param_groups(model), lr=lr,
                                     betas=(0.9, 0.95), eps=1e-8)
    if name == "muon":
        try:
            from muon import Muon
        except ImportError as exc:
            raise SystemExit("--optimizer muon needs `pip install muon` "
                             "(preregistered A/B arm, amendment §A)") from exc
        # Muon for hidden 2-D matrices, AdamW for the rest — the standard split.
        import torch
        matrix = [p for n, p in model.named_parameters()
                  if p.ndim >= 2 and "embed" not in n]
        rest = [p for n, p in model.named_parameters()
                if not (p.ndim >= 2 and "embed" not in n)]
        return Muon(matrix, lr=lr, weight_decay=0.1,
                    adamw_params=rest, adamw_lr=lr, adamw_betas=(0.9, 0.95))
    if name == "schedule-free":
        try:
            import schedulefree
        except ImportError as exc:
            raise SystemExit("--optimizer schedule-free needs `pip install "
                             "schedulefree` (preregistered A/B arm, amendment §A)"
                             ) from exc
        return schedulefree.AdamWScheduleFree(
            model.parameters(), lr=lr, betas=(0.9, 0.95), weight_decay=0.1)
    raise SystemExit(f"unknown optimizer: {name}")


def _save_checkpoint(path: Path, model, optimizer, args, step: int, epoch: int,
                     data_sha: str) -> None:
    import torch

    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"config": model.cfg.name,
                "model_state": model.state_dict(),
                "opt_state": optimizer.state_dict(),
                "step": step, "epoch": epoch, "seed": args.seed,
                "data_sha256": data_sha,
                "args": {k: str(v) for k, v in sorted(vars(args).items())},
                "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S")}, path)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", required=True, type=Path,
                    help="train.jsonl — NEVER a battery file (MC §7)")
    ap.add_argument("--weights", type=Path, default=None,
                    help="sampling_weights.json (TRAINING_SPEC §4)")
    ap.add_argument("--out", required=True, type=Path, help="checkpoint dir")
    from mercy_v4.parser.model import CONFIGS as _CFG  # single source of truth
    ap.add_argument("--config", choices=sorted(_CFG), default="51m")
    ap.add_argument("--optimizer", choices=["adamw", "muon", "schedule-free"],
                    default="adamw")
    ap.add_argument("--seed", type=int, default=TRAIN_SEED)
    ap.add_argument("--epochs", type=float, default=4.0,
                    help="~4 epochs is the amended budget ceiling (MC §7); "
                         "fractions allowed for smoke runs")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--pack-len", type=int, default=PACK_LEN)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--min-lr", type=float, default=1e-4)
    ap.add_argument("--warmup-frac", type=float, default=0.02)
    ap.add_argument("--grad-clip", type=float, default=1.0)
    ap.add_argument("--max-steps", type=int, default=None,
                    help="hard stop regardless of epochs (smoke runs)")
    ap.add_argument("--compile", action="store_true",
                    help="torch.compile — yes on T4, P100 falls back (amendment §C)")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--log-every", type=int, default=10)
    ap.add_argument("--eval-every", type=int, default=0,
                    help="diagnostic constrained decode every N steps; 0 = off")
    ap.add_argument("--eval-batteries", type=Path, default=None)
    ap.add_argument("--eval-b2-slice", type=int, default=200,
                    help="frozen B2 slice size for the diagnostic (§5)")
    args = ap.parse_args(argv)

    import torch

    from mercy_v4.parser.model import CONFIGS, OpModel, param_count

    torch.manual_seed(args.seed)
    random.seed(args.seed)

    rows = _load_rows(args.data)
    data_sha = _sha256(args.data)
    ex_ids, ex_labels = _encode_corpus(rows)
    row_weights = _op_weights(rows, args.weights)
    rng = random.Random(args.seed)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = OpModel(CONFIGS[args.config]).to(device)
    if args.compile:
        model = torch.compile(model)
    print(f"config={args.config} params={param_count(model):,} device={device} "
          f"rows={len(rows)} data_sha256={data_sha}", flush=True)

    optimizer = _build_optimizer(args.optimizer, model, args.lr)

    # precision per §4: bf16 on Ampere+, fp16 + GradScaler on T4/P100, fp32 on CPU
    if device == "cuda":
        use_bf16 = torch.cuda.get_device_capability() >= (8, 0)
        amp_dtype = torch.bfloat16 if use_bf16 else torch.float16
    else:
        use_bf16, amp_dtype = True, torch.float32
    scaler = torch.amp.GradScaler("cuda", enabled=device == "cuda" and not use_bf16)

    start_epoch, start_step = 0, 0
    ckpt_path = args.out / "last.pt"
    if args.resume and ckpt_path.exists():
        ckpt = torch.load(str(ckpt_path), map_location=device, weights_only=False)
        model.load_state_dict(ckpt["model_state"])
        optimizer.load_state_dict(ckpt["opt_state"])
        start_epoch, start_step = ckpt["epoch"], ckpt["step"]
        print(f"resumed: epoch={start_epoch} step={start_step}", flush=True)

    # whole epochs are planned up front so total_steps (cosine T) is known
    plan: List[List[Tuple[List[int], List[int]]]] = []
    n_epochs = max(1, math.ceil(args.epochs))
    for ep in range(n_epochs):
        order = _sample_epoch(list(range(len(rows))), row_weights, rng)
        seqs = _pack(ex_ids, ex_labels, order, args.pack_len)
        rng.shuffle(seqs)
        plan.append(seqs)
    steps_per_epoch = [max(1, len(s) // args.batch_size) for s in plan]
    if args.epochs < 1:                    # fractional smoke budget
        steps_per_epoch[0] = max(1, int(steps_per_epoch[0] * args.epochs))
        n_epochs = 1
    total_steps = sum(steps_per_epoch)
    if args.max_steps is not None:
        total_steps = min(total_steps, args.max_steps)
    print(f"plan: {n_epochs} epoch(s), ~{total_steps} steps "
          f"(seqs/epoch ~{len(plan[0])})", flush=True)

    step = start_step
    done = False
    for ep in range(start_epoch, n_epochs):
        if done:
            break
        seqs = plan[ep]
        for bstart in range(0, len(seqs) - args.batch_size + 1, args.batch_size):
            if step >= total_steps:
                done = True
                break
            batch = seqs[bstart:bstart + args.batch_size]
            x = torch.tensor([s[0] for s in batch], dtype=torch.long, device=device)
            y = torch.tensor([s[1] for s in batch], dtype=torch.long, device=device)
            lr = _cosine_lr(step, total_steps, args.lr, args.min_lr,
                            args.warmup_frac)
            for group in optimizer.param_groups:
                group["lr"] = lr
            with torch.autocast(device_type=device, dtype=amp_dtype,
                                enabled=device == "cuda"):
                logits = model(x)
            loss = torch.nn.functional.cross_entropy(
                logits.float().view(-1, logits.shape[-1]), y.view(-1),
                ignore_index=IGNORE_INDEX)
            scaler.scale(loss).backward()
            if scaler.is_enabled():
                scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad(set_to_none=True)
            step += 1
            if step % args.log_every == 0:
                print(f"step {step}/{total_steps} epoch {ep} "
                      f"loss {loss.item():.4f} lr {lr:.2e}", flush=True)
            if args.eval_every and step % args.eval_every == 0:
                _diagnostic(model, device, args, step)
        _save_checkpoint(ckpt_path, model, optimizer, args, step, ep + 1, data_sha)
        print(f"epoch {ep + 1} done, checkpoint -> {ckpt_path}", flush=True)

    _save_checkpoint(ckpt_path, model, optimizer, args, step, n_epochs, data_sha)
    print(f"done: {step} steps, checkpoint -> {ckpt_path}", flush=True)
    return 0


def _diagnostic(model, device: str, args, step: int) -> None:
    """TRAINING_SPEC §5: constrained greedy decode of B1 (control) + a frozen
    B2 slice. Diagnostic only — the gates decide success (prereg §6)."""

    if not args.eval_batteries:
        return
    from mercy_v4.parser.eval_parser import evaluate
    from mercy_v4.parser.neural_parser import make_predict

    model.eval()
    predict = make_predict(model, device)
    b1 = _load_rows(args.eval_batteries / "b1_scaffold_replay.jsonl")
    b2 = _load_rows(args.eval_batteries / "b2_paraphrase_holdout.jsonl")
    # the B2 slice is frozen by the training seed: same run, same slice
    slice_rng = random.Random(args.seed)
    b2_slice = slice_rng.sample(b2, min(args.eval_b2_slice, len(b2)))
    r1 = evaluate(b1, predict)
    r2 = evaluate(b2_slice, predict)
    print(f"  [diag step {step}] b1 acc {r1['accuracy']:.3f} "
          f"(n={r1['n']}) | b2-slice acc {r2['accuracy']:.3f} "
          f"(n={r2['n']})", flush=True)
    model.train()


if __name__ == "__main__":
    raise SystemExit(main())
