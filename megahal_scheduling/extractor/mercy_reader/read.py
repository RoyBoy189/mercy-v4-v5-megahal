"""ENA reading for Mercy Search: pages -> exact-span units -> scored candidates.

score = rel * (1 + W_TYPE*type + W_PROX*type*prox) * (1 + W_NEW*novelty, untyped questions only)
        * (QUESTION_FACTOR if a question) * (REFERENCE_FACTOR if a bibliography entry)
rel is BM25 relative to the query's best unit; type is how well the unit's best value fits the asked type;
prox = 1/(1+d), d the token distance from that value to the nearest question anchor; novelty counts content
words the question does not already contain. Every unit stays a candidate; nothing is filtered.
"""
from __future__ import annotations

import re

from . import answer_types as AT, config as C
from .vendor.bm25 import BM25Index
from .vendor.text import STOPWORDS

# Byte-for-byte the web_v1 / web_answer_v2 sentence regex.
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])")
_TOKEN = re.compile(r"[a-z0-9]+")
_CITATION = re.compile(r"\[\d{1,3}\]")
_TABLE_RULE = re.compile(r"^\|?\s*:?-{3,}")
# bibliography entries: '130. ↑ "Title". Publisher.'  /  '- ↑ "Title".'  /  '^ Smith'  /  a bare '"Title".'
_BULLET = r"^\s*(?:[-*•]\s*)?(?:\d{1,4}\.\s*)?"
_REFERENCE = re.compile(_BULLET + r"(?:↑|\^)|" + _BULLET +
                        r"[\"“][^\"”]{3,200}[\"”]\.?(?:\s+\*?[A-Z][^.]{0,80}\*?\.?)?\s*$")


_NON_WORD = re.compile(r"\W+")


def _norm(s):
    return _NON_WORD.sub(" ", (s or "").lower()).strip()


def search_readings(row: dict, page: dict, results: list) -> dict:
    """Readings from the search results themselves, as FORMULAS-1 defined them (analysis/formulas_1.py:40-55):
    snippet_support  how many result snippets (+ titles) contain the unit's value
    snippet_overlap  best share of the unit's words found in one snippet
    search_rank      minus the page's search ordinal (higher = earlier result)
    depth            minus log(1 + the unit's start offset) (higher = earlier in the page)"""
    import math
    snips = [_norm((r.get("snippet") or "") + " " + (r.get("title") or "")) for r in results]
    v = _norm(row["value"]["norm"]) if row.get("value") else ""
    q = set(_norm(row["text"]).split())
    ordinal = page.get("ordinal")
    return {"snippet_support": sum(1 for s in snips if len(v) > 1 and f" {v} " in f" {s} "),
            "snippet_overlap": max((len(q & set(s.split())) / max(len(q), 1) for s in snips), default=0),
            "search_rank": -(10 if ordinal is None else ordinal),
            "depth": -math.log1p(row["start"])}


def thread_readings(row: dict, page: dict, thread: dict | None) -> dict:
    """Two readings of the thread (v0.6), LOGGED on every option but NOT in learner.READINGS until a kill test
    admits them (LEARNER_VERSIONS.md §7):
    thread_overlap  share of the thread's literal tokens (its anchors + the values the user picked) found in the
                    unit's own tokens
    thread_page     1 if the unit's page is one the thread had already read (kind "thread"), else 0
    Both are None on a card that is not a follow-up: unmeasured, not zero. They read what the user asked and
    tapped and what the unit says; they encode no answer to the current question and no rule's decision."""
    if not thread:
        return {"thread_overlap": None, "thread_page": None}
    toks = thread.get("tokens") or []
    unit = set(row["tokens"])
    return {"thread_overlap": (len(unit & set(toks)) / len(toks)) if toks else None,
            "thread_page": int(page.get("kind") == "thread")}


_LEADING_TITLE = re.compile(_BULLET + r"[\"“]([^\"”]{3,300})[\"”]")


def is_reference(text: str) -> bool:
    """A bibliography entry: the patterns above, or a unit that opens with a quoted title making up at least
    half of it ('"Restoring the Senate Building - Canada.ca". www.tpsgc-pwgsc.gc.ca.')."""
    if _REFERENCE.search(text):
        return True
    m = _LEADING_TITLE.match(text)
    return bool(m) and len(m.group(0)) >= 0.5 * len(text.strip())


def tokens_with_positions(text: str):
    """Lower-case tokens without stopwords, as (token, char offset); citation markers like [12] skipped."""
    cites = [m.span() for m in _CITATION.finditer(text)]
    out = []
    for m in _TOKEN.finditer(text.lower()):
        if m.group(0) in STOPWORDS or any(a <= m.start() < b for a, b in cites):
            continue
        out.append((m.group(0), m.start()))
    return out


