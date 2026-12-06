# MegaHAL dissociation toy

Memory entries: 2560
Train time: 3.0 s

| init | arm | coverage | entropy | quality | precision | recall | W2 | diversity | interventions |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| prior | vanilla | 1.000 | 0.994 | 0.624 | 0.168 | 0.956 | 0.300 | 1.704 | 0.00 |
| prior | noise | 1.000 | 0.994 | 0.624 | 0.168 | 0.956 | 0.300 | 1.704 | 0.00 |
| prior | random | 1.000 | 0.994 | 0.624 | 0.168 | 0.956 | 0.300 | 1.704 | 0.00 |
| prior | memory_near | 1.000 | 0.994 | 0.624 | 0.168 | 0.956 | 0.300 | 1.704 | 0.00 |
| prior | memory_rand | 1.000 | 0.994 | 0.624 | 0.168 | 0.956 | 0.300 | 1.704 | 0.00 |
| prior | memory_far | 1.000 | 0.994 | 0.624 | 0.168 | 0.956 | 0.300 | 1.704 | 0.00 |
| narrow | vanilla | 0.375 | 0.296 | 0.458 | 0.281 | 0.356 | 1.000 | 0.589 | 0.00 |
| narrow | noise | 0.438 | 0.499 | 0.507 | 0.219 | 0.493 | 0.927 | 0.827 | 2.00 |
| narrow | random | 0.875 | 0.603 | 0.506 | 0.234 | 0.846 | 0.799 | 1.034 | 1.00 |
| narrow | memory_near | 0.375 | 0.320 | 0.462 | 0.273 | 0.351 | 0.997 | 0.599 | 3.00 |
| narrow | memory_rand | 0.938 | 0.628 | 0.487 | 0.289 | 0.928 | 0.762 | 1.099 | 2.00 |
| narrow | memory_far | 0.688 | 0.582 | 0.674 | 0.215 | 0.366 | 0.716 | 1.769 | 2.00 |

The null: memory-constrained dissociation must beat `random` on coverage in the
`narrow` regime without worse quality, and must not hurt the `prior` regime.
If it does not, the MegaHAL idea adds nothing over a prior-noise restart here.
