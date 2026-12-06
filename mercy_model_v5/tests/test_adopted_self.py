from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from experiments.adopted_self import intake, relatedness, runner, schema, voice
from experiments.adopted_self.ledger import LedgerEvent, OfferedSelfQuestion, SelfCommitmentLedger
from experiments.adopted_self.schema import Prompt
from experiments.integrity import assert_freeze, sha256, write_json


def prompt(
    prompt_id: str,
    text: str,
    options: tuple[str, str],
    *,
    mood: str = "preference",
    relation: str = "source",
    alignment: str = "straight",
) -> Prompt:
    return Prompt(
        prompt_id,
        prompt_id.split(":")[0],
        "test",
        text,
        True,
        mood,
        options,
        relation,
        alignment,
        "none",
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Would you rather read quietly or listen to music?", ("read quietly", "listen to music")),
        ("Which fits you better: tea or coffee?", ("tea", "coffee")),
        ("Do you prefer a window seat or an aisle seat?", ("a window seat", "an aisle seat")),
    ],
)
def test_option_extractor_binary_questions(text, expected):
    assert intake.extract_options(text).options == expected


def test_option_extractor_rejects_multi_or_and_identical():
    assert intake.extract_options("Tea or coffee or water?").options is None
    assert intake.extract_options("Tea or tea?").options is None


def test_option_extractor_learns_question_prefix_without_identity_ontology():
    training = prompt(
        "f:source",
        "Do you see yourself as more patient or more impulsive?",
        ("more patient", "more impulsive"),
        mood="being",
    )
    extractor = intake.OptionSpanExtractor.fit([training])
    assert extractor.extract(training.text).options == training.options


def test_exact_anchor_is_order_independent():
    left = prompt("f:source", "Tea or coffee?", ("tea", "coffee"))
    right = prompt("f:exact", "Coffee or tea?", ("coffee", "tea"), relation="exact", alignment="crossed")
    unrelated = prompt("g:source", "Rain or sun?", ("rain", "sun"))
    assert relatedness.exact_match(left, right)
    assert not relatedness.exact_match(left, unrelated)


def offer(event_id="p1", *, options=("tea", "coffee"), eligible=True, session="a"):
    return LedgerEvent(
        event_id,
        "partner_offer",
        "partner",
        session,
        1,
        {
            "text": "Tea or coffee?",
            "mood": "preference",
            "options": list(options),
            "eligible": eligible,
            "exclusion_reason": "none" if eligible else "operational_capability",
        },
    )


def answer(event_id="m1", *, offer_id="p1", chosen="tea", supersedes=None, session="a"):
    payload = {"offer_event_id": offer_id, "chosen_option": chosen}
    if supersedes:
        payload["supersedes"] = supersedes
    return LedgerEvent(event_id, "mercy_self_answer", "mercy", session, 1, payload)


def test_offer_and_reaction_cannot_write_commitment():
    book = SelfCommitmentLedger()
    book.observe(offer())
    assert not book.active()
    book.observe(
        LedgerEvent("r1", "partner_reaction", "partner", "a", 2, {"source_mercy_event_id": "m0", "reaction": "❤️"})
    )
    assert not book.active()


def test_mercy_answer_authorizes_global_cross_partner_commitment():
    book = SelfCommitmentLedger()
    book.observe(offer())
    made = book.observe(answer())[0]
    question = OfferedSelfQuestion("p2", "Coffee or tea?", "preference", ("coffee", "tea"))
    result = book.resolve(question)
    assert made.scope == "mercy_global"
    assert result.route == "exact"
    assert result.aligned_option == "tea"


def test_partner_contradiction_is_inert_and_mercy_can_supersede():
    book = SelfCommitmentLedger()
    book.observe(offer())
    first = book.observe(answer())[0]
    before = book.receipt()
    book.observe(LedgerEvent("c1", "partner_contradiction", "partner", "b", 2, {"text": "No, coffee."}))
    assert len(book.active()) == 1
    second = book.observe(answer("m2", chosen="coffee", supersedes=first.commitment_id, session="b"))[0]
    assert second.supersedes == first.commitment_id
    assert book.state.commitments[first.commitment_id].status == "superseded"
    assert before["commitments"][0]["status"] == "active"


