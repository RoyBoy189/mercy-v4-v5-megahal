"""Dream-state Phase 1 arms runner â€” frozen commands (prereg Â§8):

    py -3 experiments\\dream_state\\run_arms.py --group g1
    py -3 experiments\\dream_state\\run_arms.py --group g2
    py -3 experiments\\dream_state\\run_arms.py --group both
    py -3 experiments\\dream_state\\run_arms.py --verify

Arms (prereg Â§4, Amendment 2):
    per_turn                 current V4Arm, commits every observe
    staged_dream             staging; one resolution at session end (B)
    staged_no_resolve        staging; Dream never runs (ablation B-nr)
    staged_per_turn_resolve  staging; sync after every op, stick-unless-
                             ratio switching (sanity arm B-pt)

No arm reads fixture gold. No model anywhere in the pass/fail path.
Stdlib only (torch lives behind parser/, unused here).
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]          # mercy_model_v4/
WS = Path(__file__).resolve().parents[3]            # IdenityExperiments/
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))

from mercy_v4 import BeliefStore                    # noqa: E402
from mercy_v4 import perception as P                # noqa: E402
from mercy_v4.parser import cascade                 # noqa: E402
from experiments.contradiction.arms import V4Arm    # noqa: E402
sys.path.insert(0, str(REPO / "experiments" / "fragments"))
import f1_f3_candidates                             # noqa: E402

from silence import DEFER, stamp_for_op, stamp_for_text          # noqa: E402
from staging import RATIO_MIN, PROVENANCE_SCALE, StagedState      # noqa: E402
from resolver import decide, resolve_all                          # noqa: E402
from experiments.boundary_judge.trust import mint_duplicate       # noqa: E402
from experiments.boundary_judge.selfexplain import ExplanationLedger  # noqa: E402

OUT_ROOT = REPO / "experiments" / "dream_state" / "out"
ALPHA = 0.05
M = 0.05
SUBJECT = "user:speaker"
GROUP1_FAMILIES = ("noise_weight", "noise_provenance", "retraction",
                   "frequency", "accumulation", "clean")
CONTRADICTION_MEAN_FAMILIES = tuple(f for f in GROUP1_FAMILIES if f != "clean")
STRENGTH_WEIGHT = {"weak": 1.0, "confirmed": 3.0, "correction": 6.0}
SESSION_SEED = 20260822


# --------------------------------------------------------------------------- arms
class PerTurnArm:
    """Arm A: the current system, byte-for-byte the SUPPORTED configuration."""
    name = "per_turn"

    def __init__(self) -> None:
        self.inner = V4Arm()

    def run(self, ops) -> None:
        self.inner.run(ops)

    def answer(self, key: str, subject: str):
        return self.inner.answer(key, subject)


class _StagedBase:
    """Shared bookkeeping: stream ops into staged masses, commit nothing."""

    name = "staged_base"

    def __init__(self) -> None:
        self.state = StagedState()

    def run_op(self, op: dict) -> None:
        kind = op["op"]
        if kind == "observe":
            vc = P.canonical_key(op["value"])
            stamp = stamp_for_op(op["subject"], op["key"], vc,
                                 op["provenance"], op["frequency"],
                                 self.state.masses)
            self.state.apply_observe(
                ref=op["ref"], subject=op["subject"], key=op["key"],
                value=op["value"], weight=op["weight"],
                provenance=op["provenance"], frequency=op["frequency"],
                stamp=stamp, value_canon=vc)
        elif kind == "retract":
            self.state.apply_retract(op["target"])
        else:
            raise ValueError(f"op {kind!r} outside this gate's frozen scope")

    @staticmethod
    def _w(p):
        return STRENGTH_WEIGHT.get(p.get("strength"), 3.0)

    def run(self, ops) -> None:
        for op in ops:
            self.run_op(op)

    def answer(self, key: str, subject: str):
        return None


class StagedDreamArm(_StagedBase):
    """Arm B: one resolution at the session boundary."""
    name = "staged_dream"

    def __init__(self) -> None:
        super().__init__()
        self.store: BeliefStore | None = None

    def finalize(self) -> None:
        self.store = BeliefStore()
        resolve_all(self.state, store=self.store)

    def answer(self, key: str, subject: str):
        if self.store is None:
            return None
        b = self.store.active_for(key, subject)
        return None if b is None else b.value


class StagedNoResolveArm(_StagedBase):
    """Ablation B-nr: identical bookkeeping, Dream never runs."""
    name = "staged_no_resolve"


class StagedPerTurnResolveArm(_StagedBase):
    """Sanity arm B-pt: sync after every op, stick-unless-ratio switching
    (prereg Amendment 2). Session-end tie-recency deliberately absent."""
    name = "staged_per_turn_resolve"

    def __init__(self) -> None:
        super().__init__()
        self.store = BeliefStore()
        self.committed = {}     # slot_key -> (value_canon, bid)

    def _commit(self, slot_key, value, mass):
        subject, key = slot_key
        self.store.observe(key, value, mass, subject=subject)
        b = self.store.live_for_key_value(key, value, subject)
        self.committed[slot_key] = (value, None if b is None else b.bid)

    def sync_slot(self, slot_key) -> None:
        subject, key = slot_key
        slot = self.state.slots.get(slot_key)
        masses = {vc: c.mass() for vc, c in slot.items()} if slot else {}
        recency = {vc: c.last_order() for vc, c in slot.items()} if slot else {}
        kind, value = decide(masses, recency)
        cur = self.committed.get(slot_key)
        if kind == "commit" and cur is None:
            self._commit(slot_key, value, masses[value])
            return
        if kind == "commit" and value != cur[0]:
            cmass = masses.get(cur[0], 0.0)
            if cmass == 0.0 or masses[value] / cmass >= RATIO_MIN:
                if cur[1] is not None:
                    self.store.retract(cur[1])
                del self.committed[slot_key]
                self._commit(slot_key, value, masses[value])
            return
        if kind == "empty" and cur is not None and masses.get(cur[0], 0.0) == 0.0:
            # the incumbent's evidence was fully retracted out from under it
            if cur[1] is not None:
                self.store.retract(cur[1])
            del self.committed[slot_key]

    def run(self, ops) -> None:
        for op in ops:
            # capture affected slots BEFORE a retract pops its ref record
            if op["op"] == "retract":
                touched = {slot_key for slot_key, _vc
                           in self.state.refs.get(op["target"], [])}
            else:
                touched = {(op["subject"], op["key"])}
            self.run_op(op)
            for slot_key in sorted(touched):
                self.sync_slot(slot_key)

    def answer(self, key: str, subject: str):
        b = self.store.active_for(key, subject)
        return None if b is None else b.value


ARM_CLASSES = {c.name: c for c in
               (PerTurnArm, StagedDreamArm, StagedNoResolveArm,
                StagedPerTurnResolveArm)}


# --------------------------------------------------------------------------- judged arm
class JudgedDreamArm(_StagedBase):
    """staged_dream + boundary-judge proposals as staged evidence.

    Consumes judge_cache_v1.jsonl (charter Amendment A contract: cached
    verdicts are data). Per unanchored turn:
      link  -> the text's fragments stage into the anchor slot's key
      mint  -> fragments stage into a new slot keyed by key_name
      unresolvable -> UNLINKED_CANDIDATE hold, identical to baseline
    Judge contributions carry provenance "judge" (trust scale 0.5x) and are
    governed by a JudgeTrust ledger fed deterministic same-session
    detectors; counts reported, never gated.
    """
    name = "judged_dream"

    def __init__(self, cache_path=None):
        super().__init__()
        self.store: BeliefStore | None = None
        self.cache = {}
        if cache_path is None:
            cands = sorted((REPO / "experiments" / "boundary_judge" / "out")
                           .glob("audit_*/judge_cache_v1.jsonl"))
            cache_path = cands[-1] if cands else None
        if cache_path:
            for line in Path(cache_path).read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                self.cache[(r["session_idx"], r["row_idx"])] = r
        sys.path.insert(0, str(REPO / "experiments"))
        from experiments.boundary_judge.trust import JudgeTrust
        self.trust = JudgeTrust(MODEL_PRIMARY_J, "v1")

    def run_text(self, si, sess):
        """Group-2 style stream for one session with judge integration."""
        from silence import stamp_for_op
        ref_n = 0
        anchored_keys = set()
        for ri, row in enumerate(sess):
            text = row["text"]
            p = cascade.rule_predict({"text": text, "context": None})
            vrec = self.cache.get((si, ri))
            if p.get("op") == "observe":
                stats_key = "rules_hit"
                vc = P.canonical_key(p["value"])
                stamp = stamp_for_op(SUBJECT, p["key"], vc, "input",
                                     (p.get("frequency") or 1.0),
                                     self.state.masses)
                self.state.apply_observe(
                    ref=f"s{si}t{ref_n}", subject=SUBJECT, key=p["key"],
                    value=p["value"],
                    weight=self._w(p), provenance="input",
                    frequency=(p.get("frequency") or 1.0),
                    stamp=stamp, value_canon=vc)
                anchored_keys.add(p["key"])
            else:
                spans = f1_f3_candidates.candidates(text)
                if not spans or vrec is None:
                    self.state.record_hold(SUBJECT,
                                           f"<unlinked>s{si}r{ri}",
                                           "UNLINKED_CANDIDATE")
                    continue
                v = vrec["verdict"]
                if v["decision"] == "link":
                    anchors = vrec["anchors"]
                    if not anchors or v["slot"] >= len(anchors):
                        self.state.record_hold(
                            SUBJECT, f"<unlinked>s{si}r{ri}",
                            "UNLINKED_CANDIDATE")
                        continue
                    key = anchors[v["slot"]]["key"]
                    anchor_vals = set(anchors[v["slot"]]["values"])
                    span_canons = [P.canonical_key(s) for s in spans]
                    if span_canons and anchor_vals & set(span_canons):
                        self.trust.support("link_corroboration",
                                           f"s{si}r{ri}")
                    elif anchor_vals and not (anchor_vals & set(span_canons)):
                        self.trust.violation("link_no_overlap",
                                             f"s{si}r{ri}")
                    self._stage_judged(f"s{si}r{ri}", key, spans)
                elif v["decision"] == "mint":
                    key_name = v["key_name"]
                    ev = mint_duplicate(
                        {"verdict": {"decision": "mint"},
                         "key_name": key_name}, anchored_keys)
                    if ev:
                        self.trust.violation(ev, f"s{si}r{ri}")
                    self._stage_judged(f"s{si}r{ri}", key_name, spans)
                else:
                    self.state.record_hold(SUBJECT,
                                           f"<unlinked>s{si}r{ri}",
                                           "UNLINKED_CANDIDATE")

    def _w(self, p):
        return STRENGTH_WEIGHT.get(p.get("strength"), 3.0)

    def _stage_judged(self, ref, key, spans):
        from silence import VERIFY
        for s in spans:
            vc = P.canonical_key(s)
            self.state.apply_observe(
                ref=f"{ref}j{s[:12]}", subject=SUBJECT, key=key, value=s,
                weight=1.0, provenance="judge", frequency=1.0,
                stamp=VERIFY, value_canon=vc)

    def finalize(self):
        from resolver import resolve_all
        self.store = BeliefStore()
        resolve_all(self.state, store=self.store)

    def answer(self, key: str, subject: str):
        if self.store is None:
            return None
        b = self.store.active_for(key, subject)
        return None if b is None else b.value


MODEL_PRIMARY_J = "gpt-oss:20b-cloud"

ARM_CLASSES[JudgedDreamArm.name] = JudgedDreamArm


class JudgedDreamV2Arm(_StagedBase):
    """Registry v2 arm: dual-extraction verdicts -> Fellegi-Sunter scoring
    -> split-conformal sets -> single audited span staging. JudgeTrust
    unchanged. Requires prepare(sessions) before streaming."""
    name = "judged_dream_v2"

    def __init__(self):
        super().__init__()
        self.store: BeliefStore | None = None
        self.cache = {}
        self.trust_events = {"supports": 0, "violations": 0}
        self.ledger = ExplanationLedger()
        cands = sorted((REPO / "experiments" / "boundary_judge" / "out")
                       .glob("regen_v2_*/cache_v2.jsonl"))
        cache_path = cands[-1] if cands else None
        if cache_path:
            for line in cache_path.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                self.cache[(r["session_idx"], r["row_idx"])] = r

    # -- Fellegi-Sunter + conformal setup ---------------------------------
    def prepare(self, sessions):
        sys.path.insert(0, str(REPO / "experiments"))
        from experiments.boundary_judge.fs_weights import (
            comparison_pattern, em_estimate, weights_or_fallback)
        from experiments.boundary_judge.conformal_slots import calibrate

        pos_pairs = []      # (span_canon, span_tokens, slot_key)
        neg_pairs = []
        rng_neg = random.Random(20260823)
        for si, sess in enumerate(sessions):
            anchored = {}
            for row in sess:
                p = cascade.rule_predict({"text": row["text"],
                                          "context": None})
                if p.get("op") == "observe":
                    vc = P.canonical_key(p["value"])
                    anchored.setdefault(p["key"], set()).add(vc)
            anchor_list = [{"key": k, "values": sorted(v)}
                           for k, v in sorted(anchored.items())]
            if len(anchor_list) < 2:
                continue
            for ri, row in enumerate(sess):
                p = cascade.rule_predict({"text": row["text"],
                                          "context": None})
                if p.get("op") != "observe":
                    continue
                vc = P.canonical_key(p["value"])
                toks = set(vc.split())
                pos_pairs.append((vc, toks, p["key"]))
                # negatives: this fragment against other slots of session
                others = [a["key"] for a in anchor_list if a["key"] != p["key"]]
                for k in rng_neg.sample(
                        others, min(len(others), 3)):
                    neg_pairs.append((vc, toks, k))

        def pattern_for(span_canon, toks, key):
            vals = {P.canonical_key(v)
                    for a in self._anchor_index.get(key, [])
                    for v in a["values"]}
            exact = span_canon in vals
            contain = any(toks & set(v.split()) for v in vals) \
                if vals else False
            jw = max([jw_sim(span_canon, v) for v in vals], default=0.0) \
                if vals else 0.0
            # during prepare there is no staged mass yet -> c4 neutral
            masses = {kk: sum(self.state.masses(SUBJECT, kk).values())
                      for kk in self._anchor_index}
            tm = masses.get(key)
            om = [m for kk, m in masses.items() if kk != key]
            ratio = (tm / max(om)) if (tm is not None and om
                                       and max(om) > 0) else None
            return comparison_pattern(exact=exact, containment=contain,
                                      jw_sim=jw, mass_ratio=ratio)

        # anchor index built from parsed turns across sessions
        self._anchor_index = {}
        for si, sess in enumerate(sessions):
            for row in sess:
                p = cascade.rule_predict({"text": row["text"],
                                          "context": None})
                if p.get("op") == "observe":
                    self._anchor_index.setdefault(p["key"], []).append(
                        {"key": p["key"], "values":
                            [P.canonical_key(p["value"])]})

        try:
            from experiments.boundary_judge.fs_weights import jaro_winkler as jw_sim
            pat_pos = [pattern_for(vc, toks, k) for vc, toks, k in pos_pairs]
            pat_neg = [pattern_for(vc, toks, k) for vc, toks, k in neg_pairs]
            est = em_estimate(pat_pos, pat_neg)
            self.weights, self.weight_source = weights_or_fallback(est)
            self.em_report = {"converged": est["converged"],
                              "iters": est["iters"],
                              "source": self.weight_source}
            self.calib = calibrate([-self.weights[g] for g in pat_pos],
                                   [-self.weights[g] for g in pat_neg])
        except Exception as exc:  # pragma: no cover - disclosed fallback path
            from experiments.boundary_judge.fs_weights import fallback_weights, jaro_winkler as jw_sim
            self.weights, self.weight_source = fallback_weights(), \
                f"exception:{exc}"
            self.em_report = {"converged": False, "source": self.weight_source}
            self.calib = []

    def _pvals(self, span_canon, toks, anchors, si, n):
        """Registry v2 conformal p-values over presented anchor slots.
        c4 uses CURRENT staged mass of each slot vs best competing slot."""
        from experiments.boundary_judge.conformal_slots import (
            instance_rng, smoothed_p)
        rng = instance_rng(20260822, n * 1000 + si)
        pvals = {}
        for i, a in enumerate(anchors):
            vals = {P.canonical_key(v) for v in a["values"]}
            exact = span_canon in vals
            contain = bool(toks & set().union(*[set(v.split()) for v in vals])) \
                if vals else False
            jw = max([jw_sim_local(span_canon, v) for v in vals],
                     default=0.0) if vals else 0.0
            tm = sum(self.state.masses(SUBJECT, a["key"]).values())
            om = [sum(m.values()) for kk, m in
                  ((aa["key"], self.state.masses(SUBJECT, aa["key"]))
                   for aa in anchors) if kk != a["key"]]
            ratio = (tm / max(om)) if (om and max(om) > 0) else None
            g = comparison_pattern_jw(exact, contain, jw, ratio)
            s = -self.weights[g]
            pvals[i] = smoothed_p(s, self.calib, rng.random())
        return pvals

    def run_text(self, si, sess):
        from silence import VERIFY
        ref_n = 0
        anchored_keys = set()
        for ri, row in enumerate(sess):
            text = row["text"]
            p = cascade.rule_predict({"text": text, "context": None})
            vrec = self.cache.get((si, ri))
            if p.get("op") == "observe":
                vc = P.canonical_key(p["value"])
                stamp = stamp_for_op(SUBJECT, p["key"], vc, "input",
                                     (p.get("frequency") or 1.0),
                                     self.state.masses)
                self.state.apply_observe(
                    ref=f"s{si}t{ref_n}", subject=SUBJECT, key=p["key"],
                    value=p["value"], weight=self._w(p),
                    provenance="input", frequency=(p.get("frequency") or 1.0),
                    stamp=stamp, value_canon=vc)
                anchored_keys.add(p["key"])
            else:
                vrec_ok = vrec is not None
                v = vrec["verdict"] if vrec_ok else {
                    "decision": "unresolvable"}
                d = v.get("decision")
                if d == "unresolvable":
                    self.state.record_hold(SUBJECT,
                                           f"<unlinked>s{si}r{ri}",
                                           "UNLINKED_CANDIDATE")
                    ref_n += 1
                    continue
                span = v["value_span"]
                sc = P.canonical_key(span)
                toks = set(sc.split())
                anchors = vrec["anchors"]
                pvals = self._pvals(sc, toks, anchors, si,
                                    ri * 100 + len(anchors))
                kind, members = decide_set_jw(pvals, EPSILON_V2)
                if kind == "commit":
                    key = anchors[members[0]]["key"]
                    vals = {P.canonical_key(x)
                            for x in anchors[members[0]]["values"]}
                    if sc in vals:
                        # corroborated: parser and judge agree independently
                        self.trust_events["supports"] += 1
                        self._stage_single(f"s{si}r{ri}", key, span, sc,
                                           VERIFY)
                    else:
                        # Amendment D: non-corroborated -> PENDING_CAPTURE
                        # hold + self-explanation queue. Never stages.
                        self.trust_events["violations"] += 1
                        self.state.record_hold(
                            SUBJECT, f"<pending>s{si}r{ri}",
                            "PENDING_CAPTURE_UNCORROBORATED")
                        self.ledger.queue(
                            session_idx=si, row_idx=ri,
                            item={"text": text, "verdict": v,
                                  "spans": f1_f3_candidates.candidates(text)},
                            key=key,
                            slot_contents=self.state.masses(SUBJECT, key),
                            reason="link_not_corroborated")
                elif kind == "empty" and d == "mint":
                    ev = mint_duplicate(
                        {"verdict": {"decision": "mint"},
                         "key_name": v["key_name"]}, anchored_keys)
                    if ev:
                        self.trust_events["violations"] += 1
                    self.state.record_hold(SUBJECT, f"<pending>s{si}r{ri}",
                                           "PENDING_CAPTURE_MINT")
                    self.ledger.queue(
                        session_idx=si, row_idx=ri,
                        item={"text": text, "verdict": v,
                              "spans": f1_f3_candidates.candidates(text)},
                        key=v["key_name"],
                        slot_contents=self.state.masses(SUBJECT,
                                                        v["key_name"]),
                        reason="mint_unverified")
                else:
                    reason = ("AMBIGUOUS_CONFORMAL_SET" if kind == "multi"
                              else "UNLINKED_CANDIDATE")
                    self.state.record_hold(SUBJECT,
                                           f"<unlinked>s{si}r{ri}", reason)
            ref_n += 1

    def _stage_single(self, ref, key, span, vc, stamp):
        self.state.apply_observe(
            ref=f"{ref}j", subject=SUBJECT, key=key, value=span,
            weight=1.0, provenance="judge", frequency=1.0,
            stamp=stamp, value_canon=vc)

    def explain_pass(self):
        """Amendment D mechanism 2: dream-time self-explanation over every
        queued mislanding. Explanations cached; never modify memory."""
        from experiments.boundary_judge.judge import (
            MODEL_PRIMARY, call_explain_v2)
        self.explain_path = self.ledger.run(
            lambda item, slot_contents: call_explain_v2(
                item, slot_contents, model=MODEL_PRIMARY),
            model=MODEL_PRIMARY)

    def finalize(self):
        from resolver import resolve_all
        self.store = BeliefStore()
        resolve_all(self.state, store=self.store)

    def answer(self, key: str, subject: str):
        if self.store is None:
            return None
        b = self.store.active_for(key, subject)
        return None if b is None else b.value


EPSILON_V2 = 0.10


def jw_sim_local(a, b):
    from experiments.boundary_judge.fs_weights import jaro_winkler
    return jaro_winkler(a, b)


def comparison_pattern_jw(exact, contain, jw, ratio):
    from experiments.boundary_judge.fs_weights import comparison_pattern
    return comparison_pattern(exact=exact, containment=contain,
                              jw_sim=jw, mass_ratio=ratio)


def decide_set_jw(pvals, epsilon):
    from experiments.boundary_judge.conformal_slots import decide_set
    return decide_set(pvals, epsilon)


ARM_CLASSES[JudgedDreamV2Arm.name] = JudgedDreamV2Arm


# --------------------------------------------------------------------------- group 1
def run_group1(arm_names):
    sys.path.insert(0, str(REPO / "experiments"))
    from experiments.contradiction.scenarios import generate  # noqa: E402
    scenarios = [s for s in generate() if s["family"] in GROUP1_FAMILIES]

    em = {a: defaultdict(lambda: [0, 0]) for a in arm_names}
    for sc in scenarios:
        fam, q = sc["family"], sc["question"]
        for name in arm_names:
            arm = ARM_CLASSES[name]()
            arm.run(sc["ops"])
            fin = getattr(arm, "finalize", None)
            if fin is not None:
                fin()
            got = arm.answer(q["key"], q["subject"])
            if q["gold"] is None:
                ok = got is None
            else:
                ok = (got is not None
                      and P.canonical_key(got) == P.canonical_key(q["gold"]))
            em[name][fam][0] += int(ok)
            em[name][fam][1] += 1

    table = {}
    for name in arm_names:
        table[name] = {fam: em[name][fam][0] / em[name][fam][1]
                       for fam in GROUP1_FAMILIES}
        table[name]["_contradiction_mean"] = (
            sum(table[name][f] for f in CONTRADICTION_MEAN_FAMILIES)
            / len(CONTRADICTION_MEAN_FAMILIES))
        table[name]["_overall"] = (
            sum(em[name][f][0] for f in GROUP1_FAMILIES)
            / sum(em[name][f][1] for f in GROUP1_FAMILIES))
    return table


def group1_gates(table):
    A, B = table["per_turn"], table["staged_dream"]
    checks = []
    for fam in GROUP1_FAMILIES:
        checks.append((f"g1_parity_{fam}", B[fam] >= A[fam]))
    checks.append(("g1_protection_mean_ge_095",
                   B["_contradiction_mean"] >= 0.95))
    checks.append(("g1_clean_recovery", B["clean"] > A["clean"]))
    bpt = table["staged_per_turn_resolve"]["_overall"]
    checks.append(("g1_bpt_sanity_005",
                   abs(bpt - A["_overall"]) <= 0.05))
    return checks


# --------------------------------------------------------------------------- group 2
def load_unpinned():
    path = REPO / "experiments" / "normalisation" / "unpinned.jsonl"
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]
    return rows


def build_sessions(rows, seed=SESSION_SEED):
    """Frozen construction (registry Â§Group 2): round-robin over key-groups,
    seeded cut sizes in [4, 8], each row exactly once, >= 3 keys/session
    while >= 3 groups remain; the tail joins the last session."""
    rng = random.Random(seed)
    groups = defaultdict(list)
    for r in rows:
        groups[r["key"]].append(r)
    names = sorted(groups)
    sizes = [rng.randint(4, 8) for _ in range(512)]
    ptr = {g: 0 for g in names}
    stream = []
    while sum(1 for g in names if ptr[g] < len(groups[g])) >= 3:
        for g in names:
            if ptr[g] < len(groups[g]):
                stream.append(groups[g][ptr[g]])
                ptr[g] += 1
    tail = [r for g in names for r in groups[g][ptr[g]:]]
    sessions, i, si = [], 0, 0
    while i < len(stream):
        take = sizes[si % len(sizes)]
        sessions.append(stream[i:i + take])
        i += take
        si += 1
    if tail:
        if sessions:
            sessions[-1].extend(tail)
        else:
            sessions.append(tail)
    return sessions


def run_text_arm(name, sessions):
    stats = {"golds": 0, "yielded": 0, "wrong_active": 0,
             "rules_hit": 0, "abstained": 0, "holds": 0, "leak_checks": 0}
    per_row = []          # {"rules_hit": bool, "yielded": bool}
    for sess in sessions:
        if name == "per_turn":
            store = BeliefStore()
            for row in sess:
                p = cascade.rule_predict({"text": row["text"], "context": None})
                hit = p.get("op") == "observe"
                stats["rules_hit"] += int(hit)
                stats["abstained"] += int(not hit)
                if hit:
                    store.observe(p["key"], p["value"],
                                  STRENGTH_WEIGHT.get(p.get("strength"), 3.0),
                                  provenance="input",
                                  frequency=(p.get("frequency") or 1.0),
                                  subject=SUBJECT)
            final = store
        else:
            state = StagedState()
            ref_n = 0
            pending = defaultdict(list)   # canon value -> contributions
            anchors = set()               # canon values seen on REAL keys
            for row in sess:
                text = row["text"]
                p = cascade.rule_predict({"text": text, "context": None})
                if p.get("op") == "observe":
                    stats["rules_hit"] += 1
                    vc = P.canonical_key(p["value"])
                    stamp = stamp_for_op(SUBJECT, p["key"], vc, "input",
                                         (p.get("frequency") or 1.0),
                                         state.masses)
                    state.apply_observe(
                        ref=f"t{ref_n}", subject=SUBJECT, key=p["key"],
                        value=p["value"],
                        weight=STRENGTH_WEIGHT.get(p.get("strength"), 3.0),
                        provenance="input",
                        frequency=(p.get("frequency") or 1.0),
                        stamp=stamp, value_canon=vc)
                    anchors.add(vc)
                else:
                    stats["abstained"] += 1
                    stamp = stamp_for_text(p.get("op", "abstain"))
                    for span in f1_f3_candidates.candidates(text):
                        vc = P.canonical_key(span)
                        pending[vc].append(
                            {"ref": f"t{ref_n}", "text": text, "stamp": stamp})
                ref_n += 1
            if name == "staged_dream":
                # link-or-mint: cross-turn value grounding onto anchored slots
                n = 0
                for vc in sorted(pending):
                    if vc not in anchors:
                        continue
                    contribs = pending[vc]
                    anchor_slot = next(((subj, key) for (subj, key), slot
                                        in sorted(state.slots.items())
                                        if vc in slot), None)
                    if anchor_slot is None:
                        continue
                    subj, key = anchor_slot
                    for c in contribs:
                        state.apply_observe(
                            ref=f"adopt{n}", subject=subj, key=key,
                            value=vc, weight=1.0, provenance="input",
                            frequency=1.0, stamp=c["stamp"], value_canon=vc)
                        n += 1
                for vc in sorted(pending):
                    if vc not in anchors:
                        state.record_hold(SUBJECT, f"<unlinked>{vc}",
                                          "UNLINKED_CANDIDATE")
                store = BeliefStore()
                resolve_all(state, store=store)
                stats["holds"] += len(state.holds)
                stats["leak_checks"] += state._leak_checks
                final = store
            else:  # staged_no_resolve
                final = None
        for row in sess:
            stats["golds"] += 1
            got = None
            if final is not None:
                b = final.active_for(row["key"], SUBJECT)
                got = None if b is None else b.value
            hit_rules = cascade.rule_predict(
                {"text": row["text"], "context": None}).get("op") == "observe"
            y = got is not None and P.canonical_key(got) == P.canonical_key(row["value"])
            w = got is not None and not y
            stats["yielded"] += int(y)
            stats["wrong_active"] += int(w)
            if w:
                stats.setdefault("wrong_committed", []).append(
                    (row["key"], P.canonical_key(got)))
            per_row.append({"rules_hit": hit_rules, "yielded": bool(y)})
    return stats, per_row


def run_judged_arm(sessions):
    """judged_dream over the frozen sessions: score identical to
    run_text_arm, flow via JudgedDreamArm.run_text + finalize."""
    name = "judged_dream"
    stats = {"golds": 0, "yielded": 0, "wrong_active": 0,
             "rules_hit": 0, "abstained": 0, "holds": 0, "leak_checks": 0}
    per_row = []
    arm = ARM_CLASSES[name]()
    for si, sess in enumerate(sessions):
        pre_holds = len(arm.state.holds)
        arm.run_text(si, sess)
        stats["holds"] += len(arm.state.holds) - pre_holds
    arm.finalize()
    for si, sess in enumerate(sessions):
        for row in sess:
            stats["golds"] += 1
            b = arm.store.active_for(row["key"], SUBJECT)
            got = None if b is None else b.value
            hit_rules = cascade.rule_predict(
                {"text": row["text"], "context": None}).get("op") == "observe"
            stats["rules_hit" if hit_rules else "abstained"] += 1
            y = got is not None and P.canonical_key(got) == P.canonical_key(row["value"])
            w = got is not None and not y
            stats["yielded"] += int(y)
            stats["wrong_active"] += int(w)
            if w:
                stats.setdefault("wrong_committed", []).append(
                    (row["key"], P.canonical_key(got)))
            per_row.append({"rules_hit": hit_rules, "yielded": bool(y)})
    stats["trust_supports"] = arm.trust.supports
    stats["trust_violations"] = arm.trust.violations
    stats["trust_demoted"] = arm.trust.demoted
    return stats, per_row


def run_judged_v2_arm(sessions):
    """Registry v2 scored arm. FS/conformal layers prepared on the frozen
    sessions; verdicts consumed from cache_v2 as data."""
    name = "judged_dream_v2"
    stats = {"golds": 0, "yielded": 0, "wrong_active": 0,
             "rules_hit": 0, "abstained": 0, "holds": 0, "leak_checks": 0}
    per_row = []
    arm = ARM_CLASSES[name]()
    arm.prepare(sessions)
    for si, sess in enumerate(sessions):
        pre = len(arm.state.holds)
        arm.run_text(si, sess)
        stats["holds"] += len(arm.state.holds) - pre
    arm.finalize()
    # Amendment D mechanism 2: dream-time self-explanation ledger
    arm.explain_pass()
    stats["pending_captures"] = sum(
        1 for h in arm.state.holds
        if str(h.get("reason", "")).startswith("PENDING_CAPTURE"))
    stats["explained"] = arm.ledger.explained
    stats["_journal_md"] = arm.ledger.journal_markdown()
    for si, sess in enumerate(sessions):
        for row in sess:
            stats["golds"] += 1
            b = arm.store.active_for(row["key"], SUBJECT)
            got = None if b is None else b.value
            hit_rules = cascade.rule_predict(
                {"text": row["text"], "context": None}).get("op") == "observe"
            stats["rules_hit" if hit_rules else "abstained"] += 1
            y = got is not None and P.canonical_key(got) == \
                P.canonical_key(row["value"])
            w = got is not None and not y
            stats["yielded"] += int(y)
            stats["wrong_active"] += int(w)
            if w:
                stats.setdefault("wrong_committed", []).append(
                    (row["key"], P.canonical_key(got)))
            per_row.append({"rules_hit": hit_rules, "yielded": bool(y)})
    stats.update({"trust_supports": arm.trust_events["supports"],
                  "trust_violations": arm.trust_events["violations"],
                  "fs_weight_source": arm.weight_source,
                  "em_converged": arm.em_report.get("converged")})
    return stats, per_row


def stated_map():
    """Registry v2 Amendment B: corpus-wide stated-value set per key
    (evaluation-side only; arms never read it)."""
    m = defaultdict(set)
    for r in load_unpinned():
        m[r["key"]].add(P.canonical_key(r["value"]))
    return m


def decompose_wrong(wrong_committed, stated):
    """Split wrong-committed pairs into hallucination vs rival."""
    halluc = rival = 0
    for key, got_canon in wrong_committed:
        if got_canon in stated.get(key, set()):
            rival += 1
        else:
            halluc += 1
    return {"hallucination_active": halluc, "rival_active": rival}


def run_group2(arm_names):
    rows = load_unpinned()
    sessions = build_sessions(rows)
    out = {"n_sessions": len(sessions), "n_rows": sum(len(s) for s in sessions),
           "seed": SESSION_SEED}
    detail = {}
    stated = stated_map()
    for name in arm_names:
        if name == "judged_dream":
            stats, per_row = run_judged_arm(sessions)
        elif name == "judged_dream_v2":
            stats, per_row = run_judged_v2_arm(sessions)
        else:
            stats, per_row = run_text_arm(name, sessions)
        if stats.get("wrong_committed"):
            stats.update(decompose_wrong(stats["wrong_committed"], stated))
        else:
            stats.update({"hallucination_active": 0, "rival_active": 0})
        missed = [r for r in per_row if not r["rules_hit"]]
        stats["yield_overall"] = (stats["yielded"] / stats["golds"]
                                  if stats["golds"] else 0.0)
        m_golds = len(missed)
        m_yield = sum(r["yielded"] for r in missed) / m_golds if m_golds else 0.0
        stats["missed_golds"] = m_golds
        stats["yield_missed_subset"] = m_yield
        detail[name] = stats
    out["arms"] = detail
    return out


def group2_gates(g2):
    # NOTE(2026-08-23): gate pair applies to staged_dream; when judged_dream
    # is present it is gated separately here too (was hardcoded before the
    # 041119 run -- see that directory's summary.md failure ledger).
    checks = []
    A = g2["arms"]["per_turn"]
    if "staged_dream" in g2["arms"]:
        B = g2["arms"]["staged_dream"]
        checks += [
            ("g2_ingestion_yield_plus_20pts_missed",
             B["yield_missed_subset"] > A["yield_missed_subset"] + 0.20),
            ("g2_wrong_active_not_worse",
             B["wrong_active"] <= A["wrong_active"]),
        ]
    if "judged_dream" in g2["arms"]:
        J = g2["arms"]["judged_dream"]
        checks += [
            ("judged_ingestion_yield_plus_20pts_missed",
             J["yield_missed_subset"] > A["yield_missed_subset"] + 0.20),
            ("judged_wrong_active_not_worse",
             J["wrong_active"] <= A["wrong_active"]),
        ]
    if "judged_dream_v2" in g2["arms"]:
        J2 = g2["arms"]["judged_dream_v2"]
        checks += [
            ("judgedv2_ingestion_yield_plus_20pts_missed",
             J2["yield_missed_subset"] > A["yield_missed_subset"] + 0.20),
            ("judgedv2_hallucination_active_not_worse",
             J2["hallucination_active"] <= A["hallucination_active"]),
        ]
    return checks


# --------------------------------------------------------------------------- verify
def grep_gate():
    """Arms/resolver/staging/silence/kairos must never touch fixture gold."""
    bad = []
    for fname in ("staging.py", "silence.py", "resolver.py", "kairos.py"):
        src = (Path(__file__).resolve().parent / fname).read_text(encoding="utf-8")
        if '"gold"' in src or "'gold'" in src:
            bad.append(fname)
    return bad


def run_verify():
    print("VERIFY â€” prereg Â§6 validity gates")
    bad = grep_gate()
    print(f"  [gate 2] generator-decides-gold grep: {'PASS' if not bad else 'FAIL ' + str(bad)}")
    t1 = run_group1(["per_turn", "staged_dream", "staged_per_turn_resolve"])
    t2 = run_group1(["per_turn", "staged_dream", "staged_per_turn_resolve"])
    det = json.dumps(t1, sort_keys=True) == json.dumps(t2, sort_keys=True)
    print(f"  [gate 1] determinism (double run): {'PASS' if det else 'FAIL'}")
    diff = abs(t1["staged_per_turn_resolve"]["_overall"]
               - t1["per_turn"]["_overall"])
    ok4 = diff <= 0.05
    print(f"  [gate 4] B-pt sanity |{bpt_str(t1)} - "
          f"{t1['per_turn']['_overall']:.3f}| = {diff:.3f} <= 0.05: "
          f"{'PASS' if ok4 else 'FAIL'}")
    print("  [gate 5] full pytest suite must be run separately; see report")
    return {"grep_gate": not bad, "determinism": det, "bpt_diff": diff}


def bpt_str(table):
    return f"{table['staged_per_turn_resolve']['_overall']:.3f}"


# --------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--group", default="both", choices=["g1", "g2", "both"])
    ap.add_argument("--arms", default="per_turn,staged_dream,staged_no_resolve,staged_per_turn_resolve")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()

    if args.verify:
        run_verify()
        return 0

    arm_names = [a.strip() for a in args.arms.split(",") if a.strip()]
    report = {"generated_at_utc": datetime.now(timezone.utc).isoformat(),
              "arms": arm_names}

    if args.group in ("g1", "both"):
        report["g1"] = run_group1(arm_names)
        report["g1_gates"] = [{"name": n, "pass": bool(ok)}
                              for n, ok in group1_gates(report["g1"])]

    if args.group in ("g2", "both"):
        g2_arms = [a for a in arm_names if a != "staged_per_turn_resolve"]
        report["g2"] = run_group2(g2_arms)
        if "per_turn" in g2_arms and "staged_dream" in g2_arms:
            report["g2_gates"] = [{"name": n, "pass": bool(ok)}
                                  for n, ok in group2_gates(report["g2"])]

    gates = report.get("g1_gates", []) + report.get("g2_gates", [])
    supported = bool(gates) and all(g["pass"] for g in gates)
    report["verdict"] = "SUPPORTED" if supported else \
        ("PENDING" if not gates else "FAIL")

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = OUT_ROOT / ts
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in arm_names:
        s = report.get("g2", {}).get("arms", {}).get(name)
        if s and "_journal_md" in s:
            (out_dir / f"self_explanations_{name}.md").write_text(
                s.pop("_journal_md"), encoding="utf-8")
    (out_dir / "results.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")

    print(json.dumps(report["g1"], indent=2, sort_keys=True)
          if "g1" in report else "")
    if "g2" in report:
        print(json.dumps(report["g2"]["arms"], indent=2, sort_keys=True))
    print(f"\nGATES ({report['verdict']}):")
    for g in gates:
        print(f"  [{'PASS' if g['pass'] else 'FAIL'}] {g['name']}")
    print(f"\nArtifacts: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
