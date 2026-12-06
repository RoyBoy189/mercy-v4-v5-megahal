# Parser corpus stats report

seeds: generator=20260726 split=42
paraphrases input: parser_corpus\v1\paraphrases_b2.jsonl, parser_corpus\v1\paraphrases_train.jsonl

## rows
- train: 25827 (est. 1.8M input bytes before packing; epochs multiply this)
- B1 scaffold-replay: 530
- B2 paraphrase-holdout: 3151
- B3 negative: 1017 (trap 402 / junk 405 / valence 210)
- B4 unseen-key: 415 (10 keys in no training row or other battery)
- B5 capability: 478 (diagnostic, not a gate; scaffold-only delivery)
- paraphrase requests: 3869 total (940 held-out-family -> B2, 2929 -> train)
- negative share of train: 3.8%

## integrity
- scaffold misfires dropped: 0 
- B4 misfires dropped: 0 
- B4 keys appearing as a gold key in any other split: NONE
- B4 keys appearing as a substring of any other split's text: NONE
- B5 rows borrowing a B4 key: NONE
- B5 rows leaking a B1 held-out value: NONE
- B5 rows duplicating another battery (text+gold): 0
- B5 rows excluded at build: {'held-value': 48}
- B5 is NOT parse-verified by design (it carries rule-blind phrasings; filtering would rebuild the asymmetric vet)
- duplicate paraphrases removed: 0 (dedup covers paraphrases only)
- recombination rows added to train: 14904 (slot-swapped from kept train paraphrases, <= 3 subs/row)
- repeated scaffold texts in train: 627 extra rows over 25200 distinct texts (label-consistent; they up-weight, they do not conflict)
- paraphrase vetting: {'op-mismatch': 3649, 'kept': 10876, 'strength-shift': 1083, 'held-filler': 4116, 'duplicate': 580, 'frequency-shift': 1627, 'critic-reject': 436, 'slot-mutation': 1}
- held-out values appearing as an exact gold value in train: NONE
- held-out values appearing only as SUBSTRINGS in train text: ['canada', 'devon', 'galway', 'japan', 'leipzig', 'noa', 'winter']
- B2 rule-solvability (share of B2 the RULE parser already recovers; the whole point of B2 is phrasing rules cannot handle, so lower is better): 247/3151 = 7.8%

## splits
- positive families: 46 train / 19 held (held: ['assert.corr_update', 'assert.leadin_hey', 'assert.named_from', 'assert.plain', 'assert.set', 'assert.strong_abs', 'assert.weak_maybe', 'clarify.notcorrect_focus', 'clarify.notright_bare', 'ellipsis.no_its', 'query.user_what', 'retract.misheard', 'retract.never_said', 'self.assert.named', 'selfquery.changed.mind', 'selfquery.changed.wrong', 'selfquery.conflicts.have', 'selfquery.self.who', 'teach.fatarrow'])
- negative families: 80 train / 165 B3
- held-out values (B1 lexical holdout): ['a tortoise', 'amber', 'brann', 'canada', 'climbing', 'coding', 'coltrane', 'designer', 'devon', 'foundation', 'galway', 'japan', 'japanese', 'leipzig', 'mechanic', 'nina simone', 'noa', 'olives', 'orange juice', 'pho', 'stalker', 'swahili', 'white', 'winter']

## file hashes (record these in the preregistration scorecard)
- train.jsonl: 5aef80158edd0c86 (25827 rows)
- sampling_weights.json: 1476f640b3bc9716
- paraphrase_requests.jsonl: 3a1dc00f237ba0f4 (3869 rows)
- batteries/b1_scaffold_replay.jsonl: 41c6979f512e1a58 (530 rows)
- batteries/b2_paraphrase_holdout.jsonl: 39e816c4c6cce380 (3151 rows)
- batteries/b3_negative.jsonl: 7ab503cc42c1b6bc (1017 rows)
- batteries/b4_unseen_key.jsonl: 038f8bf873fe69a7 (415 rows)
- batteries/b5_capability.jsonl: 56d4e18ff29f26ec (478 rows)

## train family groups
- assert: 19121
- awaiting: 440
- clarify: 175
- ellipsis: 4282
- junk: 123
- learned: 283
- query: 51
- retract: 28
- self: 609
- selfquery: 27
- teach: 12
- trap: 481
- valence: 195

## op distribution (train)
- sampling weights: {'abstain': 3.0, 'clarify': 3.0, 'learn_pattern': 3.0, 'observe': 0.25, 'query': 3.0, 'retract_last': 3.0, 'self_query': 3.0, 'valence': 3.0}

coverage: 48 cells occupied, 16 sparse (< 20 rows) — sparse cells direct new generation
## coverage (op × subject × strength × freq × key-route × cue)

- abstain/-/-/-/-/correction-cue: 8
- abstain/-/-/-/-/none: 596
- clarify/-/-/-/focus/correction-cue: 137
- clarify/-/-/-/focus/none: 28
- clarify/-/-/-/focus/weak-cue: 1
- clarify/-/-/-/named/correction-cue: 8
- clarify/-/-/-/named/none: 1
- learn_pattern/-/-/-/-/none: 12
- observe/agent/confirmed/-/named/none: 581
- observe/agent/correction/-/named/correction-cue: 28
- observe/user/confirmed/-/named/none: 1834
- observe/user/confirmed/-/named/strong-cue: 1268
- observe/user/confirmed/-/taught/none: 256
- observe/user/confirmed/-/taught/strong-cue: 27
- observe/user/confirmed/0.0/named/quant:never: 830
- observe/user/confirmed/0.0/named/strong-cue: 42
- observe/user/confirmed/0.2/named/quant:rarely: 929
- observe/user/confirmed/0.2/named/quant:seldom: 428
- observe/user/confirmed/0.35/named/quant:occasionally: 528
- observe/user/confirmed/0.5/named/quant:sometimes: 1305
- observe/user/confirmed/0.5/named/strong-cue: 11
- observe/user/confirmed/0.7/named/quant:often: 295
- observe/user/confirmed/0.85/named/quant:generally: 611
- observe/user/confirmed/0.85/named/quant:usually: 1684
- observe/user/confirmed/1.0/named/strong-cue: 1374
- observe/user/correction/-/awaited/none: 418
- observe/user/correction/-/awaited/strong-cue: 22
- observe/user/correction/-/focus/correction-cue: 451
- observe/user/correction/-/focus/none: 3646
- observe/user/correction/-/focus/strong-cue: 185
- observe/user/correction/-/named/correction-cue: 2569
- observe/user/correction/-/named/none: 1283
- observe/user/correction/-/named/strong-cue: 17
- observe/user/weak/-/named/weak-cue: 4113
- query/agent/-/-/named/none: 18
- query/user/-/-/named/none: 17
- query/user/-/-/named/weak-cue: 16
- retract_last/-/-/-/-/correction-cue: 10
- retract_last/-/-/-/-/quant:never: 5
- retract_last/-/-/-/-/repudiation-cue: 12
- retract_last/-/-/-/-/weak-cue: 1
- self_query/-/-/-/-/correction-cue: 2
- self_query/-/-/-/-/none: 24
- self_query/-/-/-/-/weak-cue: 1
- valence/-/-/-/-/criticism-cue: 72
- valence/-/-/-/-/none: 36
- valence/-/-/-/-/praise-cue: 48
- valence/-/-/-/-/strong-cue: 39
