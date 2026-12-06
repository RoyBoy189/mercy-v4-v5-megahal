"""Always-choose ranking over witnessed candidates."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .choice import (
    Candidate,
    CandidateResourceError,
    ChoiceReceipt,
    ConversationContext,
    ScoreBreakdown,
)
from .process_memory import ProcessState
from .repetition import ConversationSurfaces, rejection_reason
from .text import content_anchors, overlap_share

ScoreFeature = Callable[[Candidate, ConversationContext], float]

#: 2026-11-08 (Roy: "no echos"; "exactly it needs to stop parroting"): the thread
#: term rewarded any candidate sharing a word the partner kept using, i.e. it paid
#: for partner-word reuse.  Its weight now defaults to 0; the reading itself is
#: still computed and kept on every ScoreBreakdown as a receipt.
#:
#: 2026-11-10 (Roy on fatigue: "it sounds like parroting"; his selection for the
#: fixed chooser: "Keep, but as a receipt only"): fatigue is computed from Mercy's
#: own earlier lines.  Its weight now defaults to 0; the reading is still computed,
#: kept on every ScoreBreakdown, and logged on the mercy_turn as a receipt.
CHOOSER_VERSION = "deterministic-v4-fatigue-receipt"


@dataclass(frozen=True, slots=True)
class ChooserWeights:
    retrieval: float = 1.0
    ctp: float = 0.0
    portability: float = 0.0
    thread: float = 0.0
    # Reserved for receipt/config compatibility; replay can no longer be enabled.
    self_history: float = 0.0
    echo_cost: float = 0.15
    generic_cost: float = 0.10
    fatigue_cost: float = 0.0

    def __post_init__(self):
        if self.self_history != 0.0:
            raise ValueError("self-history reply replay and its scoring bonus have been removed")


class DeterministicChooser:
    def __init__(
        self,
        weights: ChooserWeights | None = None,
        *,
        ctp_scorer: ScoreFeature | None = None,
        portability_scorer: ScoreFeature | None = None,
    ):
        self.weights = weights or ChooserWeights()
        self.ctp_scorer = ctp_scorer
        self.portability_scorer = portability_scorer

    def choose(
        self,
        context: ConversationContext,
        state: ProcessState,
        candidates: Sequence[Candidate],
    ) -> ChoiceReceipt:
        if not candidates:
            raise CandidateResourceError("always-choose requires at least one witnessed candidate")
        surfaces = ConversationSurfaces.from_state(context, state)
        legal = []
        exclusions = {}
        for candidate in candidates:
            reason = ("retired_exact_identity" if candidate.move_identity in state.retired_identities
                      else rejection_reason(candidate, surfaces))
            if reason:
                exclusions[candidate.candidate_id] = reason
            else:
                legal.append(candidate)
        if not legal:
            raise CandidateResourceError("candidate source has no fresh response after repetition exclusions")
        retrieval_max = max(candidate.retrieval_score for candidate in legal) or 1.0
        family_counts = Counter(candidate.family_identity for candidate in legal)
        active = state.active_threads(context.session)
        active_anchors = {thread.anchor for thread in active}
        process_sources = tuple(
            dict.fromkeys(event_id for thread in active for event_id in thread.source_event_ids)
        )
        scored: list[tuple[Candidate, ScoreBreakdown]] = []
        for candidate in legal:
            retrieval = max(0.0, candidate.retrieval_score / retrieval_max)
            ctp = self.ctp_scorer(candidate, context) if self.ctp_scorer else 0.0
            portability = (
                self.portability_scorer(candidate, context) if self.portability_scorer else 0.0
            )
            candidate_anchors = set(content_anchors(candidate.text))
            thread = 1.0 if candidate_anchors & active_anchors else 0.0
            echo = overlap_share(candidate.text, context.current_partner)
            generic = family_counts[candidate.family_identity] / len(legal)
            fatigue = state.fatigue(candidate, context.session)
            total = (
                self.weights.retrieval * retrieval
                + self.weights.ctp * ctp
                + self.weights.portability * portability
                + self.weights.thread * thread
                - self.weights.echo_cost * min(1.0, echo)
                - self.weights.generic_cost * min(1.0, generic)
                - self.weights.fatigue_cost * min(1.0, fatigue)
            )
            scored.append(
                (
                    candidate,
                    ScoreBreakdown(
                        candidate_id=candidate.candidate_id,
                        retrieval=retrieval,
                        ctp=ctp,
                        portability=portability,
                        thread=thread,
                        self_history=0.0,
                        echo_cost=echo,
                        generic_cost=generic,
                        fatigue_cost=fatigue,
                        total=total,
                    ),
                )
            )
        scored.sort(key=lambda item: (-item[1].total, item[0].candidate_id))
        margin = scored[0][1].total - scored[1][1].total if len(scored) > 1 else scored[0][1].total
        return ChoiceReceipt(
            selected=scored[0][0],
            scores=tuple(item[1] for item in scored),
            exclusions=exclusions,
            winning_margin=margin,
            process_source_ids=process_sources,
            chooser_version=CHOOSER_VERSION,
        )

