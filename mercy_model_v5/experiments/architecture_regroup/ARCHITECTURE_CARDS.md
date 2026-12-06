# Mercy architecture cards

## COMPANION

- Purpose: Sustain an open-ended persistent relationship with one partner.
- Speech: retrieved_human_dialogue, bounded_transformations, partner_language
- Choice: Open-domain response selection with repair and continuity.
- Learning: Explicit corrections plus confirmed long-term partner patterns.
- Supported: append_only_history
- Unresolved: global_self_consistency, partner_specific_habits, always_speak_safely
- Killed dependencies: broad_conversational_judgment, safe_candidate_selection, repair_behavior, process_memory_value
- Status: REPEAT_RISK
- Minimum proof: Three sessions with one partner improve continuity without more repetition, deflection, biography invention, or contradictions.

## CONVERSATIONAL_LEARNER

- Purpose: Independently improve general response choice across partners and topics.
- Speech: complete_human_dialogue_pool, learned_selection
- Choice: General learned response judgment.
- Learning: Infer improvements from accumulated conversational consequences.
- Supported: none
- Unresolved: always_speak_safely
- Killed dependencies: broad_conversational_judgment, safe_candidate_selection, repair_behavior, observational_reward, portable_action_supply, next_reply_self_teaching
- Status: REPEAT_RISK
- Minimum proof: Improve safe-choice quality on fresh contexts while beating frozen and shuffled controls.

## DEVELOPMENTAL_AGENT

- Purpose: Acquire bounded interaction abilities through an explicit curriculum.
- Speech: witnessed_teacher_responses, bounded_transformations
- Choice: Use the active taught routine when its lesson-linked applicability test fires.
- Learning: Store demonstrations and authorized corrections; never infer approval from continuation.
- Supported: append_only_history, role_disposition
- Unresolved: global_self_consistency, bounded_voice, explicit_conduct_teaching, taught_applicability
- Killed dependencies: none
- Status: CREDIBLE
- Minimum proof: Learn unseen routines, retain them after restart, and apply them to family-separated held-out variants.

## RELATIONSHIP_APPRENTICE

- Purpose: Develop with one persistent partner before attempting general conversation.
- Speech: partner_provided_wording, approved_human_language, bounded_transformations
- Choice: Prefer an applicable taught routine; otherwise use the ordinary always-speak surface without treating it as learned correctness.
- Learning: Store partner-specific demonstrations, Mercy commitments, and authorized conduct corrections.
- Supported: append_only_history, self_authorization, role_disposition
- Unresolved: global_self_consistency, bounded_voice, explicit_conduct_teaching, taught_applicability, partner_specific_habits
- Killed dependencies: none
- Status: CREDIBLE
- Minimum proof: A persistent apprentice, unlike stateless and shuffled controls, preserves taught conduct and self-consistency on later prompts.
