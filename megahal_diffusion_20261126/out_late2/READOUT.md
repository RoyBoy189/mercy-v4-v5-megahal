# MegaHAL dissociation toy

Memory entries: 23040
Train time: 30.6 s

| init | arm | coverage | entropy | quality | precision | recall | W2 | diversity | interventions |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| prior | vanilla | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | noise | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | random | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | memory_near | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | memory_rand | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| prior | memory_far | 1.000 | 0.990 | 0.204 | 0.767 | 0.862 | 0.179 | 1.800 | 0.00 |
| narrow | vanilla | 0.375 | 0.332 | 0.155 | 0.840 | 0.379 | 1.165 | 0.478 | 0.00 |
| narrow | noise | 0.375 | 0.480 | 0.327 | 0.535 | 0.608 | 1.019 | 0.808 | 2.75 |
| narrow | random | 0.906 | 0.629 | 0.211 | 0.736 | 0.857 | 0.913 | 1.019 | 1.00 |
| narrow | memory_near | 0.375 | 0.332 | 0.155 | 0.857 | 0.375 | 1.165 | 0.479 | 3.00 |
| narrow | memory_rand | 0.906 | 0.643 | 0.170 | 0.823 | 0.850 | 0.899 | 1.052 | 1.00 |
| narrow | memory_far | 0.562 | 0.563 | 0.238 | 0.697 | 0.471 | 0.747 | 1.435 | 1.00 |

The null: memory-constrained dissociation must beat `random` on coverage in the
`narrow` regime without worse quality, and must not hurt the `prior` regime.
If it does not, the MegaHAL idea adds nothing over a prior-noise restart here.