def units(text: str):
    """Units with exact spans: table rows (a row carries its table's header tokens for BM25 only) and
    sentences within each line. text[start:end] == unit text, always."""
    out, header, pos = [], None, 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        start = pos + (len(line) - len(line.lstrip()))
        pos += len(line)
        if not stripped:
            header = None
            continue
        if stripped.startswith("|"):
            if _TABLE_RULE.match(stripped):
                continue
            row = {"start": start, "end": start + len(stripped), "text": stripped, "kind": "row",
                   "context": header or ""}
            header = header if header is not None else stripped
            out.append(row)
            continue
        header = None
        cursor = start
        for part in (p.strip() for p in SENT_SPLIT.split(stripped)):
            if not part:
                continue
            s = text.find(part, cursor)
            out.append({"start": s, "end": s + len(part), "text": part, "kind": "sentence", "context": ""})
            cursor = s + len(part)
    for u in out:
        assert text[u["start"]:u["end"]] == u["text"], "unit source binding failed"
    return out


def _best_value(unit_text, toks, qtype, question, anchors, question_norms):
    """The unit's value of the asked type with the best type + proximity term (None if it holds none)."""
    best = None
    for v in AT.find_values(unit_text, qtype, question):
        if v["norm"] in question_norms:          # a value the question already states is not an answer
            continue
        vi = next((i for i, (_, p) in enumerate(toks) if p >= v["start"]), len(toks))
        # distance to question words OUTSIDE the value ("Canada West" is not next to "Canada")
        outside = [i for i, (t, p) in enumerate(toks) if t in anchors and not (v["start"] <= p < v["end"])]
        d = min((abs(vi - a) for a in outside), default=None)
        prox = 0.0 if d is None else 1.0 / (1.0 + d)
        term = 1.0 + C.W_TYPE * v["weight"] + C.W_PROX * v["weight"] * prox
        if best is None or term > best["term"]:
            best = {"value": v, "prox": prox, "distance": d, "term": term}
    return best


def candidates(question: str, pages: list, extra_anchors=None):
    """All units of all pages, scored and ranked. pages: [{url, title, text, ordinal, domain, ...}].
    `extra_anchors` (v0.6): a follow-up's thread words, added after the question's own anchors; they count for
    BM25, prox and overlap exactly as the question's own words do. Without them this is byte-for-byte v0.5."""
    qtype, anchors = AT.classify(question)
    anchors = anchors + [a for a in (extra_anchors or []) if a not in anchors]
    anchor_set = set(anchors)
    question_norms = {v["norm"] for v in AT.find_values(question, qtype, question)}
    rows = []
    for pi, page in enumerate(pages):
        for ui, u in enumerate(units(page["text"])):
            toks = tokens_with_positions(u["text"])
            rows.append({"page": pi, "unit": ui, "start": u["start"], "end": u["end"], "text": u["text"],
                         "kind": u["kind"], "tokens": [t for t, _ in tokens_with_positions(u["context"])] +
                         [t for t, _ in toks], "_toks": toks})
    if not rows:
        return qtype, anchors, []
    question_words = {t for t, _ in tokens_with_positions(question)}
    bm25 = BM25Index([r["tokens"] for r in rows]).score(anchors or sorted(question_words))
    top = float(bm25.max()) if len(bm25) and bm25.max() > 0 else 1.0
    for r, b in zip(rows, bm25):
        toks = r.pop("_toks")
        best = _best_value(r["text"], toks, qtype, question, anchor_set, question_norms)
        new = len({t for t, _ in toks} - question_words)
        r["bm25"] = float(b)
        r["rel"] = float(b) / top
        r["type_weight"] = best["value"]["weight"] if best else 0.0
        r["prox"] = best["prox"] if best else 0.0
        r["value"] = best["value"] if best else None
        r["novelty"] = min(new, C.NEW_CAP) / C.NEW_CAP
        r["is_question"] = r["text"].rstrip(" \"'”)").endswith("?")
        r["is_reference"] = is_reference(r["text"])
        # novelty stands in for "adds an answer" only when no answer type is asked; for typed questions the
        # value itself is the new information, and long word-rich sentences must not outscore it
        new_factor = (1.0 + C.W_NEW * r["novelty"]) if qtype is None else 1.0
        r["score"] = (r["rel"] * (best["term"] if best else 1.0) * new_factor
                      * (C.QUESTION_FACTOR if r["is_question"] else 1.0)
                      * (C.REFERENCE_FACTOR if r["is_reference"] else 1.0))
        r["overlap"] = len(anchor_set & set(r["tokens"]))
        r["length"] = len(r["text"])
    rows.sort(key=lambda r: (-r["score"], pages[r["page"]]["ordinal"], r["unit"]))
    return qtype, anchors, rows
