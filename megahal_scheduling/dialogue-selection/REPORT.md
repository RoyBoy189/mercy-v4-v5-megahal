# Mercy conversation and reply selection results

The trial now tracks which scheduling question the user is answering. The context-aware classifier qualified for the offline chat. B passed the grounded chat replay and fell short of the ranking threshold on the shared menus, so the CLI uses fixed reply order.

## Conversation state and interpretation

| Variant | Fresh pairs passed | Scenarios passed | Wrong schedule writes |
| --- | ---: | ---: | ---: |
| Original chat | 0/24 | 9/48 | 6 |
| Intended reply meaning supplied | 24/24 | 48/48 | 0 |
| Guarded procedure | 24/24 | 48/48 | 0 |
| Logistic classifier with wording | 3/24 | 26/48 | 0 |
| Logistic classifier with wording and conversation context | 24/24 | 48/48 | 0 |

The context classifier identified 45 of 45 labeled moves, compared with 21 of 45 for wording alone. It won by 21 pairs, clearing the four-pair promotion threshold, and made zero wrong writes. The guarded procedure also passed every case, so this experiment shows the value of tracking the open question. The relative benefit of a classifier over the procedure in natural dialogue remains unknown.

The original chat had 18 setup failures on the new pairs, including histories that required it to remember a proposal. On the original context suite, the trial passed 8 of 16 pairs compared with 7 of 16, and every previously passing pair still passed. The earlier diagnostic probes passed 3 of 4 scenarios, up from 1 of 4. The fourth trial scenario met all target checks and missed the old setup check because the confirmation now states the proposed change in full. The 18 trial unit tests passed. All seven original unit tests also passed with the promoted classifier loaded.

## Reply selection

| Shared menu family | Menus | Contained an acceptable reply | Fixed order | Pooled MiniLM | B |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct answers | 12 | 10 | 1 | 0 | 0 |
| Explanations | 12 | 10 | 5 | 0 | 0 |
| Context-dependent follow-ups | 12 | 10 | 3 | 4 | 5 |
| **Total** | **36** | **30** | **9** | **4** | **5** |

On the mirror example, B picked “Why does hot shower water fog the mirror?” The condensation explanation was available. The token trace records which words attracted the score. Testing B inside the chat over grounded wording alternatives ranked 78 turns and preserved all 48 scenario outcomes. On the shared menus it finished four picks behind fixed order, so the trial keeps it disabled.

The menus, labels, and dialogue fixtures were authored for this experiment. The fixed order was seeded before scoring, and the answer and explanation menus deliberately included strong echoes. These counts measure the frozen challenge rather than performance on ordinary conversation or search traffic.

## Reproduction

The first controlled run found six rejection failures. The implementation was corrected before training. A later compatibility fix taught the replay harness to read both historical fixture formats. All four frozen data files remained byte-identical across those revisions, and the selector results reproduced after the replay fix. The bundle includes the final freeze, trained weights, per-case traces, and the command sequence in `README.md`.
