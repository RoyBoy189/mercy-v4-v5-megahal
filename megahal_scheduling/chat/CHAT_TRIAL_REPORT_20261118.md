# MegaHAL offline chat trial

November 18, 2026

I built a raw-text chat loop with a conversation state that tracks scheduling details, short follow-ups, field-specific corrections, cancellations, and a few ordinary remarks. Statements about events can flow through the existing learned extractor and event answerer. Each reply includes the source turn IDs and enough trace data to inspect what was read or changed. The runtime uses the frozen extractors and plain Python dialogue logic. A subagent used the chat interface as an external user and rated the replies.

## Three live sessions

The subagent sent one turn at a time and chose its next turn after reading the reply. Each session started a new process. It assessed usefulness and correctness for each reply.

| Session | Build | Pass | Partial | Fail |
| --- | --- | ---: | ---: | ---: |
| Gallery workshop logistics | Initial | 6 | 0 | 2 |
| Expected and actual equipment delivery | Initial | 4 | 1 | 3 |
| Cleanup supplies and a tentative pickup | Follow-up | 7 | 0 | 1 |

These are exploratory session judgments by one subagent. The follow-up targeted problems seen in the initial trial and used different dialogue wording. The counts describe the recorded conversations.

## What happened in the chat

- **Date correction worked.** “Actually, Sunday instead. Same time.” changed Saturday to Sunday. The chat retained the 10 a.m. start and answered “Where again?” with “At the north gallery,” citing the original venue turn.
- **Plans and outcomes stayed distinct.** The chat quoted the expected noon delivery when asked about completion. After the user reported actual delivery, it answered “At 2:15 p.m.” and resolved “Where?” to the media room.
- **The initial test exposed five failures.** The chat missed a correction from aprons to gloves, then recalled the old note. It quoted noon while asking for the expected time, missed an indirect arrival question, and interpreted “Glad it finally made it” as a new event. The acknowledgment immediately after the actual delivery was rated partial because it asked generically for more detail.
- **The follow-up confirmed scoped note replacement.** “Actually, I’ll bring trash bags instead of flyers” replaced the flyer note. “What am I bringing?” returned “Trash bags,” citing the correction. The indirect question about when the bins were actually collected preserved the uncertainty in the expected pickup report.

## Repairs and remaining limits

After the first trial, I added scoped supply-note replacement, a small set of indirect question forms, and a reply path that keeps the current event in focus after a simple reaction. The dialogue adapter also recognizes explicit date and clock phrases that the learned extractor placed in the location slot. The extractor weights and its original trace are preserved, so this dialogue-level repair is visible in the output.

The follow-up found that adding “now” to “What am I bringing?” caused the reply to lose its topic. The delivered build handles that wording through the same contextual question path, with a regression test. The two trials are preserved with the code versions that produced them.

The short conversations exercise explicit planning, departures from a plan, and a small set of reactions. Broader intent recognition, paraphrase coverage, repeated-event identity, and longer conversations remain unmeasured.

## Verification and use

The delivered build passes seven regression tests. Both archived builds replay their recorded replies exactly, including source IDs and the evidence trace. The package contains both transcripts, the archived trial code, the active CLI, the required model files, and the replay checker.

Extract the archive and follow the included README. Use `conversation.py` for plain-text chat or `conversation.py --jsonl` for one JSON object per turn.
