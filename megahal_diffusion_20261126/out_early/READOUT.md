# MegaHAL dissociation toy

Memory entries: 23040
Train time: 12.4 s

| init | arm | coverage | entropy | quality | precision | recall | W2 | diversity | interventions |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| prior | vanilla | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | noise | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | random | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | memory_near | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | memory_rand | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | memory_far | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| narrow | vanilla | 0.375 | 0.332 | 0.155 | 0.840 | 0.379 | 1.165 | 0.478 | 0.00 |
| narrow | noise | 0.406 | 0.498 | 0.260 | 0.689 | 0.722 | 1.014 | 0.794 | 2.75 |
| narrow | random | 0.906 | 0.629 | 0.182 | 0.784 | 0.849 | 0.913 | 1.025 | 1.00 |
| narrow | memory_near | 0.375 | 0.334 | 0.155 | 0.865 | 0.376 | 1.164 | 0.480 | 3.00 |
| narrow | memory_rand | 0.906 | 0.643 | 0.170 | 0.824 | 0.850 | 0.899 | 1.053 | 1.00 |
| narrow | memory_far | 0.562 | 0.563 | 0.240 | 0.697 | 0.512 | 0.755 | 1.432 | 1.00 |

The null: memory-constrained dissociation must beat `random` on coverage in the
`narrow` regime without worse quality, and must not hurt the `prior` regime.
If it does not, the MegaHAL idea adds nothing over a prior-noise restart here.
