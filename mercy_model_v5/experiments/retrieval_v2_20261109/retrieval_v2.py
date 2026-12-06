"""RETRIEVAL-V2 (Fable, 2026-11-09). Experimental retrieval source; v5 core is not changed.

Roy, 2026-11-09: "How can you improve retrieval" -> Fable's fixes A-E -> Roy: "Ok let's try that".

  A  sentence queries: the partner turn is split into sentences; each is its own query. A sentence ending in "?"
     or the last sentence has weight 1.0, other sentences 0.5. previous_partner keeps weight 0.5, as in v5.
  B  two-way match: among the fused candidates, rank pool contexts by coverage = share of the context's content
     stems that appear in the partner's current turn (0 if the context has no content word); this ranking is one
     more RRF list with weight 1.0.
  D  deeper: the chooser gets 200 legal lines (v5: 50).
  C  meaning match (separate arm): frozen MiniLM cos(sentence, pool context) per sentence query, as one more RRF
     list per sentence with that sentence's weight.

Never scores a line by resemblance to the partner: every reading is about the pool row's CONTEXT, i.e. which human
exchange to borrow a reply from. The v5 echo rule (repetition.rejection_reason) still decides what is legal.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict

import numpy as np

from mercy_v5.choice import Candidate, CandidateResourceError, ConversationContext
from mercy_v5.repetition import ConversationSurfaces, rejection_reason, surface_key, word_stem
from mercy_v5.retrieval import WitnessedPoolSource
from mercy_v5.text import content_tokens, response_family, tokens

_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SPLIT.split(text or "") if tokens(s)]


def sentence_queries(text: str) -> list[tuple[str, float]]:
    sents = sentences(text)
    return [(s, 1.0 if (s.rstrip().endswith("?") or i == len(sents) - 1) else 0.5) for i, s in enumerate(sents)]


def coverage(context: str, partner_stems: set[str]) -> float:
    ctx = {word_stem(t) for t in content_tokens(context)}
    return len(ctx & partner_stems) / len(ctx) if ctx else 0.0


class RetrievalV2(WitnessedPoolSource):
    def __init__(self, rows, *, dense=None, encoder=None, default_limit: int = 200, rrf_k: int = 60):
        """dense: (N, d) unit-norm MiniLM vectors of the rows' contexts, aligned with rows (arm C only)."""
        super().__init__(rows, rrf_k=rrf_k)
        if (dense is None) != (encoder is None):
            raise ValueError("dense vectors and encoder go together")
        self.dense, self.encoder, self.default_limit = dense, encoder, default_limit

    def fused_scores(self, context: ConversationContext, depth: int) -> dict[int, float]:
        fused: dict[int, float] = defaultdict(float)
        queries = sentence_queries(context.current_partner)
        if context.previous_partner.strip():
            queries.append((context.previous_partner, 0.5))
        dense_q = None
        if self.dense is not None:
            dense_q = np.asarray(self.encoder.vectors([q for q, _ in queries]), dtype=np.float32)
            dense_q /= np.linalg.norm(dense_q, axis=1, keepdims=True).clip(1e-9)
        for qi, (query, weight) in enumerate(queries):
            rankings = [self.word_index.bm25(query, depth), self.char_index.cosine(query, depth)]
            if dense_q is not None:
                sims = self.dense @ dense_q[qi]
                top = np.argpartition(-sims, min(depth, len(sims) - 1))[:depth]
                rankings.append(sorted(((int(i), float(sims[i])) for i in top), key=lambda x: (-x[1], x[0])))
            for ranking in rankings:
                for rank, (doc_id, _s) in enumerate(ranking, 1):
                    fused[doc_id] += weight / (self.rrf_k + rank)
        # B: two-way match over the fused set
        stems = {word_stem(t) for t in content_tokens(context.current_partner)}
        pool = sorted(fused, key=lambda d: (-fused[d], d))[:depth]
        by_cov = sorted(pool, key=lambda d: (-coverage(self.rows[d].context, stems), -fused[d], d))
        for rank, doc_id in enumerate(by_cov, 1):
            fused[doc_id] += 1.0 / (self.rrf_k + rank)
        return fused

    def retrieve(self, context, state=None, *, limit=None, retired=()):
        limit = limit or self.default_limit
        retired_set = set(retired)
        surfaces = ConversationSurfaces.from_state(context, state)
        depth = min(len(self.rows), max(limit * 4, limit + len(retired_set)))
        fused = self.fused_scores(context, depth)
        if not fused:
            fused = {doc_id: 1.0 / (self.rrf_k + doc_id + 1) for doc_id in range(depth)}
        ordered = sorted(fused, key=lambda d: (-fused[d], self.rows[d].source_id))
        ordered.extend(d for d in range(len(self.rows)) if d not in fused)
        candidates, seen = [], set()
        for doc_id in ordered:  # identical to WitnessedPoolSource.retrieve from here on
            row = self.rows[doc_id]
            normalized = surface_key(row.response)
            move_identity = "witnessed:" + hashlib.sha256(f"{row.source_id}\0{normalized}".encode()).hexdigest()[:20]
            if move_identity in retired_set or normalized in seen:
                continue
            candidate = Candidate(
                candidate_id=f"pool:{row.source_id}", text=row.response, source_context=row.context,
                source_kind="witnessed_pool", source_id=row.source_id, move_identity=move_identity,
                family_identity=response_family(row.response), provenance=(row.source_id,),
                retrieval_score=fused.get(doc_id, 0.0), metadata={"corpus": row.corpus, "direction": row.direction})
            if rejection_reason(candidate, surfaces) is not None:
                continue
            seen.add(normalized)
            candidates.append(candidate)
            if len(candidates) == limit:
                break
        if not candidates:
            raise CandidateResourceError("no legal witnessed candidate remains without echo or repetition")
        return candidates
