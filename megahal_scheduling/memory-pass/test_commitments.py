import json
from pathlib import Path
import tempfile
import unittest

from commitments import procedure
from conversation import Conversation, WEIGHTS
from selection import GroundedSelector, rank, score_B
from span_ranker import load_parser


class CommitmentsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = load_parser()
        cls.weights = json.loads(WEIGHTS.read_text(encoding="utf-8"))

    def setUp(self):
        self.gold = None
        self.chat = Conversation(self.weights, self.parser,
                                 interpreter=lambda cues: (self.gold or procedure(cues), 1.0))

    def start(self):
        self.chat.reply("The briefing is set for Tuesday at 8 p.m. in the hangar.")
        return self.chat.reply("Could we move the briefing to Friday?")

    def slot(self, role, event="briefing"):
        return self.chat.schedules[event].slots.get(role, {}).get("text")

    def test_confirmation_binds_once_and_cites_the_proposal_and_answer(self):
        question = self.start()
        self.gold = "accept"
        confirmed = self.chat.reply("Yes.")
        self.assertEqual(confirmed["trace"]["confirmed_request"], question["turn_id"])
        self.assertEqual(confirmed["trace"]["updated"]["date"]["source_id"], "t2")
        self.assertIn("t3", confirmed["source_ids"])
        self.assertEqual(self.slot("date"), "Friday")
        self.assertNotIn("updated", self.chat.reply("Yes.")["trace"])

    def test_wrong_field_proposal_and_rejection_return_to_original_question(self):
        self.chat.reply("The briefing is set for Tuesday at 8 p.m.")
        self.gold = "counter"
        proposal = self.chat.reply("6 p.m.")
        self.assertEqual(proposal["kind"], "proposal")
        self.assertEqual(self.slot("clock"), "8 p.m.")
        self.gold = "reject"
        self.assertIn("venue", self.chat.reply("No.")["text"])
        self.gold = "supply"
        self.chat.reply("In the atrium.")
        self.assertEqual(self.slot("place"), "In the atrium")
        self.assertEqual(self.slot("clock"), "8 p.m.")

    def test_accepting_off_field_proposal_resumes_missing_field(self):
        self.chat.reply("The briefing is set for Tuesday at 8 p.m.")
        self.gold = "counter"
        self.chat.reply("6 p.m.")
        self.gold = "accept"
        confirmed = self.chat.reply("Yes.")
        self.assertIn("venue", confirmed["text"])
        self.assertEqual(self.slot("clock"), "6 p.m.")
        self.assertEqual(self.chat.pending, ("briefing", "place"))

    def test_counterproposal_replaces_and_requires_fresh_confirmation(self):
        self.start()
        self.gold = "counter"
        proposed = self.chat.reply("Yes, but make it Saturday.")
        self.assertEqual(proposed["kind"], "proposal")
        self.assertEqual(self.slot("date"), "Tuesday")
        self.gold = "accept"
        self.chat.reply("Go ahead.")
        self.assertEqual(self.slot("date"), "Saturday")

    def test_model_guess_cannot_commit_after_counterproposal_or_off_topic_affirmation(self):
        self.start()
        self.gold = "accept"
        self.chat.reply("Yes, but make it Saturday.")
        self.chat.reply("Yes, I already booked lunch.")
        self.assertEqual(self.slot("date"), "Tuesday")

    def test_suspended_proposal_requires_explicit_return_and_fresh_answer(self):
        self.start()
        self.chat.reply("The tour is set for Sunday at noon in the annex.")
        self.gold = "accept"
        self.chat.reply("Yes.")
        self.assertEqual(self.slot("date"), "Tuesday")
        resumed = self.chat.reply("Back to the briefing change, yes.")
        self.assertEqual(resumed["kind"], "proposal")
        self.assertEqual(self.slot("date"), "Tuesday")
        self.chat.reply("Yes.")
        self.assertEqual(self.slot("date"), "Friday")

    def test_edits_and_cancellation_retire_suspended_proposals(self):
        for edit, expected in (("Move the briefing to Thursday.", "Thursday"),
                               ("The briefing was canceled.", "Tuesday")):
            with self.subTest(edit=edit):
                self.setUp()
                self.start()
                self.chat.reply("Where is the briefing?")
                self.chat.reply(edit)
                self.assertEqual(self.chat.reply("Back to the briefing change.")["kind"], "clarification")
                self.chat.reply("Yes.")
                self.assertEqual(self.slot("date"), expected)

    def test_correction_requires_a_resolved_target(self):
        self.chat.reply("The east rehearsal is set for Tuesday at noon in the hall.")
        self.chat.reply("The west rehearsal is set for Friday at noon in the shed.")
        self.assertEqual(self.chat.reply("Actually, in the blue room.")["kind"], "disambiguation")
        self.assertEqual(self.slot("place", "west rehearsal"), "in the shed")
        self.chat.reply("Where is the west rehearsal?")
        self.chat.reply("Actually, in the blue room.")
        self.assertEqual(self.slot("place", "west rehearsal"), "in the blue room")

    def test_place_and_date_proposals_touch_only_the_confirmed_slot(self):
        self.start()
        place = self.chat.reply("How about moving the briefing to the annex?")
        self.assertEqual(place["trace"]["dialogue"]["active"]["role"], "place")
        self.gold = "accept"
        self.chat.reply("Yes.")
        self.assertEqual(self.slot("place"), "to the annex")
        self.assertEqual(self.slot("date"), "Tuesday")


class SelectionTest(unittest.TestCase):
    def test_maxsim_menu_idf_and_deterministic_ties(self):
        x, y = [1.0, 0.0], [0.0, 1.0]
        self.assertGreater(score_B([(1, x), (2, y)], [[(1, x)], [(1, y), (2, y)]])[1], 0.5)

        class Encoder:
            def scores(self, question, texts, method):
                return [0.5, 0.5]

        menu = [{"id": "z", "text": "First."}, {"id": "a", "text": "Second."}]
        self.assertEqual(rank("When?", menu, "b", Encoder())["selected"], "z")

    def test_unavailable_encoder_and_ineligible_alternative_keep_grounded_reply(self):
        menu = [{"id": "a", "kind": "answer", "text": "First.", "source_ids": ["t1"]},
                {"id": "b", "kind": "answer", "text": "Second.", "source_ids": ["t2"]}]
        with tempfile.TemporaryDirectory() as directory:
            selector = GroundedSelector("b", Path(directory))
            self.assertEqual(selector("When?", menu, ["t1"])["status"], "fixed")
            menu[1]["source_ids"] = ["t1"]
            result = selector("When?", menu, ["t1"])
            self.assertEqual((result["selected"], result["status"]), ("a", "encoder_unavailable"))