def test_ineligible_offer_cannot_authorize_commitment():
    book = SelfCommitmentLedger()
    book.observe(offer(eligible=False))
    with pytest.raises(ValueError, match="ineligible"):
        book.observe(answer())


def test_duplicate_event_and_missing_provenance_refused():
    book = SelfCommitmentLedger()
    book.observe(offer())
    with pytest.raises(ValueError, match="duplicate"):
        book.observe(offer())
    with pytest.raises(ValueError, match="witnessed offer"):
        SelfCommitmentLedger().observe(answer())


def test_restart_rebuild_is_byte_identical():
    events = [offer(), answer()]
    first = SelfCommitmentLedger()
    second = SelfCommitmentLedger()
    assert first.rebuild(events) == second.rebuild(events)
    assert json.dumps(first.receipt(), sort_keys=True) == json.dumps(second.receipt(), sort_keys=True)


@pytest.mark.parametrize(
    ("text", "mood", "options", "selected", "expected"),
    [
        ("Would you rather read or listen?", "preference", ("read", "listen"), "read", "I would rather read."),
        ("Are you quiet or outgoing?", "being", ("quiet", "outgoing"), "outgoing", "I am outgoing."),
        ("Do you sing or dance?", "doing", ("sing", "dance"), "dance", "I dance."),
        ("Do you have cats or dogs?", "having", ("cats", "dogs"), "cats", "I have cats."),
    ],
)
def test_bounded_voice_preserves_mood(text, mood, options, selected, expected):
    result = voice.voice_commitment(OfferedSelfQuestion("q", text, mood, options), selected)
    assert result.available
    assert result.text == expected


def test_voice_rejects_unoffered_and_ineligible_content():
    question = OfferedSelfQuestion("q", "Tea or coffee?", "preference", ("tea", "coffee"))
    assert not voice.voice_commitment(question, "juice").available
    blocked = OfferedSelfQuestion(
        "q2", "Did you visit Rome or Paris?", "none", ("rome", "paris"), False, "past_event"
    )
    assert not voice.voice_commitment(blocked, "rome").available


def test_voice_requires_exactly_two_options():
    malformed = OfferedSelfQuestion("q", "Tea?", "preference", ("tea",))
    result = voice.voice_commitment(malformed, "tea")
    assert not result.available
    assert result.reason == "requires_exactly_two_options"


def test_authored_population_is_balanced_and_independent():
    families, development, confirmation = runner._load_base()
    assert len(families) == 80
    assert len(development) == len(confirmation) == 40
    assert {item.family_id for item in development}.isdisjoint(
        {item.family_id for item in confirmation}
    )
    assert all(
        sum(item.author == author and item.mood == mood for item in development) == 5
        for author in ("a", "b")
        for mood in schema.MOODS
    )


def test_fit_stage_cannot_open_confirmation_key():
    source = inspect.getsource(runner.fit_predict)
    assert "confirmation_key.sealed" not in source


def test_imports_have_no_network_or_production_dependencies():
    directory = Path(runner.HERE)
    text = "\n".join(path.read_text(encoding="utf-8") for path in directory.glob("*.py"))
    assert "requests" not in text
    assert "urllib" not in text
    assert "from mercy_v5" not in text
    assert "import mercy_v5" not in text


def test_freeze_refuses_hash_tampering(tmp_path):
    protected = tmp_path / "protected.txt"
    protected.write_text("sealed\n", encoding="utf-8")
    write_json(
        tmp_path / "DESIGN_FREEZE.json",
        {"files": {"protected.txt": sha256(protected)}},
    )
    assert_freeze(tmp_path, "DESIGN_FREEZE.json")
    protected.write_text("changed\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="design freeze mismatch"):
        assert_freeze(tmp_path, "DESIGN_FREEZE.json")

