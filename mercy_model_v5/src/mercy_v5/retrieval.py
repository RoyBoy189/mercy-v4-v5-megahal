"""Witnessed-response retrieval.

The index combines word BM25 and character 3--5 gram TF-IDF (and, when pool
context vectors are supplied, frozen-MiniLM cosine) using weighted
reciprocal-rank fusion.  It stores source context/response pairs and never
generates or rewrites candidate text.

2026-11-09 (RETRIEVAL-V2; Roy: "I agree lets do this"): the partner turn is
queried sentence by sentence (a question or the last sentence weighs 1.0,
others 0.5); pool contexts mostly covered by the partner turn are preferred
(two-way match); the chooser gets 200 legal lines; and with vectors, a meaning
match over pool contexts joins the fusion.  Every reading is about the pool
row's CONTEXT -- which human exchange to borrow from -- never the line's
resemblance to the partner.  Evidence: experiments/retrieval_v2_20261109/.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .choice import Candidate, CandidateResourceError, ConversationContext
from .repetition import ConversationSurfaces, rejection_reason, surface_key, word_stem
from .text import char_ngrams, content_tokens, response_family, tokens

RETRIEVAL_VERSION = "sentence-twoway-200-v1"
DENSE_SUFFIX = "+minilm-context"
PAIR_FIT_SUFFIX = "+pairfit-receipt"
DEFAULT_LIMIT = 200
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def sentence_queries(text: str) -> list[tuple[str, float]]:
    """A: one query per sentence; a question or the last sentence weighs 1.0, others 0.5."""
    sents = [s.strip() for s in _SENTENCE_SPLIT.split(text or "") if tokens(s)]
    return [(s, 1.0 if (s.rstrip().endswith("?") or i == len(sents) - 1) else 0.5)
            for i, s in enumerate(sents)]


def context_coverage(context: str, partner_stems: set[str]) -> float:
    """B: share of a pool context's content words (any form) that the partner's turn contains."""
    ctx = {word_stem(t) for t in content_tokens(context)}
    return len(ctx & partner_stems) / len(ctx) if ctx else 0.0


@dataclass(frozen=True, slots=True)
class PoolRow:
    corpus: str
    dialogue_id: str
    turn_idx: int
    context: str
    response: str
    direction: str

    @property
    def source_id(self) -> str:
        return f"{self.corpus}:{self.dialogue_id}:{self.turn_idx}"


def load_adjacency_pool(path: str | Path) -> list[PoolRow]:
    source = Path(path)
    if not source.is_file():
        raise CandidateResourceError(f"witnessed response pool is missing: {source}")
    rows: list[PoolRow] = []
    with source.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                raw = json.loads(line)
                row = PoolRow(
                    corpus=str(raw["corpus"]),
                    dialogue_id=str(raw["dialogue_id"]),
                    turn_idx=int(raw["turn_idx"]),
                    context=str(raw["context"]),
                    response=str(raw["response"]),
                    direction=str(raw["direction"]),
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise CandidateResourceError(
                    f"invalid witnessed pool row at line {line_number}: {exc}"
                ) from exc
            if not row.context.strip() or not row.response.strip():
                raise CandidateResourceError(f"blank context/response at line {line_number}")
            rows.append(row)
    if not rows:
        raise CandidateResourceError("witnessed response pool is empty")
    return rows


class _SparseIndex:
    def __init__(self, documents: Sequence[str], *, character: bool = False):
        self.character = character
        self.size = len(documents)
        self.lengths: list[int] = []
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.idf: dict[str, float] = {}
        self.norms: list[float] = [0.0] * self.size
        for doc_id, text in enumerate(documents):
            features = char_ngrams(text) if character else tokens(text)
            counts = Counter(features)
            self.lengths.append(sum(counts.values()))
            for feature, count in counts.items():
                self.postings[feature].append((doc_id, count))
        for feature, posting in self.postings.items():
            self.idf[feature] = math.log((1 + self.size) / (1 + len(posting))) + 1.0
        if character:
            accum = [0.0] * self.size
            for feature, posting in self.postings.items():
                weight = self.idf[feature]
                for doc_id, count in posting:
                    accum[doc_id] += (count * weight) ** 2
            self.norms = [math.sqrt(value) for value in accum]
        self.average_length = sum(self.lengths) / max(1, self.size)

    def bm25(self, query: str, limit: int) -> list[tuple[int, float]]:
        scores: dict[int, float] = defaultdict(float)
        for feature in set(tokens(query)):
            posting = self.postings.get(feature, ())
            if not posting:
                continue
            idf = math.log(1.0 + (self.size - len(posting) + 0.5) / (len(posting) + 0.5))
            for doc_id, frequency in posting:
                length_ratio = self.lengths[doc_id] / max(self.average_length, 1.0)
                denominator = frequency + 1.5 * (1.0 - 0.75 + 0.75 * length_ratio)
                scores[doc_id] += idf * frequency * 2.5 / denominator
        return _top(scores, limit)

    def cosine(self, query: str, limit: int) -> list[tuple[int, float]]:
        features = Counter(char_ngrams(query))
        query_norm = math.sqrt(
            sum((count * self.idf.get(feature, 0.0)) ** 2 for feature, count in features.items())
        )
        if query_norm == 0.0:
            return []
        dots: dict[int, float] = defaultdict(float)
        for feature, query_count in features.items():
            idf = self.idf.get(feature)
            if idf is None:
                continue
            query_weight = query_count * idf
            for doc_id, doc_count in self.postings[feature]:
                dots[doc_id] += query_weight * doc_count * idf
        scores = {
            doc_id: dot / (query_norm * self.norms[doc_id])
            for doc_id, dot in dots.items()
            if self.norms[doc_id] > 0.0
        }
        return _top(scores, limit)


def _top(scores: dict[int, float], limit: int) -> list[tuple[int, float]]:
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:limit]


class WitnessedPoolSource:
    FIELD_WEIGHTS = (("current_partner", 1.0), ("previous_partner", 0.5))

    def __init__(self, rows: Sequence[PoolRow], *, rrf_k: int = 60, dense=None, encoder=None,
                 pair_fit=None):
        if not rows:
            raise CandidateResourceError("cannot index an empty witnessed pool")
        self.rows = tuple(rows)
        contexts = [row.context for row in rows]
        self.word_index = _SparseIndex(contexts)
        self.char_index = _SparseIndex(contexts, character=True)
        self.rrf_k = rrf_k
        if (dense is None) != (encoder is None):
            raise ValueError("pool context vectors and an encoder go together")
        if dense is not None and len(dense) != len(self.rows):
            raise ValueError(f"{len(dense)} context vectors for {len(self.rows)} pool rows")
        self.dense, self.encoder = dense, encoder
        # PAIR-FIT-1 (Roy 2026-11-09: "Receipt only for now"): a per-row score of
        # whether the stored reply fits its own stored context.  It rides on each
        # candidate's metadata and is logged; nothing here or in the chooser reads it.
        if pair_fit is not None and len(pair_fit) != len(self.rows):
            raise ValueError(f"{len(pair_fit)} pair fit scores for {len(self.rows)} pool rows")
        self.pair_fit = pair_fit
        self.version = (RETRIEVAL_VERSION + (DENSE_SUFFIX if dense is not None else "")
                        + (PAIR_FIT_SUFFIX if pair_fit is not None else ""))

    @classmethod
    def from_jsonl(cls, path: str | Path, *, dense=None, encoder=None, pair_fit=None) -> WitnessedPoolSource:
        return cls(load_adjacency_pool(path), dense=dense, encoder=encoder, pair_fit=pair_fit)

    def _dense_ranking(self, vector, depth: int) -> list[tuple[int, float]]:
        """C: cosine against pool contexts, in float32 chunks (vectors may be stored as float16)."""
        import numpy as np

        sims = np.empty(len(self.rows), dtype=np.float32)
        for start in range(0, len(self.rows), 20000):
            block = np.asarray(self.dense[start:start + 20000], dtype=np.float32)
            sims[start:start + len(block)] = block @ vector
        depth = min(depth, len(sims))
        top = np.argpartition(-sims, depth - 1)[:depth]
        return sorted(((int(i), float(sims[i])) for i in top), key=lambda item: (-item[1], item[0]))

    def fused_scores(self, context: ConversationContext, depth: int) -> dict[int, float]:
        fused: dict[int, float] = defaultdict(float)
        queries = sentence_queries(context.current_partner)
        if context.previous_partner.strip():
            queries.append((context.previous_partner, 0.5))
        vectors = None
        if self.dense is not None and queries:
            import numpy as np

            vectors = np.asarray(self.encoder.vectors([q for q, _ in queries]), dtype=np.float32)
            vectors /= np.linalg.norm(vectors, axis=1, keepdims=True).clip(1e-9)
        for index, (query, weight) in enumerate(queries):
            rankings = [self.word_index.bm25(query, depth), self.char_index.cosine(query, depth)]
            if vectors is not None:
                rankings.append(self._dense_ranking(vectors[index], depth))
            for ranking in rankings:
                for rank, (doc_id, _score) in enumerate(ranking, 1):
                    fused[doc_id] += weight / (self.rrf_k + rank)
        if fused:
            stems = {word_stem(t) for t in content_tokens(context.current_partner)}
            pool = sorted(fused, key=lambda d: (-fused[d], d))[:depth]
            by_coverage = sorted(
                pool, key=lambda d: (-context_coverage(self.rows[d].context, stems), -fused[d], d))
            for rank, doc_id in enumerate(by_coverage, 1):
                fused[doc_id] += 1.0 / (self.rrf_k + rank)
        return fused

    def retrieve(
        self,
        context: ConversationContext,
        state: object | None = None,
        *,
        limit: int | None = None,
        retired: Iterable[str] = (),
    ) -> list[Candidate]:
        limit = limit or DEFAULT_LIMIT
        retired_set = set(retired)
        surfaces = ConversationSurfaces.from_state(context, state)
        depth = min(len(self.rows), max(limit * 4, limit + len(retired_set)))
        fused = self.fused_scores(context, depth)
        if not fused:
            # Zero lexical overlap still guesses deterministically from witnessed text.
            fused = {doc_id: 1.0 / (self.rrf_k + doc_id + 1) for doc_id in range(depth)}
        ordered = sorted(fused, key=lambda doc_id: (-fused[doc_id], self.rows[doc_id].source_id))
        ordered.extend(
            doc_id
            for doc_id in range(len(self.rows))
            if doc_id not in fused
        )
        candidates: list[Candidate] = []
        seen_responses: set[str] = set()
        for doc_id in ordered:
            row = self.rows[doc_id]
            normalized = surface_key(row.response)
            move_identity = "witnessed:" + hashlib.sha256(
                f"{row.source_id}\0{normalized}".encode()
            ).hexdigest()[:20]
            if move_identity in retired_set or normalized in seen_responses:
                continue
            candidate = Candidate(
                candidate_id=f"pool:{row.source_id}",
                text=row.response,
                source_context=row.context,
                source_kind="witnessed_pool",
                source_id=row.source_id,
                move_identity=move_identity,
                family_identity=response_family(row.response),
                provenance=(row.source_id,),
                retrieval_score=fused[doc_id],
                metadata={"corpus": row.corpus, "direction": row.direction,
                          **({"pair_fit": float(self.pair_fit[doc_id])} if self.pair_fit is not None else {})},
            )
            if rejection_reason(candidate, surfaces) is not None:
                continue
            seen_responses.add(normalized)
            candidates.append(candidate)
            if len(candidates) == limit:
                break
        if not candidates:
            raise CandidateResourceError("no legal witnessed candidate remains without echo or repetition")
        return candidates

