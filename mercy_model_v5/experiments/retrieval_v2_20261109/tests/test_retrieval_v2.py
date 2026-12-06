import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]
from mercy_v5 import ConversationContext, PoolRow  # noqa: E402
from mercy_v5.repetition import ConversationSurfaces, rejection_reason  # noqa: E402
from retrieval_v2 import RetrievalV2, coverage, sentence_queries  # noqa: E402


def test_sentence_queries_weight_questions_and_last():
    q = sentence_queries("Hi Mercy. It's a quiet Saturday in Milwaukee. How's your morning going?")
    assert [w for _, w in q] == [0.5, 0.5, 1.0]
    assert sentence_queries("at spoke. the bike shop i work at.")[-1][1] == 1.0


def test_coverage_is_share_of_context_words_the_partner_said():
    assert coverage("i work at a coffee shop but i hate it", {"work", "shop", "bike"}) == 2 / 4
    assert coverage("how so ?", {"work"}) == 0.0


def rows():
    return [PoolRow("t", "milw", 1, "i live in milwaukee i am in quality", "the school i teach at is far away", "a->b"),
            PoolRow("t", "morning", 1, "how has your morning been going so far", "pretty relaxed, coffee and a book", "a->b"),
            PoolRow("t", "x", 1, "unrelated chatter about trains", "trains are loud", "a->b")]


def test_question_sentence_outranks_a_rare_detail_word():
    ctx = ConversationContext("s", 1, "It's a quiet Saturday here in Milwaukee. How's your morning going?")
    got = RetrievalV2(rows()).retrieve(ctx)
    assert got[0].source_id == "t:morning:1"


def test_every_returned_line_is_legal_under_the_echo_rule():
    ctx = ConversationContext("s", 1, "How's your morning going? I'm reading a book.")
    surfaces = ConversationSurfaces.from_state(ctx, None)
    got = RetrievalV2(rows()).retrieve(ctx)
    assert got and all(rejection_reason(c, surfaces) is None for c in got)
    assert "t:morning:1" not in {c.source_id for c in got}  # its reply says "book"
