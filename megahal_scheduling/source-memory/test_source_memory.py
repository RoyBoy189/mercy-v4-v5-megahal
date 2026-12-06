from dataclasses import replace
import unittest

from conversation import Conversation
import test_memory_pass


class SourceMemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup = test_memory_pass.MemoryPassTests
        setup.setUpClass()
        cls.parser = setup.parser
        cls.weights = setup.weights
        cls.interpreter = setup.interpreter

    def setUp(self):
        self.chat = Conversation(self.weights, self.parser, interpreter=self.interpreter)

    def proposal(self):
        self.chat.reply("The briefing is set for Tuesday at noon in the library.")
        return self.chat.reply("Could we move the briefing to Friday?")

    def test_cites_exact_question_that_authorized_the_change(self):
        issued = self.proposal()
        trace = issued["trace"]["dialogue"]["active"]["evidence"]
        self.assertEqual(trace["text"], issued["text"])
        self.assertEqual((trace["recipient"], trace["event"], trace["field"]), ("PARTNER", "briefing", "date"))
        verdict = self.chat.reply("Yes.")["trace"]
        self.assertEqual(verdict["dialogue"]["decisions"][0]["question_id"], trace["question_id"])
        self.assertEqual(verdict["memory"]["actions"][0]["question_id"], trace["question_id"])
        self.assertEqual(verdict["updated"]["date"]["source_id"], "t2")

    def test_missing_receipt_cannot_authorize_an_edit(self):
        self.proposal()
        self.chat.commitments.active = replace(self.chat.commitments.active, evidence=None)
        verdict = self.chat.reply("Yes.")
        self.assertNotEqual(verdict["kind"], "update")
        self.assertEqual(self.chat.schedules["briefing"].slots["date"]["text"], "Tuesday")

    def test_resumed_question_gets_a_new_receipt_and_preserves_proposal_source(self):
        initial = self.proposal()["trace"]["dialogue"]["active"]["evidence"]
        self.chat.reply("What day is the briefing?")
        self.chat.reply("Yes.")
        resumed = self.chat.reply("Back to the briefing change.")["trace"]["dialogue"]["active"]["evidence"]
        self.assertNotEqual(initial["question_id"], resumed["question_id"])
        self.assertIn("t2", resumed["source_ids"])
        update = self.chat.reply("Yes.")["trace"]
        self.assertEqual(update["dialogue"]["decisions"][0]["question_id"], resumed["question_id"])

    def test_qualified_cause_is_visible_to_trace_but_not_asserted(self):
        self.chat.reply("The kettle may switch off because steam heats its thermostat.")
        answer = self.chat.reply("Why does the kettle switch off?")
        self.assertEqual(answer["kind"], "clarification")
        self.assertEqual(answer["trace"]["memory"]["actions"][0]["status"], "qualified")

    def test_negation_inside_the_cause_can_still_explain_an_affirmative_effect(self):
        self.chat.reply("The jar cracked because the lid wasn't vented.")
        answer = self.chat.reply("Why did the jar crack?")
        self.assertEqual(answer["kind"], "explanation")
        self.assertEqual(answer["trace"]["reason"]["text"], "the lid wasn't vented")
