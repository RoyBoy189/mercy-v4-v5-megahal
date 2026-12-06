# Architecture dependency graph

```text
DEVELOPMENTAL_AGENT
  supported  -> append_only_history, role_disposition
  unresolved -> global_self_consistency, bounded_voice, explicit_conduct_teaching, taught_applicability
  killed     -> none
  decision   -> credible
RELATIONSHIP_APPRENTICE
  supported  -> append_only_history, self_authorization, role_disposition
  unresolved -> global_self_consistency, bounded_voice, explicit_conduct_teaching, taught_applicability, partner_specific_habits
  killed     -> none
  decision   -> credible
COMPANION
  supported  -> append_only_history
  unresolved -> global_self_consistency, partner_specific_habits, always_speak_safely
  killed     -> broad_conversational_judgment, safe_candidate_selection, repair_behavior, process_memory_value
  decision   -> repeat risk
CONVERSATIONAL_LEARNER
  supported  -> none
  unresolved -> always_speak_safely
  killed     -> broad_conversational_judgment, safe_candidate_selection, repair_behavior, observational_reward, portable_action_supply, next_reply_self_teaching
  decision   -> repeat risk
```
