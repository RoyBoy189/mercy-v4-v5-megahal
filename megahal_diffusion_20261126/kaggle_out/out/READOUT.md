# MegaHAL dissociation toy

Memory entries: 51200
Train time: 7.5 s

| init | arm | coverage | entropy | quality | precision | recall | W2 | diversity | interventions |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| prior | vanilla | 1.000 | 0.995 | 0.143 | 0.877 | 0.867 | 0.146 | 1.797 | 0.00 |
| prior | noise | 1.000 | 0.995 | 0.143 | 0.877 | 0.867 | 0.146 | 1.797 | 0.00 |
| prior | random | 1.000 | 0.995 | 0.143 | 0.877 | 0.867 | 0.146 | 1.797 | 0.00 |
| prior | memory_near | 1.000 | 0.995 | 0.143 | 0.877 | 0.867 | 0.146 | 1.797 | 0.00 |
| prior | memory_rand | 1.000 | 0.995 | 0.143 | 0.877 | 0.867 | 0.146 | 1.797 | 0.00 |
| prior | memory_far | 1.000 | 0.995 | 0.143 | 0.877 | 0.867 | 0.146 | 1.797 | 0.00 |
| narrow | vanilla | 0.375 | 0.349 | 0.109 | 0.894 | 0.429 | 1.165 | 0.482 | 0.00 |
| narrow | noise | 0.400 | 0.506 | 0.188 | 0.812 | 0.689 | 1.028 | 0.774 | 2.80 |
| narrow | random | 0.963 | 0.649 | 0.134 | 0.858 | 0.870 | 0.903 | 1.041 | 1.00 |
| narrow | memory_near | 0.375 | 0.350 | 0.108 | 0.896 | 0.417 | 1.165 | 0.483 | 3.00 |
| narrow | memory_rand | 0.950 | 0.644 | 0.116 | 0.891 | 0.822 | 0.915 | 1.041 | 1.00 |
| narrow | memory_far | 0.600 | 0.590 | 0.164 | 0.815 | 0.420 | 0.781 | 1.394 | 1.00 |

The null: memory-constrained dissociation must beat `random` on coverage in the
`narrow` regime without worse quality, and must not hurt the `prior` regime.
If it does not, the MegaHAL idea adds nothing over a prior-noise restart here.
