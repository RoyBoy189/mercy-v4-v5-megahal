# MegaHAL-style dissociation for continuous diffusion (2D toy)

A first, falsifiable test of one idea: when a continuous diffusion sampler
collapses into one basin, jumping to a **retrieved, on-manifold state** that the
model itself produced earlier escapes the collapse better than jumping to fresh
prior noise, without hurting sample quality.

This is a separate research line. It is not part of Mercy and does not use any
pretrained part.

## Arms

| Arm | At a collapse checkpoint |
|---|---|
| `vanilla` | nothing |
| `noise` | add Gaussian noise to every particle |
| `random` | replace a fraction with fresh prior noise (off-manifold) |
| `memory_near` | replace with the nearest stored state at the same timestep |
| `memory_rand` | replace with a random stored state at the same timestep |
| `memory_far` | replace with the farthest of a random pool of stored states |

The memory is built only from the model's own vanilla samples. Mode labels are
used for scoring and logging, never for retrieval. No training data enters the
memory.

## Two regimes

- **prior**: standard sampling from `N(0, I)`.
- **narrow**: a warm start in one basin. This is the stress test for escape.

## The null

In the `narrow` regime, memory-constrained dissociation must beat `random` on
mode coverage without worse quality, and must not hurt the `prior` regime. If it
does not, the MegaHAL idea adds nothing over a prior-noise restart here.

A weaker but still useful result: memory-constrained dissociation matches the
coverage of a prior-noise restart with better sample quality and precision. That
would support the "dissociate to a valid state" part of the idea even if it does
not improve coverage.

## Files

- `dissociation_toy.py` — the experiment; `--smoke` for a local check.
- `make_notebook.py` — turns the `.py` into `kernel/notebook.ipynb`.
- `kernel/kernel-metadata.json` — Kaggle kernel metadata.
- `out*/` — results (`results.json`, `READOUT.md`, `samples.png`).

## Run locally

```powershell
py -3 -B dissociation_toy.py --smoke --out out_smoke
py -3 -B dissociation_toy.py --out out --train-steps 4000 --particles 512 --eval-runs 10 --warmup-runs 12 --n-steps 50
```

## Run on Kaggle

The kernel is already configured for `roypowell/megahal-dissociation-toy`.

```powershell
py -3 -m kaggle kernels push -p kernel
py -3 -m kaggle kernels status roypowell/megahal-dissociation-toy
py -3 -m kaggle kernels output roypowell/megahal-dissociation-toy -p kaggle_out
```

The notebook writes `out/results.json`, `out/READOUT.md`, and `out/samples.png`
under `/kaggle/working`.

## What would count as a result

- **Positive:** in `narrow`, `memory_rand` or `memory_far` beats `random` on
  coverage with equal or better quality, and `prior` is unchanged.
- **Mixed:** coverage ties, but memory arms have better quality/precision. This
  supports on-manifold jumps without a coverage gain.
- **Null:** memory arms are no better than `random`, or they hurt quality. The
  MegaHAL transfer fails at this scale.

The full Kaggle run (4,000 steps, 512 particles, 10 eval runs) confirmed the
"mixed" pattern: `narrow` vanilla coverage 0.375, `random` 0.963, `memory_rand`
0.950 with quality 0.116 versus 0.134, and `memory_far` 0.600. Coverage is a tie
within one run; quality and precision favor `memory_rand`. See
`RESULTS_20261126.md` for the table, the per-run check, and the next tests.
