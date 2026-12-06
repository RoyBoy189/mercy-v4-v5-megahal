"""The belief store: observe evidence -> select a transition -> apply -> relabel.

This is the top-level loop and the evidence-driven controller. It replaces
Mercy's discrete-signal controller with expectation-based selection, while
reusing Mercy's state-mutation semantics (the delta shapes).

Per-key invariant: at most one `VALIDATED` (active) belief — the live belief
with the highest NARS expectation. Other live beliefs on the key are
`PROVISIONAL` challengers. Transition selection:

    new key / no active          -> COMMIT_ACTIVE_NEW           (add, VALIDATED)
    contradiction, challenger wins, new value  -> SUPERSEDE_ACTIVE   (replace active, add winner)
    contradiction, challenger loses, new value -> CREATE_NEEDS_CHECK_PRESERVE_ACTIVE (add PROVISIONAL)
    pending challenger revised and now wins     -> RESOLVE_NEEDS_CHECK_TO_ACTIVE (replace active, replace winner)
    pending challenger revised, still loses      -> REMAIN_NEEDS_CHECK  (no structural change)
    reinforce the active belief                  -> NO_WRITE           (confidence up, no structural change)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple

from .beliefs import Belief, LIVE, PROVISIONAL, REJECTED, SUPERSEDED, VALIDATED
from .budget import (
    DEFAULT_DURABILITY, boost, decay, evidence_floor, eviction_key, floor_caps, initial_priority,
)
from .graph import AUTHORITY_REQUIRED, DERIVED_FROM, Edge, relabel
from .kernel import Constitution
from .learning import LearningState
from .policy import PolicyState
from .subject import SELF
from .transitions import (
    COMMIT_ACTIVE_NEW, CONSTITUTIONAL_AMEND, CONSTITUTIONAL_HOLD,
    CREATE_NEEDS_CHECK_PRESERVE_ACTIVE, NO_WRITE,
    REMAIN_NEEDS_CHECK, RESOLVE_NEEDS_CHECK_TO_ACTIVE, SUPERSEDE_ACTIVE,
    Snap, derive_delta,
)
from .truth import (
    Truth, deduction, evidence_to_truth, positive_evidence, revise, truth_to_evidence,
)


class Source(str, Enum):
    """Evidence flavors (mirrors Mercy verification / observed-event weights)."""
    WEAK_USER_CLAIM = "weak_user_claim"
    USER_CONFIRMED = "user_confirmed"
    CORRECTION_CONFIRMED = "correction_confirmed"


_SOURCE_WEIGHT: Dict[Source, float] = {
    Source.WEAK_USER_CLAIM: 1.0,
    Source.USER_CONFIRMED: 3.0,
    Source.CORRECTION_CONFIRMED: 6.0,
}

#: Provenance governs TRUST: how much an observation weighs, by where it came
#: from. Direct user statements weigh full; things the being produced itself
#: (a taught pattern firing, an inference) weigh half — the being's own
#: derivations must not acquire the force of someone's direct word. Unknown
#: provenance defaults to 1.0 (a new source is trusted until measured otherwise).
#: This is the wiring that moves provenance off its measured-inert delta 0.000
#: (see experiments/causal W8; frequency axis got the same treatment in W7).
_PROVENANCE_WEIGHT: Dict[str, float] = {
    "input": 1.0,
    "taught": 0.5,
    "inference": 0.5,
    "self": 1.0,
    "constitution": 1.0,
    "tool": 1.0,
}

# The relabel trace is a debug ring buffer; bound it so a long stream with
# dependency churn cannot leak memory (audit finding).
_TRACE_MAX = 512


@dataclass
class BeliefStore:
    order: List[str] = field(default_factory=list)          # bids in insertion order (for deltas)
    by_id: Dict[str, Belief] = field(default_factory=dict)
    edges: List[Edge] = field(default_factory=list)
    trace: List[str] = field(default_factory=list)
    capacity: Optional[int] = None   # Stage-2 forgetting bound; None => unbounded (Stage 0/1 behavior)
    #: OPT-IN second budget, so a being can learn language without paying for it
    #: in knowledge. Set BOTH to activate; with either unset the original single
    #: -budget path runs untouched.
    #:
    #: Why it exists (MEASURED, prereg E1): 178 taught generation frames stored as
    #: SELF beliefs evicted 80% of weakly-held user knowledge at capacity 32-64.
    #: Language and knowledge shared one budget with the priority ordering
    #: backwards — a phrasing the being was *taught* outranked a fact the user
    #: *stated*. Forgetting how to say something must never cost you something you
    #: know, so the two evict against separate caps and neither can displace the
    #: other.
    #:
    #: `language_prefixes` is CALLER-SUPPLIED on purpose: this module and
    #: `budget.py` know nothing about `pattern:`/`say:` namespaces — those are an
    #: `agent.py` convention — and teaching the core about them would invert the
    #: layering. The store holds an opaque config value and does a prefix match;
    #: policy stays with the caller.
    #:
    #: It is a TUPLE OF PREFIXES rather than a predicate because a callable
    #: cannot be serialized. MEASURED HAZARD (prereg L2): with a callable, a being
    #: saved *with* a language budget loaded with it INERT — `partitioned` fell
    #: back to False and the next forgetting cycle silently restored E1's harm,
    #: with no error and no signal. A declaration persists, so the failure stops
    #: existing rather than needing to be detected.
    language_capacity: Optional[int] = None
    language_prefixes: Tuple[str, ...] = ()
    constitution: Constitution = field(default_factory=Constitution)  # Stage-3 kernel (empty => inert)
    _n: int = 0
    _step: int = 0

    #: EXPERIMENT-ONLY engagement recorder (E-T2, experiments/usage_log/).
    #: When not None, every engagement appends (step, kind) to usage[bid]:
    #: create, revise, retract, restore, derive. Dormant by default; nothing in
    #: the shipped policy reads it, it is not persisted, and it never feeds a
    #: decision unless an experiment patches the eviction path. Opt in by
    #: setting `store.usage = {}`.
    usage: Optional[Dict[str, List[Tuple[int, str]]]] = None
    learning: LearningState = field(default_factory=LearningState)
    policy: PolicyState = field(default_factory=PolicyState)

    def _engage(self, bid: str, kind: str) -> None:
        if self.usage is None:
            return
        log = self.usage.setdefault(bid, [])
        log.append((self._step, kind))
        if len(log) > 32:                    # bounded, like every other record
            del log[:-32]

    # -- construction ------------------------------------------------------
    def _new_belief(self, key: str, value: str, truth: Truth, status: str,
                    provenance: str = "input", subject: str = SELF) -> Belief:
        self._n += 1
        bid = f"b{self._n}:{key}"
        b = Belief(bid, key, value, truth, status, subject=subject,
                   priority=initial_priority(truth), durability=DEFAULT_DURABILITY,
                   provenance=provenance,
                   first_step=self._step, last_step=self._step)
        self.by_id[bid] = b
        self.order.append(bid)
        self._engage(bid, "create")
        return b

    def seed(self, key: str, value: str, provenance: str = "constitution",
             subject: str = SELF) -> Belief:
        """Install a constitutional (protected) belief: VALIDATED, never evicted,
        never casually superseded. Changed only via `amend`."""
        b = self._new_belief(key, value, Truth(1.0, 0.9), VALIDATED,
                             provenance=provenance, subject=subject)
        self.constitution.protect(key, subject)
        self._forget()          # capacity applies to every write path, not just observe()
        self._trim_trace()
        return b

    def add_dependency(self, dependent_id: str, requires_id: str,
                       edge_type: str = AUTHORITY_REQUIRED) -> None:
        edge = Edge(dependent_id, requires_id, edge_type)
        if edge not in self.edges:   # dedup: bounds edges by C^2 (no duplicate justifications)
            self.edges.append(edge)

    # -- reads -------------------------------------------------------------
    def _positions(self) -> List[Snap]:
        return [(b.subject, b.key, b.value, b.status)
                for b in (self.by_id[i] for i in self.order)]

    def active_for(self, key: str, subject: str = SELF) -> Optional[Belief]:
        """The VALIDATED belief on `(subject, key)`. The per-key invariant is now
        per-(subject, key): Mercy's name and the user's name are different beliefs
        and each gets its own active slot."""
        for b in self.by_id.values():
            if b.subject == subject and b.key == key and b.status == VALIDATED:
                return b
        return None

    #: pre-subject name, defaulting to the being's own beliefs
    active_for_key = active_for

    def live_for_key_value(self, key: str, value: str,
                           subject: str = SELF) -> Optional[Belief]:
        for b in self.by_id.values():
            if (b.subject == subject and b.key == key and b.value == value
                    and b.status in LIVE):
                return b
        return None

    def snapshot(self, bid: str) -> Tuple:
        return self.by_id[bid].snapshot()

    # -- the core operator -------------------------------------------------
    def observe(self, key: str, value: str, weight: float,
                provenance: str = "input",
                subject: str = SELF,
                frequency: float = 1.0) -> Tuple[str, List[Tuple[str, int]]]:
        """One observation. `frequency` is the positive fraction of the evidence:
        1.0 (default, identical to the pre-quantifier `positive_evidence(weight)`)
        down to 0.0 (pure counter-evidence against this value). Quantified
        language ("sometimes", "rarely") enters the store through this parameter
        — it is what moves the frequency axis off its measured-inert f=1.0."""
        self._step += 1
        weight *= _PROVENANCE_WEIGHT.get(provenance, 1.0)   # provenance governs trust
        incoming = evidence_to_truth(weight * frequency, weight * (1.0 - frequency))
        before = self._positions()
        transition = self._select_apply(key, value, incoming, provenance, subject)
        delta = derive_delta(before, self._positions())
        relabel(self.by_id, self.edges, self.trace)  # propagate to dependents (post-transition)
        self._repair_actives()                        # revival can leave a key without an active
        self._forget()                                # Stage-2: one cycle of decay + bounded eviction
        self._trim_trace()
        return transition, delta

    def _trim_trace(self) -> None:
        """Keep the debug trace bounded. Must be called by EVERY entry point that
        can append to it, not just observe() (audit finding)."""
        if len(self.trace) > _TRACE_MAX:
            del self.trace[:-_TRACE_MAX]

    def _select_victims(self, population: List[Belief],
                        cap: Optional[int]) -> Set[str]:
        """Which beliefs in this population lose their place, to fit `cap`.

        Factored out of `_forget` so the single-budget and two-budget paths use
        one implementation and cannot drift. Constitutional beliefs are never
        candidates but DO count toward the population total — capacity stays a
        soft bound *below* the constitution, exactly as before.
        """
        if cap is None or len(population) <= cap:
            return set()
        candidates = [b for b in population
                      if not self.constitution.is_protected(b)]
        victims = sorted(candidates, key=eviction_key)
        return {b.bid for b in victims[: len(population) - cap]}

    def _forget(self) -> None:
        """One control cycle: decay priorities, then evict least-useful beliefs
        down to `capacity`. History (SUPERSEDED/STALE) is forgotten before live
        beliefs; if a live authority-parent is forced out, its now-unsupported
        dependents cascade to STALE. No-op when capacity is None.

        When `language_capacity` AND `is_language` are both set, the population is
        split first and each half evicts against its own cap, so language and
        knowledge cannot displace one another (see the field docs above). Decay
        still applies to every belief either way.
        """
        partitioned = (self.language_capacity is not None
                       and bool(self.language_prefixes))
        if self.capacity is None and not partitioned:
            return
        caps = floor_caps(self.by_id.values())      # per-subject floor cap (budget)
        for b in self.by_id.values():                 # decay is O(len) <= O(capacity)
            # Two floors, whichever is higher: the capped per-SUBJECT floor (an
            # agreement should outlast trivia) and the per-BELIEF evidence floor
            # (what the being is most sure of should outlast what it heard last —
            # without this, decay erases the evidence signal entirely and eviction
            # ranks by recency alone). See budget.EVIDENCE_FLOOR_K.
            floor = max(caps.get(b.bid, 0.0), evidence_floor(b.truth))
            b.priority = decay(b.priority, b.durability, floor)
        if partitioned:
            language = [b for b in self.by_id.values()
                        if b.key.startswith(self.language_prefixes)]
            knowledge = [b for b in self.by_id.values()
                         if not b.key.startswith(self.language_prefixes)]
            evicted = (self._select_victims(language, self.language_capacity)
                       | self._select_victims(knowledge, self.capacity))
        else:
            evicted = self._select_victims(list(self.by_id.values()), self.capacity)
        if not evicted:
            return
        for bid in evicted:                           # drop beliefs, but KEEP edges for now
            del self.by_id[bid]
            if self.usage is not None:
                self.usage.pop(bid, None)
        self.order = [bid for bid in self.order if bid not in evicted]
        # cascade FIRST (a dependent whose parents are all gone/non-live is now
        # unsupported -> STALE), using edges that still point at the evicted ids...
        relabel(self.by_id, self.edges, self.trace)
        # ...THEN drop dead edges (both endpoints must still exist).
        self.edges = [e for e in self.edges
                      if e.source in self.by_id and e.target in self.by_id]

    def observe_source(self, key: str, value: str, source: Source):
        return self.observe(key, value, _SOURCE_WEIGHT[source])

    def _hold_conflict(self, active: Belief, incoming_value: str, incoming: Truth) -> str:
        """A contradiction to a constitutional belief is witnessed, not applied."""
        self.constitution.record_conflict(
            key=active.key, held_value=active.value, incoming_value=incoming_value,
            incoming_confidence=incoming.confidence, at_step=self._step,
            subject=active.subject)
        return CONSTITUTIONAL_HOLD

    def _select_apply(self, key: str, value: str, incoming: Truth,
                      provenance: str = "input", subject: str = SELF) -> str:
        active = self.active_for(key, subject)
        same = self.live_for_key_value(key, value, subject)

        if same is not None:
            same.truth = revise(same.truth, incoming)
            same.priority = boost(same.priority, same.truth.confidence)  # reuse -> more salient
            self._engage(same.bid, "revise")
            same.confirmations += 1   # re-assertion of a value already held (see Belief)
            same.last_step = self._step   # ...and WHEN. `confirmations` counts over a
            # whole life with no recency, which is how "you've said york 11 times"
            # got said to someone who never said it once.
            if same.status == VALIDATED:
                return NO_WRITE  # reinforced the active winner (confidence up, no structural change)
            # same is a PROVISIONAL challenger
            if active is None or same.truth.expectation() > active.truth.expectation():
                if active is not None:
                    if self.constitution.is_protected(active):
                        return self._hold_conflict(active, value, incoming)  # flag & hold
                    active.status = SUPERSEDED
                    active.superseded_by = same.bid       # lineage, so retract can undo
                same.status = VALIDATED
                return RESOLVE_NEEDS_CHECK_TO_ACTIVE
            return REMAIN_NEEDS_CHECK

        # new value on this key
        if active is None:
            self._new_belief(key, value, incoming, VALIDATED, provenance, subject)
            return COMMIT_ACTIVE_NEW
        if incoming.expectation() > active.truth.expectation():
            if self.constitution.is_protected(active):
                return self._hold_conflict(active, value, incoming)          # flag & hold
            winner = self._new_belief(key, value, incoming, VALIDATED, provenance, subject)
            active.status = SUPERSEDED
            active.superseded_by = winner.bid                # lineage, so retract can undo
            return SUPERSEDE_ACTIVE
        self._new_belief(key, value, incoming, PROVISIONAL, provenance, subject)
        return CREATE_NEEDS_CHECK_PRESERVE_ACTIVE

    def _recompute(self, key: str, subject: str = SELF) -> None:
        """Restore the per-(subject, key) invariant: the highest-expectation live
        belief is VALIDATED, every other live belief on that pair is PROVISIONAL.

        A **constitutional incumbent keeps the active slot regardless of
        expectation** — otherwise retracting an unrelated belief on a protected
        key would silently hand the slot to a challenger that the kernel has been
        deliberately holding (flag & hold). The core changes only via `amend`.
        """
        live = [b for b in self.by_id.values()
                if b.subject == subject and b.key == key and b.status in LIVE]
        if not live:
            return
        incumbent = next((b for b in live if b.status == VALIDATED), None)
        if self.constitution.is_protected_pair(key, subject) and incumbent is not None:
            winner = incumbent
        else:
            winner = max(live, key=lambda b: b.truth.expectation())
        for b in live:
            b.status = VALIDATED if b is winner else PROVISIONAL

    #: pre-subject name, defaulting to the being's own beliefs
    _recompute_key = _recompute

    def _repair_actives(self) -> None:
        """Re-derive the winner for any (subject, key) whose active slot is broken
        (none, or more than one). Needed because well-founded relabeling can
        *revive* beliefs, and because writes can leave a pair without an active.
        Pairs that are already well-formed are left untouched."""
        by_pair: Dict[Tuple[str, str], List[Belief]] = {}
        for b in self.by_id.values():
            if b.status in LIVE:
                by_pair.setdefault((b.subject, b.key), []).append(b)
        for (subject, key), live in by_pair.items():
            actives = sum(1 for b in live if b.status == VALIDATED)
            if actives != 1:
                self._recompute(key, subject)

    def retract(self, belief_id: str, reason: str = "repudiated") -> List[str]:
        """AGM **contraction**: this belief was never valid (a misparse), as opposed
        to `SUPERSEDE` (it was valid, the world changed).

        Marks it REJECTED, **restores anything it wrongly superseded** (if the
        displacer was never valid, the displaced belief was never truly displaced),
        and cascades invalidation to dependents that lose all support.

        Returns the ids of restored beliefs. Constitutional beliefs cannot be
        retracted — the core changes only through the deliberate `amend` path.
        """
        belief = self.by_id.get(belief_id)
        if belief is None:
            raise KeyError(f"unknown belief {belief_id!r}")
        if self.constitution.is_protected(belief):
            raise ValueError(f"{belief.key!r} is constitutional; use amend(), not retract()")

        self._step += 1
        belief.status = REJECTED
        self.learning.invalidate_binding(belief_id, f"retract:{reason}")
        belief.provenance = f"retracted:{reason}"
        self._engage(belief.bid, "retract")

        # undo wrongful supersession
        restored: List[str] = []
        for other in self.by_id.values():
            if other.superseded_by == belief_id and other.status == SUPERSEDED:
                other.status = PROVISIONAL          # recomputed below
                other.superseded_by = None
                restored.append(other.bid)
                self._engage(other.bid, "restore")

        pairs = {(belief.subject, belief.key)} | {
            (self.by_id[r].subject, self.by_id[r].key) for r in restored}
        for subject, key in pairs:
            self._recompute(key, subject)

        relabel(self.by_id, self.edges, self.trace)   # cascade + revive on restored support
        self._repair_actives()
        self.trace.append(f"retract {belief_id} ({reason}); restored={restored}")
        self._trim_trace()
        return restored

    def derive(self, key: str, value: str, premise_bids: List[str],
               subject: str = SELF,
               provenance: str = "inference",
               discount_provenance: bool = True,
               frequency: Optional[float] = None) -> Tuple[str, Optional[str]]:
        """Deduce a new belief from live premises (NAL deduction).

        `provenance` defaults to `"inference"`, which is what every existing
        caller gets. It is settable so a caller whose premise is a LEARNED
        PARSING RULE can keep the `taught` label that names where the
        competence came from — both carry the same 0.5 trust discount in
        `_PROVENANCE_WEIGHT`, so this changes the label and not the weighting.

        The conclusion's truth is `deduction` folded over the premises, and it
        enters the store through the public `observe` path, so everything an
        observation is subject to —
        the half-trust discount, transition selection, constitutional hold,
        relabeling, forgetting — applies to a derivation too. Each premise is
        then attached with a `DERIVED_FROM` edge, which carries support: if a
        premise stops being live, the conclusion goes STALE (and revives if
        the premise returns).

        Deliberately NO forward-chaining controller lives here: `derive` is
        called explicitly by whoever decides an inference is worth attempting.
        Choosing *which* of the combinatorially many inferences to attempt is
        the open control problem, and it is not this method's business.

        Returns `(transition, bid)`; `bid` is None when nothing was written
        (e.g. the conclusion contradicted a constitutional belief and was
        witnessed-and-held instead).
        """
        if not premise_bids:
            raise ValueError("derive needs at least one premise")
        premises = []
        for pid in premise_bids:
            p = self.by_id.get(pid)
            if p is None:
                raise KeyError(f"unknown premise {pid!r}")
            if not p.is_live():
                raise ValueError(f"premise {pid!r} is {p.status}, not live")
            premises.append(p)

        concluded = premises[0].truth
        for p in premises[1:]:
            concluded = deduction(concluded, p.truth)
        w_pos, w_neg = truth_to_evidence(concluded)
        weight = w_pos + w_neg
        if weight <= 0.0:
            raise ValueError("premises carry no evidence to deduce from")
        # The deduced frequency, taken BEFORE any weight rescaling below.
        #
        # An explicit `frequency` splits the two things a conclusion carries:
        # the PREMISES supply how much evidence there is (weight -> confidence),
        # while the caller may know how often the statement holds. For a learned
        # parsing rule they are genuinely different sources — the rule's record
        # says how far to trust the parse; "i love usually jazz" says how often
        # the fact holds — and collapsing them loses the speaker's own
        # quantifier (pinned by `test_frequency`).
        freq = w_pos / weight if frequency is None else frequency
        if not discount_provenance:
            # Pre-divide so `observe`'s provenance multiply cancels and the
            # conclusion lands on EXACTLY the deduced truth.
            #
            # For a premise that is a learned parsing rule, the rule's own
            # (f, c) already IS how far it is trusted — it was discounted once
            # when it was learned. Discounting again taxes it twice for the same
            # secondhandedness, and `test_provenance` pins what the right answer
            # is: a taught pattern firing yields w_eff = 1.5, half of a direct
            # statement, once.
            weight /= _PROVENANCE_WEIGHT.get(provenance, 1.0)

        transition = self.observe(key, value, weight,
                                  provenance=provenance, subject=subject,
                                  frequency=freq)[0]
        conclusion = self.live_for_key_value(key, value, subject)
        if conclusion is None:      # held (constitutional) or already forgotten
            return transition, None
        for pid in premise_bids:
            self.add_dependency(conclusion.bid, pid, DERIVED_FROM)
            self._engage(pid, "derive")
        relabel(self.by_id, self.edges, self.trace)   # edges changed post-observe
        self._repair_actives()
        self._trim_trace()
        return transition, conclusion.bid

    def amend(self, key: str, new_value: str, weight: float = 6.0,
              provenance: str = "self", subject: str = SELF) -> str:
        """The deliberate path to change the core. Supersedes the current
        constitutional belief (allowed here, unlike ordinary evidence), installs
        the new one as constitutional, and resolves that key's held conflicts."""
        if not self.constitution.is_protected_pair(key, subject):
            raise ValueError(f"{key!r} is not a constitutional key; use observe()")
        self._step += 1
        current = self.active_for(key, subject)
        replacement = self._new_belief(key, new_value, positive_evidence(weight),
                                       VALIDATED, provenance, subject)
        if current is not None:
            # ALWAYS retire the incumbent — even when the value is unchanged —
            # or the key would end up with two VALIDATED beliefs.
            current.status = SUPERSEDED
            current.superseded_by = replacement.bid
        self.constitution.clear_conflicts(key, subject)
        relabel(self.by_id, self.edges, self.trace)  # dependents of the old core may go STALE
        self._repair_actives()
        self._forget()          # capacity applies to every write path
        self._trim_trace()
        return CONSTITUTIONAL_AMEND


__all__ = ["BeliefStore", "Source"]
