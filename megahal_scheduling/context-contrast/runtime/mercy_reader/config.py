"""Mercy Search v0: every fixed number in one place, printed on each card's receipt."""
from pathlib import Path

# 0.4 (2026-10-30): the learner's cue set and its missing-value policy are now named and recorded, so a card
# says which learner produced it. Reading schema: readings-15 (see learner.READINGS_SCHEMA). The four
# search-result readings are part of the live cue set, so TTB ranks on 15 readings x 2 directions = 30 cues,
# not the 22 (11 x 2) that v0.3 and RESULT_SIM_USER_1.md describe. Old cards keep their own receipt.
# 0.5 (2026-11-05): domain_prior is pick-only, per decision (DOMAIN_PRIOR); the "None of these" control is gone
# and Engine.taps([]) is refused; a second pick on a card is refused (engine.AlreadyAnswered). Old cards keep
# their logged readings and old `none` events replay as before.
# 0.6 (2026-11-05): a declared follow-up (Engine.search(..., thread_id)) carries its thread: provider query by
# THREAD_QUERY, the thread's pages re-read from the cache, two thread readings logged but not cued.
VERSION = "MERCY_SEARCH_0.6"
HERE = Path(__file__).resolve().parent
STATE = HERE / "state"                 # event log, page cache; local only, never uploaded
EVENT_LOG = STATE / "events.jsonl"
PAGE_CACHE = STATE / "pages"

# Mercy's fixed pick rule (declared before Roy's first use; changing it is a new version).
# score = rel * (1 + W_TYPE*type + W_PROX*type*prox) * (1 + W_NEW*novelty) * (QUESTION_FACTOR if a question)
# rel = BM25 / best BM25 for this query. Every factor is a weight, never a filter: nothing is removed.
# EXPOSURE: these values were set after reading the 30-record replay (out/replay_001), so those 30 records
# cannot evaluate this rule; Roy's own searches and a fresh blind set can.
W_TYPE = 1.0          # unit holds a value of the asked type
W_PROX = 1.0          # times 1/(1+d), d = token distance from that value to the nearest question anchor
PARTIAL_TYPE = 0.5    # a bare year where a full date was asked counts half
W_NEW = 1.0           # novelty = min(new content tokens not in the question, NEW_CAP) / NEW_CAP
NEW_CAP = 5
QUESTION_FACTOR = 0.5 # a unit that is itself a question ("When did X happen?") rarely answers one
REFERENCE_FACTOR = 0.3  # a bibliography entry ('130. ↑ "Title". *Publisher*.') cites, it doesn't answer
                        # (added after the 10-question live smoke, 2026-10-28; same exposure note applies)
AGREE_TOP = 15        # agreement and rival values are counted over the top-ranked units only

# search and reading
SEARCH_RESULTS = 10   # results asked from the provider (fetched in parallel; the first PAGES_READ that read win)
PAGES_READ = 6        # pages fetched and read
OPTIONS_SHOWN = 5     # Mercy's pick + up to four alternatives, one per page
CARD_MODE = "mercy"   # "mercy" (Mercy's pick on top) or "interleaved" (fixed rule vs learner, unlabelled)
TOP_CARD = "learner"  # whose pick sits on top in mercy mode; the other is recorded as the shadow.
                      # Roy 2026-10-30: "B" (the learner on top; the fixed rule kept in the background)
LEARNER = "ttb"       # which learner is "the learner" in mercy mode: "ttb" or "logit". SIM-USER-2 decides; a swap
                      # needs Roy's yes
TEAMS = ("fixed", "ttb")  # the two rankings an interleaved card drafts from (SIM-USER-1: fixed vs ttb)
LOGIT_READINGS = ("overlap", "bm25", "type_weight", "snippet_overlap", "agreement", "centrality")  # FORMULAS-2 F5s
LOGIT_LR = 0.5        # declared before FORMULAS-2 ran; its sensitivity grid was not used to choose
LOGIT_L2 = 0.01
SHUFFLE_P = 0.2       # share of searches whose alternatives 2..5 are shuffled (position bias)
NEAR_DUP_JACCARD = 0.5  # 7-gram shingle overlap at which two pages count as one source
SIMILAR_COSINE = 0.70   # untyped agreement: MiniLM cosine at which another page "says the same"
DOMAIN_PRIOR = "pick-only-per-decision"   # v0.5; before: "shows-all-cards" (every shown option on every card)
THREAD_QUERY = "question + thread anchors + picked values"   # v0.6 follow-up rule (thread.thread_query)
THREAD_PAGES_READ = 6   # a follow-up re-reads at most this many of its thread's pages from the cache

# fetching
FETCH_TIMEOUT_S = 10
FETCH_MAX_BYTES = 2_000_000
SEARCH_MIN_INTERVAL_S = 2.0
USER_AGENT = "MercySearch/0.1 (personal, local; respects robots.txt)"


def receipt() -> dict:
    import learner as L                       # lazy: learner imports config too (inside OnlineLogit)
    return {"version": VERSION,
            "readings_schema": L.READINGS_SCHEMA, "learner_schema": L.LEARNER_SCHEMA,
            "learner_readings": L.N_READINGS, "learner_cues": L.N_READINGS * 2,
            "missing_policy": L.MISSING_POLICY,
            "domain_prior": DOMAIN_PRIOR, "thread_query": THREAD_QUERY, "thread_pages_read": THREAD_PAGES_READ,
            "w_type": W_TYPE, "w_prox": W_PROX, "partial_type": PARTIAL_TYPE,
            "w_new": W_NEW, "new_cap": NEW_CAP, "question_factor": QUESTION_FACTOR, "agree_top": AGREE_TOP,
            "reference_factor": REFERENCE_FACTOR,
            "pages_read": PAGES_READ, "options_shown": OPTIONS_SHOWN, "shuffle_p": SHUFFLE_P,
            "near_dup_jaccard": NEAR_DUP_JACCARD, "similar_cosine": SIMILAR_COSINE, "top_card": TOP_CARD,
            "learner": LEARNER, "logit_readings": list(LOGIT_READINGS), "logit_lr": LOGIT_LR, "logit_l2": LOGIT_L2}
