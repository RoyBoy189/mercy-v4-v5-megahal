"""Descriptive, disposable replay into fresh Mercy stores after scoring."""

from __future__ import annotations

from mercy_v4.store import BeliefStore

from .schema import ArmOutcome, Trajectory


def replay_outcome(case: Trajectory, outcome: ArmOutcome) -> dict[str, int]:
    """Replay associations without mutating production or persistent state."""
    store = BeliefStore(capacity=2048)
    action_by_id = {item.mention_id: item for item in outcome.actions}
    true_conflicts = false_conflicts = fragmented_updates = 0
    previous_gold_values: dict[str, str] = {}
    for mention in case.mentions:
        action = action_by_id[mention.mention_id]
        if action.kind not in ("known", "new") or not action.slot_id:
            continue
        before = store.active_for(action.slot_id, subject="user")
        store.observe(action.slot_id, mention.literal_value, 3.0, subject="user")
        if before is not None and before.value != mention.literal_value:
            if mention.gold_slot_id in previous_gold_values:
                true_conflicts += 1
            else:
                false_conflicts += 1
        if mention.gold_slot_id is not None:
            previous = previous_gold_values.get(mention.gold_slot_id)
            if previous is not None and previous != mention.literal_value and before is None:
                fragmented_updates += 1
            previous_gold_values[mention.gold_slot_id] = mention.literal_value
    return {
        "true_conflicts_exposed": true_conflicts,
        "false_conflicts_invented": false_conflicts,
        "updates_fragmented": fragmented_updates,
        "belief_count": len(store.by_id),
    }
